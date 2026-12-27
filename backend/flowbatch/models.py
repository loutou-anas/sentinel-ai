import uuid

from django.conf import settings
from django.db import models

def input_path(instance, filename):
    return f"flows/{instance.pk}.csv"

def result_path(instance, filename):
    return f"results/{instance.pk}.csv"

class BatchUpload(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        RUNNING = "RUNNING", "Running"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="flow_batches")
    filename = models.CharField(max_length=180)
    file = models.FileField(upload_to=input_path, max_length=120)
    result_file = models.FileField(upload_to=result_path, max_length=120, blank=True)
    size_bytes = models.PositiveIntegerField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.QUEUED, db_index=True)
    model_run_id = models.CharField(max_length=40)
    model_sha256 = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    rows_total = models.PositiveIntegerField(default=0)
    predicted_benign = models.PositiveIntegerField(default=0)
    predicted_attack = models.PositiveIntegerField(default=0)
    abstained = models.PositiveIntegerField(default=0)
    preview = models.JSONField(default=list, blank=True)
    error = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
