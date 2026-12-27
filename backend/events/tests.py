from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import transaction
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from alerts.tasks import generate_synthetic_alert
from .protocol import ALERT_CHANNEL, ADMIN_BATCH_CHANNEL, MLOPS_CHANNEL, REPLAY_CHANNEL, owner_channel
from .publish import notify_alerts, notify_batch

@override_settings(SENTINEL_REALTIME_ENABLED=True)
class EventTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user("admin-events")
        self.admin.groups.add(Group.objects.create(name="ADMIN"))
        self.analyst = User.objects.create_user("analyst-events")
        self.analyst.groups.add(Group.objects.create(name="ANALYST"))
        self.other = User.objects.create_user("guest-events")
        self.client = APIClient()
        self.headers = {"HTTP_ACCEPT": "text/event-stream, application/json"}

    def auth(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")

    def test_bearer_required_and_no_query_token(self):
        self.assertEqual(self.client.get("/api/events/", **self.headers).status_code,401)
        token = str(AccessToken.for_user(self.admin))
        self.assertEqual(self.client.get("/api/events/", {"token":token}, **self.headers).status_code,401)

    def test_no_role_denied(self):
        self.auth(self.other)
        self.assertEqual(self.client.get("/api/events/", **self.headers).status_code,403)

    @patch("events.views.event_body")
    def test_admin_stream_has_only_admin_batch_channel(self, event_body):
        async def empty():
            if False:
                yield b""
        event_body.return_value = empty()
        self.auth(self.admin)
        response = self.client.get("/api/events/", **self.headers)
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.is_async)
        self.assertIn("text/event-stream", response["Content-Type"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(event_body.call_args.args[0],
                         {ALERT_CHANNEL:"alerts", ADMIN_BATCH_CHANNEL:"batches", MLOPS_CHANNEL:"mlops", REPLAY_CHANNEL:"replay"})
        response.close()

    @patch("events.views.event_body")
    def test_analyst_stream_scoped_to_owner(self, event_body):
        async def empty():
            if False:
                yield b""
        event_body.return_value = empty()
        self.auth(self.analyst)
        response = self.client.get("/api/events/", **self.headers)
        self.assertEqual(response.status_code,200)
        self.assertEqual(event_body.call_args.args[0],
                         {ALERT_CHANNEL:"alerts", owner_channel(self.analyst.pk):"batches"})
        response.close()

    @override_settings(SENTINEL_REALTIME_ENABLED=False)
    def test_feature_flag(self):
        self.auth(self.admin)
        self.assertEqual(self.client.get("/api/events/", **self.headers).status_code,503)

    @patch("events.publish._publish")
    def test_notify_after_commit(self, publish):
        with self.captureOnCommitCallbacks(execute=True):
            notify_alerts()
            notify_batch(self.analyst.pk)
            publish.assert_not_called()
        self.assertEqual(publish.call_count,2)
        self.assertEqual(publish.call_args_list[0].args[0], (ALERT_CHANNEL,))
        self.assertEqual(publish.call_args_list[1].args[0],
                         (ADMIN_BATCH_CHANNEL, owner_channel(self.analyst.pk), MLOPS_CHANNEL))

    @patch("events.publish._publish")
    def test_rolled_back_write_has_no_notification(self, publish):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError):
                with transaction.atomic():
                    notify_alerts()
                    raise RuntimeError("rollback")
        publish.assert_not_called()

    @patch("events.publish._publish")
    def test_celery_alert_task_emits_notification(self, publish):
        with self.captureOnCommitCallbacks(execute=True):
            result = generate_synthetic_alert()
        self.assertEqual(result["source"],"SYNTHETIC")
        publish.assert_called_once_with((ALERT_CHANNEL,))
