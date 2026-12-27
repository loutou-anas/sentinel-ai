import uuid
from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    initial = True
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("flowbatch", "0001_initial"),
    ]
    operations = [
        migrations.CreateModel(
            name="ReplaySession",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("status", models.CharField(choices=[("RUNNING","Running"),("COMPLETED","Completed"),("STOPPED","Stopped"),("FAILED","Failed")],default="RUNNING",max_length=12)),
                ("active_slot", models.PositiveSmallIntegerField(default=1,editable=False,null=True,unique=True)),
                ("model_run_id", models.CharField(max_length=40)),
                ("model_sha256", models.CharField(max_length=64)),
                ("source_sha256", models.CharField(max_length=64)),
                ("total", models.PositiveIntegerField()),
                ("chunk_size", models.PositiveIntegerField()),
                ("processed", models.PositiveIntegerField(default=0)),
                ("benign", models.PositiveIntegerField(default=0)),
                ("attack", models.PositiveIntegerField(default=0)),
                ("abstained", models.PositiveIntegerField(default=0)),
                ("recent", models.JSONField(default=list)),
                ("history", models.JSONField(default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("finished_at", models.DateTimeField(null=True)),
                ("last_tick_at", models.DateTimeField(null=True)),
                ("parity", models.CharField(default="PENDING",max_length=12)),
                ("error", models.CharField(blank=True,max_length=240)),
                ("claim_token", models.UUIDField(editable=False,null=True)),
                ("claim_until", models.DateTimeField(editable=False,null=True)),
                ("attempts", models.PositiveSmallIntegerField(default=0,editable=False)),
                ("requested_by", models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to=settings.AUTH_USER_MODEL)),
                ("source", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT,related_name="replays",to="flowbatch.batchupload")),
            ],
            options={"ordering":["-created_at","-id"]},
        ),
    ]
