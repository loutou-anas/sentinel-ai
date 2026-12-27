from django.db import models

class Alert(models.Model):
    class Severity(models.TextChoices):
        LOW = "LOW", "Low"
        MEDIUM = "MEDIUM", "Medium"
        HIGH = "HIGH", "High"
        CRITICAL = "CRITICAL", "Critical"

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
        RESOLVED = "RESOLVED", "Resolved"

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    attack_type = models.CharField(max_length=40, db_index=True)
    severity = models.CharField(max_length=8, choices=Severity.choices, db_index=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    source_ip = models.GenericIPAddressField()
    destination_ip = models.GenericIPAddressField()
    protocol = models.CharField(max_length=8)
    source = models.CharField(max_length=16, default="SYNTHETIC")
    summary = models.CharField(max_length=240)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.attack_type} ({self.severity})"
