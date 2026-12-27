import time
import unittest

from .protocol import ALERT_CHANNEL, ADMIN_BATCH_CHANNEL, REPLAY_CHANNEL, channels_for, owner_channel, stream_frames

class FakePubSub:
    def __init__(self, messages=()):
        self.messages = list(messages)
        self.subscribed = None

    async def subscribe(self, *channels):
        self.subscribed = channels
        self.messages = [
            {"type":"subscribe","channel":channel} for channel in channels
        ] + self.messages

    async def get_message(self, **kwargs):
        return self.messages.pop(0) if self.messages else None

class ProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_confirmed_subscription_and_alert_invalidation(self):
        pubsub = FakePubSub([
            {"type":"message","channel":ALERT_CHANNEL,"data":"changed"},
        ])
        stream = stream_frames(pubsub, channels_for("ADMIN", 1), time.monotonic()+5)
        try:
            self.assertEqual(await anext(stream), b'event: ready\ndata: {"status":"connected"}\n\n')
            self.assertEqual(await anext(stream), b'event: change\ndata: {"topic":"alerts"}\n\n')
        finally:
            await stream.aclose()

    async def test_analyst_only_receives_own_batch_channel(self):
        pubsub = FakePubSub([
            {"type":"message","channel":ADMIN_BATCH_CHANNEL,"data":"changed"},
            {"type":"message","channel":REPLAY_CHANNEL,"data":"changed"},
            {"type":"message","channel":owner_channel(2),"data":"changed"},
            {"type":"message","channel":owner_channel(1),"data":"arbitrary untrusted content"},
            {"type":"message","channel":owner_channel(1),"data":"changed"},
        ])
        stream = stream_frames(pubsub, channels_for("ANALYST", 1), time.monotonic()+5)
        try:
            await anext(stream)
            self.assertEqual(set(pubsub.subscribed), {ALERT_CHANNEL, owner_channel(1)})
            self.assertEqual(await anext(stream), b'event: change\ndata: {"topic":"batches"}\n\n')
            self.assertEqual(await anext(stream), b": heartbeat\n\n")
        finally:
            await stream.aclose()

    async def test_reconnection_subscription_ack_triggers_resync(self):
        pubsub = FakePubSub([{"type":"subscribe","channel":ALERT_CHANNEL}])
        stream = stream_frames(pubsub, channels_for("ADMIN", 1), time.monotonic()+5)
        try:
            await anext(stream)
            self.assertEqual(await anext(stream), b'event: ready\ndata: {"status":"resync"}\n\n')
        finally:
            await stream.aclose()

    async def test_expired_stream_never_subscribes(self):
        pubsub = FakePubSub()
        stream = stream_frames(pubsub, channels_for("ADMIN", 1), time.monotonic()-1)
        with self.assertRaises(StopAsyncIteration):
            await anext(stream)
        self.assertIsNone(pubsub.subscribed)

    async def test_unknown_role_rejected(self):
        with self.assertRaises(ValueError):
            channels_for("GUEST", 1)
