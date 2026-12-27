from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from mlops.models import TrainingJob

class Command(BaseCommand):
    help = "Release a stuck training job only after the dedicated trainer has stopped."

    def add_arguments(self, parser):
        parser.add_argument("job_id")
        parser.add_argument("--confirm-trainer-stopped", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_trainer_stopped"]:
            raise CommandError("Stop the trainer container first, then supply --confirm-trainer-stopped.")
        try:
            count = TrainingJob.objects.filter(pk=options["job_id"],active_slot=1,
                     status__in=[TrainingJob.Status.RUNNING,TrainingJob.Status.QUEUED]).update(
                     status=TrainingJob.Status.FAILED,active_slot=None,finished_at=timezone.now(),
                     error="Manually recovered after trainer stopped.")
        except (ValueError, TypeError):
            raise CommandError("Invalid training job ID.") from None
        if count != 1:
            raise CommandError("No active training job matched.")
        self.stdout.write(self.style.SUCCESS("Training job released. Existing artifacts were not changed."))
