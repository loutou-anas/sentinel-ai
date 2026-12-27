import logging
import time

from django.conf import settings
from django.http import StreamingHttpResponse
from redis import asyncio as async_redis
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOperator, role_for_user
from .protocol import channels_for, frame, stream_frames

logger = logging.getLogger(__name__)

async def event_body(channels, deadline, redis_url):
    try:
        async with async_redis.Redis.from_url(
            redis_url, decode_responses=True, socket_connect_timeout=2,
            socket_timeout=12,
        ) as client:
            async with client.pubsub() as subscription:
                async for event in stream_frames(subscription, channels, deadline):
                    yield event
    except Exception:
        logger.warning("Realtime stream unavailable", exc_info=True)
        yield frame("unavailable", {"status": "polling"})

class EventStreamView(APIView):
    permission_classes = [IsOperator]

    def get(self, request):
        if not settings.SENTINEL_REALTIME_ENABLED:
            return Response({"detail": "Realtime is disabled."}, status=503)
        role = role_for_user(request.user)
        # SimpleJWT validated the bearer token and user before this view.
        # Never hold a stream past the token expiration; recheck permissions
        # at least once per minute on the next authenticated connection.
        expires_in = float(request.auth["exp"]) - time.time()
        if expires_in <= 0:
            return Response({"detail": "Token expired."}, status=401)
        channels = channels_for(role, request.user.pk)
        deadline = time.monotonic() + min(expires_in, 60.0)
        response = StreamingHttpResponse(
            event_body(channels, deadline, settings.REDIS_URL),
            content_type="text/event-stream; charset=utf-8",
        )
        response["Cache-Control"] = "no-store, no-transform"
        response["X-Accel-Buffering"] = "no"
        return response
