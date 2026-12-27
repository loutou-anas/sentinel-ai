"""Small synthetic input fixtures only: not dataset performance evidence."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from sentinel_ml.dataset import SPLITS, deduplicate_splits, prepare, sample_file, sha256_file, url_for
from sentinel_ml.schema import FEATURES
from sentinel_ml.training import metrics, train

def fixture(offset, n=100):
    rng = np.random.default_rng(offset + 9)
    positive = np.arange(n) % 2 == 1
    features = rng.uniform(0, 40, (n, len(FEATURES))) + positive[:, None]*35
    features[:, -1] = offset + np.arange(n)
    df = pd.DataFrame(features, columns=FEATURES)
    df["Label"] = np.where(positive, "DoS attacks-Hulk", "Benign")
    return df

def labeled(frame):
    result = frame.drop(columns="Label").astype("float32")
    result["target"] = (frame["Label"] != "Benign").astype("int8")
    return result

class PipelineTests(unittest.TestCase):
    def test_aws_url(self):
        url = url_for(SPLITS["train"][0])
        self.assertTrue(url.startswith("https://cse-cic-ids2018.s3.ca-central-1.amazonaws.com/"))
        self.assertIn("Processed%20Traffic%20Data", url)
        with self.assertRaises(ValueError):
            url_for("../../unexpected.csv")

    def test_clean_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.csv"
            frame = fixture(100)
            frame.loc[0, FEATURES[0]] = np.inf
            frame.loc[1, FEATURES[1]] = -1
            header = pd.DataFrame([list(frame.columns)], columns=frame.columns)
            pd.concat([frame, header], ignore_index=True).to_csv(path, index=False)
            result, stats = sample_file(path, 200, 42, chunk_size=17)
            self.assertEqual(len(result), 100)
            self.assertEqual(stats["repeated_headers"], 1)
            self.assertEqual(result[list(FEATURES)].isna().sum().sum(), 2)
            self.assertEqual(list(result.columns), [*FEATURES, "target"])

    def test_sampling_reproducibility(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample.csv"
            fixture(1000, 200).to_csv(path, index=False)
            a, _ = sample_file(path, 30, 42, chunk_size=13)
            b, _ = sample_file(path, 30, 42, chunk_size=13)
            pd.testing.assert_frame_equal(a, b)
            self.assertEqual(len(a), 30)

    def test_unknown_label_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.csv"
            frame = fixture(0)
            frame.loc[0, "Label"] = "not a known label"
            frame.to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "Unexpected labels"):
                sample_file(path, 20, 42)

    def test_missing_feature_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.csv"
            fixture(0).drop(columns=FEATURES[0]).to_csv(path, index=False)
            with self.assertRaisesRegex(ValueError, "Missing required"):
                sample_file(path, 20, 42)

    def test_deduplicate(self):
        train_df = labeled(fixture(1000))
        val_df = labeled(fixture(2000))
        test_df = labeled(fixture(3000))
        conflict = train_df.iloc[[2]].copy()
        conflict["target"] = 1 - conflict["target"]
        splits, stats = deduplicate_splits({
            "train": pd.concat([train_df, train_df.iloc[[0]], conflict]),
            "validation": pd.concat([val_df, train_df.iloc[[0]]]),
            "test": pd.concat([test_df, val_df.iloc[[0]]]),
        })
        self.assertEqual(stats["train"]["conflicting_rows_removed"], 2)
        self.assertEqual(stats["train"]["within_split_duplicates_removed"], 1)
        self.assertEqual(stats["validation"]["cross_split_overlap_removed"], 1)
        self.assertEqual(stats["test"]["cross_split_overlap_removed"], 1)
        self.assertEqual(len(splits["test"]), 100)

    def test_metrics(self):
        result = metrics([0,0,1,1], [0.1,0.9,0.8,0.2])
        self.assertEqual(result["confusion_matrix"], {"tn":1,"fp":1,"fn":1,"tp":1})
        self.assertEqual(result["false_positive_rate"], 0.5)

    def run_training_fixture(self, model_names):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            raw = directory / "raw"
            raw.mkdir()
            for i, filename in enumerate(f for files in SPLITS.values() for f in files):
                fixture(1000*(i+1), n=120).to_csv(raw / filename, index=False)
            splits, prep = prepare(raw, rows_per_file=100)
            artifacts = directory / "artifacts"
            report = train(splits, prep, artifacts, model_names=model_names)
            run = artifacts / report["run_id"]
            manifest = json.loads((run / "manifest.json").read_text())
            self.assertEqual(manifest["model_sha256"], sha256_file(run / "model.joblib"))
            self.assertEqual(manifest["metrics_sha256"], sha256_file(run / "metrics.json"))
            model = joblib.load(run / "model.joblib")
            self.assertEqual(model["features"], list(FEATURES))
            scores = model["pipeline"].predict_proba(splits["test"][list(FEATURES)])[:,1]
            self.assertTrue(np.isfinite(scores).all())
            self.assertEqual(report["test"], metrics(splits["test"]["target"], scores))
            latest = json.loads((artifacts / "latest.json").read_text())
            self.assertEqual(latest["run_id"], report["run_id"])

    def test_random_forest_training_and_artifact(self):
        self.run_training_fixture(("random_forest",))

    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "XGBoost not installed")
    def test_model_comparison_and_artifact(self):
        self.run_training_fixture(("random_forest", "xgboost"))

if __name__ == "__main__":
    unittest.main()
