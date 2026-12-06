"""Synthetic checks for pilot refinement identity, scope and review exports."""

import csv
import io
import unittest

from app.benchmark_data.identifiers import question_id
from app.benchmark_data.pilot_refinement import (
    HUMAN_FIELDS, apply_edit, classify, draft_csv, stamp_identity,
)
from app.benchmark_data.schema import EvidenceGroup, EvidenceItem, Provenance, QuestionRecord, Review


def make_row(*, answerability: str = "single_passage") -> QuestionRecord:
    qid = question_id("pilot-v1", "01")
    item = EvidenceItem("e-fixture", "paper", 1, "chunk", 0, 12, "sample quote")
    groups = [] if answerability == "unanswerable" else [EvidenceGroup(f"{qid}:g1", [item])]
    answer = None if not groups else "Fixture answer."
    return QuestionRecord(
        qid, "How does the device work?", "conceptual", "easy", "family-fixture",
        answer, answerability, groups, ["paper"],
        Provenance("llm_assisted", "codex-session", "candidate author", "fixture",
                   "2026-12-06T12:00:00+00:00"),
        "draft", Review("pending", None, None, None), None,
    )


class RefinementTests(unittest.TestCase):
    def test_revisions_and_replacements_have_expected_identity(self):
        original = make_row()
        group = original.gold_evidence_groups[0].group_id
        same, _ = stamp_identity(original, {"evidence_groups": [{"group_id": group}]},
                                 original, "01", False)
        changed, details = stamp_identity(
            original, {"evidence_groups": [{"group_id": group}]}, original, "01", True,
        )
        self.assertEqual(same.family_id, original.family_id)
        self.assertEqual(same.question_id, original.question_id)
        self.assertNotEqual(changed.family_id, original.family_id)
        self.assertEqual(changed.question_id, question_id("pilot-v2", "01"))
        self.assertEqual(details["evidence_groups"][0]["group_id"],
                         changed.gold_evidence_groups[0].group_id)
        self.assertEqual(changed.review.status, "pending")

    def test_alternative_group_addition_leaves_original_intake_unchanged(self):
        original = {"question": "Q original", "reference_answer": "A",
                    "evidence_groups": [[{"evidence": "a"}]]}
        edit = {"alternative_groups": [[{"evidence": "b"}]], "question": "Q revised"}
        result = apply_edit(original, edit)
        self.assertEqual(len(original["evidence_groups"]), 1)
        self.assertEqual(len(result["evidence_groups"]), 2)
        self.assertEqual(result["reference_answer"], "A")

    def test_partial_case_distinguishes_scope_from_legacy_projection(self):
        row = make_row(answerability="unanswerable")
        annotation = {"query_characteristics": ["scenario_based"],
                      "retrieval_difficulty": 3, "reasoning_difficulty": 2}
        result = classify(row, annotation, {"absence_mechanism": "partial_answerability"})
        self.assertEqual(result["evidence_scope"], "partial_single_passage")
        self.assertEqual(result["phase3a_answerability"], "unanswerable")
        self.assertEqual(result["reasoning"]["type"], "partial_answer")
        self.assertFalse(row.gold_evidence_groups)

    def test_csv_preserves_original_and_leaves_human_fields_blank(self):
        row = make_row()
        changes = {row.question_id: {
            "original_question_id": row.question_id, "intake_key": "01",
            "original_question": "Original fixture wording", "reason": "Refine",
            "disposition": "refined",
        }}
        annotation = {"query_characteristics": ["scenario_based"],
                      "retrieval_difficulty": 1, "reasoning_difficulty": 2}
        annotations = {row.question_id: classify(row, annotation, {})}
        data = draft_csv([row], changes, annotations).decode("utf-8-sig")
        result = next(csv.DictReader(io.StringIO(data)))
        self.assertEqual(result["original_question"], "Original fixture wording")
        self.assertTrue(all(result[key] == "" for key in HUMAN_FIELDS))
        data = draft_csv([row], changes, annotations, adjudication=True).decode("utf-8-sig")
        adjudication = next(csv.DictReader(io.StringIO(data)))
        self.assertFalse(adjudication["adjudication_decision"])
