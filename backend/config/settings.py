import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = os.getenv("DJANGO_DEBUG", "0") == "1"
ALLOWED_HOSTS = [
    item.strip() for item in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if item.strip()
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "health",
    "accounts",
    "alerts",
    "flowbatch",
    "mlops",
    "replay",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ["MYSQL_DATABASE"],
        "USER": os.environ["MYSQL_USER"],
        "PASSWORD": os.environ["MYSQL_PASSWORD"],
        "HOST": os.getenv("DB_HOST", "mysql"),
        "PORT": os.getenv("DB_PORT", "3306"),
        "OPTIONS": {"charset": "utf8mb4", "connect_timeout": 4},
    }
}
LANGUAGE_CODE = "en-us"
TIME_ZONE = os.getenv("TZ", "Africa/Casablanca")
USE_I18N = True
USE_TZ = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    "DEFAULT_THROTTLE_RATES": {"auth": "10/min"},
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TRACK_STARTED = True

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
    "ROTATE_REFRESH_TOKENS": False,
}
# Demo alert rows only. No network capture, scanning or automated remediation.
SENTINEL_SYNTHETIC_FEED = os.getenv("SENTINEL_SYNTHETIC_FEED", "1" if DEBUG else "0") == "1"
CELERY_BEAT_SCHEDULE = {
    "demo-alerts": {"task": "alerts.tasks.generate_synthetic_alert", "schedule": 30.0},
} if SENTINEL_SYNTHETIC_FEED else {}

# Phase 2B: explicit trusted experimental candidate, never a production model.
SENTINEL_ARTIFACT_DIR = Path(os.getenv("SENTINEL_ARTIFACT_DIR", "/artifacts"))
SENTINEL_MODEL_RUN_ID = os.getenv("SENTINEL_MODEL_RUN_ID", "20261227T162732Z-492a053a")
MEDIA_ROOT = Path(os.getenv("SENTINEL_UPLOAD_DIR", "/uploads"))
FILE_UPLOAD_MAX_MEMORY_SIZE = 512 * 1024
DATA_UPLOAD_MAX_NUMBER_FILES = 1

# Phase 3: event notifications; REST remains authoritative.
SENTINEL_REALTIME_ENABLED = os.getenv("SENTINEL_REALTIME_ENABLED", "1") == "1"

# Phase 4: isolated CPU retraining, disabled weekly schedule by default.
from celery.schedules import crontab
SENTINEL_TRAINING_ENABLED = os.getenv("SENTINEL_TRAINING_ENABLED", "1") == "1"
SENTINEL_SCHEDULED_TRAINING = os.getenv("SENTINEL_SCHEDULED_TRAINING", "0") == "1"
SENTINEL_TRAINING_RAW_DIR = Path(os.getenv("SENTINEL_TRAINING_RAW_DIR", "/data/raw"))
SENTINEL_CANDIDATE_DIR = Path(os.getenv("SENTINEL_CANDIDATE_DIR", "/candidate-artifacts"))
CELERY_TASK_ROUTES = {"mlops.tasks.run_training_job": {"queue": "training"}}
if SENTINEL_SCHEDULED_TRAINING and SENTINEL_TRAINING_ENABLED:
    CELERY_BEAT_SCHEDULE["weekly-development-experiment"] = {
        "task": "mlops.tasks.schedule_training",
        "schedule": crontab(hour=3, minute=0, day_of_week="sunday"),
    }

# Phase 5: bounded, offline recorded-flow replay, no packet capture.
SENTINEL_REPLAY_ENABLED = os.getenv("SENTINEL_REPLAY_ENABLED", "1") == "1"
if SENTINEL_REPLAY_ENABLED:
    CELERY_BEAT_SCHEDULE["recorded-flow-replay"] = {
        "task": "replay.tasks.replay_tick", "schedule": 5.0,
        "options": {"queue": "celery", "expires": 4},
    }
