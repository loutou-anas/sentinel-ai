from .settings import *  # noqa: F403

# Isolation: integration tests never modify or need to create a MySQL database.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True

# Tests do not publish to the live Redis service.
SENTINEL_REALTIME_ENABLED = False

SENTINEL_SCHEDULED_TRAINING = False
