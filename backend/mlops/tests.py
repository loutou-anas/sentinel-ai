import hashlib
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase, override_settings
from rest_framework.test import APIClient
from flowbatch.artifacts import ArtifactUnavailable
from flowbatch.models import BatchUpload
from .models import TrainingJob
from .registry import list_candidates, read_candidate
from .tasks import run_training_job, schedule_training

FROZEN="20261227T162732Z-492a053a"
NEW="20261227T183000Z-aabbccdd"

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def fixture(root,run_id,holdout=False):
    path=root/"development"/run_id
    path.mkdir(parents=True)
    (path/"model.joblib").write_bytes(b"test only; not a real pickle")
    m={"accuracy":0.9,"recall_attack":0.5,"f1_attack":0.6}
    report={"run_id":run_id,"deployment_status":"NOT_APPROVED","selected_model":"random_forest","threshold":0.58,
            "features":["Flow Duration"],"development_evaluation":m,
            "created_at_utc":"2026-12-27T16:27:32+00:00","preparation":{"rows_per_file":100000}}
    (path/"metrics.json").write_text(json.dumps(report))
    manifest={"run_id":run_id,"deployment_status":"NOT_APPROVED","model":"model.joblib","metrics":"metrics.json",
              "model_sha256":sha(path/"model.joblib"),"metrics_sha256":sha(path/"metrics.json")}
    (path/"manifest.json").write_text(json.dumps(manifest))
    if holdout:
        folder=root/"holdout"/run_id
        folder.mkdir(parents=True)
        (folder/"metrics.json").write_text(json.dumps({
            "run_id":run_id,"deployment_status":"NOT_APPROVED","model":"random_forest",
            "threshold":0.58,"features":report["features"],"model_sha256":manifest["model_sha256"],
            "development_metrics_sha256":manifest["metrics_sha256"],"research_target_status":"FAIL_RESEARCH_TARGETS",
            "full_sample":{"metrics":m},"novel_unique_sample":{"metrics":m}
        }))
    return path

@override_settings(SENTINEL_TRAINING_ENABLED=True, SENTINEL_SCHEDULED_TRAINING=False)
class MLOpsTests(TestCase):
    def setUp(self):
        User=get_user_model()
        self.admin=User.objects.create_user("ops-admin")
        self.admin.groups.add(Group.objects.create(name="ADMIN"))
        self.analyst=User.objects.create_user("ops-analyst")
        self.analyst.groups.add(Group.objects.create(name="ANALYST"))
        self.client=APIClient()
        self.client.force_authenticate(self.admin)

    def test_analyst_denied_all_admin_routes(self):
        self.client.force_authenticate(self.analyst)
        for url in ("/api/ml/train/","/api/ml/models/","/api/ml/monitoring/",f"/api/ml/models/{FROZEN}/report/"):
            self.assertEqual(self.client.get(url).status_code,403,url)
        self.assertEqual(self.client.post("/api/ml/train/",{"rows_per_file":100000},format="json").status_code,403)

    def test_train_rejects_invalid_rows(self):
        self.assertEqual(self.client.post("/api/ml/train/",{"rows_per_file":999999},format="json").status_code,400)
        self.assertFalse(TrainingJob.objects.exists())

    @override_settings(SENTINEL_TRAINING_ENABLED=False)
    def test_training_disabled(self):
        self.assertEqual(self.client.post("/api/ml/train/",{},format="json").status_code,503)

    @patch("mlops.tasks.run_training_job.apply_async")
    def test_single_active_training_job(self,dispatch):
        with self.captureOnCommitCallbacks(execute=True):
            response=self.client.post("/api/ml/train/",{"rows_per_file":30000},format="json")
        self.assertEqual(response.status_code,202)
        job=TrainingJob.objects.get()
        dispatch.assert_called_once_with(args=[str(job.pk)],queue="training",task_id=str(job.pk))
        self.assertEqual(self.client.post("/api/ml/train/",{},format="json").status_code,409)
        self.assertEqual(self.client.get("/api/ml/train/").data["active_job"],str(job.pk))

    @override_settings(SENTINEL_MODEL_RUN_ID=FROZEN)
    @patch("mlops.tasks.fit_candidate",return_value={"run_id":NEW,"deployment_status":"NOT_APPROVED"})
    def test_worker_success_releases_slot_without_promotion(self,fit):
        job=TrainingJob.objects.create(trigger="MANUAL",requested_by=self.admin,rows_per_file=30000)
        run_training_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.status,"COMPLETED")
        self.assertEqual(job.run_id,NEW)
        self.assertIsNone(job.active_slot)
        run_training_job(str(job.pk))
        fit.assert_called_once_with(30000,42)
        self.assertEqual(settings.SENTINEL_MODEL_RUN_ID,FROZEN)
        self.assertNotEqual(job.run_id,settings.SENTINEL_MODEL_RUN_ID)

    @patch("mlops.tasks.fit_candidate",side_effect=RuntimeError("failed"))
    def test_failed_training_releases_slot(self,fit):
        job=TrainingJob.objects.create(trigger="MANUAL",requested_by=self.admin)
        with self.assertLogs("mlops.tasks",level="ERROR"):
            run_training_job(str(job.pk))
        job.refresh_from_db()
        self.assertEqual(job.status,"FAILED")
        self.assertIsNone(job.active_slot)
        self.assertEqual(job.run_id,"")

    @patch("mlops.tasks.run_training_job.apply_async")
    def test_scheduled_training_opt_in(self,dispatch):
        schedule_training()
        self.assertFalse(TrainingJob.objects.exists())
        self.assertFalse(dispatch.called)
        with override_settings(SENTINEL_SCHEDULED_TRAINING=True):
            with self.captureOnCommitCallbacks(execute=True):
                schedule_training()
        self.assertEqual(TrainingJob.objects.get().trigger,"SCHEDULED")
        dispatch.assert_called_once()

    def test_monitoring_counts_retained_jobs(self):
        BatchUpload.objects.create(owner=self.admin,filename="test.csv",file="flows/test.csv",size_bytes=1,
                                   status="COMPLETED",model_run_id=FROZEN,model_sha256="a"*64,
                                   rows_total=1000,predicted_benign=985,predicted_attack=15,abstained=0)
        BatchUpload.objects.create(owner=self.admin,filename="bad.csv",file="flows/bad.csv",size_bytes=1,
                                   status="FAILED",model_run_id=FROZEN,model_sha256="a"*64)
        data=self.client.get("/api/ml/monitoring/").data
        self.assertEqual(data["completed_totals"]["flows"],1000)
        self.assertEqual(data["attack_candidate_rate"],0.015)
        self.assertEqual(data["status_counts"]["FAILED"],1)
        self.assertEqual(data["by_model"][0]["batches"],1)

    def test_registry_versions_and_report_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fixture(root,FROZEN,holdout=True)
            fixture(root/"retraining",NEW)
            with override_settings(SENTINEL_ARTIFACT_DIR=root,SENTINEL_MODEL_RUN_ID=FROZEN):
                result=self.client.get("/api/ml/models/").data
                versions={entry["run_id"]:entry for entry in result["results"]}
                self.assertTrue(versions[FROZEN]["configured_for_batch"])
                self.assertEqual(versions[FROZEN]["research_status"],"FAIL_RESEARCH_TARGETS")
                self.assertFalse(versions[NEW]["configured_for_batch"])
                self.assertEqual(versions[NEW]["research_status"],"NOT_INDEPENDENTLY_EVALUATED")
                response=self.client.get(f"/api/ml/models/{NEW}/report/")
                self.assertEqual(response.status_code,200)
                payload=json.loads(response.content)
                self.assertIsNone(payload["holdout"])
                self.assertEqual(payload["registry"]["integrity"],"MODEL_AND_REPORT_VERIFIED")

    def test_report_checksum_and_model_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=fixture(root,FROZEN)
            with override_settings(SENTINEL_ARTIFACT_DIR=root,SENTINEL_MODEL_RUN_ID=FROZEN):
                self.assertEqual(read_candidate(FROZEN,verify_model=True)[0]["model"],"random_forest")
                (path/"model.joblib").write_bytes(b"tampered")
                with self.assertRaises(ArtifactUnavailable):
                    read_candidate(FROZEN,verify_model=True)
                (path/"metrics.json").write_text("{}")
                self.assertEqual(list_candidates()["results"][0]["integrity"],"INVALID")
                self.assertEqual(self.client.get(f"/api/ml/models/{FROZEN}/report/").status_code,404)

    def test_invalid_run_id_never_resolves(self):
        with self.assertRaises(ArtifactUnavailable):
            read_candidate("../secret")
