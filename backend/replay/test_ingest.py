import io
import unittest
from flowbatch.scoring import InputError, score_csv
from flowbatch.test_scoring import FEATURES, FakeModel, csv_bytes
from .ingest import read_source, score_chunk

class ReplayIngestTests(unittest.TestCase):
    def test_replay_matches_full_batch(self):
        content=csv_bytes([[1]*20,[10]*20,["NaN"]*20,[1]*20])
        digest,header,rows=read_source(io.BytesIO(content),4)
        full,_,_=score_csv(io.BytesIO(content),FakeModel(),FEATURES,.58)
        a,first=score_chunk(header,rows,0,3,FakeModel(),FEATURES,.58)
        b,last=score_chunk(header,rows,3,3,FakeModel(),FEATURES,.58)
        self.assertEqual({key:a[key]+b[key] for key in a},full)
        self.assertEqual([r["row"] for r in first+last],[1,2,3,4])
        self.assertEqual(len(digest),64)

    def test_reject_source_row_count_change(self):
        with self.assertRaises(InputError):
            read_source(io.BytesIO(csv_bytes([[1]*20])),2)

    def test_last_twenty_global_rows(self):
        content=csv_bytes([[1]*20]*100)
        _,header,rows=read_source(io.BytesIO(content),100)
        counts,recent=score_chunk(header,rows,50,50,FakeModel(),FEATURES,.58)
        self.assertEqual(counts["rows_total"],50)
        self.assertEqual([r["row"] for r in recent],list(range(81,101)))

    def test_invalid_encoding(self):
        with self.assertRaises(InputError):
            read_source(io.BytesIO(b"\xff"),1)
