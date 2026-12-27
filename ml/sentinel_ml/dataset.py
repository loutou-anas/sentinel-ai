"""Download selected official CSV objects and process them in bounded chunks."""
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

import numpy as np
import pandas as pd

from .schema import FEATURES, LABEL, KNOWN_ATTACKS, normalized, resolve_columns

DATASET_CITATION = "https://registry.opendata.aws/cse-cic-ids2018/"
DATASET_INFO = "https://www.unb.ca/cic/datasets/ids-2018.html"
BUCKET = "https://cse-cic-ids2018.s3.ca-central-1.amazonaws.com/"
PREFIX = "Processed Traffic Data for ML Algorithms/"
SPLITS = {
    "train": (
        "Wednesday-14-02-2018_TrafficForML_CICFlowMeter.csv",
        "Thursday-15-02-2018_TrafficForML_CICFlowMeter.csv",
    ),
    "validation": ("Friday-16-02-2018_TrafficForML_CICFlowMeter.csv",),
    "test": ("Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv",),
}
SEED = 42
CHUNK_SIZE = 40_000

def write_json(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)

def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()

def url_for(filename):
    if filename not in {f for files in SPLITS.values() for f in files}:
        raise ValueError("Unknown dataset filename")
    return BUCKET + quote(PREFIX + filename, safe="/")

def download(raw_dir):
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for split, filenames in SPLITS.items():
        for filename in filenames:
            url = url_for(filename)
            target = raw_dir / filename
            print(f"Checking {filename}...", flush=True)
            with urlopen(Request(url, method="HEAD"), timeout=60) as response:
                size = int(response.headers["Content-Length"])
                etag = response.headers.get("ETag", "")
            if not target.exists() or target.stat().st_size != size:
                if shutil.disk_usage(raw_dir).free < size + 100*1024*1024:
                    raise OSError("Not enough disk space for the next dataset file")
                partial = target.with_suffix(".csv.part")
                total = 0
                last_report = time.monotonic()
                with urlopen(Request(url, headers={"If-Match": etag} if etag else {}), timeout=60) as response, partial.open("wb") as output:
                    for block in iter(lambda: response.read(1024*1024), b""):
                        output.write(block)
                        total += len(block)
                        if time.monotonic() - last_report > 4:
                            print(f"  {total / size:.0%} ({total / 2**20:.0f} MiB)", flush=True)
                            last_report = time.monotonic()
                if total != size:
                    raise OSError(f"Incomplete download for {filename}: {total} != {size}")
                os.replace(partial, target)
            digest = sha256_file(target)
            print(f"  Ready: {size / 2**20:.1f} MiB, SHA256 {digest[:16]}...", flush=True)
            manifest.append({"split": split, "filename": filename, "bytes": size,
                             "sha256": digest, "url": url, "etag": etag})
    write_json(raw_dir / "download_manifest.json", {
        "dataset": "CSE-CIC-IDS2018", "citation": DATASET_CITATION,
        "source": DATASET_INFO, "files": manifest,
    })
    print("All four CSV files are ready.", flush=True)

def clean_chunk(chunk, mapping):
    labels = chunk[mapping[LABEL]].fillna("").map(normalized)
    repeated = labels.eq("label")
    missing = labels.eq("")
    unknown = set(labels[~repeated & ~missing].unique()) - KNOWN_ATTACKS - {"benign"}
    if unknown:
        raise ValueError(f"Unexpected labels (inspect source before mapping): {sorted(unknown)}")
    valid_label = ~(repeated | missing)
    numeric = pd.DataFrame({
        name: pd.to_numeric(chunk[mapping[name]], errors="coerce")
        for name in FEATURES
    }).astype("float32")
    numeric = numeric.where(np.isfinite(numeric) & (numeric >= 0))
    enough_values = numeric.notna().sum(axis=1) >= len(FEATURES)*0.75
    keep = valid_label & enough_values
    result = numeric.loc[keep].copy()
    result["target"] = labels.loc[keep].ne("benign").astype("int8")
    return result, {
        "raw_rows": len(chunk),
        "repeated_headers": int(repeated.sum()),
        "missing_labels": int(missing.sum()),
        "too_many_invalid_features": int((valid_label & ~enough_values).sum()),
        "eligible_rows": int(keep.sum()),
        "eligible_malicious": int(result["target"].sum()),
    }

def sample_file(path, limit, seed, chunk_size=CHUNK_SIZE):
    """Uniform random-priority sample of eligible rows (before deduplication)."""
    path = Path(path)
    if limit < 1 or chunk_size < 1:
        raise ValueError("Sampling parameters must be positive")
    header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
    mapping = resolve_columns(header.columns)
    rng = np.random.default_rng(seed)
    sample = None
    counts = {}
    for chunk in pd.read_csv(path, usecols=list(mapping.values()), dtype=str,
                             chunksize=chunk_size, encoding="utf-8-sig"):
        cleaned, stats = clean_chunk(chunk, mapping)
        for key, value in stats.items():
            counts[key] = counts.get(key, 0) + value
        if cleaned.empty:
            continue
        cleaned["_priority"] = rng.random(len(cleaned))
        candidate = cleaned if sample is None else pd.concat([sample, cleaned], ignore_index=True)
        sample = candidate.nsmallest(limit, "_priority")
    if sample is None:
        raise ValueError(f"No eligible network flows in {path.name}")
    sample = sample.drop(columns="_priority").reset_index(drop=True)
    counts.update({"sampled_rows": len(sample), "sampled_malicious": int(sample["target"].sum())})
    return sample, counts

def deduplicate_splits(samples):
    """Remove conflicting/duplicate rows within each split and overlap with earlier splits."""
    seen = set()
    splits, stats = {}, {}
    for split in ("train", "validation", "test"):
        frame = samples[split].copy()
        fingerprints = pd.util.hash_pandas_object(frame[list(FEATURES)], index=False)
        frame["_fingerprint"] = fingerprints
        conflicting = frame.groupby("_fingerprint")["target"].nunique().gt(1)
        conflicts = set(conflicting[conflicting].index)
        conflict_mask = frame["_fingerprint"].isin(conflicts)
        clean = frame.loc[~conflict_mask].copy()
        mask = clean["_fingerprint"].duplicated()
        duplicates = int(mask.sum())
        clean = clean.loc[~mask].copy()
        mask = clean["_fingerprint"].isin(seen)
        overlap = int(mask.sum())
        clean = clean.loc[~mask].copy()
        seen.update(clean["_fingerprint"].tolist())
        clean = clean.drop(columns="_fingerprint").reset_index(drop=True)
        stats[split] = {
            "before_dedup": len(frame), "conflicting_rows_removed": int(conflict_mask.sum()),
            "within_split_duplicates_removed": duplicates, "cross_split_overlap_removed": overlap,
            "rows": len(clean), "benign": int((clean["target"] == 0).sum()),
            "malicious": int((clean["target"] == 1).sum()),
            "missing_feature_values": int(clean[list(FEATURES)].isna().sum().sum()),
        }
        if clean["target"].nunique() != 2:
            raise ValueError(f"{split} has fewer than two classes after cleaning: {stats[split]}")
        splits[split] = clean
    return splits, stats

def prepare(raw_dir, rows_per_file, seed=SEED):
    raw_dir = Path(raw_dir)
    inputs, samples = [], {}
    for split, filenames in SPLITS.items():
        frames = []
        for filename in filenames:
            path = raw_dir / filename
            if not path.is_file():
                raise FileNotFoundError(f"Missing {path}. Run download first.")
            print(f"Reading {split}: {filename}", flush=True)
            frame, counts = sample_file(path, rows_per_file, seed + len(inputs))
            frames.append(frame)
            entry = {"split": split, "filename": filename, "bytes": path.stat().st_size,
                     "sha256": sha256_file(path), **counts}
            inputs.append(entry)
            print(json.dumps(entry, indent=2), flush=True)
        samples[split] = pd.concat(frames, ignore_index=True)
    splits, stats = deduplicate_splits(samples)
    print("Final split counts:", json.dumps(stats, indent=2), flush=True)
    return splits, {"files": inputs, "splits": stats, "rows_per_file": rows_per_file, "seed": seed}
