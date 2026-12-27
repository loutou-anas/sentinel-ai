from django.conf import settings
from django.db import connections
from django.http import JsonResponse
from django.views.decorators.http import require_GET
import redis

def database_ready():
    try:
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone()[0] == 1
    except Exception:
        return False

def broker_ready():
    try:
        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
        )
        return bool(client.ping())
    except Exception:
        return False

@require_GET
def health_view(request):
    checks = {"database": database_ready(), "redis": broker_ready()}
    ready = all(checks.values())
    return JsonResponse(
        {
            "status": "healthy" if ready else "degraded",
            "checks": {"api": True, **checks},
            "phase": 1,
        },
        status=200 if ready else 503,
    )
