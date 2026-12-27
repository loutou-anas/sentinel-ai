import uuid
import django.db.models.deletion
import flowbatch.models
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(
            name="BatchUpload",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("filename", models.CharField(max_length=180)),
                ("file", models.FileField(max_length=120, upload_to=flowbatch.models.input_path)),
                ("result_file", models.FileField(blank=True, max_length=120, upload_to=flowbatch.models.result_path)),
                ("size_bytes", models.PositiveIntegerField()),
                ("status", models.CharField(choices=[("QUEUED","Queued"),("RUNNING","Running"),("COMPLETED","Completed"),("FAILED","Failed")], db_index=True, default="QUEUED", max_length=12)),
                ("model_run_id", models.CharField(max_length=40)),
                ("model_sha256", models.CharField(max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("started_at", models.DateTimeField(blank=True, null=True)),
                ("finished_at", models.DateTimeField(blank=True, null=True)),
                ("rows_total", models.PositiveIntegerField(default=0)),
                ("predicted_benign", models.PositiveIntegerField(default=0)),
                ("predicted_attack", models.PositiveIntegerField(default=0)),
                ("abstained", models.PositiveIntegerField(default=0)),
                ("preview", models.JSONField(blank=True, default=list)),
                ("error", models.CharField(blank=True, max_length=240)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="flow_batches", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering":["-created_at","-id"]},
        ),
    ]
