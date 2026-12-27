"""A small, payload-free SSE protocol. REST remains the source of truth."""
import asyncio
import json
import time

ALERT_CHANNEL = "sentinel:events:v1:alerts"
ADMIN_BATCH_CHANNEL = "sentinel:events:v1:batches:admins"
MLOPS_CHANNEL = "sentinel:events:v1:mlops:admins"
REPLAY_CHANNEL = "sentinel:events:v1:replay:admins"

def owner_channel(user_id):
    return f"sentinel:events:v1:batches:owner:{int(user_id)}"

def channels_for(role, user_id):
    if role == "ADMIN":
        return {ALERT_CHANNEL: "alerts", ADMIN_BATCH_CHANNEL: "batches", MLOPS_CHANNEL: "mlops", REPLAY_CHANNEL: "replay"}
    if role == "ANALYST":
        return {ALERT_CHANNEL: "alerts", owner_channel(user_id): "batches"}
    raise ValueError("Operator role required")

def frame(event, data):
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n".encode("utf-8")

async def stream_frames(pubsub, channels, deadline, heartbeat=10.0):
    """Subscribe, confirm subscription, then send only invalidation events.

    Deadline is monotonic and bounds authentication lifetime. Subscribe ACKs
    after a Redis reconnect cause a resync rather than trusting lost messages.
    """
    if deadline <= time.monotonic():
        return
    await asyncio.wait_for(pubsub.subscribe(*channels), timeout=4)
    pending = set(channels)
    subscribe_deadline = min(deadline, time.monotonic() + 4)
    while pending:
        remaining = subscribe_deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Redis subscription not acknowledged")
        message = await asyncio.wait_for(
            pubsub.get_message(ignore_subscribe_messages=False, timeout=remaining),
            timeout=remaining + 0.2,
        )
        if message and message.get("type") == "subscribe":
            pending.discard(message.get("channel"))
    if time.monotonic() >= deadline:
        return
    yield frame("ready", {"status": "connected"})

    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        wait = max(0.001, min(heartbeat, remaining))
        message = await asyncio.wait_for(
            pubsub.get_message(ignore_subscribe_messages=False, timeout=wait),
            timeout=wait + 1,
        )
        if time.monotonic() >= deadline:
            return
        if message is None:
            yield b": heartbeat\n\n"
        elif message.get("type") == "subscribe" and message.get("channel") in channels:
            yield frame("ready", {"status": "resync"})
        elif message.get("type") == "message" and message.get("data") == "changed":
            topic = channels.get(message.get("channel"))
            if topic:
                yield frame("change", {"topic": topic})
