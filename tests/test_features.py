import unittest

from app.adaptive.features import FEATURE_NAMES, extract_features, feature_vector
from app.evaluation.evaluate_retrievers import extract_experiment_features
from support import document, result


class FeatureTests(unittest.TestCase):
    def setUp(self):
        self.first = document("first")
        self.second = document("second")
        self.third = document("third")

    def test_dense_distance_is_negated_once_and_bm25_preserved(self):
        dense = [(self.first, 0.25), (self.second, 0.75)]
        bm25 = [result(self.second, 8.0), result(self.third, 3.0)]
        features = extract_features("What is this?", dense, bm25)
        self.assertEqual(features["dense_top_score"], -0.25)
        self.assertEqual(features["dense_second_score"], -0.75)
        self.assertEqual(features["dense_score_gap"], 0.5)
        self.assertEqual(features["dense_score_mean"], -0.5)
        self.assertEqual(features["dense_score_std"], 0.25)
        self.assertEqual(features["bm25_top_score"], 8.0)
        self.assertEqual(features["bm25_second_score"], 3.0)
        self.assertEqual(features["bm25_score_gap"], 5.0)
        self.assertEqual(dense[0][1], 0.25)
        self.assertEqual(bm25[0]["score"], 8.0)

    def test_same_callable_and_canonical_order(self):
        self.assertIs(extract_experiment_features, extract_features)
        features = extract_features("why?", [(self.first, 0.25)], [])
        self.assertEqual(tuple(features), FEATURE_NAMES)
        self.assertEqual(len(FEATURE_NAMES), 22)
        reversed_features = dict(reversed(list(features.items())))
        self.assertEqual(feature_vector(reversed_features), list(features.values()))

    def test_empty_query_and_retrieval(self):
        features = extract_features("", [], [])
        self.assertEqual(set(features.values()), {0.0})

    def test_single_result_uses_same_second_score(self):
        features = extract_features("Why?", [(self.first, 0.25)], [(self.first, 3)])
        for prefix, score in (("dense", -0.25), ("bm25", 3.0)):
            with self.subTest(prefix=prefix):
                self.assertEqual(features[f"{prefix}_top_score"], score)
                self.assertEqual(features[f"{prefix}_second_score"], score)
                self.assertEqual(features[f"{prefix}_score_mean"], score)
                self.assertEqual(features[f"{prefix}_score_gap"], 0.0)
                self.assertEqual(features[f"{prefix}_score_std"], 0.0)

    def test_identical_scores_have_zero_gap_and_variance(self):
        dense = [(self.first, 0.5), (self.second, 0.5)]
        bm25 = [result(self.first, 4), result(self.second, 4)]
        features = extract_features("How?", dense, bm25)
        for prefix in ("dense", "bm25"):
            self.assertEqual(features[f"{prefix}_score_gap"], 0.0)
            self.assertEqual(features[f"{prefix}_score_std"], 0.0)

    def test_invalid_scores_and_features_are_rejected(self):
        for value in ("1", None, True, float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value):
                features = dict.fromkeys(FEATURE_NAMES, 0.0)
                features["query_length"] = value
                with self.assertRaisesRegex(ValueError, "query_length"):
                    feature_vector(features)
                with self.assertRaisesRegex(ValueError, "Chroma distance"):
                    extract_features("x", [(self.first, value)], [])
                with self.assertRaisesRegex(ValueError, "BM25 score"):
                    extract_features("x", [], [result(self.first, value)])

    def test_missing_and_unexpected_feature_keys_are_rejected(self):
        features = dict.fromkeys(FEATURE_NAMES, 0.0)
        del features["question_mark"]
        features["other"] = 0
        with self.assertRaisesRegex(ValueError, "question_mark.*other"):
            feature_vector(features)

    def test_chunk_overlap_deduplicates_and_uses_jaccard(self):
        features = extract_features(
            "why?",
            [(self.first, 0.1), (self.first, 0.2), (self.second, 0.3)],
            [result(self.second, 2), result(self.third, 1)],
        )
        self.assertEqual(features["overlap_count"], 1)
        self.assertAlmostEqual(features["overlap_ratio"], 1 / 3)
        self.assertEqual(
            extract_features("why?", [(self.first, 0.1)], [])["overlap_ratio"],
            0,
        )

    def test_feature_statistics_do_not_reorder_rankings(self):
        features = extract_features(
            "why?",
            [(self.first, 0.75), (self.second, 0.25)],
            [result(self.first, 1), result(self.second, 4)],
        )
        self.assertEqual(features["dense_top_score"], -0.75)
        self.assertEqual(features["bm25_top_score"], 1)
