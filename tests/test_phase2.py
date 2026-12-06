import io
import math
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace

from app.evaluation.analysis import (
    METHODS, bootstrap_statistics, majority_strategy, random_expected,
    random_selections, random_trials, routing_summary,
)
from app.evaluation.benchmark import corrected_rows
from app.evaluation.metrics import (
    denominators, relevance_status, retrieval_metrics, score_ranking,
)
from app.evaluation.timing import DEPLOYABLE, benchmark_timings, timed_query
from app.retrieval.hybrid_retriever import HybridRetriever
from support import DenseSearch, LexicalSearch, document, result


class RetrievalMetricsTests(unittest.TestCase):
    def test_duplicate_keeps_original_rank_and_does_not_count_twice(self):
        scores = retrieval_metrics(["a", "a", "x", "b"], {"a", "b", "c"}, 5)
        self.assertEqual(scores["hit@5"], 1)
        self.assertEqual(scores["recall@5"], 2 / 3)
        self.assertEqual(scores["precision@5"], 2 / 5)
        self.assertEqual(scores["rr@5"], 1)
        dcg = 1 + 1 / math.log2(5)
        self.assertAlmostEqual(scores["dcg@5"], dcg)
        self.assertAlmostEqual(scores["ndcg@5"], dcg / (1 + 1 / math.log2(3) + 0.5))

    def test_single_gold_hit_and_recall_agree_and_rr_respects_cutoff(self):
        ranking = ["x", "x", "gold"]
        for k in (1, 5):
            metrics = retrieval_metrics(ranking, ["gold"], k)
            self.assertEqual(metrics[f"hit@{k}"], metrics[f"recall@{k}"])
            self.assertEqual(metrics[f"rr@{k}"], (1 / 3) if k == 5 else 0)

    def test_empty_ranking_retains_an_eligible_query(self):
        self.assertEqual(set(retrieval_metrics([], {"gold"}, 5).values()), {0})

    def test_missing_and_empty_relevance_have_separate_denominators(self):
        rows = [{}, {"relevant_chunks": []}, {"relevant_chunks": ["a"]}]
        self.assertIsNone(score_ranking([], rows[0]))
        self.assertIsNone(score_ranking([], rows[1]))
        self.assertEqual(
            denominators(relevance_status(row) for row in rows),
            {"total": 3, "eligible": 1, "missing_annotations": 1, "empty_relevance": 1},
        )
        with self.assertRaisesRegex(ValueError, "nonempty gold"):
            retrieval_metrics(["a"], [], 5)


class AnalysisTests(unittest.TestCase):
    def rows(self):
        patterns = [
            ("dense", ["dense", "bm25", "hybrid"], "hybrid", {"dense": 0, "bm25": 0, "hybrid": 0}),
            ("dense", ["dense", "hybrid"], "hybrid", {"dense": 1, "bm25": 0, "hybrid": 1}),
            ("bm25", ["bm25"], "dense", {"dense": 0.5, "bm25": 1, "hybrid": 0}),
        ]
        rows = []
        for preferred, acceptable, selected, values in patterns:
            scores = {strategy: {"rr@5": rr, "recall@5": float(bool(rr))}
                      for strategy, rr in values.items()}
            metrics = {**scores, "majority": scores["dense"], "adaptive": scores[selected],
                       "oracle": scores[preferred], "random": random_expected(scores)}
            rows.append(dict(relevance_status="eligible", preferred=preferred,
                             acceptable=acceptable, selected=selected,
                             oracle_best_rr=max(values.values()),
                             regret=max(values.values()) - values[selected], metrics=metrics))
        return rows

    def test_routing_accuracy_variants_and_oracle_regret(self):
        report = routing_summary(self.rows())
        self.assertEqual(report["legacy_tie_aware"]["accuracy"], 2 / 3)
        self.assertEqual(report["tie_aware_among_any_hit"]["accuracy"], 0.5)
        self.assertEqual(report["exact_preferred"]["accuracy"], 0)
        self.assertEqual(report["unique_best"]["accuracy"], 0)
        self.assertEqual(report["all_strategy_misses"]["count"], 1)
        self.assertEqual(report["mean_oracle_regret"], 0.5 / 3)
        self.assertEqual(report["confusion_preferred_by_selected"]["dense"]["hybrid"], 2)

    def test_majority_strategy_uses_only_supplied_training_labels(self):
        majority = majority_strategy(["bm25", "dense", "bm25"])
        self.assertEqual(majority, "bm25")

    def test_random_and_bootstrap_are_reproducible(self):
        rows = self.rows()
        self.assertEqual(random_selections(20, 5200), random_selections(20, 5200))
        self.assertNotEqual(random_selections(20, 5200), random_selections(20, 5201))
        self.assertEqual(random_trials(rows, (1, 2)), random_trials(rows, (1, 2)))
        summary = bootstrap_statistics(rows, seed=8, resamples=200)
        self.assertEqual(summary, bootstrap_statistics(rows, seed=8, resamples=200))
        self.assertEqual(set(summary["method_ci95"]), set(METHODS))
        self.assertEqual(summary["adaptive_vs_hybrid"]["mrr@5"],
                         {"wins": 1, "ties": 2, "losses": 0})

    def test_corrected_row_records_current_oracle_regret(self):
        question = {"id": "a", "category": "fixture", "relevant_chunks": ["gold"]}
        old = {
            "id": "a", "oracle_label": "bm25", "acceptable_labels": ["bm25"],
            "adaptive": {"selected_retriever": "dense"},
            "dense": {"sources": [{"chunk_id": "different"}, {"chunk_id": "gold"}]},
            "hybrid": {"sources": []},
            "bm25": {"sources": [{"chunk_id": "gold"}]},
        }
        row, = corrected_rows([question], [old], "hybrid")
        self.assertEqual(row["regret"], 0.5)
        self.assertEqual(row["metrics"]["oracle"]["rr@5"], 1.0)
        self.assertAlmostEqual(row["metrics"]["random"]["rr@5"], 0.5)


class TimingProtocolTests(unittest.TestCase):
    def setUp(self):
        first, second = document("a"), document("b")
        self.query = {"id": "q1", "question": "fixture"}
        dense = DenseSearch({"fixture": [(first, 0.2), (second, 0.4)]})
        bm25 = LexicalSearch({"fixture": [result(second, 2), result(first, 1)]})
        hybrid = HybridRetriever([first, second], dense)
        hybrid.bm25_retriever = bm25
        self.corpus = {"vector_store": dense, "bm25": bm25, "hybrid": hybrid}

    def time(self, strategy, route):
        router = SimpleNamespace(predict_one=lambda _: route)
        return timed_query(self.corpus, "fixture", strategy, router, "dense", "bm25")

    def test_adaptive_reuses_the_selected_initial_result(self):
        observed = self.time("adaptive", "dense")
        self.assertTrue(observed["reused_initial_results"])
        self.assertEqual(observed["retrieval_calls"], {"dense": 1, "bm25": 1})
        self.assertIn("features", observed["components_ms"])
        self.assertNotIn("dense", observed["components_ms"])
        self.assertGreaterEqual(observed["total_ms"], sum(observed["components_ms"].values()))

    def test_adaptive_hybrid_executes_both_extra_candidate_searches(self):
        observed = self.time("adaptive", "hybrid")
        self.assertFalse(observed["reused_initial_results"])
        self.assertEqual(observed["retrieval_calls"], {"dense": 2, "bm25": 2})
        self.assertIn("rrf", observed["components_ms"])
        fixed = self.time("hybrid", "dense")
        self.assertEqual(fixed["retrieval_calls"], {"dense": 1, "bm25": 1})
        self.assertEqual(fixed["results"], observed["results"])

    def test_exactly_five_timed_repetitions_per_deployable_strategy(self):
        router = SimpleNamespace(predict_one=lambda _: "bm25")
        checkpoint = []
        with redirect_stdout(io.StringIO()):
            observations, protocol = benchmark_timings(
                self.corpus, [self.query], [self.query], router, "dense",
                checkpoint.append,
            )
        self.assertEqual(len(observations), len(DEPLOYABLE) * 5)
        self.assertEqual(observations, checkpoint)
        self.assertEqual(protocol["warmup_invocations"], len(DEPLOYABLE))
        for method in DEPLOYABLE:
            self.assertEqual(sorted(row["repetition"] for row in observations
                                    if row["method"] == method), [1, 2, 3, 4, 5])
