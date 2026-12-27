from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.test import TestCase,override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from alerts.models import Alert
from flowbatch.models import BatchUpload
from flowbatch.scoring import InputError
from flowbatch.test_scoring import FEATURES,FakeModel,csv_bytes
from .models import ReplaySession
from .tasks import claim,commit_chunk,replay_tick
import tempfile

@override_settings(SENTINEL_REPLAY_ENABLED=True)
class ReplayTests(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        setting=override_settings(MEDIA_ROOT=tmp.name)
        setting.enable()
        self.addCleanup(setting.disable)
        User=get_user_model()
        self.admin=User.objects.create_user("replay-admin")
        self.admin.groups.add(Group.objects.create(name="ADMIN"))
        self.analyst=User.objects.create_user("replay-analyst")
        self.analyst.groups.add(Group.objects.create(name="ANALYST"))
        self.client=APIClient()
        self.client.force_authenticate(self.admin)
        self.content=csv_bytes([[1]*20]*50+[[10]*20]*7+[["NaN"]*20]*3)
        self.batch=BatchUpload(owner=self.admin,filename="recorded.csv",size_bytes=len(self.content),
            status="COMPLETED",model_run_id="20261227T162732Z-492a053a",model_sha256="a"*64,
            rows_total=60,predicted_benign=50,predicted_attack=7,abstained=3)
        self.batch.file.save("recorded.csv",ContentFile(self.content),save=False)
        self.batch.save()

    def start(self):
        with patch("replay.views.resolve_artifact"):
            response=self.client.post("/api/data/replays/",{"source":str(self.batch.pk),"chunk_size":50},format="json")
        self.assertEqual(response.status_code,202,response.data)
        return ReplaySession.objects.get(pk=response.data["id"])

    def test_analyst_denied(self):
        self.client.force_authenticate(self.analyst)
        self.assertEqual(self.client.get("/api/data/replays/").status_code,403)
        self.assertEqual(self.client.post("/api/data/replays/",{}).status_code,403)

    def test_disabled(self):
        with override_settings(SENTINEL_REPLAY_ENABLED=False):
            self.assertEqual(self.client.post("/api/data/replays/",{}).status_code,503)

    def test_chunk_size_bounded(self):
        self.assertEqual(self.client.post("/api/data/replays/",{"source":str(self.batch.pk),"chunk_size":10000},format="json").status_code,400)

    def test_one_active_and_list(self):
        job=self.start()
        self.assertEqual(self.client.get("/api/data/replays/").data["active_id"],str(job.pk))
        self.assertEqual(self.client.post("/api/data/replays/",{"source":str(self.batch.pk)},format="json").status_code,409)

    def test_replay_recomputes_and_final_counts_match(self):
        job=self.start()
        before=Alert.objects.count()
        with patch("replay.tasks.resolve_artifact",return_value={"features":FEATURES,"threshold":.58}) as artifact, patch("replay.tasks.load_pipeline",return_value=FakeModel()):
            replay_tick()
            job.refresh_from_db()
            self.assertEqual((job.status,job.processed,job.benign),("RUNNING",50,50))
            replay_tick()
            job.refresh_from_db()
            self.assertEqual((job.status,job.processed,job.benign,job.attack,job.abstained,job.parity),("COMPLETED",60,50,7,3,"MATCH"))
            self.assertIsNone(job.active_slot)
            self.assertEqual(len(job.recent),20)
            self.assertEqual([r["row"] for r in job.recent],list(range(41,61)))
            replay_tick()
            self.assertEqual(artifact.call_count,2)
            artifact.assert_called_with(job.model_run_id,job.model_sha256)
            self.assertEqual(Alert.objects.count(),before)

    def test_claim_prevents_duplicate_tick(self):
        job=self.start()
        first=claim()
        self.assertEqual(first.pk,job.pk)
        self.assertIsNone(claim())

    def test_stale_claim_cannot_apply_after_new_claim(self):
        job=self.start()
        old=claim()
        ReplaySession.objects.filter(pk=job.pk).update(claim_until=timezone.now()-timedelta(seconds=1))
        new=claim()
        self.assertNotEqual(new.claim_token,old.claim_token)
        commit_chunk(old,{"rows_total":50,"predicted_benign":50,"predicted_attack":0,"abstained":0},[],1)
        job.refresh_from_db()
        self.assertEqual(job.processed,0)

    def test_stop_blocks_late_commit_and_allows_next_job(self):
        job=self.start()
        old=claim()
        self.client.post(f"/api/data/replays/{job.pk}/stop/")
        commit_chunk(old,{"rows_total":50,"predicted_benign":50,"predicted_attack":0,"abstained":0},[],1)
        job.refresh_from_db()
        self.assertEqual((job.status,job.processed),("STOPPED",0))
        self.assertIsNone(job.active_slot)
        self.assertNotEqual(self.start().pk,job.pk)

    def test_batch_deletion_requires_removing_replay_first(self):
        job=self.start()
        self.assertEqual(self.client.delete(f"/api/data/uploads/{self.batch.pk}/").status_code,409)
        self.assertEqual(self.client.delete(f"/api/data/replays/{job.pk}/").status_code,409)
        self.client.post(f"/api/data/replays/{job.pk}/stop/")
        self.assertEqual(self.client.delete(f"/api/data/replays/{job.pk}/").status_code,204)
        self.assertEqual(self.client.delete(f"/api/data/uploads/{self.batch.pk}/").status_code,204)

    def test_failed_tick_releases_slot(self):
        job=self.start()
        with patch("replay.tasks.evaluate",side_effect=InputError("Replay source checksum changed.")):
            replay_tick()
        job.refresh_from_db()
        self.assertEqual(job.status,"FAILED")
        self.assertIsNone(job.active_slot)

    def test_repeated_expired_claims_fail_safely(self):
        job=self.start()
        ReplaySession.objects.filter(pk=job.pk).update(attempts=3,claim_until=timezone.now()-timedelta(seconds=1))
        self.assertIsNone(claim())
        job.refresh_from_db()
        self.assertEqual(job.status,"FAILED")
        self.assertIsNone(job.active_slot)

    def test_changed_source_is_rejected_before_inference(self):
        job=self.start()
        with self.batch.file.open("wb") as handle:
            handle.write(self.content.replace(b"1,1",b"2,1",1))
        with patch("replay.tasks.load_pipeline") as load:
            replay_tick()
            load.assert_not_called()
        job.refresh_from_db()
        self.assertEqual(job.status,"FAILED")
        self.assertIn("checksum",job.error)

    def test_aggregate_mismatch_is_reported(self):
        job=self.start()
        BatchUpload.objects.filter(pk=self.batch.pk).update(predicted_benign=49,predicted_attack=8)
        with patch("replay.tasks.resolve_artifact",return_value={"features":FEATURES,"threshold":.58}), patch("replay.tasks.load_pipeline",return_value=FakeModel()):
            replay_tick()
            replay_tick()
        job.refresh_from_db()
        self.assertEqual(job.parity,"DIFFER")
        self.assertEqual(job.status,"COMPLETED")
