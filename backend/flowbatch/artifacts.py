"""Only locally generated, read-only, hash-checked development artifacts."""
import hashlib
import json
import math
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from django.conf import settings

RUN_ID = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[0-9a-f]{8}$")
HEX = re.compile(r"^[a-f0-9]{64}$")
MODE = "EXPERIMENTAL_BATCH_ONLY"

class ArtifactUnavailable(Exception):
    pass

def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            digest.update(block)
    return digest.hexdigest()

def read_json(path):
    if path.stat().st_size > 2*1024*1024:
        raise ArtifactUnavailable("Artifact metadata is oversized")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ArtifactUnavailable("Invalid artifact metadata")
    return data

def resolve_artifact(run_id=None, expected_hash=None):
    run_id = run_id or settings.SENTINEL_MODEL_RUN_ID
    if not isinstance(run_id, str) or not RUN_ID.fullmatch(run_id):
        raise ArtifactUnavailable("No valid configured experimental model")
    root = Path(settings.SENTINEL_ARTIFACT_DIR)
    candidate = root/"development"/run_id
    try:
        manifest = read_json(candidate/"manifest.json")
        if manifest["run_id"] != run_id or manifest["deployment_status"] != "NOT_APPROVED":
            raise ArtifactUnavailable("Invalid experimental manifest")
        if manifest["model"] != "model.joblib" or manifest["metrics"] != "metrics.json":
            raise ArtifactUnavailable("Unexpected manifest filenames")
        model_hash = manifest["model_sha256"]
        report_hash = manifest["metrics_sha256"]
        if not HEX.fullmatch(model_hash) or not HEX.fullmatch(report_hash):
            raise ArtifactUnavailable("Invalid artifact hashes")
        if expected_hash is not None and model_hash != expected_hash:
            raise ArtifactUnavailable("The queued model artifact changed")
        if sha256(candidate/"model.joblib") != model_hash or sha256(candidate/"metrics.json") != report_hash:
            raise ArtifactUnavailable("Artifact integrity verification failed")
        report = read_json(candidate/"metrics.json")
        holdout = read_json(root/"holdout"/run_id/"metrics.json")
        if (report["run_id"] != run_id or holdout["run_id"] != run_id
                or report["deployment_status"] != "NOT_APPROVED"
                or holdout["deployment_status"] != "NOT_APPROVED"
                or holdout["model_sha256"] != model_hash
                or holdout["development_metrics_sha256"] != report_hash
                or holdout["threshold"] != report["threshold"]
                or holdout["model"] != report["selected_model"]
                or holdout["features"] != report["features"]
                or holdout["research_target_status"] not in {"PASS_RESEARCH_TARGETS","FAIL_RESEARCH_TARGETS"}):
            raise ArtifactUnavailable("Holdout report does not match the frozen candidate")
        features = report["features"]
        if (not isinstance(features,list) or not 1 <= len(features) <= 100
                or not all(isinstance(c,str) and 0 < len(c) <= 80 for c in features)
                or len(set(features)) != len(features)
                or not math.isfinite(report["threshold"]) or not 0 <= report["threshold"] <= 2):
            raise ArtifactUnavailable("Invalid model feature contract")
        return {
            "run_id":run_id, "model_sha256":model_hash, "model":report["selected_model"],
            "threshold":report["threshold"], "features":features, "mode":MODE,
            "deployment_status":"NOT_APPROVED", "research_target_status":holdout["research_target_status"],
            "development_metrics":report["development_evaluation"],
            "full_holdout_metrics":holdout["full_sample"]["metrics"],
            "novel_holdout_metrics":holdout["novel_unique_sample"]["metrics"],
            "packages":report["packages"], "path":candidate/"model.joblib",
        }
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ArtifactUnavailable("Experimental model artifacts unavailable or invalid") from exc

def public_metadata(metadata):
    return {key:value for key,value in metadata.items() if key not in ("packages","path")}

def load_pipeline(metadata):
    # joblib/pickle is only used for trusted model files created locally.
    # Hash checks detect accidental changes; they are not a signature.
    try:
        import joblib
        for package in ("numpy","pandas","scikit-learn","joblib","xgboost-cpu","xgboost"):
            try:
                installed = version(package)
            except PackageNotFoundError:
                installed = None
            if installed != metadata["packages"].get(package):
                raise ArtifactUnavailable("ML package versions differ from the frozen artifact")
        bundle = joblib.load(metadata["path"])
        if (bundle["run_id"] != metadata["run_id"] or bundle["features"] != metadata["features"]
                or bundle["threshold"] != metadata["threshold"] or bundle["model_name"] != metadata["model"]
                or bundle["deployment_status"] != "NOT_APPROVED"):
            raise ArtifactUnavailable("Stored model bundle metadata mismatch")
        model = bundle["pipeline"]
        if list(model.classes_) != [0,1]:
            raise ArtifactUnavailable("Unexpected classifier class order")
        return model
    except ArtifactUnavailable:
        raise
    except Exception as exc:
        raise ArtifactUnavailable("Experimental model could not be loaded") from exc
