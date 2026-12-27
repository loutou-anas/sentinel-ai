"""Development protocol tests; all rows below are artificial fixtures."""
import json
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sentinel_ml.dataset import SPLITS, sha256_file
from sentinel_ml.development import (
    DEV_SPLITS, choose_features, choose_threshold, column_map,
    dedup_grouped, grouped_split, prepare_development, train_development,
)
from sentinel_ml.schema import FEATURES
from sentinel_ml.training import metrics

def day_fixture(day_offset, n=240):
    rng = np.random.default_rng(100+day_offset)
    target = np.arange(n) % 2
    numeric = rng.uniform(0, 20, (n,len(FEATURES))) + target[:,None]*25
    numeric[:, -1] = np.arange(n)+day_offset*1000
    result = pd.DataFrame(numeric, columns=FEATURES)
    result["Protocol"] = np.where(target == 1, 6, 17)
    result["Timestamp"] = pd.date_range("2018-02-14", periods=n, freq="3min").strftime("%d/%m/%Y %H:%M:%S")
    result["Label"] = np.where(target==1, "DoS attacks-Hulk", "Benign")
    result["Dst Port"] = np.where(target==1, 80, 443)
    return result

class DevelopmentTests(unittest.TestCase):
    def test_features_exclude_identifiers(self):
        first = column_map(day_fixture(1).columns)
        second = column_map(day_fixture(2).drop(columns="Protocol").columns)
        self.assertIn("Protocol", choose_features([first,first]))
        self.assertNotIn("Protocol", choose_features([first,second]))
        for name in ("Timestamp","Label","Dst Port"):
            self.assertNotIn(name, choose_features([first,first]))

    def test_threshold_respects_fpr(self):
        y = np.array([0,0,0,0,1,1,1,1])
        scores = np.array([.01,.02,.8,.1,.9,.95,.3,.4])
        threshold = choose_threshold(y,scores,max_fpr=0.0)
        result = metrics(y,scores,threshold=threshold)
        self.assertEqual(result["false_positive_rate"],0.0)
        self.assertEqual(result["recall_attack"],0.5)

    def test_no_usable_threshold(self):
        y = np.array([0,0,1,1])
        scores = np.array([1.,.9,.2,.1])
        threshold = choose_threshold(y,scores,max_fpr=0.0)
        result = metrics(y,scores,threshold=threshold)
        self.assertEqual(result["confusion_matrix"],{"tn":2,"fp":0,"fn":2,"tp":0})

    def test_group_split_and_dedup(self):
        rng = np.random.default_rng(1)
        frame = pd.DataFrame(rng.random((200,len(FEATURES))), columns=FEATURES)
        frame["target"] = np.arange(200)%2
        frame["_label"] = np.where(frame["target"]==1,"attack","benign")
        frame["_group"] = [f"group-{i//10}" for i in range(200)]
        frame["_day"] = "fixture"
        # Same model features repeated across two time groups, same label.
        frame.loc[10,list(FEATURES)] = frame.loc[0,list(FEATURES)].to_numpy()
        parts, _ = grouped_split(frame)
        output, _ = dedup_grouped(parts,list(FEATURES))
        fingerprints = [set(pd.util.hash_pandas_object(output[key][list(FEATURES)],index=False)) for key in DEV_SPLITS]
        groups = [set(parts[key]["_group"]) for key in DEV_SPLITS]
        for i in range(3):
            for j in range(i+1,3):
                self.assertFalse(fingerprints[i]&fingerprints[j])
                self.assertFalse(groups[i]&groups[j])

    def test_end_to_end_development_does_not_promote(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = root/"raw"
            raw.mkdir()
            artifact_dir = root/"artifacts"
            artifact_dir.mkdir()
            sentinel = artifact_dir/"latest.json"
            sentinel.write_text('{"run_id":"failed-baseline"}')
            filenames = [name for filenames in SPLITS.values() for name in filenames]
            for i,name in enumerate(filenames):
                day_fixture(i+1).to_csv(raw/name,index=False)
            splits, features, prep = prepare_development(raw,200,42)
            self.assertIn("Protocol",features)
            self.assertNotIn("Timestamp",features)
            report = train_development(splits,features,prep,artifact_dir,42,model_names=("random_forest",))
            self.assertEqual(sentinel.read_text(),'{"run_id":"failed-baseline"}')
            run = artifact_dir/"development"/report["run_id"]
            manifest = json.loads((run/"manifest.json").read_text())
            self.assertEqual(manifest["deployment_status"],"NOT_APPROVED")
            self.assertEqual(manifest["model_sha256"],sha256_file(run/"model.joblib"))
            pipeline = joblib.load(run/"model.joblib")
            self.assertEqual(pipeline["deployment_status"],"NOT_APPROVED")
            self.assertEqual(pipeline["threshold"],report["threshold"])
            self.assertIn("development_evaluation",report)

if __name__ == "__main__":
    unittest.main()
