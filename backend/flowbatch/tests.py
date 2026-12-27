import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from .artifacts import ArtifactUnavailable, resolve_artifact
from .models import BatchUpload
from .tasks import score_batch
from .test_scoring import FEATURES, FakeModel, csv_bytes

RUN_ID="20261227T162732Z-492a053a"
MODEL_HASH="a"*64

def metadata():
    return {"run_id":RUN_ID,"model_sha256":MODEL_HASH,"features":FEATURES,"threshold":0.58,
            "path":Path("/private/model.joblib"),"packages":{},"deployment_status":"NOT_APPROVED"}

class BatchTests(TestCase):
    def setUp(self):
        self.storage=tempfile.TemporaryDirectory()
        self.addCleanup(self.storage.cleanup)
        cfg=override_settings(MEDIA_ROOT=self.storage.name)
        cfg.enable()
        self.addCleanup(cfg.disable)
        User=get_user_model()
        analyst_group=Group.objects.create(name="ANALYST")
        admin_group=Group.objects.create(name="ADMIN")
        self.owner=User.objects.create_user("owner")
        self.owner.groups.add(analyst_group)
        self.other=User.objects.create_user("other")
        self.other.groups.add(analyst_group)
        self.admin=User.objects.create_user("admin")
        self.admin.groups.add(admin_group)
        self.client=APIClient()

    def create_batch(self):
        return BatchUpload.objects.create(owner=self.owner, filename="sample.csv",
            file=SimpleUploadedFile("sample.csv",csv_bytes([[1]*20,[10]*20])),
            size_bytes=100,model_run_id=RUN_ID,model_sha256=MODEL_HASH)

    def test_requires_authentication(self):
        self.assertEqual(self.client.get("/api/data/uploads/").status_code,401)

    def test_roles_and_ownership(self):
        batch=self.create_batch()
        url=f"/api/data/uploads/{batch.pk}/"
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(url).status_code,404)
        self.assertEqual(self.client.get("/api/data/uploads/").data["count"],0)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get(url).status_code,200)

    @patch("flowbatch.views.resolve_artifact",side_effect=ArtifactUnavailable("Unavailable"))
    def test_unavailable_model(self,_):
        self.client.force_authenticate(self.owner)
        response=self.client.get("/api/ml/models/current/")
        self.assertEqual(response.status_code,503)
        self.assertEqual(response.data["deployment_status"],"NOT_APPROVED")

    @patch("flowbatch.views.resolve_artifact")
    def test_metadata_does_not_expose_local_paths(self,resolve):
        resolve.return_value=metadata()
        self.client.force_authenticate(self.owner)
        response=self.client.get("/api/ml/models/current/")
        self.assertEqual(response.status_code,200)
        self.assertNotIn("path",response.data)
        self.assertNotIn("packages",response.data)

    @patch("flowbatch.views.score_batch.delay")
    @patch("flowbatch.views.resolve_artifact")
    def test_upload_queues_a_frozen_model(self,resolve,delay):
        resolve.return_value=metadata()
        self.client.force_authenticate(self.owner)
        response=self.client.post("/api/data/uploads/",{"file":SimpleUploadedFile("flows.csv",csv_bytes([[1]*20]))},format="multipart")
        self.assertEqual(response.status_code,202)
        batch=BatchUpload.objects.get(pk=response.data["id"])
        self.assertEqual(batch.model_sha256,MODEL_HASH)
        delay.assert_called_once_with(str(batch.pk))

    def test_rejects_pcap(self):
        self.client.force_authenticate(self.owner)
        response=self.client.post("/api/data/uploads/",{"file":SimpleUploadedFile("capture.pcap",b"invalid")},format="multipart")
        self.assertEqual(response.status_code,400)

    @patch("flowbatch.tasks.notify_batch")
    @patch("flowbatch.tasks.load_pipeline",return_value=FakeModel())
    @patch("flowbatch.tasks.resolve_artifact")
    def test_scoring_and_result_download(self,resolve,load,notify):
        resolve.return_value=metadata()
        batch=self.create_batch()
        score_batch(str(batch.pk))
        batch.refresh_from_db()
        self.assertEqual(batch.status,"COMPLETED")
        self.assertEqual(batch.predicted_attack,1)
        self.assertEqual(batch.predicted_benign,1)
        score_batch(str(batch.pk))
        load.assert_called_once()
        self.assertEqual(notify.call_count,2)
        self.assertTrue(all(call.args == (self.owner.pk,) for call in notify.call_args_list))
        self.client.force_authenticate(self.owner)
        response=self.client.get(f"/api/data/uploads/{batch.pk}/result/",HTTP_ACCEPT="text/csv, application/json")
        self.assertEqual(response.status_code,200)
        self.assertIn(b"ATTACK_CANDIDATE",response.content)
        response.close()
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(f"/api/data/uploads/{batch.pk}/result/").status_code,404)

    def test_cannot_delete_queued_batch(self):
        batch=self.create_batch()
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.delete(f"/api/data/uploads/{batch.pk}/").status_code,409)

    def test_delete_finished_batch(self):
        batch=self.create_batch()
        batch.status="FAILED"
        batch.save(update_fields=["status"])
        storage,name=batch.file.storage,batch.file.name
        self.client.force_authenticate(self.owner)
        with self.captureOnCommitCallbacks(execute=True):
            response=self.client.delete(f"/api/data/uploads/{batch.pk}/")
        self.assertEqual(response.status_code,204)
        self.assertFalse(storage.exists(name))

class ArtifactTests(TestCase):
    def test_valid_metadata_then_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            dev=root/"development"/RUN_ID
            hold=root/"holdout"/RUN_ID
            dev.mkdir(parents=True)
            hold.mkdir(parents=True)
            model=dev/"model.joblib"
            model.write_bytes(b"test fixture; never deserialized")
            h=hashlib.sha256(model.read_bytes()).hexdigest()
            report={"run_id":RUN_ID,"deployment_status":"NOT_APPROVED","features":FEATURES,
                    "threshold":0.58,"selected_model":"random_forest","development_evaluation":{},"packages":{}}
            report_file=dev/"metrics.json"
            report_file.write_text(json.dumps(report))
            rh=hashlib.sha256(report_file.read_bytes()).hexdigest()
            (dev/"manifest.json").write_text(json.dumps({"run_id":RUN_ID,"deployment_status":"NOT_APPROVED",
                "model":"model.joblib","metrics":"metrics.json","model_sha256":h,"metrics_sha256":rh}))
            (hold/"metrics.json").write_text(json.dumps({"run_id":RUN_ID,"deployment_status":"NOT_APPROVED",
                "model_sha256":h,"development_metrics_sha256":rh,"threshold":0.58,"model":"random_forest",
                "features":FEATURES,"research_target_status":"FAIL_RESEARCH_TARGETS",
                "full_sample":{"metrics":{}},"novel_unique_sample":{"metrics":{}}}))
            with override_settings(SENTINEL_ARTIFACT_DIR=root,SENTINEL_MODEL_RUN_ID=RUN_ID):
                self.assertEqual(resolve_artifact()["model_sha256"],h)
                model.write_bytes(b"changed")
                with self.assertRaisesRegex(ArtifactUnavailable,"integrity"):
                    resolve_artifact()
