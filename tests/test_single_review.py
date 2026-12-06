"""Exercise tier transitions against a synthetic, temporary review ledger."""

import json
import tempfile
import unittest
from pathlib import Path

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.annotation import (
    ADJ_FIELDS, ID_FIELDS, REV_FIELDS, csv_content, import_csv, validate_review, workspace,
)
from app.benchmark_data.annotation_packet import review_snapshot
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.single_review import FACTS_CONFIRMED, initialize, refresh, report_for, validation_tier
from test_annotation_workflow import candidate, decision, form


class SingleReviewTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.release = Path(directory.name)
        self.original = workspace(self.release)
        self.entry = candidate()
        inputs = self.original / "inputs"
        atomic_json(inputs / "catalog.json", {"entries": {"fixture": self.entry}})
        atomic_json(inputs / "calibration.json", {"records": [{"question_id": "fixture"}]})
        atomic_json(inputs / "pending-corrections.json", {})
        seal(inputs)
        seal(self.original)
        self.root = initialize(self.release)

    def import_rows(self, rows, kind="review"):
        path = self.release / "judgments.csv"
        head = ("review_slot", *REV_FIELDS) if kind == "review" else ADJ_FIELDS
        path.write_bytes(csv_content((*ID_FIELDS, "intake_key", *head), rows))
        return import_csv(self.root, self.release, path, kind)

    def filled_form(self, slot, name):
        return {**form(self.entry, slot, name), "comments": FACTS_CONFIRMED}

    def test_upgrade_is_separate_verified_and_adjudicated_explicitly(self):
        self.assertEqual(check_seal(self.original / "inputs"), check_seal(self.root / "inputs"))
        self.assertEqual(refresh(self.root)["tier_counts"]["unreviewed"], 1)
        a = self.filled_form("A", "synthetic-alpha")
        first = self.import_rows([a])
        report = refresh(self.root)
        self.assertEqual(report["tier_counts"]["single_reviewer_validated"], 1)
        self.assertEqual(report["current_human_judgments"], 1)
        self.assertFalse(report["agreement_computed"])
        self.assertFalse(report["split_assigned"])
        with self.assertRaisesRegex(ValueError, "two qualifying"):
            self.import_rows([decision(self.entry)], "adjudication")
        with self.assertRaisesRegex(ValueError, "different human"):
            self.import_rows([self.filled_form("B", " SYNTHETIC-ALPHA ")])
        b = self.filled_form("B", "synthetic-beta")
        with self.assertRaisesRegex(ValueError, "version differs"):
            self.import_rows([{**b, "question_version": "old"}])
        self.import_rows([b])
        self.assertEqual(refresh(self.root)["tier_counts"]["independently_validated"], 1)
        self.import_rows([decision(self.entry)], "adjudication")
        self.assertEqual(refresh(self.root)["tier_counts"]["independently_validated_and_adjudicated"], 1)
        _, reviews, _, events, _, _ = review_snapshot(self.root)
        self.assertEqual(first["source_sha256"], events[0]["source_sha256"])
        self.assertEqual(reviews[("fixture", self.entry["question_version"])]["A"]["duration_minutes"], 10)
        self.assertEqual(len(events), 3)
        self.assertTrue(check_seal(self.original))
        self.assertEqual(review_snapshot(self.original)[3], [])

    def test_disputed_and_incomplete_approvals_remain_unresolved(self):
        approved = validate_review(self.filled_form("A", "synthetic-a"), self.entry)
        missing_facts = {**approved, "comments": ""}
        self.assertEqual(validation_tier(self.entry, {"A": missing_facts}, {}), "unresolved")
        self.assertEqual(validation_tier(self.entry, {"A": approved, "B": approved}, {}), "unresolved")
        variant = self.filled_form("B", "synthetic-b")
        variant["retrieval_difficulty"] = "3"
        b = validate_review(variant, self.entry)
        self.assertEqual(validation_tier(self.entry, {"A": approved, "B": b}, {}), "unresolved")
        for recommendation, tier in (("revise", "revision_required"), ("reject", "rejected"),
                                     ("uncertain", "unresolved")):
            self.assertEqual(validation_tier(self.entry, {"A": {**approved,
                                                                 "recommendation": recommendation}}, {}), tier)

    def test_blank_packets_reference_real_versions_and_no_local_approvals(self):
        result = self.import_rows([{"question_id": "fixture", "question_version": self.entry["question_version"],
                                    "intake_key": "T001", "review_slot": "A"}])
        self.assertEqual(result["status"], "no_judgments")
        for filename in ("review.html", "review-blind.html", "calibration-blind.html"):
            page = (self.root / filename).read_text(encoding="utf-8")
            config = page.split('id="single-review-config">', 1)[1].split("</script>", 1)[0]
            row, = json.loads(config)["rows"]
            self.assertEqual(row["question_version"], self.entry["question_version"])
            self.assertEqual(row["imported_slots"], [])
            self.assertIn('id="qT001"', page)
            self.assertIn("sample.pdf#page=1", page)
        self.assertNotIn("AI fixture rationale", (self.root / "review-blind.html").read_text(encoding="utf-8"))

    def test_absence_partial_and_joint_evidence_are_preserved_and_prioritized(self):
        partial = candidate("partial")
        partial["details"]["intake_key"] = "T002"
        partial["facets"]["answerability_detail"] = "partial_answerability"
        absent = candidate("none")
        absent["details"]["intake_key"] = "T003"
        absent["facets"]["answerability_detail"] = "unanswerable"
        absent["facets"]["category"] = "unanswerable"
        absent["record"]["category"] = "unanswerable"
        absent["record"]["answerability"] = "unanswerable"
        absent["record"]["reference_answer"] = None
        absent["record"]["gold_evidence_groups"] = []
        joint = candidate("joint")
        joint["details"]["intake_key"] = "T004"
        evidence = joint["record"]["gold_evidence_groups"][0]["items"]
        evidence.append({**evidence[0], "evidence_id": "another-passage"})
        report = report_for({"partial": partial, "none": absent, "joint": joint}, {}, {}, {}, {"records": []})
        self.assertEqual(report["candidates"]["partial"]["answerability"], "partially_answerable")
        self.assertEqual(report["candidates"]["none"]["answerability"], "unanswerable")
        self.assertEqual(report["candidates"]["joint"]["prioritize_independent_review"], ["joint_evidence"])
        self.assertEqual(report["independent_priority"], ["T002", "T003", "T004"])
