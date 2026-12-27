from django.urls import include, path
from health.views import health_view

urlpatterns = [
    path("api/health/", health_view, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/alerts/", include("alerts.urls")),
    path("api/", include("flowbatch.urls")),
]
