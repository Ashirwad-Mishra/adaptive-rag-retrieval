"""Synthetic tests for independent review, adjudication, agreement and feasibility."""

import json
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.annotation import (
    ADJ_FIELDS, ID_FIELDS, REV_FIELDS, adjudicate, csv_content, import_csv,
    ledger, packet_version, validate_review,
)
from app.benchmark_data.annotation_packet import calibration_batch, make_html
from app.benchmark_data.annotation_reports import attainable_totals, paired_agreement, review_reports
from app.benchmark_data.expansion import seal
from app.benchmark_data.schema import (
    EvidenceGroup, EvidenceItem, Provenance, QuestionRecord, Review,
)


def candidate(key: str = "fixture") -> dict:
    item = EvidenceItem("test-evidence", "test-paper", 1, "test-chunk", 0, 9, "Gold text")
    row = QuestionRecord(
        key, "What does the source describe?", "factual", "easy", "test-family",
        "An observation.", "single_passage", [EvidenceGroup("test-group", [item])],
        ["test-paper"], Provenance("llm_assisted", "fixture", "author", "test-source",
                                  "2026-12-06T09:00:00+00:00"),
        "draft", Review("pending", None, None, None), None,
    )
    entry = {
        "source_release": "fixture", "record": asdict(row),
        "facets": {"domain": "machine_learning", "category": "factual", "difficulty": "easy",
                   "reasoning_type": "single_passage", "answerability_detail": "fully_answerable",
                   "difficulty_axes": {"retrieval": 1, "reasoning": 1, "evidence": 1}},
        "details": {"domain": "machine_learning", "intake_key": "T001",
                    "construction_rationale": "AI fixture rationale",
                    "joint_support_explanation": None, "essential_facts": ["An observation."],
                    "evidence": {"test-evidence": {
                        "source_filename": "sample.pdf", "paper_title": "Sample Paper",
                        "relevance": "AI fixture evidence recommendation",
                        "page_warnings": ["sample_warning"], "evidence_token_status": "fully_retained",
                        "chunk_tokens_with_special_tokens": 12, "token_limit": 256,
                    }}},
        "context": {},
    }
    return {**entry, "question_version": packet_version(entry)}


def form(entry: dict, slot: str, user: str) -> dict:
    result = {
        "question_id": entry["record"]["question_id"], "question_version": entry["question_version"],
        "intake_key": "T001", "review_slot": slot, "reviewer_id": user,
        "reviewer_role": "human_reviewer", "reviewed_at": "2026-12-06T09:00:00+00:00",
        "duration_minutes": "10", "observed_category": "factual",
        "retrieval_difficulty": "1", "reasoning_difficulty": "1", "evidence_complexity": "1",
        "recommendation": "approve", "answerability": "fully_answerable",
        "evidence_refs": "test-group; test-evidence", "comments": "",
        "alternative_evidence_validity": "na",
    }
    for label in ("question_validity", "question_clarity", "reference_answer_correctness",
                  "evidence_relevance", "evidence_sufficiency", "evidence_necessity",
                  "category_correctness"):
        result[label] = "yes"
    return result


def decision(entry: dict, mode: str = "approve") -> dict:
    return {
        "question_id": entry["record"]["question_id"], "question_version": entry["question_version"],
        "intake_key": "T001", "adjudicator_id": "synthetic-adjudicator",
        "adjudicator_role": "human_adjudicator", "adjudicated_at": "2026-12-06T12:00:00+00:00",
        "decision": mode, "authorization": "authorize", "rationale": "Synthetic review example.",
        "evidence_refs": "test-evidence", "revision_filename": "", "correction_action": "",
        "supersedes": "",
    }


class AnnotationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.entry = candidate()
        self.catalog = {self.entry["record"]["question_id"]: self.entry}
        atomic_json(self.root / "inputs/catalog.json", {"entries": self.catalog})
        atomic_json(self.root / "inputs/pending-corrections.json", {})
        seal(self.root / "inputs")
        self.path = self.root / "review.csv"

    def import_reviews(self, rows):
        self.path.write_bytes(csv_content((*ID_FIELDS, "intake_key", "review_slot", *REV_FIELDS), rows))
        return import_csv(self.root, self.root, self.path, "review")

    def test_blank_rows_and_exact_resubmission(self):
        blank = {k: v for k, v in form(self.entry, "B", "synthetic-b").items()
                 if k in (*ID_FIELDS, "intake_key", "review_slot")}
        a = form(self.entry, "A", "synthetic-a")
        self.assertEqual(self.import_reviews([blank])["status"], "no_judgments")
        self.assertEqual(self.import_reviews([a, blank])["records"], 1)
        self.assertEqual(self.import_reviews([a, blank])["status"], "already_imported")
        _, reviews, _, events = ledger(self.root, self.catalog)
        self.assertEqual(len(events), 1)
        self.assertEqual(len(next(iter(reviews.values()))), 1)

    def test_unknown_wrong_version_invalid_decision_or_evidence_rejects_transaction(self):
        valid = form(self.entry, "A", "synthetic-a")
        for amendment in (
            {"question_id": "unknown"}, {"question_version": "old"}, {"recommendation": "accepted"},
            {"evidence_refs": "missing-span"}, {"reviewed_at": "2026-12-06T11:00:00"},
            {"duration_minutes": "inf"}, {"reviewer_role": "bot"}, {"question_clarity": ""},
        ):
            bad = {**form(self.entry, "B", "synthetic-b"), **amendment}
            with self.subTest(amendment=amendment), self.assertRaisesRegex(ValueError, "no records"):
                self.import_reviews([valid, bad])
        self.assertEqual(ledger(self.root, self.catalog)[3], [])

    def test_duplicate_conflict_and_same_reviewer_slots_are_rejected(self):
        a = form(self.entry, "A", "synthetic-a")
        self.import_reviews([a])
        with self.assertRaisesRegex(ValueError, "conflicting judgment"):
            self.import_reviews([{**a, "comments": "Changed assessment"}])
        with self.assertRaisesRegex(ValueError, "different human reviewers"):
            self.import_reviews([form(self.entry, "B", " SYNTHETIC-A ")])
        self.assertEqual(len(ledger(self.root, self.catalog)[3]), 1)

    def test_final_approval_requires_two_reviews_and_correction_handling(self):
        a = validate_review(form(self.entry, "A", "synthetic-a"), self.entry)
        b = validate_review(form(self.entry, "B", "synthetic-b"), self.entry)
        draft = decision(self.entry)
        with self.assertRaisesRegex(ValueError, "two qualifying"):
            adjudicate(self.root, self.path, draft, self.entry, {"A": a}, {}, None)
        paired = {"A": a, "B": b}
        with self.assertRaisesRegex(ValueError, "independent"):
            adjudicate(self.root, self.path, {**draft, "adjudicator_id": "synthetic-a"},
                       self.entry, paired, {}, None)
        with self.assertRaisesRegex(ValueError, "pending correction"):
            adjudicate(self.root, self.path, draft, self.entry, paired, {},
                       {"proposed_wording": "Different wording."})
        self.import_reviews([form(self.entry, "A", "synthetic-a"),
                             form(self.entry, "B", "synthetic-b")])
        source = self.root / "adjudication.csv"
        source.write_bytes(csv_content((*ID_FIELDS, "intake_key", *ADJ_FIELDS), [draft]))
        import_csv(self.root, self.root, source, "adjudication")
        entries, reviews, decisions, _ = ledger(self.root, self.catalog)
        self.assertEqual(review_reports(entries, reviews, decisions, {})["progress"]["approved_candidates"], 1)

    def test_authorized_revision_gets_new_version_without_carrying_over_judgments(self):
        self.import_reviews([form(self.entry, "A", "synthetic-a")])
        source = self.root / "adjudication.csv"
        revision = self.root / "revision.json"
        atomic_json(revision, {"reference_answer": "A revised observation.",
                              "essential_facts": ["A revised observation."]})
        proposed = {**decision(self.entry, "authorize_revision"), "revision_filename": revision.name}
        source.write_bytes(csv_content((*ID_FIELDS, "intake_key", *ADJ_FIELDS), [proposed]))
        with patch("app.benchmark_data.annotation.evidence_details",
                   return_value=self.entry["details"]["evidence"]):
            import_csv(self.root, self.root, source, "adjudication")
        entries, reviews, decisions, _ = ledger(self.root, self.catalog)
        revised = entries[self.entry["record"]["question_id"]]
        self.assertNotEqual(revised["question_version"], self.entry["question_version"])
        self.assertEqual(self.entry["record"]["reference_answer"], "An observation.")
        report = review_reports(entries, reviews, decisions, {})
        self.assertEqual(report["progress"]["first_review_completed"], 0)
        self.assertEqual(report["progress"]["pending_revisions"], 1)
        self.assertEqual(report["progress"]["approved_candidates"], 0)

    def test_blind_packet_omits_advice_and_status_but_preserves_evidence(self):
        self.entry["context"] = {
            "supported_portion": "Draft support", "missing_portion": "Private AI absence conclusion",
        }
        full = make_html(self.catalog, {"fixture": "unanimous_approval"}, blind=False)
        blind = make_html(self.catalog, {"fixture": "unanimous_approval"}, blind=True)
        for secret in ("AI fixture rationale", "AI fixture evidence recommendation",
                       "data-status=", "test-source", "Private AI absence conclusion"):
            self.assertIn(secret, full)
            self.assertNotIn(secret, blind)
        self.assertIn("Gold text", blind)
        self.assertIn("sample_warning", blind)
        self.assertIn("sample.pdf#page=1", blind)


class MetricsTests(unittest.TestCase):
    def test_categorical_and_weighted_kappa_with_undefined_cases(self):
        data = [("a", "a"), ("a", "b"), ("b", "b"), ("b", "a")]
        report = paired_agreement(data, ("a", "b"))
        self.assertEqual(report["raw_agreement"], 0.5)
        self.assertEqual(report["kappa"], 0)
        ordinal = paired_agreement([("1", "2"), ("3", "3")], ("1", "2", "3"), ordinal=True)
        self.assertAlmostEqual(ordinal["weighted_agreement"], 0.875)
        self.assertAlmostEqual(ordinal["kappa"], 2 / 3)
        self.assertIsNone(paired_agreement([], ("a", "b"))["kappa"])
        self.assertIsNone(paired_agreement([("a", "a")], ("a", "b"))["kappa"])

    def test_counts_do_not_infer_approval_from_matching_reviews(self):
        entry = candidate()
        qid = entry["record"]["question_id"]
        entries = {qid: entry}
        self.assertEqual(review_reports(entries, {}, {}, {})["progress"]["unreviewed_candidates"], 1)
        pair = {slot: validate_review(form(entry, slot, "synthetic-" + slot), entry) for slot in "AB"}
        key = qid, entry["question_version"]
        result = review_reports(entries, {key: pair}, {}, {})
        self.assertEqual(result["candidate_status"][qid], "unanimous_approval")
        self.assertEqual(result["progress"]["approved_candidates"], 0)
        self.assertEqual(result["progress"]["mean_review_minutes"], 10.0)
        pair["B"]["reasoning_difficulty"] = "2"
        changed = review_reports(entries, {key: pair}, {}, {})
        self.assertEqual(changed["progress"]["disagreement_count"], 1)

    def test_count_feasibility_respects_indivisible_groups_and_calibration_limits(self):
        target = {"train": 6, "validation": 2, "test": 2}
        self.assertTrue(attainable_totals([(6, False), (2, True), (2, True)], target)
                        ["exact_count_ratio_possible"])
        self.assertFalse(attainable_totals([(6, True), (2, False), (2, False)], target)
                         ["exact_count_ratio_possible"])

    def test_calibration_excludes_untouched_test_and_has_reproducible_strata(self):
        entries = {}
        for i in range(5):
            for label in ("easy", "hard", "absence", "breadth"):
                entry = candidate(f"{i}-{label}")
                entry["facets"]["domain"] = f"domain-{i}"
                if label == "hard":
                    entry["record"].update(difficulty="hard", answerability="multiple_passages")
                elif label == "absence":
                    entry["record"]["answerability"] = "unanswerable"
                elif label == "breadth":
                    entry["record"]["difficulty"] = "medium"
                entries[entry["record"]["question_id"]] = entry
        report = calibration_batch(entries)
        self.assertEqual(len(report["records"]), 20)
        self.assertEqual(set(report["domain_counts"].values()), {4})
        self.assertFalse(any(x["untouched_test_eligible_if_used_for_calibration"] for x in report["records"]))
        self.assertEqual(report, calibration_batch(dict(reversed(list(entries.items())))))
