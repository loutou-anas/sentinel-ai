from django.urls import path
from .views import ReplayView, ReplayDetailView, ReplayStopView

urlpatterns=[
    path("data/replays/",ReplayView.as_view(),name="replays"),
    path("data/replays/<uuid:pk>/",ReplayDetailView.as_view(),name="replay-detail"),
    path("data/replays/<uuid:pk>/stop/",ReplayStopView.as_view(),name="replay-stop"),
]
