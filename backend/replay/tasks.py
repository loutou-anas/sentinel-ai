import logging
import time
import uuid
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from events.publish import notify_replay
from flowbatch.artifacts import ArtifactUnavailable, load_pipeline, resolve_artifact
from flowbatch.scoring import InputError
from .ingest import read_source, score_chunk
from .models import ReplaySession

logger = logging.getLogger(__name__)

def finish(job, status, error=""):
    job.status = status
    job.error = error
    job.active_slot = None
    job.claim_token = None
    job.claim_until = None
    job.finished_at = timezone.now()
    if status != "COMPLETED":
        job.parity = "NOT_TESTED"
    job.save()
    notify_replay()

def claim():
    # Short transaction: the model inference runs outside the DB lock.
    with transaction.atomic():
        job = ReplaySession.objects.select_for_update().filter(active_slot=1,status="RUNNING").first()
        if not job:
            return None
        now = timezone.now()
        if job.claim_until and job.claim_until > now:
            return None
        if job.attempts >= 3:
            finish(job,"FAILED","Replay worker exceeded the retry limit.")
            return None
        job.claim_token = uuid.uuid4()
        job.claim_until = now + timedelta(seconds=60)
        job.attempts += 1
        job.save(update_fields=["claim_token","claim_until","attempts"])
        return job

def evaluate(job):
    with job.source.file.open("rb") as handle:
        digest, header, rows = read_source(handle, job.total)
    if digest != job.source_sha256:
        raise InputError("Replay source checksum changed.")
    metadata = resolve_artifact(job.model_run_id, job.model_sha256)
    model = load_pipeline(metadata)
    return score_chunk(header, rows, job.processed, job.chunk_size, model, metadata["features"], metadata["threshold"])

def commit_chunk(claimed, counts, recent, duration):
    # Compare claim token and cursor: retries or late/aborted tasks cannot
    # double count a flow or write after an administrator stops the replay.
    with transaction.atomic():
        job = ReplaySession.objects.select_for_update().filter(pk=claimed.pk,status="RUNNING",
            claim_token=claimed.claim_token,processed=claimed.processed).first()
        if not job:
            return
        n = counts["rows_total"]
        if n != min(job.chunk_size,job.total-job.processed) or n != sum(counts[k] for k in ("predicted_benign","predicted_attack","abstained")):
            finish(job,"FAILED","Inconsistent replay chunk counts.")
            return
        job.processed += n
        job.benign += counts["predicted_benign"]
        job.attack += counts["predicted_attack"]
        job.abstained += counts["abstained"]
        job.last_tick_at = timezone.now()
        job.recent = (job.recent + recent)[-20:]
        job.history = (job.history + [{"processed":job.processed,"rows":n,"benign":counts["predicted_benign"],
            "attack":counts["predicted_attack"],"abstained":counts["abstained"],
            "seconds":round(duration,3),"at":job.last_tick_at.isoformat()}])[-24:]
        job.claim_token = None
        job.claim_until = None
        job.attempts = 0
        if job.processed == job.total:
            source=job.source
            job.parity = "MATCH" if (job.benign,job.attack,job.abstained)==(
                source.predicted_benign,source.predicted_attack,source.abstained) else "DIFFER"
            finish(job,"COMPLETED")
        else:
            job.save()
            notify_replay()

@shared_task(ignore_result=True,soft_time_limit=40,time_limit=45)
def replay_tick():
    if not settings.SENTINEL_REPLAY_ENABLED:
        return
    job=claim()
    if not job:
        return
    started=time.monotonic()
    try:
        counts,recent=evaluate(job)
        commit_chunk(job,counts,recent,time.monotonic()-started)
    except Exception as exc:
        if isinstance(exc,(InputError,ArtifactUnavailable)):
            message=str(exc)[:240]
        else:
            logger.exception("Replay inference failed: %s",job.pk)
            message="Replay inference failed; check worker logs."
        with transaction.atomic():
            current=ReplaySession.objects.select_for_update().filter(pk=job.pk,status="RUNNING",claim_token=job.claim_token).first()
            if current:
                finish(current,"FAILED",message)
