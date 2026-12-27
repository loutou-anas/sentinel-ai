import logging
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import generics,status
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOperator,role_for_user,ADMIN
from events.publish import notify_batch
from .artifacts import ArtifactUnavailable, public_metadata, resolve_artifact
from .models import BatchUpload
from .scoring import MAX_BYTES
from .serializers import BatchSerializer
from .tasks import score_batch

logger = logging.getLogger(__name__)

def delete_files(files):
    for storage, name in files:
        try:
            storage.delete(name)
        except OSError:
            logger.warning("Could not remove stored batch file", exc_info=True)

def accessible(user):
    qs = BatchUpload.objects.select_related("owner")
    return qs if role_for_user(user) == ADMIN else qs.filter(owner=user)

class BatchPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 25

class CurrentModelView(APIView):
    permission_classes=[IsOperator]
    def get(self,request):
        try:
            return Response(public_metadata(resolve_artifact()))
        except ArtifactUnavailable as exc:
            return Response({"detail":str(exc),"deployment_status":"NOT_APPROVED"},status=503)

class BatchListView(generics.ListCreateAPIView):
    permission_classes=[IsOperator]
    serializer_class=BatchSerializer
    pagination_class=BatchPagination
    parser_classes=[MultiPartParser]
    def get_queryset(self):
        return accessible(self.request.user)

    def create(self,request,*args,**kwargs):
        uploaded = request.FILES.get("file")
        if uploaded is None or len(request.FILES.getlist("file")) != 1:
            raise ValidationError({"detail":"Select one CSV file."})
        if not uploaded.name.lower().endswith(".csv") or not 0 < uploaded.size <= MAX_BYTES:
            raise ValidationError({"detail":"Only CSV files up to 10 MiB are accepted."})
        if BatchUpload.objects.filter(owner=request.user).count() >= 25:
            raise ValidationError({"detail":"Delete a completed or failed batch before uploading more."})
        try:
            metadata = resolve_artifact()
        except ArtifactUnavailable as exc:
            return Response({"detail":str(exc)},status=503)
        batch = BatchUpload(
            owner=request.user,filename=uploaded.name[:180],size_bytes=uploaded.size,
            model_run_id=metadata["run_id"],model_sha256=metadata["model_sha256"],
        )
        batch.file.save(uploaded.name,uploaded,save=False)
        try:
            batch.save()
        except Exception:
            batch.file.delete(save=False)
            raise
        notify_batch(batch.owner_id)
        try:
            score_batch.delay(str(batch.pk))
        except Exception:
            BatchUpload.objects.filter(pk=batch.pk,status=BatchUpload.Status.QUEUED).update(
                status=BatchUpload.Status.FAILED,error="Could not queue the scoring job.",finished_at=timezone.now())
            notify_batch(batch.owner_id)
            return Response({"detail":"Could not queue scoring. Check Celery; failed batch retained."},status=503)
        batch.refresh_from_db()
        return Response(self.get_serializer(batch).data,status=status.HTTP_202_ACCEPTED)

class BatchDetailView(generics.RetrieveDestroyAPIView):
    permission_classes=[IsOperator]
    serializer_class=BatchSerializer
    def get_queryset(self):
        return accessible(self.request.user)

    def destroy(self,request,*args,**kwargs):
        with transaction.atomic():
            batch = self.get_object()
            batch = BatchUpload.objects.select_for_update().get(pk=batch.pk)
            if batch.status not in (BatchUpload.Status.COMPLETED,BatchUpload.Status.FAILED):
                return Response({"detail":"Only finished batches may be deleted."},status=409)
            if batch.replays.exists():
                return Response({"detail":"Delete the associated replay sessions before deleting this batch."},status=409)
            files = [(field.storage,field.name) for field in (batch.file,batch.result_file) if field]
            owner_id = batch.owner_id
            batch.delete()
            notify_batch(owner_id)
            transaction.on_commit(lambda: delete_files(files))
        return Response(status=204)

class BatchResultView(generics.GenericAPIView):
    permission_classes=[IsOperator]
    def get_queryset(self):
        return accessible(self.request.user)
    def get(self,request,*args,**kwargs):
        batch=self.get_object()
        if batch.status != BatchUpload.Status.COMPLETED or not batch.result_file:
            return Response({"detail":"Scoring results are not available."},status=409)
        try:
            # Results contain at most 10,000 short rows. Use a bounded
            # synchronous read before returning to ASGI, rather than
            # passing a synchronous file iterator into an async response.
            with batch.result_file.open("rb") as handle:
                content = handle.read(2 * 1024 * 1024 + 1)
            if len(content) > 2 * 1024 * 1024:
                return Response({"detail":"Result file exceeds the expected limit."},status=409)
            response = HttpResponse(content,content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="sentinel-{batch.pk}.csv"'
            response["Cache-Control"] = "private, no-store"
            return response
        except FileNotFoundError:
            return Response({"detail":"Result file is unavailable."},status=404)
