import csv
import io
import unittest

import numpy as np

from .scoring import MANDATORY, InputError, score_csv

FEATURES = list(MANDATORY)

class FakeModel:
    def predict_proba(self, frame):
        score = np.where(frame[FEATURES[0]].to_numpy() > 5, 0.85, 0.1)
        return np.column_stack((1-score,score))

def csv_bytes(rows, header=None):
    stream=io.StringIO(newline="")
    writer=csv.writer(stream)
    writer.writerow(FEATURES if header is None else header)
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")

class ScoringTests(unittest.TestCase):
    def test_scores_and_abstention(self):
        rows=[[1]*20,[10]*20,["NaN"]*20]
        counts, preview, data=score_csv(io.BytesIO(csv_bytes(rows)),FakeModel(),FEATURES,0.58)
        self.assertEqual(counts,{"rows_total":3,"predicted_benign":1,"predicted_attack":1,"abstained":1})
        self.assertEqual([row["decision"] for row in preview],["BENIGN_CANDIDATE","ATTACK_CANDIDATE","ABSTAIN"])
        self.assertIn(b"3,ABSTAIN,,EXPERIMENTAL",data)

    def test_label_ignored_and_order_restored(self):
        ranks=list(reversed(FEATURES))+["Label"]
        row=[1]*19+[10,"Benign"]
        counts,_,_=score_csv(io.BytesIO(csv_bytes([row],ranks)),FakeModel(),FEATURES,0.5)
        self.assertEqual(counts["predicted_attack"],1)

    def test_missing_headers(self):
        with self.assertRaisesRegex(InputError,"Missing required"):
            score_csv(io.BytesIO(csv_bytes([[1]*19],FEATURES[:-1])),FakeModel(),FEATURES,0.5)

    def test_duplicate_headers(self):
        with self.assertRaisesRegex(InputError,"duplicate"):
            score_csv(io.BytesIO(csv_bytes([[1]*21],FEATURES+["flow duration"])),FakeModel(),FEATURES,0.5)

    def test_ragged_rows(self):
        with self.assertRaisesRegex(InputError,"unexpected number"):
            score_csv(io.BytesIO(csv_bytes([[1]*19])),FakeModel(),FEATURES,0.5)

    def test_row_limit(self):
        with self.assertRaisesRegex(InputError,"flow limit"):
            score_csv(io.BytesIO(csv_bytes([[1]*20]*2)),FakeModel(),FEATURES,0.5,row_limit=1)

    def test_empty_input(self):
        with self.assertRaisesRegex(InputError,"no data rows"):
            score_csv(io.BytesIO(csv_bytes([])),FakeModel(),FEATURES,0.5)
