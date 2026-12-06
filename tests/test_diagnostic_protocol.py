"""Tests for the diagnostic stratum partition and balanced job schedule."""

from collections import Counter
import unittest

from app.evaluation.diagnostic_protocol import balanced_jobs, diagnostic_stratum, semantic_key


class DiagnosticProtocolTests(unittest.TestCase):
    def test_diagnostic_categories_are_exclusive(self):
        self.assertEqual(diagnostic_stratum("unanswerable", 2, (True,) * 3), "provisional_unanswerable")
        self.assertEqual(diagnostic_stratum("multiple_documents", 2, (False,) * 3), "cross_document")
        self.assertEqual(diagnostic_stratum("multiple_passages", 1, (False,) * 3), "within_document_multi_passage")
        self.assertEqual(diagnostic_stratum("single_passage", 1, (True, False, True)), "initial_coverage_failure")
        self.assertEqual(diagnostic_stratum("single_passage", 1, (True,) * 3), "straightforward_answerable")
        self.assertIsNone(diagnostic_stratum("single_passage", 1, (True,)))

    def test_all_matched_jobs_and_one_or_two_appearances_per_system_per_wave(self):
        questions = [f"q{i}" for i in range(10)]
        systems = tuple(f"s{i}" for i in range(8))
        records = list(balanced_jobs(questions, systems, 431038))
        self.assertEqual(len({(r["question_id"], r["system"]) for r in records}), 80)
        self.assertEqual(records, list(balanced_jobs(questions[::-1], systems, 431038)))
        appearances = Counter((r["wave"], r["system"]) for r in records)
        self.assertEqual(set(appearances.values()), {1, 2})
        self.assertEqual(len(appearances), 64)

    def test_shortfall_keeps_all_matching_jobs(self):
        rows = list(balanced_jobs(["q2", "q1"], tuple("abcdefgh"), 42))
        self.assertEqual(len(rows), 16)

    def test_dedup_binds_context_and_exact_citations(self):
        first = semantic_key("qv1", "text", ["id1", "id2"], "context-a")
        self.assertNotEqual(first, semantic_key("qv1", "text", ["id2", "id1"], "context-a"))
        self.assertNotEqual(first, semantic_key("qv1", "text", ["id1", "id2"], "context-b"))
        self.assertNotEqual(first, semantic_key("qv1", "text ", ["id1", "id2"], "context-a"))
