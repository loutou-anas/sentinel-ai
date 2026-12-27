"""Queue controlled experiment requests; never change the serving model."""
import logging
from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from events.publish import notify_mlops
from .models import TrainingJob

logger = logging.getLogger(__name__)
ALLOWED_ROWS = (30000,100000)

class TrainingUnavailable(Exception):
    pass

class TrainingBusy(Exception):
    pass

def enqueue_training(rows_per_file, requested_by=None, trigger=TrainingJob.Trigger.MANUAL):
    if not settings.SENTINEL_TRAINING_ENABLED:
        raise TrainingUnavailable("Training is disabled.")
    if rows_per_file not in ALLOWED_ROWS or isinstance(rows_per_file,bool):
        raise ValueError("Rows per file must be 30000 or 100000.")
    try:
        with transaction.atomic():
            job=TrainingJob.objects.create(requested_by=requested_by,trigger=trigger,rows_per_file=rows_per_file,seed=42)
    except IntegrityError as exc:
        if TrainingJob.objects.filter(active_slot=1).exists():
            raise TrainingBusy("An experiment is already queued or running.") from exc
        raise

    def dispatch():
        from .tasks import run_training_job
        try:
            run_training_job.apply_async(args=[str(job.pk)],queue="training",task_id=str(job.pk))
        except Exception:
            # A possibly delivered duplicate will be ignored by atomic claim.
            logger.exception("Could not enqueue training job %s",job.pk)
            TrainingJob.objects.filter(pk=job.pk,status=TrainingJob.Status.QUEUED).update(
                status=TrainingJob.Status.FAILED,active_slot=None,finished_at=timezone.now(),error="Could not queue experiment.")
            notify_mlops()

    notify_mlops()
    transaction.on_commit(dispatch)
    return job
