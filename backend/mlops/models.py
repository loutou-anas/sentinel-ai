import uuid
from django.conf import settings
from django.db import models

class TrainingJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    class Trigger(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        SCHEDULED = "SCHEDULED", "Scheduled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="training_jobs")
    trigger = models.CharField(max_length=12, choices=Trigger.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.QUEUED, db_index=True)
    rows_per_file = models.PositiveIntegerField(default=100000)
    seed = models.PositiveIntegerField(default=42)
    # MySQL and SQLite permit multiple NULLs in a UNIQUE column. Exactly one
    # active job can own slot 1, even across concurrent requests.
    active_slot = models.PositiveSmallIntegerField(null=True, blank=True, unique=True, default=1, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    run_id = models.CharField(max_length=40, blank=True)
    error = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
