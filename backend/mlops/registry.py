"""Read-only catalog of trusted local development reports. Never unpickle."""
import math
from pathlib import Path
from django.conf import settings
from flowbatch.artifacts import ArtifactUnavailable, HEX, RUN_ID, read_json, sha256

METRICS = ("accuracy","precision_attack","recall_attack","f1_attack","roc_auc",
           "average_precision","false_positive_rate")

def clean_metrics(values):
    if not isinstance(values, dict):
        raise ArtifactUnavailable("Invalid metric object")
    clean = {}
    for key in METRICS:
        value = values.get(key)
        if value is None:
            clean[key] = None
        elif isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value) and 0 <= value <= 1:
            clean[key] = float(value)
        else:
            raise ArtifactUnavailable("Invalid metric value")
    return clean

def roots():
    main = Path(settings.SENTINEL_ARTIFACT_DIR)
    return (("FROZEN_HISTORY", main), ("RETRAINING", main/"retraining"))

def candidate_paths(run_id):
    if not isinstance(run_id,str) or not RUN_ID.fullmatch(run_id):
        raise ArtifactUnavailable("Invalid model run ID")
    result = [(source,root,root/"development"/run_id) for source,root in roots()
              if (root/"development"/run_id).is_dir()]
    if len(result) != 1:
        raise ArtifactUnavailable("Model run missing or ambiguous")
    return result[0]

def read_candidate(run_id, verify_model=False):
    source, root, directory = candidate_paths(run_id)
    try:
        # Host artifacts are trusted local inputs, not files uploaded by users.
        # Reject symlinked candidate roots/files to avoid resolving elsewhere.
        files = [directory/"manifest.json", directory/"metrics.json", directory/"model.joblib"]
        if directory.is_symlink() or any(p.is_symlink() or not p.is_file() for p in files):
            raise ArtifactUnavailable("Incomplete candidate")
        manifest = read_json(files[0])
        report = read_json(files[1])
        if (manifest["run_id"] != run_id or manifest["deployment_status"] != "NOT_APPROVED"
                or manifest["model"] != "model.joblib" or manifest["metrics"] != "metrics.json"
                or report["run_id"] != run_id or report["deployment_status"] != "NOT_APPROVED"
                or not HEX.fullmatch(manifest["model_sha256"])
                or not HEX.fullmatch(manifest["metrics_sha256"])
                or sha256(files[1]) != manifest["metrics_sha256"]):
            raise ArtifactUnavailable("Candidate report integrity failed")
        if verify_model and sha256(files[2]) != manifest["model_sha256"]:
            raise ArtifactUnavailable("Model checksum mismatch")
        if report["selected_model"] not in ("random_forest","xgboost") or not math.isfinite(report["threshold"]) or not 0 <= report["threshold"] <= 2:
            raise ArtifactUnavailable("Invalid model selection")
        if not isinstance(report["features"],list) or not 1 <= len(report["features"]) <= 100 or not all(isinstance(x,str) for x in report["features"]):
            raise ArtifactUnavailable("Invalid feature contract")
        holdout_file = root/"holdout"/run_id/"metrics.json"
        holdout = None
        if holdout_file.exists():
            if holdout_file.is_symlink():
                raise ArtifactUnavailable("Invalid holdout file")
            holdout = read_json(holdout_file)
            if (holdout["run_id"] != run_id or holdout["deployment_status"] != "NOT_APPROVED"
                    or holdout["model_sha256"] != manifest["model_sha256"]
                    or holdout["development_metrics_sha256"] != manifest["metrics_sha256"]
                    or holdout["threshold"] != report["threshold"] or holdout["features"] != report["features"]
                    or holdout["model"] != report["selected_model"]
                    or holdout["research_target_status"] not in ("PASS_RESEARCH_TARGETS","FAIL_RESEARCH_TARGETS")):
                raise ArtifactUnavailable("Holdout does not match candidate")
        active = source == "FROZEN_HISTORY" and run_id == settings.SENTINEL_MODEL_RUN_ID
        entry = {
            "run_id":run_id, "source":source, "configured_for_batch":active,
            "deployment_status":"NOT_APPROVED",
            "research_status":holdout["research_target_status"] if holdout else "NOT_INDEPENDENTLY_EVALUATED",
            "integrity":"MODEL_AND_REPORT_VERIFIED" if verify_model else "REPORT_VERIFIED",
            "model":report["selected_model"], "model_sha256":manifest["model_sha256"],
            "created_at":report["created_at_utc"], "threshold":report["threshold"], "feature_count":len(report["features"]),
            "rows_per_file":report["preparation"]["rows_per_file"],
            "development_metrics":clean_metrics(report["development_evaluation"]),
            "validation_models":{name:clean_metrics(model["validation_selected"])
                                 for name,model in report.get("models",{}).items()
                                 if name in ("random_forest","xgboost")},
            "full_holdout_metrics":clean_metrics(holdout["full_sample"]["metrics"]) if holdout else None,
            "novel_holdout_metrics":clean_metrics(holdout["novel_unique_sample"]["metrics"]) if holdout else None,
        }
        return entry, report, holdout, manifest
    except (OSError, TypeError, ValueError, KeyError, AttributeError) as exc:
        raise ArtifactUnavailable("Candidate metadata invalid or unavailable") from exc

def list_candidates(limit=25):
    ids = set()
    for _,root in roots():
        directory = root/"development"
        if directory.is_dir():
            ids.update(p.name for p in directory.iterdir() if RUN_ID.fullmatch(p.name) and p.is_dir())
    # Always include the configured frozen candidate even if older than the limit.
    latest = sorted(ids, reverse=True)[:limit]
    configured = settings.SENTINEL_MODEL_RUN_ID
    if configured in ids and configured not in latest:
        latest.append(configured)
    entries = []
    for run_id in latest:
        try:
            entries.append(read_candidate(run_id)[0])
        except ArtifactUnavailable:
            entries.append({"run_id":run_id, "integrity":"INVALID", "deployment_status":"NOT_APPROVED",
                            "configured_for_batch": False, "research_status":"UNAVAILABLE"})
    return {"configured_run_id":configured, "total_versions":len(ids), "results":entries}
