"""Grouped development experiment using only the four already-inspected days.

This is a known-scenario diagnostic, not a new independent cross-day test.
Never promote this development artifact automatically.
"""
from collections import Counter
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import uuid

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import roc_curve
from sklearn.model_selection import StratifiedGroupKFold

from .dataset import (
    CHUNK_SIZE, DATASET_CITATION, DATASET_INFO, SEED, SPLITS, sha256_file, write_json,
)
from .schema import FEATURES, KNOWN_ATTACKS, LABEL, normalized
from .training import make_model, metrics, package_versions

# An explicit allowlist: only statistical flow attributes, never IPs, ports,
# timestamps, record IDs, labels or source days. Use optional columns only
# if present in every input file.
OPTIONAL_FEATURES = (
    "Protocol", "Fwd Pkt Len Min", "Bwd Pkt Len Min", "Flow IAT Min",
    "Fwd IAT Tot", "Fwd IAT Std", "Fwd IAT Max", "Fwd IAT Min",
    "Bwd IAT Tot", "Bwd IAT Std", "Bwd IAT Max", "Bwd IAT Min",
    "Flow Byts/s", "Flow Pkts/s", "Fwd Pkts/s", "Bwd Pkts/s",
    "Pkt Len Min", "Pkt Len Max", "Pkt Len Mean", "Pkt Len Std", "Pkt Len Var",
    "PSH Flag Cnt", "URG Flag Cnt", "ECE Flag Cnt", "Down/Up Ratio",
    "Pkt Size Avg", "Fwd Seg Size Avg", "Bwd Seg Size Avg",
    "Subflow Fwd Pkts", "Subflow Fwd Byts", "Subflow Bwd Pkts", "Subflow Bwd Byts",
)
DEV_SPLITS = ("train", "validation", "development_evaluation")
MAX_FPR = 0.05
BLOCK_MINUTES = 15
DEV_VERSION = "0.3.1-development"

def column_map(headers):
    accepted = {normalized(col): col for col in (*FEATURES, *OPTIONAL_FEATURES, LABEL, "Timestamp")}
    found = {}
    for actual in headers:
        key = normalized(actual)
        if key in accepted:
            canonical = accepted[key]
            if canonical in found:
                raise ValueError(f"Duplicate recognized header: {canonical}")
            found[canonical] = actual
    missing = [column for column in (*FEATURES, LABEL, "Timestamp") if column not in found]
    if missing:
        raise ValueError(f"Required columns absent: {missing}")
    return found

def choose_features(maps):
    return list(FEATURES) + [name for name in OPTIONAL_FEATURES if all(name in m for m in maps)]

def sample_day(path, mapping, features, limit, seed, chunk_size=CHUNK_SIZE):
    rng = np.random.default_rng(seed)
    sample = None
    stats = Counter()
    raw_labels = Counter()
    for chunk in pd.read_csv(path, usecols=[mapping[name] for name in (*features, LABEL, "Timestamp")],
                             dtype=str, chunksize=chunk_size, encoding="utf-8-sig"):
        labels = chunk[mapping[LABEL]].fillna("").map(normalized)
        valid_label = ~labels.isin(["label", ""])
        unknown = set(labels[valid_label].unique()) - KNOWN_ATTACKS - {"benign"}
        if unknown:
            raise ValueError(f"Unexpected labels in {path.name}: {sorted(unknown)}")
        raw_labels.update(labels[valid_label].value_counts().to_dict())
        # Timestamp solely establishes groups, never a model feature.
        date = pd.to_datetime(chunk[mapping["Timestamp"]], format="mixed", dayfirst=True, errors="coerce")
        numeric = pd.DataFrame({
            name: pd.to_numeric(chunk[mapping[name]], errors="coerce")
            for name in features
        }).astype("float32")
        numeric = numeric.where(np.isfinite(numeric) & (numeric >= 0))
        # Keep the mandatory-feature eligibility rule comparable with the baseline.
        enough = numeric[list(FEATURES)].notna().sum(axis=1) >= len(FEATURES)*0.75
        keep = valid_label & date.notna() & enough
        stats.update({
            "raw_rows": len(chunk),
            "invalid_label_rows": int((~valid_label).sum()),
            "invalid_timestamp_rows": int((valid_label & date.isna()).sum()),
            "insufficient_features_rows": int((valid_label & date.notna() & ~enough).sum()),
            "eligible_rows": int(keep.sum()),
        })
        if not keep.any():
            continue
        clean = numeric.loc[keep].copy()
        clean["target"] = labels.loc[keep].ne("benign").astype("int8")
        clean["_label"] = labels.loc[keep]
        clean["_day"] = path.name
        clean["_group"] = path.name + "|" + date.loc[keep].dt.floor(
            f"{BLOCK_MINUTES}min").dt.strftime("%Y-%m-%dT%H:%M")
        clean["_priority"] = rng.random(len(clean))
        candidate = clean if sample is None else pd.concat([sample, clean], ignore_index=True)
        sample = candidate.nsmallest(limit, "_priority")
    if sample is None:
        raise ValueError(f"No eligible flows in {path.name}")
    if stats["invalid_timestamp_rows"] > max(1, stats["raw_rows"] * 0.05):
        raise ValueError(f"More than 5% of timestamps are invalid in {path.name}; inspect format.")
    sample = sample.drop(columns="_priority").reset_index(drop=True)
    stats["sampled_rows"] = len(sample)
    report = {"filename": path.name, "bytes": path.stat().st_size, "sha256": sha256_file(path),
              **dict(stats), "raw_label_counts": dict(raw_labels),
              "sampled_label_counts": sample["_label"].value_counts().to_dict(),
              "time_groups": int(sample["_group"].nunique())}
    return sample, report

def grouped_split(frame, seed=SEED):
    """Three disjoint sets of whole time blocks, using a fixed seeded split.

    Stratification uses the binary target, not per-attack subtype. It does not
    ensure that every attack appears in every split, so record subtype counts.
    """
    if frame["_group"].nunique() < 5:
        raise ValueError("At least five time groups are required")
    cv = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    folds = [val for _, val in cv.split(frame[["target"]], frame["target"], frame["_group"])]
    # Select first two folds that contain both binary classes. This uses label
    # distribution only, never fitted model scores; the remaining folds train.
    valid_folds = [i for i, idx in enumerate(folds) if frame.iloc[idx]["target"].nunique() == 2]
    if len(valid_folds) < 2:
        raise ValueError("Unable to construct two grouped holdouts containing both classes")
    validation, evaluation = valid_folds[:2]
    train_indices = np.concatenate([idx for i, idx in enumerate(folds) if i not in (validation, evaluation)])
    result = {
        "train": frame.iloc[train_indices].reset_index(drop=True),
        "validation": frame.iloc[folds[validation]].reset_index(drop=True),
        "development_evaluation": frame.iloc[folds[evaluation]].reset_index(drop=True),
    }
    group_sets = [set(result[name]["_group"]) for name in DEV_SPLITS]
    if any(group_sets[i] & group_sets[j] for i in range(3) for j in range(i+1, 3)):
        raise AssertionError("Time group overlap between splits")
    if any(data["target"].nunique() != 2 for data in result.values()):
        raise ValueError("Grouped split lacks both classes")
    return result, {"fold_count": 5, "validation_fold": validation,
                    "development_evaluation_fold": evaluation, "block_minutes": BLOCK_MINUTES}

def dedup_grouped(splits, features):
    seen, reports, result = set(), {}, {}
    for name in DEV_SPLITS:
        frame = splits[name].copy()
        frame["_fingerprint"] = pd.util.hash_pandas_object(frame[features], index=False)
        conflicting = frame.groupby("_fingerprint")["target"].nunique().gt(1)
        conflict = frame["_fingerprint"].isin(set(conflicting[conflicting].index))
        clean = frame.loc[~conflict].copy()
        duplicates = clean["_fingerprint"].duplicated()
        clean = clean.loc[~duplicates].copy()
        overlap = clean["_fingerprint"].isin(seen)
        clean = clean.loc[~overlap].copy()
        seen.update(clean["_fingerprint"].tolist())
        clean = clean.drop(columns="_fingerprint").reset_index(drop=True)
        if clean["target"].nunique() != 2:
            raise ValueError(f"{name} lost one class after duplicate removal")
        reports[name] = {
            "before_dedup": len(frame), "conflicting_rows_removed": int(conflict.sum()),
            "within_split_duplicates_removed": int(duplicates.sum()),
            "cross_split_overlap_removed": int(overlap.sum()),
            "rows": len(clean), "benign": int(clean["target"].eq(0).sum()),
            "malicious": int(clean["target"].eq(1).sum()),
            "time_groups": int(clean["_group"].nunique()),
            "label_counts": clean["_label"].value_counts().to_dict(),
            "day_counts": clean["_day"].value_counts().to_dict(),
        }
        result[name] = clean
    return result, reports

def prepare_development(raw_dir, rows_per_file, seed):
    paths = [Path(raw_dir) / filename for filenames in SPLITS.values() for filename in filenames]
    mappings = [column_map(pd.read_csv(path, nrows=0, encoding="utf-8-sig").columns) for path in paths]
    features = choose_features(mappings)
    snapshots, reports = [], []
    print(f"Using {len(features)} candidate features (time is used only for grouping)", flush=True)
    for i, (path, mapping) in enumerate(zip(paths, mappings)):
        print("Reading development data:", path.name, flush=True)
        sample, report = sample_day(path, mapping, features, rows_per_file, seed+i)
        snapshots.append(sample)
        reports.append(report)
        print(json.dumps(report, indent=2), flush=True)
    splits, group_info = grouped_split(pd.concat(snapshots, ignore_index=True), seed)
    splits, dedup_info = dedup_grouped(splits, features)
    # Avoid fitting imputation on a completely empty input column.
    features = [col for col in features if splits["train"][col].notna().any()]
    print("Split counts:", json.dumps(dedup_info, indent=2), flush=True)
    return splits, features, {"files": reports, "grouping": group_info, "splits": dedup_info,
                              "seed": seed, "rows_per_file": rows_per_file}

def choose_threshold(y, scores, max_fpr=MAX_FPR):
    """Pick highest validation attack F1 among thresholds with FPR <= cap."""
    y, scores = np.asarray(y), np.asarray(scores)
    if len(y) == 0 or len(np.unique(y)) != 2 or not np.isfinite(scores).all():
        raise ValueError("Threshold selection requires finite scores and both classes")
    fpr, tpr, thresholds = roc_curve(y, scores, drop_intermediate=False)
    positives, negatives = int((y == 1).sum()), int((y == 0).sum())
    tp, fp = tpr*positives, fpr*negatives
    fn = positives - tp
    f1 = np.divide(2*tp, 2*tp+fp+fn, out=np.zeros_like(tp), where=(2*tp+fp+fn)>0)
    valid = np.flatnonzero((fpr <= max_fpr) & np.isfinite(thresholds) & (tpr > 0))
    if not len(valid):
        # Explicit no-op: no positive prediction is possible at an allowed point.
        return 2.0
    idx = max(valid, key=lambda i: (f1[i], tpr[i], -fpr[i], thresholds[i]))
    return float(thresholds[idx])

def train_development(splits, features, prep, artifact_dir, seed=SEED,
                      model_names=("random_forest", "xgboost")):
    start = time.monotonic()
    train_df, val_df, evaluation_df = (splits[name] for name in DEV_SPLITS)
    comparison, fitted = {}, {}
    for name in model_names:
        print("Training development candidate:", name, flush=True)
        t0 = time.monotonic()
        model = make_model(name, train_df["target"], seed)
        model.fit(train_df[features], train_df["target"])
        scores = model.predict_proba(val_df[features])[:, 1]
        threshold = choose_threshold(val_df["target"], scores)
        params = model.named_steps["classifier"].get_params()
        params = {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k,v in params.items()}
        comparison[name] = {
            "validation_default": metrics(val_df["target"], scores),
            "validation_selected": metrics(val_df["target"], scores, threshold=threshold),
            "parameters": params,
            "fit_validation_seconds": round(time.monotonic()-t0, 3),
        }
        fitted[name] = (model, threshold)
        print(json.dumps(comparison[name]["validation_selected"], indent=2), flush=True)
    winner = max(comparison, key=lambda name: (
        comparison[name]["validation_selected"]["f1_attack"],
        comparison[name]["validation_selected"]["average_precision"], name))
    model, threshold = fitted[winner]
    dev_scores = model.predict_proba(evaluation_df[features])[:,1]
    report_metrics = metrics(evaluation_df["target"], dev_scores, threshold=threshold)
    # Quantify per-subtype recall but never infer actual attack type in production.
    by_label = {}
    predicted = dev_scores >= threshold
    for label in sorted(evaluation_df["_label"].unique()):
        mask = evaluation_df["_label"].to_numpy() == label
        by_label[label] = {"rows": int(mask.sum()), "predicted_attack_rate": float(predicted[mask].mean())}
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    report = {
        "run_id": run_id, "pipeline_version": DEV_VERSION,
        "created_at_utc": now.isoformat(), "dataset": "CSE-CIC-IDS2018",
        "dataset_citation": DATASET_CITATION, "dataset_info": DATASET_INFO,
        "evaluation_protocol": "Grouped development using previously inspected four capture days; not independent cross-day test.",
        "deployment_status": "NOT_APPROVED",
        "max_validation_fpr": MAX_FPR,
        "selection": "best validation attack F1 at a validation-selected threshold subject to FPR <= 0.05; AP and name tie-break",
        "features": features, "packages": package_versions(), "preparation": prep,
        "models": comparison, "selected_model": winner, "threshold": threshold,
        "development_evaluation": report_metrics,
        "development_evaluation_by_label": by_label,
        "elapsed_seconds": round(time.monotonic()-start, 3),
        "limitations": [
            "Days were previously inspected. These are known-scenario development results only.",
            "Nearby time blocks may be correlated. No independent generalization claim.",
            "Validation FPR constraint does not guarantee FPR on another set.",
            "Attack scores are not calibrated probabilities. Classification is binary.",
            "Do not deploy automatically; require a new untouched capture-day evaluation.",
        ],
    }
    directory = Path(artifact_dir) / "development"
    directory.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".run-", dir=directory))
    try:
        joblib.dump({"pipeline": model, "features": features, "threshold": threshold, "run_id": run_id,
                     "pipeline_version": DEV_VERSION, "model_name": winner,
                     "deployment_status": "NOT_APPROVED", "packages": package_versions()},
                    stage/"model.joblib", compress=3)
        write_json(stage/"metrics.json", report)
        write_json(stage/"manifest.json", {
            "run_id": run_id, "deployment_status": "NOT_APPROVED", "model": "model.joblib",
            "model_sha256": sha256_file(stage/"model.joblib"),
            "metrics": "metrics.json", "metrics_sha256": sha256_file(stage/"metrics.json"),
        })
        os.replace(stage, directory/run_id)
        write_json(directory/"latest.json", {
            "run_id": run_id, "selected_model": winner, "threshold": threshold,
            "deployment_status": "NOT_APPROVED", "report": run_id+"/metrics.json",
            "development_evaluation": report_metrics,
            "development_evaluation_by_label": by_label,
        })
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print("Development results (not an independent test):", json.dumps(report_metrics, indent=2), flush=True)
    print("Per-label development results:", json.dumps(by_label, indent=2), flush=True)
    print("Saved NOT_APPROVED development candidate:", directory/run_id, flush=True)
    return report

def run_development(raw_dir, artifact_dir, rows_per_file, seed=SEED):
    splits, features, prep = prepare_development(raw_dir, rows_per_file, seed)
    return train_development(splits, features, prep, artifact_dir, seed)
