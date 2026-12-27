"""One frozen development-candidate evaluation on an untouched capture day."""
from datetime import datetime, timezone
import json
import re
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from .dataset import DATASET_CITATION, DATASET_INFO, SPLITS, sha256_file, write_json
from .development import column_map, prepare_development, sample_day
from .training import metrics, package_versions

HOLDOUT_FILENAME = "Friday-02-03-2018_TrafficForML_CICFlowMeter.csv"
HOLDOUT_SEED = 24680
HOLDOUT_ROWS = 100_000
TARGETS = {"recall_min": 0.90, "f1_min": 0.85, "fpr_max": 0.05, "roc_auc_min": 0.90}
RUN_ID = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")

def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))

def checked_candidate(artifact_dir, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid development run ID")
    run_dir = Path(artifact_dir) / "development" / run_id
    manifest = read_json(run_dir/"manifest.json")
    if manifest["run_id"] != run_id or manifest["deployment_status"] != "NOT_APPROVED":
        raise ValueError("Expected an unapproved frozen development candidate")
    if manifest["model"] != "model.joblib" or manifest["metrics"] != "metrics.json":
        raise ValueError("Unexpected artifact filenames")
    for filename, digest_name in (("model.joblib","model_sha256"),("metrics.json","metrics_sha256")):
        if sha256_file(run_dir/filename) != manifest[digest_name]:
            raise ValueError(f"Artifact hash mismatch: {filename}")
    report = read_json(run_dir/"metrics.json")
    if report["run_id"] != run_id or report["deployment_status"] != "NOT_APPROVED":
        raise ValueError("Development report does not match the candidate")
    old_versions = report["packages"]
    current = package_versions()
    for name in ("numpy", "pandas", "scikit-learn", "joblib", "xgboost-cpu", "xgboost"):
        if old_versions.get(name) != current.get(name):
            raise ValueError(f"Dependency version changed: {name}. Use the original pinned ML image.")
    # Only load trusted, self-generated local artifacts, never an external upload.
    model = joblib.load(run_dir/"model.joblib")
    if (model["run_id"] != run_id or model["deployment_status"] != "NOT_APPROVED"
            or model["features"] != report["features"] or model["threshold"] != report["threshold"]
            or model["model_name"] != report["selected_model"]):
        raise ValueError("Model bundle metadata differs from frozen report")
    if not np.isfinite(model["threshold"]) or not 0 <= model["threshold"] <= 2:
        raise ValueError("Invalid frozen threshold")
    return model, report, manifest

def reconstructed_reference(raw_dir, report):
    """Rebuild exact previously sampled development partitions, not fit models."""
    prep = report["preparation"]
    expected_files = {item["filename"]: item["sha256"] for item in prep["files"]}
    expected_names = {name for group in SPLITS.values() for name in group}
    if expected_files.keys() != expected_names or HOLDOUT_FILENAME in expected_files:
        raise ValueError("Unexpected development dataset membership")
    for filename, digest in expected_files.items():
        if sha256_file(Path(raw_dir)/filename) != digest:
            raise ValueError(f"Development input changed: {filename}")
    splits, features, rebuilt = prepare_development(Path(raw_dir), prep["rows_per_file"], prep["seed"])
    if features != report["features"] or rebuilt["grouping"] != prep["grouping"] or rebuilt["splits"] != prep["splits"]:
        raise ValueError("Could not reproduce the original development splits")
    # Recheck files during reconstruction; splitting is deterministic with pinned packages.
    if {item["filename"]: item["sha256"] for item in rebuilt["files"]} != expected_files:
        raise ValueError("Development data changed during reconstruction")
    fingerprints = set()
    for frame in splits.values():
        fingerprints.update(pd.util.hash_pandas_object(frame[features], index=False).tolist())
    print(f"Reconstructed {len(fingerprints):,} distinct retained development feature vectors.", flush=True)
    return fingerprints

def novel_sample(frame, features, reference):
    sample = frame.copy()
    sample["_fingerprint"] = pd.util.hash_pandas_object(sample[features], index=False)
    # Report within-holdout conflicts distinctly; never silently relabel rows.
    conflicts = sample.groupby("_fingerprint")["target"].nunique().gt(1)
    conflict = sample["_fingerprint"].isin(set(conflicts[conflicts].index))
    clean = sample.loc[~conflict].copy()
    overlap = clean["_fingerprint"].isin(reference)
    clean = clean.loc[~overlap].copy()
    duplicate = clean["_fingerprint"].duplicated()
    clean = clean.loc[~duplicate].drop(columns="_fingerprint").reset_index(drop=True)
    return clean, {
        "sampled_rows": len(sample), "conflicting_rows_removed": int(conflict.sum()),
        "overlap_with_retained_development_rows_removed": int(overlap.sum()),
        "duplicates_within_holdout_removed": int(duplicate.sum()),
        "novel_unique_rows": len(clean),
        "label_counts": clean["_label"].value_counts().to_dict(),
    }

def evaluate(frame, bundle):
    counts = {"rows": len(frame), "benign": int(frame["target"].eq(0).sum()),
              "malicious": int(frame["target"].eq(1).sum())}
    if not len(frame):
        return {"counts": counts, "metrics": None, "by_label": {},
                "reason": "No eligible records"}
    classifier = bundle["pipeline"]
    # Both saved classifiers use target classes 0,1; enforce instead of assuming.
    if list(classifier.classes_) != [0,1]:
        raise ValueError("Unexpected stored classifier class order")
    scores = classifier.predict_proba(frame[bundle["features"]])[:,1]
    if not np.isfinite(scores).all():
        raise ValueError("Non-finite model scores")
    threshold = bundle["threshold"]
    pred = scores >= threshold
    by_label = {}
    for label in sorted(frame["_label"].unique()):
        mask = frame["_label"].to_numpy() == label
        by_label[label] = {"rows": int(mask.sum()), "predicted_attack_rate": float(pred[mask].mean())}
    if frame["target"].nunique() != 2:
        return {"counts": counts, "metrics": None, "by_label": by_label,
                "reason": "Both classes are required for complete metrics"}
    return {"counts": counts, "metrics": metrics(frame["target"], scores, threshold), "by_label": by_label}

def meets_targets(result):
    m = result["metrics"]
    return bool(m is not None and m["recall_attack"] >= TARGETS["recall_min"]
                and m["f1_attack"] >= TARGETS["f1_min"]
                and m["false_positive_rate"] <= TARGETS["fpr_max"]
                and m["roc_auc"] >= TARGETS["roc_auc_min"])

def run_holdout(raw_dir, artifact_dir, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("Invalid development run ID")
    folder = Path(artifact_dir) / "holdout" / run_id
    output = folder/"metrics.json"
    if output.exists():
        raise FileExistsError(f"Holdout already evaluated for {run_id}; read {output} instead.")
    path = Path(raw_dir)/HOLDOUT_FILENAME
    if not path.is_file():
        raise FileNotFoundError(f"Download the designated untouched CSV to {path}")
    bundle, report, manifest = checked_candidate(artifact_dir,run_id)
    print(f"Frozen candidate {run_id} ({bundle['model_name']}), threshold {bundle['threshold']}", flush=True)
    print("Reconstructing retained development feature vectors (no model fitting).", flush=True)
    reference = reconstructed_reference(raw_dir, report)
    mapping = column_map(pd.read_csv(path,nrows=0,encoding="utf-8-sig").columns)
    missing = [col for col in bundle["features"] if col not in mapping]
    if missing:
        raise ValueError(f"Holdout CSV missing frozen features: {missing}")
    print("Reading independently reserved capture day:", HOLDOUT_FILENAME, flush=True)
    sample, input_report = sample_day(path, mapping, bundle["features"], HOLDOUT_ROWS, HOLDOUT_SEED)
    novel, dedup = novel_sample(sample,bundle["features"],reference)
    full_result = evaluate(sample,bundle)
    novel_result = evaluate(novel,bundle)
    target_status = "PASS_RESEARCH_TARGETS" if meets_targets(full_result) and meets_targets(novel_result) else "FAIL_RESEARCH_TARGETS"
    result = {
        "run_id": run_id, "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model": bundle["model_name"], "model_sha256": manifest["model_sha256"],
        "development_metrics_sha256": manifest["metrics_sha256"], "threshold": bundle["threshold"],
        "features": bundle["features"], "dataset_citation": DATASET_CITATION,
        "dataset_info": DATASET_INFO, "holdout_filename": HOLDOUT_FILENAME,
        "holdout_seed": HOLDOUT_SEED, "holdout_max_rows": HOLDOUT_ROWS,
        "holdout_input": input_report, "novel_unique_filter": dedup,
        "full_sample": full_result, "novel_unique_sample": novel_result,
        "research_targets": TARGETS, "research_target_status": target_status,
        "deployment_status": "NOT_APPROVED",
        "limitations": [
            "One new capture day and a limited sampled distribution; not a production IDS acceptance test.",
            "Novel-unique results remove overlap with retained sampled development vectors only, not all possible raw source flows.",
            "Novel-unique metrics change the sample's traffic frequencies; both full and novel results must be reported.",
            "Attack scores are not calibrated probabilities, binary predictions are not attack-type assignments.",
            "Do not tune against this holdout and then reuse it as independent evidence.",
        ],
    }
    folder.mkdir(parents=True,exist_ok=True)
    if output.exists():
        raise FileExistsError("A holdout report already exists")
    write_json(output,result)
    print("Full sampled held-out day:",json.dumps(full_result,indent=2),flush=True)
    print("Novel unique held-out flows:",json.dumps(novel_result,indent=2),flush=True)
    print("Research target status:",target_status,flush=True)
    print("Deployment status: NOT_APPROVED; frozen candidate unchanged",flush=True)
    print("Saved holdout report:",output,flush=True)
    return result
