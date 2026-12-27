import uuid
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="TrainingJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("trigger", models.CharField(choices=[("MANUAL","Manual"),("SCHEDULED","Scheduled")], max_length=12)),
                ("status", models.CharField(choices=[("QUEUED","Queued"),("RUNNING","Running"),("COMPLETED","Completed"),("FAILED","Failed")],db_index=True,default="QUEUED",max_length=12)),
                ("rows_per_file", models.PositiveIntegerField(default=100000)),
                ("seed", models.PositiveIntegerField(default=42)),
                ("active_slot", models.PositiveSmallIntegerField(blank=True, default=1, editable=False, null=True, unique=True)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("run_id", models.CharField(blank=True, max_length=40)),
                ("error", models.CharField(blank=True, max_length=240)),
                ("requested_by", models.ForeignKey(blank=True,null=True,on_delete=django.db.models.deletion.SET_NULL,related_name="training_jobs",to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering":["-created_at","-id"]},
        ),
    ]
