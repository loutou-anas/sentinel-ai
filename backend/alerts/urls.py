from django.urls import path
from .views import AlertDetailView, AlertListView, AlertSummaryView, GenerateAlertView

urlpatterns = [
    path("", AlertListView.as_view(), name="alerts"),
    path("summary/", AlertSummaryView.as_view(), name="alert-summary"),
    path("generate/", GenerateAlertView.as_view(), name="alert-generate"),
    path("<int:pk>/", AlertDetailView.as_view(), name="alert-detail"),
]
