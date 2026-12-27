import logging
from celery import shared_task
from django.core.files.base import ContentFile
from django.utils import timezone

from events.publish import notify_batch

from .artifacts import ArtifactUnavailable, load_pipeline, resolve_artifact
from .models import BatchUpload
from .scoring import InputError, score_csv

logger = logging.getLogger(__name__)

@shared_task(soft_time_limit=180,time_limit=210,ignore_result=True)
def score_batch(batch_id):
    # Claim once. Duplicate messages cannot score the same completed/running job.
    claimed = BatchUpload.objects.filter(pk=batch_id,status=BatchUpload.Status.QUEUED).update(
        status=BatchUpload.Status.RUNNING,started_at=timezone.now())
    if not claimed:
        return
    batch = BatchUpload.objects.get(pk=batch_id)
    notify_batch(batch.owner_id)
    try:
        metadata = resolve_artifact(batch.model_run_id,batch.model_sha256)
        model = load_pipeline(metadata)
        with batch.file.open("rb") as input_file:
            counts,preview,content = score_csv(input_file,model,metadata["features"],metadata["threshold"])
        for name,value in counts.items():
            setattr(batch,name,value)
        batch.preview = preview
        batch.result_file.save("scores.csv",ContentFile(content),save=False)
        batch.status = BatchUpload.Status.COMPLETED
        batch.finished_at = timezone.now()
        batch.save(update_fields=[*counts.keys(),"preview","result_file","status","finished_at"])
        notify_batch(batch.owner_id)
    except (InputError,ArtifactUnavailable) as exc:
        BatchUpload.objects.filter(pk=batch_id,status=BatchUpload.Status.RUNNING).update(
            status=BatchUpload.Status.FAILED,error=str(exc)[:240],finished_at=timezone.now())
        notify_batch(batch.owner_id)
    except Exception:
        logger.exception("Experimental batch scoring failed for %s",batch_id)
        BatchUpload.objects.filter(pk=batch_id,status=BatchUpload.Status.RUNNING).update(
            status=BatchUpload.Status.FAILED,error="Batch scoring failed; contact the administrator.",finished_at=timezone.now())
        notify_batch(batch.owner_id)
