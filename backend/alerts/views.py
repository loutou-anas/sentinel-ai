from django.db import transaction
from django.db.models import Count, Q
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdministrator, IsOperator
from events.publish import notify_alerts
from .models import Alert
from .serializers import AlertSerializer, StatusSerializer
from .tasks import generate_synthetic_alert

class AlertPagination(PageNumberPagination):
    page_size = 15
    page_size_query_param = "page_size"
    max_page_size = 100

class AlertListView(generics.ListAPIView):
    permission_classes = [IsOperator]
    serializer_class = AlertSerializer
    pagination_class = AlertPagination

    def get_queryset(self):
        qs = Alert.objects.all()
        params = self.request.query_params
        for key, choices in (("severity", Alert.Severity.values), ("status", Alert.Status.values)):
            value = params.get(key)
            if value:
                if value not in choices:
                    raise ValidationError({key: "Invalid filter value."})
                qs = qs.filter(**{key: value})
        attack = params.get("attack_type", "").strip()[:40]
        if attack:
            qs = qs.filter(attack_type__iexact=attack)
        search = params.get("search", "").strip()[:100]
        if search:
            qs = qs.filter(
                Q(attack_type__icontains=search) | Q(source_ip__icontains=search) |
                Q(destination_ip__icontains=search) | Q(summary__icontains=search)
            )
        return qs

class AlertDetailView(generics.RetrieveUpdateAPIView):
    queryset = Alert.objects.all()
    permission_classes = [IsOperator]
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        # Serialize competing status changes against the same alert.
        return queryset.select_for_update() if self.request.method == "PATCH" else queryset

    @transaction.atomic
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    def perform_update(self, serializer):
        serializer.save()
        notify_alerts()

    def get_serializer_class(self):
        return StatusSerializer if self.request.method == "PATCH" else AlertSerializer

class AlertSummaryView(APIView):
    permission_classes = [IsOperator]

    def get(self, request):
        counts = Alert.objects.aggregate(
            total=Count("pk"),
            new=Count("pk", filter=Q(status=Alert.Status.NEW)),
            critical=Count("pk", filter=Q(severity=Alert.Severity.CRITICAL, status__in=[Alert.Status.NEW, Alert.Status.ACKNOWLEDGED])),
            resolved=Count("pk", filter=Q(status=Alert.Status.RESOLVED)),
        )
        return Response(counts)

class GenerateAlertView(APIView):
    permission_classes = [IsAdministrator]

    def post(self, request):
        task = generate_synthetic_alert.delay()
        return Response({"task_id": task.id, "status": "queued"}, status=status.HTTP_202_ACCEPTED)
