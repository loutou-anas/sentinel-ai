from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Alert",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("attack_type", models.CharField(db_index=True, max_length=40)),
                ("severity", models.CharField(choices=[("LOW", "Low"), ("MEDIUM", "Medium"), ("HIGH", "High"), ("CRITICAL", "Critical")], db_index=True, max_length=8)),
                ("status", models.CharField(choices=[("NEW", "New"), ("ACKNOWLEDGED", "Acknowledged"), ("RESOLVED", "Resolved")], db_index=True, default="NEW", max_length=12)),
                ("source_ip", models.GenericIPAddressField()),
                ("destination_ip", models.GenericIPAddressField()),
                ("protocol", models.CharField(max_length=8)),
                ("source", models.CharField(default="SYNTHETIC", max_length=16)),
                ("summary", models.CharField(max_length=240)),
            ],
            options={"ordering": ["-created_at", "-id"]},
        ),
    ]
