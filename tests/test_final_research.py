"""Regression fixtures for the isolated final evaluation boundary."""

import sqlite3
import unittest
from contextlib import closing

from app.evaluation.final_research import ARMS, POLICIES, Ledger, job_plan
from app.evaluation.final_research_audit import check_span, text_digest
from app.evaluation.final_research_report import holm, sign_flip
from app.benchmark_data.schema import ChunkRecord


class FinalResearchTests(unittest.TestCase):
    def test_checkpoint_uses_only_locked_slots_and_replays(self):
        ids = [f"test{i}" for i in range(49)]
        warm = ["train0"]
        partitions = {**dict.fromkeys(ids, "test"), "train0": "train"}
        entries = {q: {"question_version": "v1", "record": {"question": q}} for q in partitions}
        slots = job_plan(ids, warm, 3, 42061)
        self.assertEqual(len(slots), (49 * 3 + 1) * len(ARMS) + 50 * len(POLICIES))
        with closing(sqlite3.connect(":memory:")) as database:
            ledger = Ledger(database, slots, entries, partitions, ids, warm, {"freeze": "yes"})
            one, reused = ledger.collect(slots[0], lambda query: {"observed_query": query})
            self.assertFalse(reused)
            two, reused = ledger.collect(slots[0], lambda query: self.fail("Replayed the backend"))
            self.assertTrue(reused)
            self.assertEqual(one, two)
            with self.assertRaises(ValueError):
                ledger.collect(("initial", 0, "outside", ARMS[0]), self.fail)
            with self.assertRaises(ValueError):
                Ledger(database, slots, entries, partitions, ids, warm, {"freeze": "changed"})

    def test_component_sign_flip_and_holm(self):
        left = {str(i): 1 for i in range(10)}
        right = dict.fromkeys(left, 0)
        self.assertIsNone(sign_flip(left, right, dict.fromkeys(left, "one_component")))
        self.assertEqual(sign_flip(left, right, {q: q for q in left}), 2 / 1024)
        rows = [{"p_value": p} for p in (0.03, 0.01, 0.04)]
        holm(rows)
        self.assertEqual([row["holm_adjusted_p"] for row in rows], [0.06, 0.03, 0.06])

    def test_span_verification_detects_changed_quote(self):
        page = "start exact evidence end"
        chunk = ChunkRecord("c", "d", 1, 6, 20, text_digest(page[6:20]), "p")
        item = {"document_id": "d", "page_number": 1, "chunk_id": "c", "start": 6, "end": 11, "quote": "exact"}
        pages = {("d", 1): {"text": page, "text_sha256": text_digest(page)}}
        self.assertTrue(check_span(item, pages, {"c": chunk}))
        self.assertFalse(check_span({**item, "quote": "other"}, pages, {"c": chunk}))
