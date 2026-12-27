from django.urls import path
from .views import BatchDetailView,BatchListView,BatchResultView,CurrentModelView

urlpatterns = [
    path("ml/models/current/",CurrentModelView.as_view(),name="current_model"),
    path("data/uploads/",BatchListView.as_view(),name="batch_list"),
    path("data/uploads/<uuid:pk>/",BatchDetailView.as_view(),name="batch_detail"),
    path("data/uploads/<uuid:pk>/result/",BatchResultView.as_view(),name="batch_result"),
]
