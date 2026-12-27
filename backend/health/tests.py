from unittest.mock import patch
from django.test import SimpleTestCase

class HealthTests(SimpleTestCase):
    @patch("health.views.broker_ready", return_value=True)
    @patch("health.views.database_ready", return_value=True)
    def test_healthy(self, database, broker):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "healthy")

    @patch("health.views.broker_ready", return_value=False)
    @patch("health.views.database_ready", return_value=True)
    def test_degraded(self, database, broker):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.json()["checks"]["redis"])

    def test_post_rejected(self):
        self.assertEqual(self.client.post("/api/health/").status_code, 405)
