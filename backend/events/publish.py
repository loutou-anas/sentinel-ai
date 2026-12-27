"""Best-effort notification after committed database writes."""
import logging

import redis
from redis.backoff import NoBackoff
from redis.retry import Retry
from django.conf import settings
from django.db import transaction

from .protocol import ALERT_CHANNEL, ADMIN_BATCH_CHANNEL, MLOPS_CHANNEL, REPLAY_CHANNEL, owner_channel

logger = logging.getLogger(__name__)

def _publish(channels):
    try:
        with redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1,
            retry=Retry(NoBackoff(), 0), retry_on_timeout=False,
        ) as client:
            with client.pipeline(transaction=False) as pipeline:
                for channel in channels:
                    pipeline.publish(channel, "changed")
                pipeline.execute()
    except Exception:
        # Notifications are optional. A Redis outage must not undo a database
        # write or turn a successful scoring job into a failure.
        logger.warning("Realtime notification unavailable; REST remains authoritative", exc_info=True)

def _after_commit(channels):
    if settings.SENTINEL_REALTIME_ENABLED:
        transaction.on_commit(lambda: _publish(channels))

def notify_alerts():
    _after_commit((ALERT_CHANNEL,))

def notify_batch(user_id):
    _after_commit((ADMIN_BATCH_CHANNEL, owner_channel(user_id), MLOPS_CHANNEL))

def notify_mlops():
    _after_commit((MLOPS_CHANNEL,))

def notify_replay():
    _after_commit((REPLAY_CHANNEL,))
