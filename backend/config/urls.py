from django.urls import include, path
from health.views import health_view
from events.views import EventStreamView

urlpatterns = [
    path("api/events/", EventStreamView.as_view(), name="events"),
    path("api/health/", health_view, name="health"),
    path("api/auth/", include("accounts.urls")),
    path("api/alerts/", include("alerts.urls")),
    path("api/", include("flowbatch.urls")),
    path("api/", include("mlops.urls")),
    path("api/", include("replay.urls")),
]
