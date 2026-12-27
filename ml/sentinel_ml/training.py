"""Train on selected days, choose on validation, evaluate winner once on test."""
import json
import os
import platform
import shutil
import tempfile
import time
import uuid
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score, average_precision_score, confusion_matrix, f1_score,
    precision_score, recall_score, roc_auc_score,
)
from sklearn.pipeline import Pipeline

from . import __version__
from .dataset import DATASET_CITATION, DATASET_INFO, SEED, prepare, sha256_file, write_json
from .schema import FEATURES

THRESHOLD = 0.5

def package_versions():
    packages = {}
    for name in ("numpy", "pandas", "scikit-learn", "joblib", "xgboost-cpu", "xgboost"):
        try:
            packages[name] = version(name)
        except PackageNotFoundError:
            continue
    return {"python": platform.python_version(), **packages}

def metrics(y_true, scores, threshold=THRESHOLD):
    predicted = np.asarray(scores) >= threshold
    tn, fp, fn, tp = (int(v) for v in confusion_matrix(y_true, predicted, labels=[0, 1]).ravel())
    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy_score(y_true, predicted)),
        "precision_attack": float(precision_score(y_true, predicted, zero_division=0)),
        "recall_attack": float(recall_score(y_true, predicted, zero_division=0)),
        "f1_attack": float(f1_score(y_true, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(y_true, scores)),
        "average_precision": float(average_precision_score(y_true, scores)),
        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
    }

def make_model(name, y, seed):
    if name == "random_forest":
        classifier = RandomForestClassifier(
            n_estimators=100, max_depth=16, min_samples_leaf=3,
            class_weight="balanced_subsample", random_state=seed, n_jobs=2,
        )
    elif name == "xgboost":
        from xgboost import XGBClassifier
        positive = int((y == 1).sum())
        negative = int((y == 0).sum())
        classifier = XGBClassifier(
            objective="binary:logistic", eval_metric="logloss", tree_method="hist",
            device="cpu", n_estimators=160, max_depth=6, learning_rate=0.08,
            subsample=0.85, colsample_bytree=0.85, scale_pos_weight=negative / positive,
            random_state=seed, n_jobs=2,
        )
    else:
        raise ValueError(f"Unknown model {name}")
    # Fit only on training data. No scaling is required for tree models.
    return Pipeline([
        ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
        ("classifier", classifier),
    ])

def train(splits, preparation, artifact_dir, seed=SEED, model_names=("random_forest", "xgboost")):
    start = time.monotonic()
    cols = list(FEATURES)
    X_train = splits["train"][cols]
    y_train = splits["train"]["target"]
    X_val = splits["validation"][cols]
    y_val = splits["validation"]["target"]
    X_test = splits["test"][cols]
    y_test = splits["test"]["target"]
    if any(y.nunique() != 2 for y in (y_train, y_val, y_test)):
        raise ValueError("All splits must contain both classes")
    if X_train.isna().all(axis=0).any():
        raise ValueError("A required training feature has no valid values")
    comparisons = {}
    candidates = {}
    for name in model_names:
        print(f"Training {name}...", flush=True)
        t0 = time.monotonic()
        model = make_model(name, y_train, seed)
        model.fit(X_train, y_train)
        val_scores = model.predict_proba(X_val)[:, 1]
        comparisons[name] = {
            "fit_and_validation_seconds": round(time.monotonic() - t0, 3),
            "parameters": model.named_steps["classifier"].get_params(),
            "validation": metrics(y_val, val_scores),
        }
        candidates[name] = model
        print(json.dumps(comparisons[name]["validation"], indent=2), flush=True)
    winner = max(comparisons, key=lambda name: (
        comparisons[name]["validation"]["f1_attack"],
        comparisons[name]["validation"]["average_precision"],
        # deterministic tie-breaking by model name
        name,
    ))
    selected = candidates[winner]
    test_scores = selected.predict_proba(X_test)[:, 1]
    test_metrics = metrics(y_test, test_scores)
    classifier = selected.named_steps["classifier"]
    importances = sorted(
        ({"feature": feature, "importance": float(value)}
         for feature, value in zip(FEATURES, classifier.feature_importances_)),
        key=lambda x: -x["importance"],
    )
    now = datetime.now(timezone.utc)
    run_id = now.strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    report = {
        "run_id": run_id,
        "dataset": "CSE-CIC-IDS2018",
        "dataset_citation": DATASET_CITATION,
        "dataset_info": DATASET_INFO,
        "pipeline_version": __version__,
        "created_at_utc": now.isoformat(),
        "classes": {"0": "BENIGN", "1": "ATTACK"},
        "features": cols,
        "preparation": preparation,
        "packages": package_versions(),
        "training_seed": seed,
        "selection": "highest validation attack F1 at 0.5; then validation AP; then name",
        "models": comparisons,
        "selected_model": winner,
        "test": test_metrics,
        "feature_importances": importances,
        "elapsed_seconds": round(time.monotonic() - start, 3),
        "limitations": [
            "Offline binary detection only. Attack scores are not calibrated probabilities of compromise.",
            "Four selected capture days; sampled, cleaned, exact-feature-deduplicated evaluation.",
            "Day split reduces leakage; correlated traffic and dataset biases may remain.",
            "Feature importances describe this model, not causal factors.",
        ],
    }
    # xgboost's optional parameters can use NaN defaults; replace those with JSON null.
    for candidate in report["models"].values():
        for key, value in candidate["parameters"].items():
            if isinstance(value, float) and not np.isfinite(value):
                candidate["parameters"][key] = None
    artifact_dir = Path(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".run-", dir=artifact_dir))
    try:
        joblib.dump({
            "pipeline": selected, "features": cols, "threshold": THRESHOLD,
            "run_id": run_id, "model_name": winner,
            "pipeline_version": __version__, "packages": package_versions(),
        }, stage / "model.joblib", compress=3)
        write_json(stage / "metrics.json", report)
        manifest = {
            "run_id": run_id, "selected_model": winner,
            "model": "model.joblib", "model_sha256": sha256_file(stage / "model.joblib"),
            "metrics": "metrics.json", "metrics_sha256": sha256_file(stage / "metrics.json"),
        }
        write_json(stage / "manifest.json", manifest)
        os.replace(stage, artifact_dir / run_id)
        write_json(artifact_dir / "latest.json", {
            "run_id": run_id, "selected_model": winner,
            "report": run_id + "/metrics.json",
            "test": test_metrics,
        })
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print("Selected model:", winner, flush=True)
    print("Test metrics:", json.dumps(test_metrics, indent=2), flush=True)
    print("Saved run:", artifact_dir / run_id, flush=True)
    return report

def run_training(raw_dir, artifact_dir, rows_per_file, seed=SEED):
    splits, preparation = prepare(raw_dir, rows_per_file, seed)
    return train(splits, preparation, artifact_dir, seed)
