from datetime import timedelta
from django.conf import settings
from django.db.models import Count, Sum
from django.http import JsonResponse
from django.utils import timezone
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.permissions import IsAdministrator
from flowbatch.artifacts import ArtifactUnavailable
from flowbatch.models import BatchUpload
from .models import TrainingJob
from .registry import list_candidates, read_candidate
from .services import ALLOWED_ROWS, TrainingBusy, TrainingUnavailable, enqueue_training

class JobSerializer(serializers.ModelSerializer):
    requested_by = serializers.CharField(source="requested_by.username", default=None, read_only=True)
    class Meta:
        model = TrainingJob
        fields = ("id","requested_by","trigger","status","rows_per_file","seed","created_at",
                  "started_at","finished_at","run_id","error")
        read_only_fields = fields

class TrainRequest(serializers.Serializer):
    rows_per_file = serializers.ChoiceField(choices=ALLOWED_ROWS,default=100000)

class TrainView(APIView):
    permission_classes = [IsAdministrator]
    def get(self, request):
        jobs = list(TrainingJob.objects.select_related("requested_by")[:25])
        active = TrainingJob.objects.filter(active_slot=1).select_related("requested_by").first()
        if active and all(job.pk != active.pk for job in jobs):
            jobs.append(active)
        return Response({"training_enabled":settings.SENTINEL_TRAINING_ENABLED,
                         "scheduled_training":settings.SENTINEL_SCHEDULED_TRAINING,
                         "active_job":str(active.pk) if active else None,
                         "results":JobSerializer(jobs,many=True).data})
    def post(self,request):
        payload=TrainRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            job=enqueue_training(payload.validated_data["rows_per_file"],requested_by=request.user)
        except TrainingBusy as exc:
            return Response({"detail":str(exc)},status=409)
        except TrainingUnavailable as exc:
            return Response({"detail":str(exc)},status=503)
        job.refresh_from_db()
        return Response(JobSerializer(job).data,status=503 if job.status==TrainingJob.Status.FAILED else 202)

class RegistryView(APIView):
    permission_classes = [IsAdministrator]
    def get(self,request):
        return Response(list_candidates())

class ModelReportView(APIView):
    permission_classes = [IsAdministrator]
    def get(self,request,run_id):
        try:
            entry, report, holdout, manifest = read_candidate(run_id,verify_model=True)
        except ArtifactUnavailable:
            return Response({"detail":"Model report unavailable or failed integrity checks."},status=404)
        result=JsonResponse({"registry":entry,"manifest":manifest,"development":report,"holdout":holdout},
                            json_dumps_params={"indent":2,"allow_nan":False})
        result["Content-Disposition"] = f'attachment; filename="sentinel-report-{run_id}.json"'
        result["Cache-Control"] = "private, no-store"
        return result

class MonitoringView(APIView):
    permission_classes = [IsAdministrator]
    def get(self,request):
        since=timezone.now()-timedelta(days=7)
        recent=BatchUpload.objects.filter(created_at__gte=since)
        status_counts={row["status"]:row["count"] for row in recent.values("status").annotate(count=Count("pk")).order_by()}
        completed=recent.filter(status=BatchUpload.Status.COMPLETED)
        totals=completed.aggregate(flows=Sum("rows_total"),benign=Sum("predicted_benign"),attack=Sum("predicted_attack"),abstained=Sum("abstained"))
        totals={key:value or 0 for key,value in totals.items()}
        times=completed.filter(started_at__isnull=False,finished_at__isnull=False).order_by("-finished_at").values_list("started_at","finished_at")[:100]
        durations=[(end-start).total_seconds() for start,end in times if end>=start]
        by_run=list(completed.values("model_run_id","model_sha256").annotate(
            batches=Count("pk"),flows=Sum("rows_total"),attack=Sum("predicted_attack"),abstained=Sum("abstained")
        ).order_by("-flows","model_run_id","model_sha256")[:25])
        return Response({
            "window_days":7,"since":since,"basis":"retained batch jobs created within window",
            "status_counts":status_counts,"completed_totals":totals,
            "attack_candidate_rate":totals["attack"]/totals["flows"] if totals["flows"] else None,
            "abstention_rate":totals["abstained"]/totals["flows"] if totals["flows"] else None,
            "mean_processing_seconds":sum(durations)/len(durations) if durations else None,
            "duration_sample_count":len(durations),"by_model":by_run,
            "limitations":"Predictions only. No ground truth, measured detection accuracy or validated drift estimate."
        })
