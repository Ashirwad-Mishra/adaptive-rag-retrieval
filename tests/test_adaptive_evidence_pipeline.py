"""Use only synthetic documents, mocked retrievers and mocked LLM providers."""

import json
import unittest
from dataclasses import replace
from unittest.mock import Mock, patch

from app.adaptive.query_routing import FixedRouter, Strategy
from app.generation.grounded import LLMGenerator, ResponseStatus
from app.rag.adaptive_pipeline import AdaptivePipeline, PipelineConfig
from app.rag.comparators import Comparator, make_comparator
from app.rag.escalation import EscalationChoice, EvidenceGuidedEscalation, FixedHybridFallback, NoEscalation
from app.rag.pipeline import RAGPipeline
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.rag.sufficiency import AssessmentState, AlwaysInsufficient, AlwaysSufficient, LLMAssessor
from app.retrieval.hybrid_retriever import HybridRetriever
from test_evidence_sufficiency import assessment_json, hit, mocked_provider

ALPHA = hit("The device uses a ceramic casing.", "alpha")
BETA = hit("The casing has thickness 4 fictional units.", "beta", source="other.pdf")
GAMMA = hit("The casing requires cycle Q.", "gamma", source="third.pdf")


def lexical(*hits):
    return [{"document": hit.document, "score": hit.score} for hit in hits]


def backends():
    dense = Mock(side_effect=lambda query, k: [GAMMA.document, BETA.document] if k >= 20 else [BETA.document])
    bm25 = Mock(return_value=lexical(ALPHA))
    native = HybridRetriever([], Mock(similarity_search=dense), bm25_retriever=Mock(retrieve=bm25))
    return RetrievalBackends.from_hybrid(native), dense, bm25


def supplied(prompt):
    return json.loads(prompt.rsplit("\nEvidence JSON array: ", 1)[1])


def claim_json(status, ids=(), unresolved=()):
    claims = [{"text": "The device uses a ceramic casing.", "evidence_ids": list(ids)}] if ids else []
    return json.dumps({"status": status, "claims": claims, "unresolved": list(unresolved)})


def adaptive_example():
    backend, _, _ = backends()
    assessor = mocked_provider()
    generator = mocked_provider()

    def evaluate(prompt):
        evidence = supplied(prompt)
        ids = [item["evidence_id"] for item in evidence]
        if len(ids) == 1:
            return assessment_json("partially_sufficient", ids, unresolved=("Casing thickness",))
        return assessment_json("sufficient", ids)

    assessor.generate.side_effect = evaluate
    def generate(prompt):
        by_chunk = {item["source"]["chunk_id"]: item["evidence_id"] for item in supplied(prompt)}
        claims = [
            {"text": "The device uses a ceramic casing.", "evidence_ids": [by_chunk["alpha"]]},
            {"text": "The casing is 4 fictional units thick.", "evidence_ids": [by_chunk["beta"]]},
        ]
        return json.dumps({"status": "answered", "claims": claims, "unresolved": []})

    generator.generate.side_effect = generate
    pipe = AdaptivePipeline(QueryRoutedRetrieval(FixedRouter(Strategy.BM25), backend),
                            LLMAssessor(assessor), EvidenceGuidedEscalation(), LLMGenerator(generator))
    return pipe.run("What are the casing properties?")


def abstention_example():
    backend, _, bm25 = backends()
    bm25.return_value = []
    assessor, generator = mocked_provider(), mocked_provider()
    pipe = AdaptivePipeline(QueryRoutedRetrieval(FixedRouter(Strategy.BM25), backend),
                            LLMAssessor(assessor), NoEscalation(), LLMGenerator(generator))
    return pipe.run("Which unspecified device was observed?")


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.backends, self.dense, self.bm25 = backends()
        self.assessment = mocked_provider()
        self.answer = mocked_provider()
        self.assessment.generate.return_value = assessment_json("insufficient", missing=("property",))
        self.answer.generate.side_effect = lambda prompt: claim_json(
            "answered", (supplied(prompt)[0]["evidence_id"],))

    def pipe(self, *, strategy=Strategy.BM25, assessor=None, policy=None, config=PipelineConfig()):
        return AdaptivePipeline(QueryRoutedRetrieval(FixedRouter(strategy), self.backends),
                                assessor or LLMAssessor(self.assessment),
                                policy or EvidenceGuidedEscalation(), LLMGenerator(self.answer), config)

    def test_synthetic_partial_to_sufficient_and_actual_costs(self):
        result = adaptive_example()
        self.assertEqual(result.response.status, ResponseStatus.ANSWERED)
        self.assertIn("4 fictional units", result.response.answer_text)
        trace = result.trace
        self.assertEqual(trace.initial_strategy, Strategy.BM25)
        self.assertEqual((trace.initial_dense_calls, trace.initial_bm25_calls), (0, 1))
        self.assertEqual((trace.retrieval.escalation_dense_calls, trace.retrieval.escalation_bm25_calls), (1, 0))
        self.assertEqual((trace.cache_hits, trace.cache_misses), (1, 2))
        self.assertEqual([item.state for item in trace.assessments],
                         [AssessmentState.PARTIAL, AssessmentState.SUFFICIENT])
        self.assertEqual((trace.assessment_calls, trace.assessment_provider_calls), (2, 2))
        self.assertEqual((trace.generation_calls, trace.generation_provider_calls), (1, 1))
        self.assertEqual(trace.generation_context_ids, trace.contexts[-1].supplied_ids)
        self.assertEqual(trace.termination_reason, "sufficient_evidence")
        disjoint = vars(trace.timing).copy()
        total = disjoint.pop("total_ns")
        self.assertGreaterEqual(total, sum(disjoint.values()))
        self.assertIsNone(trace.generation_provider.measured_output_tokens)
        self.assertEqual(json.loads(json.dumps(trace.as_dict()))["schema"], "adaptive-rag-trace-v1")

    def test_deeper_rankings_require_fresh_execution_and_dense_first_reuse(self):
        original_dense = self.dense.side_effect
        self.dense.side_effect = lambda query, k: original_dense(query, k)
        result = self.pipe(strategy=Strategy.DENSE, assessor=AlwaysInsufficient()).run("sample")
        self.assertEqual(result.response.status, ResponseStatus.ABSTAINED)
        self.assertEqual([call.kwargs["k"] for call in self.dense.call_args_list], [5, 20])
        self.assertEqual([call.kwargs["k"] for call in self.bm25.call_args_list], [10, 20])
        self.assertEqual(result.trace.retrieval.escalation_dense_calls, 1)
        self.assertEqual(result.trace.retrieval.escalation_bm25_calls, 2)
        self.assertEqual(result.trace.cache_hits, 1)
        self.assertEqual(len(result.trace.assessments), 3)
        self.answer.generate.assert_not_called()

    def test_fixed_fallback_can_reuse_both_compatible_hybrid_rankings(self):
        result = self.pipe(strategy=Strategy.HYBRID, policy=FixedHybridFallback(10)).run("sample")
        self.assertEqual((self.dense.call_count, self.bm25.call_count), (1, 1))
        self.assertEqual(result.trace.cache_hits, 2)
        self.assertEqual(result.trace.retrieval_stop_reason, "unchanged_context")
        self.assertEqual(result.trace.assessment_calls, 1)
        self.assertEqual(result.trace.escalations[0].reason, "fixed_hybrid_fallback")

    def test_repeated_plan_and_no_escalation_do_not_spend_backend_calls(self):
        policy = Mock(spec=["next_action"])
        policy.next_action.side_effect = lambda request, assessment, previous: EscalationChoice(previous[0], "repeat")
        result = self.pipe(policy=policy).run("sample")
        self.assertEqual(result.trace.retrieval_stop_reason, "repeated_plan")
        self.assertEqual(result.trace.escalations[0].outcome, "repeated_plan")
        other = self.pipe(policy=NoEscalation()).run("sample")
        self.assertEqual(other.trace.retrieval_stop_reason, "policy_stopped")
        self.assertEqual(other.trace.cache_hits, 0)
        self.assertEqual(self.dense.call_count, 0)
        self.assertEqual(self.bm25.call_count, 2)

    def test_backend_assessment_round_and_initial_budgets(self):
        cases = (
            (Strategy.HYBRID, PipelineConfig(max_backend_calls=1), "initial_retrieval_budget", "backend_calls", 0),
            (Strategy.BM25, PipelineConfig(max_backend_calls=1), "retrieval_budget", "backend_calls", 1),
            (Strategy.BM25, PipelineConfig(max_assessments=1), "assessment_budget", "assessment_calls", 1),
            (Strategy.BM25, PipelineConfig(max_assessments=0), "assessment_budget", "assessment_calls", 1),
            (Strategy.BM25, PipelineConfig(max_escalation_rounds=0), "escalation_round_budget",
             "escalation_rounds", 1),
        )
        for route, config, expected, budget, calls in cases:
            with self.subTest(expected=expected, config=config):
                result = self.pipe(strategy=route, config=config).run("sample")
                self.assertEqual(result.trace.retrieval_stop_reason, expected)
                self.assertEqual(result.trace.budget_exhausted, budget)
                self.assertEqual(result.trace.cache_misses, calls)
                self.assertEqual(result.trace.generation_calls, 0)
        with self.assertRaises(ValueError):
            PipelineConfig(max_assessments=-1)

    def test_elapsed_limit_stops_second_backend_after_first_finishes_late(self):
        tick = [0]

        def late_dense(query, *, k):
            tick[0] = 2_000_000
            return [BETA.document]

        self.dense.side_effect = late_dense
        config = PipelineConfig(max_elapsed_ms=1)
        with patch("app.rag.adaptive_pipeline.perf_counter_ns", side_effect=lambda: tick[0]):
            result = self.pipe(strategy=Strategy.HYBRID, config=config).run("sample")
        self.assertEqual(result.trace.termination_reason, "elapsed_time_budget")
        self.assertEqual(result.trace.budget_exhausted, "elapsed_time")
        self.assertEqual(result.trace.initial_dense_calls, 1)
        self.bm25.assert_not_called()

    def test_empty_results_even_for_forced_positive_control(self):
        self.bm25.return_value = []
        result = self.pipe(assessor=AlwaysSufficient(), policy=NoEscalation()).run("sample")
        self.assertEqual(result.trace.assessments[0].state, AssessmentState.SUFFICIENT)
        self.assertEqual(result.trace.termination_reason, "empty_evidence")
        self.assertEqual(result.response.status, ResponseStatus.ABSTAINED)
        self.answer.generate.assert_not_called()

    def test_retrieval_and_assessment_failures_are_traceable(self):
        self.bm25.side_effect = RuntimeError("hidden")
        result = self.pipe().run("sample")
        self.assertEqual(result.trace.errors, ("initial_retrieval_failure",))
        self.assertFalse(result.trace.retrieval.operations[0].succeeded)
        self.assertEqual(result.trace.termination_reason, "initial_retrieval_error")
        self.bm25.side_effect = None
        self.assessment.generate.return_value = "bad JSON"
        result = self.pipe().run("sample")
        self.assertEqual(result.trace.errors, ("invalid_assessment_output",))
        self.assertEqual(result.response.status, ResponseStatus.ABSTAINED)
        self.assertEqual(result.trace.termination_reason, "assessment_error")
        self.dense.side_effect = RuntimeError("hidden")
        self.assessment.generate.return_value = assessment_json("insufficient")
        result = self.pipe().run("sample")
        self.assertEqual(result.trace.errors, ("escalation_retrieval_failure",))
        self.assertEqual(result.trace.escalations[0].outcome, "retrieval_error")
        self.answer.generate.assert_not_called()

    def test_contradiction_abstains_and_deliberate_generator_abstention_is_preserved(self):
        self.assessment.generate.side_effect = lambda prompt: assessment_json(
            "uncertain", contradictions=(supplied(prompt)[0]["evidence_id"],))
        result = self.pipe(policy=NoEscalation()).run("sample")
        self.assertEqual(result.trace.termination_reason, "contradictory_evidence")
        self.answer.generate.assert_not_called()
        self.answer.generate.side_effect = None
        self.answer.generate.return_value = claim_json("abstained", unresolved=("Evidence does not resolve a conflict.",))
        result = self.pipe(assessor=AlwaysSufficient(), policy=NoEscalation()).run("sample")
        self.assertEqual(result.response.status, ResponseStatus.ABSTAINED)
        self.assertEqual(result.trace.termination_reason, "generator_abstained")

    def test_guided_contradiction_uses_broader_complement_and_preserves_cache(self):
        self.assessment.generate.side_effect = lambda prompt: assessment_json(
            "uncertain", contradictions=(supplied(prompt)[0]["evidence_id"],))
        result = self.pipe(config=PipelineConfig(max_escalation_rounds=1)).run("sample")
        self.dense.assert_called_once_with("sample", k=20)
        self.bm25.assert_called_once_with("sample", k=5)
        self.assertEqual(result.trace.escalations[0].reason, "contradiction:broader_complement")
        self.assertEqual(result.trace.cache_hits, 1)
        self.assertEqual(result.trace.termination_reason, "contradictory_evidence")

    def test_partial_answer_policy_preserves_assessor_missing_parts(self):
        self.assessment.generate.side_effect = lambda prompt: assessment_json(
            "partially_sufficient", (supplied(prompt)[0]["evidence_id"],), missing=("finish",))
        self.answer.generate.side_effect = lambda prompt: claim_json(
            "partially_answered", (supplied(prompt)[0]["evidence_id"],), ("thickness",))
        default = self.pipe(policy=NoEscalation()).run("sample")
        self.assertEqual(default.trace.termination_reason, "partial_answer_disabled")
        self.answer.generate.assert_not_called()
        allowed = self.pipe(policy=NoEscalation(), config=PipelineConfig(allow_partial=True)).run("sample")
        self.assertEqual(allowed.response.status, ResponseStatus.PARTIAL)
        self.assertEqual(allowed.response.unresolved, ("thickness", "finish"))
        self.assertIn("\n\nUnresolved:\n", allowed.response.answer_text)
        self.answer.generate.side_effect = lambda prompt: claim_json(
            "answered", (supplied(prompt)[0]["evidence_id"],))
        invalid = self.pipe(config=PipelineConfig(allow_partial=True), policy=NoEscalation()).run("sample")
        self.assertEqual(invalid.response.status, ResponseStatus.ERROR)

    def test_unknown_missing_inline_citations_and_provider_timeout_fail_cleanly(self):
        self.answer.generate.side_effect = None
        for bad in (claim_json("answered", ("ev_invented",)), claim_json("answered"),
                    '{"status":"answered","claims":[{"text":"fake [ev_bad]","evidence_ids":[]}],"unresolved":[]}'):
            with self.subTest(bad=bad):
                self.answer.generate.return_value = bad
                result = self.pipe(assessor=AlwaysSufficient()).run("sample")
                self.assertEqual(result.response.status, ResponseStatus.ERROR)
                self.assertIsNone(result.response.answer_text)
                self.assertEqual(result.trace.errors, ("invalid_generation_output",))
        self.answer.generate.side_effect = TimeoutError("hidden")
        result = self.pipe(assessor=AlwaysSufficient()).run("sample")
        self.assertEqual(result.trace.errors, ("provider_timeout",))
        self.assertEqual(result.trace.generation_provider_calls, 1)

    def test_comparator_presets_historical_method_and_request_isolation(self):
        historical = RAGPipeline.__new__(RAGPipeline)
        self.assertEqual(historical._normalize_evidence_check("SUFFICIENT"), ("SUFFICIENT", True))
        generator = LLMGenerator(self.answer)
        fixed = make_comparator(Comparator.FIXED_BM25, backends=self.backends, assessor=AlwaysSufficient(),
                                generator=generator)
        one, two = fixed.run("one"), fixed.run("two")
        self.assertEqual(one.trace.initial_strategy, Strategy.BM25)
        self.assertEqual(two.trace.cache_hits, 0)
        self.assertEqual([call.args[0] for call in self.bm25.call_args_list], ["one", "two"])
        settings = {"backends": self.backends, "assessor": AlwaysSufficient(), "generator": generator,
                    "router": FixedRouter(Strategy.BM25)}
        default_guided = make_comparator(Comparator.GUIDED, **settings)
        strict = make_comparator(Comparator.GUIDED_ABSTENTION, **settings,
                                 config=replace(default_guided.config, allow_partial=True))
        self.assertTrue(default_guided.config.allow_partial)
        self.assertFalse(strict.config.allow_partial)
        self.assertIsInstance(make_comparator(Comparator.FIXED_ESCALATION, **settings).policy,
                              FixedHybridFallback)
        with self.assertRaises(ValueError):
            make_comparator(Comparator.HISTORICAL, **settings)
