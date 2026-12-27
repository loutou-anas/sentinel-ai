from django.urls import path
from .views import ModelReportView, MonitoringView, RegistryView, TrainView

urlpatterns = [
    path("ml/train/",TrainView.as_view(),name="train"),
    path("ml/models/",RegistryView.as_view(),name="model_registry"),
    path("ml/models/<str:run_id>/report/",ModelReportView.as_view(),name="model_report"),
    path("ml/monitoring/",MonitoringView.as_view(),name="ml_monitoring"),
]
