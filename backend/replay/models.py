import uuid
from django.conf import settings
from django.db import models

class ReplaySession(models.Model):
    class Status(models.TextChoices):
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        STOPPED = "STOPPED", "Stopped"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source = models.ForeignKey("flowbatch.BatchUpload", on_delete=models.PROTECT, related_name="replays")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.RUNNING)
    active_slot = models.PositiveSmallIntegerField(null=True, unique=True, default=1, editable=False)
    model_run_id = models.CharField(max_length=40)
    model_sha256 = models.CharField(max_length=64)
    source_sha256 = models.CharField(max_length=64)
    total = models.PositiveIntegerField()
    chunk_size = models.PositiveIntegerField()
    processed = models.PositiveIntegerField(default=0)
    benign = models.PositiveIntegerField(default=0)
    attack = models.PositiveIntegerField(default=0)
    abstained = models.PositiveIntegerField(default=0)
    recent = models.JSONField(default=list)
    history = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)
    last_tick_at = models.DateTimeField(null=True)
    parity = models.CharField(max_length=12, default="PENDING")
    error = models.CharField(max_length=240, blank=True)
    claim_token = models.UUIDField(null=True, editable=False)
    claim_until = models.DateTimeField(null=True, editable=False)
    attempts = models.PositiveSmallIntegerField(default=0, editable=False)

    class Meta:
        ordering = ["-created_at", "-id"]
