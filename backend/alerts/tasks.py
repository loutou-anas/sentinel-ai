import random
from celery import shared_task
from .models import Alert
from events.publish import notify_alerts

# Reserved documentation addresses only; no packets are transmitted.
SCENARIOS = (
    ("Port scan", "MEDIUM", "TCP", "Simulated scan-like flow pattern."),
    ("Brute force", "HIGH", "TCP", "Simulated repeated authentication failures."),
    ("DDoS", "CRITICAL", "UDP", "Simulated high-volume flow pattern."),
    ("Anomalous flow", "LOW", "TCP", "Simulated unusual connection pattern."),
)

@shared_task
def generate_synthetic_alert():
    attack_type, severity, protocol, summary = random.choice(SCENARIOS)
    alert = Alert.objects.create(
        attack_type=attack_type,
        severity=severity,
        source_ip=f"192.0.2.{random.randint(1, 254)}",
        destination_ip=f"198.51.100.{random.randint(1, 254)}",
        protocol=protocol,
        source="SYNTHETIC",
        summary=summary,
    )
    notify_alerts()
    return {"id": alert.pk, "source": alert.source}
