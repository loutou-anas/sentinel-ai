from django.conf import settings
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.permissions import IsAdministrator
from events.publish import notify_replay
from flowbatch.artifacts import ArtifactUnavailable, resolve_artifact
from flowbatch.models import BatchUpload
from flowbatch.scoring import InputError
from .ingest import CHUNK_SIZES, read_source
from .models import ReplaySession
from .tasks import finish

class ReplayRequest(serializers.Serializer):
    source = serializers.UUIDField()
    chunk_size = serializers.ChoiceField(choices=CHUNK_SIZES,default=100)

class ReplaySerializer(serializers.ModelSerializer):
    filename = serializers.CharField(source="source.filename",read_only=True)
    class Meta:
        model=ReplaySession
        fields=("id","source","filename","status","model_run_id","model_sha256","source_sha256",
                "total","chunk_size","processed","benign","attack","abstained","recent","history",
                "created_at","finished_at","last_tick_at","parity","error")
        read_only_fields=fields

class ReplayView(APIView):
    permission_classes=[IsAdministrator]
    def get(self,request):
        jobs=list(ReplaySession.objects.select_related("source")[:25])
        active=next((job for job in jobs if job.active_slot==1),None)
        if active is None:
            active=ReplaySession.objects.select_related("source").filter(active_slot=1).first()
            if active:
                jobs.append(active)
        sources=BatchUpload.objects.filter(status="COMPLETED",rows_total__gt=0).values(
            "id","filename","rows_total","model_run_id")[:25]
        return Response({"enabled":settings.SENTINEL_REPLAY_ENABLED,"interval_seconds":5,
                         "active_id":str(active.pk) if active else None,"sources":list(sources),
                         "results":ReplaySerializer(jobs,many=True).data})

    def post(self,request):
        if not settings.SENTINEL_REPLAY_ENABLED:
            return Response({"detail":"Replay is disabled."},status=503)
        payload=ReplayRequest(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            with transaction.atomic():
                if ReplaySession.objects.filter(active_slot=1).exists():
                    return Response({"detail":"A replay is already running."},status=409)
                if ReplaySession.objects.count() >= 25:
                    return Response({"detail":"Delete a finished replay before starting another."},status=409)
                source=BatchUpload.objects.select_for_update().filter(pk=payload.validated_data["source"],status="COMPLETED").first()
                if not source or not source.file or source.rows_total==0:
                    return Response({"detail":"Choose a completed CSV batch."},status=400)
                resolve_artifact(source.model_run_id, source.model_sha256)
                with source.file.open("rb") as handle:
                    digest,_,_=read_source(handle,source.rows_total)
                job=ReplaySession.objects.create(source=source,requested_by=request.user,
                    model_run_id=source.model_run_id,model_sha256=source.model_sha256,source_sha256=digest,
                    total=source.rows_total,chunk_size=payload.validated_data["chunk_size"])
                notify_replay()
        except IntegrityError:
            return Response({"detail":"A replay is already running or its source changed."},status=409)
        except (ArtifactUnavailable,InputError,OSError):
            return Response({"detail":"Source CSV or frozen model is unavailable or invalid."},status=409)
        return Response(ReplaySerializer(job).data,status=202)

class ReplayDetailView(APIView):
    permission_classes=[IsAdministrator]
    def delete(self,request,pk):
        with transaction.atomic():
            job=ReplaySession.objects.select_for_update().filter(pk=pk).first()
            if not job:
                return Response({"detail":"Replay not found."},status=404)
            if job.active_slot:
                return Response({"detail":"Stop the active replay first."},status=409)
            job.delete()
            notify_replay()
        return Response(status=204)

class ReplayStopView(APIView):
    permission_classes=[IsAdministrator]
    def post(self,request,pk):
        with transaction.atomic():
            job=ReplaySession.objects.select_for_update().filter(pk=pk).first()
            if not job:
                return Response({"detail":"Replay not found."},status=404)
            if job.status!="RUNNING":
                return Response({"detail":"Replay is not running."},status=409)
            finish(job,"STOPPED")
        return Response(ReplaySerializer(job).data)
