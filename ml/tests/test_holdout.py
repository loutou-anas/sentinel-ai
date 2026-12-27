"""Holdout protocol tests; synthetic fixtures, not real detector performance."""
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from sentinel_ml.dataset import SPLITS, sha256_file
from sentinel_ml.development import prepare_development, train_development
from sentinel_ml.holdout import HOLDOUT_FILENAME, checked_candidate, meets_targets, novel_sample, run_holdout
from test_development import day_fixture

class HoldoutTests(unittest.TestCase):
    def test_novel_filter(self):
        frame = pd.DataFrame({
            "feature": [1.0,2.0,2.0,3.0,3.0,4.0],
            "target": [0,1,1,0,1,1],
            "_label": ["benign","bot","bot","benign","bot","bot"],
        })
        reference = set(pd.util.hash_pandas_object(frame.loc[[0],["feature"]],index=False))
        remaining, stats = novel_sample(frame,["feature"],reference)
        self.assertEqual(stats["conflicting_rows_removed"],2)
        self.assertEqual(stats["overlap_with_retained_development_rows_removed"],1)
        self.assertEqual(stats["duplicates_within_holdout_removed"],1)
        self.assertEqual(len(remaining),2)

    def test_research_targets(self):
        self.assertTrue(meets_targets({"metrics":{
            "recall_attack":.95,"f1_attack":.92,"false_positive_rate":.01,"roc_auc":.98}}))
        self.assertFalse(meets_targets({"metrics":{
            "recall_attack":.20,"f1_attack":.92,"false_positive_rate":.01,"roc_auc":.98}}))
        self.assertFalse(meets_targets({"metrics":None}))

    def test_run_id_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                checked_candidate(directory,"../../unsafe")

    def test_frozen_holdout_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            raw=root/"raw"
            raw.mkdir()
            artifacts=root/"artifacts"
            artifacts.mkdir()
            for i,name in enumerate(f for group in SPLITS.values() for f in group):
                day_fixture(i+1).to_csv(raw/name,index=False)
            holdout=day_fixture(9)
            holdout["Label"]=holdout["Label"].replace("DoS attacks-Hulk","Bot")
            holdout.to_csv(raw/HOLDOUT_FILENAME,index=False)
            parts,features,prep=prepare_development(raw,200,42)
            dev_report=train_development(parts,features,prep,artifacts,42,model_names=("random_forest",))
            run_id=dev_report["run_id"]
            frozen=artifacts/"development"/run_id/"model.joblib"
            digest=sha256_file(frozen)
            pointer=artifacts/"development"/"latest.json"
            original_pointer=pointer.read_bytes()
            report=run_holdout(raw,artifacts,run_id)
            self.assertEqual(report["deployment_status"],"NOT_APPROVED")
            self.assertEqual(report["threshold"],dev_report["threshold"])
            self.assertEqual(report["model_sha256"],digest)
            self.assertEqual(sha256_file(frozen),digest)
            self.assertEqual(pointer.read_bytes(),original_pointer)
            self.assertIn("bot",report["full_sample"]["by_label"])
            self.assertIn("metrics",report["novel_unique_sample"])
            self.assertEqual(json.loads((artifacts/"holdout"/run_id/"metrics.json").read_text()),report)
            with self.assertRaises(FileExistsError):
                run_holdout(raw,artifacts,run_id)
            # Tampering must be rejected before deserializing the model.
            frozen.write_bytes(frozen.read_bytes()+b"tampered")
            with self.assertRaisesRegex(ValueError,"Artifact hash mismatch"):
                checked_candidate(artifacts,run_id)

if __name__=="__main__":
    unittest.main()
