from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.cache import cache
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Alert
from .tasks import generate_synthetic_alert

PASSWORD = "Strong-Demo-Test-Phrase-475"

class OperatorTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        User = get_user_model()
        self.admin = User.objects.create_user(username="admin-test", password=PASSWORD)
        self.analyst = User.objects.create_user(username="analyst-test", password=PASSWORD)
        self.other = User.objects.create_user(username="other-test", password=PASSWORD)
        self.admin.groups.add(Group.objects.create(name="ADMIN"))
        self.analyst.groups.add(Group.objects.create(name="ANALYST"))
        self.alert = Alert.objects.create(
            attack_type="Port scan", severity="HIGH",
            source_ip="192.0.2.1", destination_ip="198.51.100.2",
            protocol="TCP", summary="Synthetic event",
        )

    def login(self, user):
        response = self.client.post("/api/auth/login/", {"username": user.username, "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
        return response.data

    def test_unauthenticated_rejected(self):
        self.assertEqual(self.client.get("/api/alerts/").status_code, 401)

    def test_no_role_cannot_login(self):
        response = self.client.post("/api/auth/login/", {"username": self.other.username, "password": PASSWORD}, format="json")
        self.assertEqual(response.status_code, 401)

    def test_login_refresh_and_me(self):
        tokens = self.login(self.analyst)
        self.assertEqual(self.client.get("/api/auth/me/").data["role"], "ANALYST")
        response = self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)

    def test_list_filters_and_pagination(self):
        self.login(self.analyst)
        response = self.client.get("/api/alerts/?severity=HIGH&page_size=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.alert.pk)
        self.assertEqual(self.client.get("/api/alerts/?severity=INVALID").status_code, 400)
        self.assertEqual(self.client.get("/api/alerts/?severity=LOW").data["count"], 0)

    def test_status_transition(self):
        self.login(self.analyst)
        url = f"/api/alerts/{self.alert.pk}/"
        response = self.client.patch(url, {"status": "ACKNOWLEDGED"}, format="json")
        self.assertEqual(response.status_code, 200)
        self.alert.refresh_from_db()
        self.assertEqual(self.alert.status, "ACKNOWLEDGED")
        self.assertEqual(self.client.patch(url, {"status": "NEW"}, format="json").status_code, 400)
        self.assertEqual(self.client.get("/api/alerts/summary/").data["new"], 0)

    def test_analyst_cannot_generate(self):
        self.login(self.analyst)
        self.assertEqual(self.client.post("/api/alerts/generate/").status_code, 403)

    def test_admin_can_generate(self):
        self.login(self.admin)
        self.assertEqual(self.client.post("/api/alerts/generate/").status_code, 202)
        self.assertEqual(Alert.objects.count(), 2)

    def test_synthetic_source(self):
        result = generate_synthetic_alert()
        self.assertEqual(Alert.objects.get(pk=result["id"]).source, "SYNTHETIC")
