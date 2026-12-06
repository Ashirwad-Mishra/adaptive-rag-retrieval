"""Regression checks for the faithful original retrieval-aware timing path."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from langchain_core.documents import Document

from app.adaptive.features import FEATURE_NAMES, extract_features
from app.evaluation.phase4f1 import check_rank
from app.evaluation.retrieval_aware_comparator import (
    RetrievalAwareComparator, ScoredBackends, fit_original, historical_label, validate_original_calls,
)


def document(key: str) -> Document:
    return Document(page_content="synthetic", metadata={"chunk_id": key, "source": "file", "page_number": 1})


def metrics(rr, recall, first):
    return {"metrics": {"5": {"chunk": {"mrr": rr, "recall": recall}},
                        "1": {"chunk": {"recall": first}}}}


class OriginalArchitectureTests(unittest.TestCase):
    def setUp(self):
        a, b = document("a"), document("b")
        self.dense_scores = Mock(return_value=[(a, 0.25), (b, 0.8)])
        self.dense = Mock(return_value=[a, b])
        self.bm25 = Mock(return_value=[{"document": b, "score": 2.0}])
        self.fuse = Mock(return_value=[{"document": a, "score": 0.02}])
        self.backends = ScoredBackends(self.dense_scores, self.dense, self.bm25, self.fuse)

    def test_scored_first_pass_shared_sign_and_single_backend_reuse(self):
        tree = Mock()
        tree.predict_one.return_value = "bm25"
        result = RetrievalAwareComparator(self.backends, tree).run("Why compare?")
        validate_original_calls("bm25", result["operations"])
        actual = result["features"]
        self.assertEqual(tuple(actual), FEATURE_NAMES)
        self.assertEqual(actual, extract_features("Why compare?", self.dense_scores.return_value,
                                                  self.bm25.return_value))
        self.assertEqual(actual["dense_top_score"], -0.25)
        self.assertAlmostEqual(actual["dense_score_gap"], 0.55)
        self.assertAlmostEqual(actual["overlap_ratio"], 0.5)
        self.assertEqual((result["dense_calls"], result["bm25_calls"]), (1, 1))
        self.assertEqual(result["ranked_chunk_ids"], ["b"])
        self.assertEqual(result["score_lists"]["dense"][0]["raw_l2_distance"], 0.25)
        self.dense_scores.assert_called_once_with("Why compare?", k=5)
        self.bm25.assert_called_once_with("Why compare?", k=5)
        self.dense.assert_not_called()
        self.fuse.assert_not_called()

    def test_hybrid_spends_fresh_calls_at_original_candidate_depths(self):
        tree = Mock()
        tree.predict_one.return_value = "hybrid"
        result = RetrievalAwareComparator(self.backends, tree).run("Synthetic text")
        validate_original_calls("hybrid", result["operations"])
        self.assertEqual((result["dense_calls"], result["bm25_calls"]), (2, 2))
        self.assertEqual([call.kwargs["k"] for call in self.bm25.call_args_list], [5, 10])
        self.dense.assert_called_once_with("Synthetic text", k=10)
        self.fuse.assert_called_once()
        self.assertEqual(self.fuse.call_args.kwargs["k"], 5)
        timing = result["timings_ns"]
        self.assertGreaterEqual(timing["total_ns"], sum(value for key, value in timing.items() if key != "total_ns"))
        with self.assertRaisesRegex(ValueError, "call order"):
            validate_original_calls("hybrid", result["operations"][:2])

    def test_legacy_label_tiebreak_and_miss_encoding(self):
        empty = metrics(0., 0., 0.)
        self.assertEqual(historical_label(dict.fromkeys(("dense", "bm25", "hybrid"), empty)), "dense")
        self.assertEqual(historical_label({"dense": metrics(1., 0.2, 0.2),
                                           "bm25": metrics(1., 0.5, 0.2), "hybrid": empty}), "bm25")

    def test_locked_fit_rejects_validation_even_with_same_id(self):
        example = {"question_id": "q", "question_version": "v", "partition": "train"}
        inputs = SimpleNamespace(records=lambda _: [example], phases={"q": "train"}, examples={"q": example})
        with self.assertRaisesRegex(ValueError, "training records only"):
            fit_original(inputs, [{**example, "partition": "validation"}])

    def test_ranking_verification_detects_drift(self):
        ids = [f"d{i}" for i in range(5)]
        saved = {("q", "dense"): [{"chunk_id": key} for key in ids]}
        check_rank("q", {"strategy": "dense", "ranked_chunk_ids": ids}, saved)
        with self.assertRaisesRegex(ValueError, "ranking"):
            check_rank("q", {"strategy": "dense", "ranked_chunk_ids": ids[::-1]}, saved)
