import logging
from pathlib import Path
from celery import shared_task
from django.conf import settings
from django.utils import timezone
from events.publish import notify_mlops
from flowbatch.artifacts import RUN_ID
from .models import TrainingJob

logger = logging.getLogger(__name__)

def fit_candidate(rows_per_file, seed):
    # Import only in the dedicated trainer. All dataset paths and parameters
    # are fixed server-side; no arbitrary path, script or serialized upload.
    from sentinel_ml.development import run_development
    return run_development(Path(settings.SENTINEL_TRAINING_RAW_DIR),
                           Path(settings.SENTINEL_CANDIDATE_DIR),rows_per_file,seed)

@shared_task(soft_time_limit=840,time_limit=900,ignore_result=True)
def run_training_job(job_id):
    claimed = TrainingJob.objects.filter(pk=job_id,status=TrainingJob.Status.QUEUED,active_slot=1).update(
        status=TrainingJob.Status.RUNNING,started_at=timezone.now())
    if not claimed:
        return
    notify_mlops()
    job = TrainingJob.objects.get(pk=job_id)
    try:
        if not settings.SENTINEL_TRAINING_ENABLED:
            raise RuntimeError("Training is disabled")
        report = fit_candidate(job.rows_per_file,job.seed)
        run_id = report["run_id"]
        if not RUN_ID.fullmatch(run_id) or report["deployment_status"] != "NOT_APPROVED":
            raise RuntimeError("Unexpected training artifact metadata")
        TrainingJob.objects.filter(pk=job_id,status=TrainingJob.Status.RUNNING).update(
            status=TrainingJob.Status.COMPLETED,run_id=run_id,finished_at=timezone.now(),active_slot=None)
    except Exception:
        logger.exception("Development experiment failed: %s",job_id)
        TrainingJob.objects.filter(pk=job_id,status=TrainingJob.Status.RUNNING).update(
            status=TrainingJob.Status.FAILED,finished_at=timezone.now(),active_slot=None,
            error="Development experiment failed. See trainer logs.")
    finally:
        notify_mlops()

@shared_task(ignore_result=True)
def schedule_training():
    from .services import enqueue_training, TrainingBusy, TrainingUnavailable
    if not settings.SENTINEL_SCHEDULED_TRAINING or not settings.SENTINEL_TRAINING_ENABLED:
        return
    try:
        enqueue_training(100000,trigger=TrainingJob.Trigger.SCHEDULED)
    except (TrainingBusy, TrainingUnavailable):
        logger.info("Scheduled training skipped: disabled or another experiment is active")
