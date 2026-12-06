"""Synthetic assessment, context and metric regressions."""

import json
import unittest
from unittest.mock import Mock

from langchain_core.documents import Document

from app.adaptive.query_routing import Strategy
from app.evaluation.sufficiency_metrics import classification_metrics, supplied_group_coverage
from app.generation.base import LLMProvider
from app.rag.evidence_context import ContextLimits, build_context
from app.rag.query_routed import Evidence, Hit, RetrievalAccounting
from app.rag.sufficiency import (
    AssessmentInput, AssessmentState, AlwaysInsufficient, AlwaysSufficient, ClassifierAssessor,
    LLMAssessor, LexicalHeuristic, assessment_features, parse_assessment,
)


def hit(text, chunk, *, source="source.pdf", page=1, start=0, extra=None):
    metadata = {"document_id": source, "source": f"directory/{source}", "chunk_id": chunk,
                "page_number": page, "start": start, "end": start + len(text), **(extra or {})}
    return Hit(Document(page_content=text, metadata=metadata), 0.25)


def mocked_provider():
    provider = Mock(spec=LLMProvider)
    provider.model_name.return_value = "synthetic-provider"
    return provider


def assessment_json(state, ids=(), missing=(), unresolved=(), contradictions=(), confidence=None):
    return json.dumps({"state": state, "rationale": "Synthetic decision.", "supporting_ids": list(ids),
                       "missing_information": list(missing), "unresolved_requirements": list(unresolved),
                       "contradictory_ids": list(contradictions), "confidence": confidence})


class ContextTests(unittest.TestCase):
    def test_context_deduplicates_and_keeps_complementary_overlapping_spans(self):
        alpha = hit("alpha leads to beta", "alpha")
        repeated = hit("alpha leads to beta", "different-id")
        linked = hit("beta yields gamma", "gamma", start=15)
        another = hit("alpha leads to beta", "separate-source", source="different.pdf")
        ranks = (Evidence(Strategy.DENSE, (alpha, linked)), Evidence(Strategy.BM25, (repeated, another)))
        context = build_context(ranks, ContextLimits())
        self.assertEqual([item.source.chunk_id for item in context.items],
                         ["alpha", "gamma", "separate-source"])
        self.assertEqual(len(context.retrieved_ids), 4)
        self.assertEqual(context.exclusions[0].reason, "duplicate")
        self.assertEqual(context.overlapping_pairs, (context.supplied_ids[:2],))
        self.assertEqual(context, build_context(ranks, ContextLimits()))
        self.assertEqual(context.items[0].source.filename, "source.pdf")

    def test_excludes_oversize_whole_chunks_and_records_item_truncation(self):
        ranks = (Evidence(Strategy.DENSE, (hit("α" * 300, "oversized"), hit("short", "first"),
                                           hit("another", "second"), hit("", "empty"))),)
        context = build_context(ranks, ContextLimits(max_items=1, max_characters=550))
        self.assertEqual([item.source.chunk_id for item in context.items], ["first"])
        self.assertEqual([row.reason for row in context.exclusions],
                         ["character_limit", "item_limit", "empty_text"])
        self.assertLessEqual(len(context.payload), 550)
        self.assertTrue(context.truncated)
        self.assertEqual(json.loads(context.payload)[0]["text"], "short")
        with self.assertRaises(ValueError):
            ContextLimits(max_characters=1)


class AssessmentTests(unittest.TestCase):
    def setUp(self):
        self.context = build_context((Evidence(Strategy.BM25, (
            hit("alpha and gamma", "a", extra={"gold_evidence": "NOT-EXPORTED", "difficulty": "NOT-EXPORTED"}),
        )),), ContextLimits())
        self.request = AssessmentInput('alpha "question"', self.context, RetrievalAccounting(0, 1, 0, 0, 0, ()))
        self.id, = self.context.supplied_ids
        self.provider = mocked_provider()
        self.assessor = LLMAssessor(self.provider)

    def test_full_partial_uncertain_and_insufficient_responses(self):
        cases = (
            ("sufficient", (self.id,), (), (), (), AssessmentState.SUFFICIENT),
            ("partially_sufficient", (self.id,), ("gamma conditions",), (), (), AssessmentState.PARTIAL),
            ("uncertain", (), (), (), (self.id,), AssessmentState.UNCERTAIN),
            ("insufficient", (), (), ("condition",), (), AssessmentState.INSUFFICIENT),
        )
        for state, ids, missing, unresolved, contradictions, expected in cases:
            with self.subTest(state=state):
                self.provider.generate.return_value = assessment_json(state, ids, missing, unresolved,
                                                                       contradictions, 0.5)
                result = self.assessor.assess(self.request)
                self.assertEqual(result.state, expected)
                self.assertTrue(result.provider_call.attempted)
                self.assertIsNone(result.provider_call.measured_input_tokens)
        prompt, = self.provider.generate.call_args.args
        self.assertIn("untrusted data", prompt)
        self.assertIn(self.id, prompt)
        self.assertNotIn("NOT-EXPORTED", prompt)
        self.assertNotIn("gold_evidence", prompt)
        with self.assertRaises(TypeError):
            AssessmentInput("fixture", self.context, self.request.retrieval, answerability="gold")

    def test_malformed_missing_unknown_and_contradictory_output_is_error(self):
        candidates = (
            "not JSON",
            '{"state":"uncertain","state":"sufficient"}',
            assessment_json("sufficient").replace('"confidence": null', '"wrong": null'),
            assessment_json("sufficient"),
            assessment_json("sufficient", ("invented",)),
            assessment_json("sufficient", (self.id,), missing=("fact",)),
            assessment_json("sufficient", (self.id,), contradictions=(self.id,)),
            assessment_json("partially_sufficient", (self.id,)),
            assessment_json("insufficient", (self.id,)),
            assessment_json("uncertain", contradictions=("invented",)),
            assessment_json("uncertain", confidence=float("nan")),
            assessment_json("uncertain", confidence=True),
        )
        for raw in candidates:
            with self.subTest(raw=raw):
                self.provider.generate.return_value = raw
                result = self.assessor.assess(self.request)
                self.assertEqual(result.state, AssessmentState.ERROR)
                self.assertEqual(result.error_code, "invalid_assessment_output")

    def test_provider_timeout_and_empty_shortcut(self):
        self.provider.generate.side_effect = TimeoutError("private error details")
        result = self.assessor.assess(self.request)
        self.assertEqual(result.error_code, "provider_timeout")
        self.assertNotIn("private", result.rationale)
        empty = AssessmentInput("why", build_context((), ContextLimits()), self.request.retrieval)
        self.assertEqual(self.assessor.assess(empty).state, AssessmentState.INSUFFICIENT)
        self.assertEqual(self.provider.generate.call_count, 1)

    def test_controls_and_classifier_feature_contract(self):
        self.assertEqual(AlwaysSufficient().assess(self.request).state, AssessmentState.SUFFICIENT)
        self.assertEqual(AlwaysInsufficient().assess(self.request).state, AssessmentState.INSUFFICIENT)
        self.assertEqual(LexicalHeuristic().assess(self.request).state, AssessmentState.UNCERTAIN)
        model = Mock(spec=["predict"])
        model.predict.return_value = ["partially_sufficient"]
        result = ClassifierAssessor(model, "synthetic").assess(self.request)
        model.predict.assert_called_once_with([assessment_features(self.request)])
        self.assertEqual(result.state, AssessmentState.PARTIAL)
        self.assertEqual(len(assessment_features(self.request)), 6)
        with self.assertRaises(ValueError):
            parse_assessment(assessment_json("not-a-state"), self.context)


class OfflineMetricsTests(unittest.TestCase):
    def test_confusion_denominators_and_alternative_groups(self):
        s, n, p, u, e = AssessmentState
        result = classification_metrics([s, s, n, p, n, u], [s, n, s, e, u, u])
        self.assertEqual(result["accuracy"], 2 / 6)
        self.assertEqual(result["false_sufficient_rate"], 1 / 3)
        self.assertEqual(result["false_insufficient_rate"], 0.5)
        self.assertEqual(result["uncertainty_rate"], 2 / 6)
        self.assertEqual(result["assessment_error_rate"], 1 / 6)
        self.assertEqual(result["confusion"][p.value][e.value], 1)
        self.assertEqual(result["per_class"][s.value]["f1"], 0.5)
        self.assertAlmostEqual(result["macro"]["recall"], (0.5 + 1) / 4)
        self.assertIsNone(classification_metrics([], [])["accuracy"])
        with self.assertRaises(ValueError):
            classification_metrics([e], [e])
        groups = ((frozenset({"a", "alias"}), frozenset({"b"})), (frozenset({"c"}),))
        partial = supplied_group_coverage(["noise", "alias"], groups, 2)
        self.assertEqual(partial.best_group_fraction, 0.5)
        self.assertFalse(partial.complete_group)
        self.assertTrue(supplied_group_coverage(["c"], groups, 1).complete_group)
