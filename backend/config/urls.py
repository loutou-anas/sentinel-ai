from django.urls import path
from health.views import health_view

urlpatterns = [
    path("api/health/", health_view, name="health"),
]
