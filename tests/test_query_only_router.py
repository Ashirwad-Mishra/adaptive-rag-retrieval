"""Synthetic contract tests. No index, model training, or benchmark is involved."""

import json
import unittest
from unittest.mock import Mock

from langchain_core.documents import Document

from app.adaptive.query_features import (
    FEATURE_NAMES, FEATURE_SCHEMA, PreparedQuery, extract_query_features, preprocess_query,
)
from app.adaptive.query_routing import (
    ClassifierRouter, FixedRouter, RuleRouter, Strategy, router_from_descriptor,
)
from app.adaptive.routing_objectives import ObjectiveWeights, Outcome, evaluate_route, evidence_coverage
from app.rag.query_routed import QueryRoutedRetrieval, RequestRetrieval, RetrievalBackends
from app.retrieval.hybrid_retriever import HybridRetriever


class QueryFeatureTests(unittest.TestCase):
    def test_schema_order_and_shared_training_runtime_vector(self):
        expected = (
            "character_count", "token_count", "unique_token_count", "unique_token_ratio",
            "mean_token_length", "wh_opening", "starts_what_which", "starts_who_where_when",
            "starts_why", "starts_how", "numeric_expression_count", "measurement_indicator",
            "comparison_indicator", "definition_indicator", "causal_indicator",
            "procedural_indicator", "technical_token_count", "acronym_count",
            "max_acronym_length", "quoted_span_count", "question_mark_count",
            "punctuation_count", "compositional_marker_count",
        )
        self.assertEqual(FEATURE_SCHEMA, "query-only-v1")
        self.assertEqual(FEATURE_NAMES, expected)
        query = ' Ｈow   does RAG compare with "α-2" at 3.5 ms？ '
        prepared = preprocess_query(query)
        self.assertEqual(prepared.text, 'How does RAG compare with "α-2" at 3.5 ms?')
        features = extract_query_features(query)
        self.assertEqual(features, extract_query_features(prepared))
        self.assertEqual(features.values, (42, 9, 9, 1, 31 / 9, 1, 0, 0, 0, 1,
                                           2, 1, 1, 0, 0, 1, 1, 1, 3, 1, 1, 5, 0))

    def test_malformed_input_and_no_benchmark_feature_arguments(self):
        for item in ("", "   ", "???", "a\0b", PreparedQuery("", ())):
            with self.subTest(item=item), self.assertRaises(ValueError):
                extract_query_features(item)
        for item in (None, 8, {"question": "text", "category": "factual"}):
            with self.subTest(item=item), self.assertRaises(TypeError):
                extract_query_features(item)
        with self.assertRaises(TypeError):
            extract_query_features("A question", gold_evidence=["private"])

    def test_descriptor_round_trip_fixed_rules_and_classifier_families(self):
        features = extract_query_features("Why do clouds form?")
        rule = router_from_descriptor(json.loads(json.dumps(RuleRouter().descriptor())))
        for query, expected in (
            ("Why do clouds form?", Strategy.DENSE),
            ("Which one uses 30 ms?", Strategy.BM25),
            ("Compare X and Y.", Strategy.HYBRID),
            ("Tell me more.", Strategy.HYBRID),
        ):
            self.assertEqual(rule.select(extract_query_features(query)), expected)
        for strategy in Strategy:
            descriptor = json.loads(json.dumps(FixedRouter(strategy).descriptor()))
            self.assertEqual(router_from_descriptor(descriptor).select(features), strategy)
        classifier = Mock(spec=["predict", "n_features_in_", "feature_names_in_"])
        classifier.n_features_in_ = len(FEATURE_NAMES)
        classifier.feature_names_in_ = FEATURE_NAMES
        classifier.predict.return_value = ["bm25"]
        for family in ("decision_tree", "logistic_regression", "random_forest", "other"):
            original = ClassifierRouter(classifier, family, "test-model")
            data = json.loads(json.dumps(original.descriptor()))
            router = router_from_descriptor(data, {"test-model": classifier})
            self.assertEqual(router.select(features), Strategy.BM25)
            classifier.predict.assert_called_with([features.values])
        with self.assertRaises(ValueError):
            router_from_descriptor(data)
        classifier.feature_names_in_ = FEATURE_NAMES[::-1]
        with self.assertRaisesRegex(ValueError, "schema"):
            ClassifierRouter(classifier, "other", "test-model")
        with self.assertRaises(ValueError):
            router_from_descriptor({**data, "features": "unknown"})


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.document = Document(page_content="synthetic", metadata={"chunk_id": "test"})
        self.dense = Mock(return_value=[self.document])
        self.bm25 = Mock(return_value=[{"document": self.document, "score": 3.0}])
        self.fuse = Mock(return_value=[{"document": self.document, "score": 0.03}])
        self.backends = RetrievalBackends(self.dense, self.bm25, self.fuse, 10, 5)

    def test_strategy_chosen_before_any_retrieval_and_only_required_calls(self):
        for strategy, expected in zip(Strategy, ((1, 0, 0), (0, 1, 0), (1, 1, 1)), strict=True):
            def choose(features):
                self.assertEqual(features, extract_query_features("An exact query"))
                self.assertEqual(tuple(mock.call_count for mock in (self.dense, self.bm25, self.fuse)),
                                 (0, 0, 0))
                return strategy

            for mock in (self.dense, self.bm25, self.fuse):
                mock.reset_mock()
            router = Mock(spec=["select"])
            router.select.side_effect = choose
            result = QueryRoutedRetrieval(router, self.backends).run(" An   exact query ")
            self.assertEqual(result.evidence.strategy, strategy)
            accounting = result.initial_accounting
            self.assertEqual((accounting.dense_calls, accounting.bm25_calls, self.fuse.call_count), expected)
            times = result.timings
            components = (times.preprocessing_ns, times.feature_extraction_ns,
                          times.router_inference_ns, times.retrieval_ns)
            self.assertTrue(all(value >= 0 for value in components))
            self.assertGreaterEqual(times.total_ns, sum(components))
            for mock in (self.dense, self.bm25):
                if mock.called:
                    self.assertEqual(mock.call_args.args, ("An exact query",))

    def test_cache_reuse_exact_cutoff_phases_and_request_isolation(self):
        runner = QueryRoutedRetrieval(FixedRouter(Strategy.BM25), self.backends)
        run = runner.run("Repeated query", k=5)
        run.request.retrieve(Strategy.HYBRID, k=5, phase="escalation")
        run.request.retrieve(Strategy.BM25, k=10, phase="escalation")
        counts = run.request.accounting()
        self.assertEqual((counts.dense_calls, counts.bm25_calls, counts.cache_reuses), (1, 2, 1))
        self.assertEqual((counts.escalation_dense_calls, counts.escalation_bm25_calls), (1, 1))
        self.assertEqual(run.initial_accounting.dense_calls, 0)
        self.assertEqual(runner.run("Repeated query", k=5).initial_accounting.cache_reuses, 0)
        self.assertEqual(self.bm25.call_count, 3)

    def test_failed_backend_attempt_is_counted_and_retried(self):
        self.dense.side_effect = [RuntimeError("synthetic failure"), [self.document]]
        request = RequestRetrieval("Synthetic", self.backends)
        with self.assertRaises(RuntimeError):
            request.retrieve(Strategy.DENSE, k=5, phase="initial")
        request.retrieve(Strategy.DENSE, k=5, phase="escalation")
        counts = request.accounting()
        self.assertEqual(counts.dense_calls, 2)
        self.assertEqual([op.succeeded for op in counts.operations], [False, True])
        self.bm25.assert_not_called()

    def test_legacy_hybrid_fusion_and_candidate_depths_are_reused(self):
        dense = Mock(spec=["similarity_search"])
        dense.similarity_search = self.dense
        bm25 = Mock(spec=["retrieve"])
        bm25.retrieve = self.bm25
        hybrid = HybridRetriever([], dense, bm25_retriever=bm25)
        expected = hybrid.retrieve("Synthetic text", k=3)
        routed = QueryRoutedRetrieval(FixedRouter(Strategy.HYBRID), RetrievalBackends.from_hybrid(hybrid))
        result = routed.run("Synthetic text", k=3)
        self.assertEqual([(hit.document, hit.score) for hit in result.evidence.items],
                         [(row["document"], row["score"]) for row in expected])
        self.dense.assert_called_with("Synthetic text", k=hybrid.dense_k)
        self.bm25.assert_called_with("Synthetic text", k=hybrid.bm25_k)


class ObjectiveTests(unittest.TestCase):
    def test_single_and_multi_item_metrics(self):
        groups = ((frozenset({"a", "a2"}), frozenset({"b"})),)
        partial = evidence_coverage(["noise", "a2", "a2", "b"], groups, 2)
        self.assertEqual((partial.hit_at_k, partial.mrr_at_k, partial.best_group_fraction,
                          partial.complete_group), (True, 0.5, 0.5, False))
        self.assertTrue(evidence_coverage(["noise", "a2", "a2", "b"], groups, 3).complete_group)
        alternative = (frozenset({"c"}),)
        self.assertTrue(evidence_coverage(["c"], (*groups, alternative), 1).complete_group)

    def test_cost_ties_regret_and_all_miss(self):
        gold = ((frozenset({"a"}),),)
        found = evidence_coverage(["a"], gold, 1)
        miss = evidence_coverage([], gold, 1)
        weights = ObjectiveWeights(mrr=2, latency_per_ms=0.1, call=0.1, escalation=1)
        outcomes = {
            Strategy.DENSE: Outcome(found, 3, 1, 0),
            Strategy.BM25: Outcome(found, 2, 1, 0.1),
            Strategy.HYBRID: Outcome(miss, 5, 2, 0),
        }
        result = evaluate_route(outcomes, Strategy.HYBRID, weights, tie_tolerance=1e-10)
        self.assertEqual(result.preferred, (Strategy.DENSE, Strategy.BM25))
        self.assertFalse(result.within_tolerance)
        self.assertAlmostEqual(result.utility_regret, 2.3)
        result = evaluate_route({strategy: Outcome(miss, 1, 1, 0) for strategy in Strategy},
                                Strategy.DENSE, weights)
        self.assertTrue(result.all_miss)
        self.assertEqual(result.preferred, ())
        self.assertIsNone(result.within_tolerance)
        self.assertIsNone(result.utility_regret)
