"""Regression contracts for collapse diagnostics and training-only representation fits."""

import unittest

import numpy as np

from app.adaptive.query_features import extract_query_features, preprocess_query
from app.adaptive.query_features_v2 import FEATURE_NAMES_V2, QueryRepresentation, lexical_features
from app.evaluation.collapse_diagnostics import guard_summary, pairwise_margins, pareto_options
from app.evaluation.collapse_models import CANDIDATES, decisions, fit, preferred_weights, shortlist
from test_router_phase4e import example


GUARDS = {"concentration_fraction": 0.95, "unique_opportunity_n": 3, "prediction_mean_bias": 0.05,
          "strategy_specific_mean_regret": 0.25}


class RepresentationTests(unittest.TestCase):
    def test_v2_keeps_v1_prefix_and_attends_to_identifier_structure(self):
        query = preprocess_query('How does "API_v2" call io.read?')
        numeric = lexical_features(query)
        baseline = extract_query_features(query).values
        self.assertEqual(numeric[:len(baseline)], baseline)
        mapped = dict(zip(FEATURE_NAMES_V2, numeric, strict=True))
        self.assertGreater(mapped["identifier_separator_ratio"], 0)
        self.assertGreater(mapped["quoted_character_ratio"], 0)
        self.assertGreater(mapped["mixed_letter_digit_ratio"], 0)

    def test_tfidf_word_vocabulary_and_idf_exclude_validation_text(self):
        train = ["same anchor lexical token", "same anchor other token", "same anchor source"]
        representation = QueryRepresentation("v2_tfidf").fit(train)
        words = representation.vectorizers["word"]
        self.assertIn("anchor", words.vocabulary_)
        self.assertNotIn("withheld", words.vocabulary_)
        anchor_idf = words.idf_[words.vocabulary_["anchor"]]
        self.assertEqual(anchor_idf, 1.0)
        out = representation.transform(["unseen withheld phrase"])
        self.assertEqual(words.idf_[words.vocabulary_["anchor"]], anchor_idf)
        self.assertEqual(out.shape[1], len(FEATURE_NAMES_V2) + sum(
            len(model.vocabulary_) for model in representation.vectorizers.values()))


class MitigationTests(unittest.TestCase):
    def test_utility_fit_can_use_misses_and_classifiers_cannot(self):
        rows = [example(0, "dense"), example(1, "bm25"), example(2, "hybrid"), example(3, miss=True)]
        text = {row["question_id"]: f"Which query has item number {i}?" for i, row in enumerate(rows)}
        utility, fitted = fit(CANDIDATES["utility_v1"], 10, rows, text, {}, {})
        ordinary, informative = fit(CANDIDATES["rr_v1"], 10, rows, text, {}, {})
        self.assertEqual(len(fitted), 4)
        self.assertEqual(len(informative), 3)
        self.assertEqual(utility.score_domain, "nominal_utility")
        self.assertEqual(ordinary.score_domain, "reciprocal_rank")
        with self.assertRaisesRegex(ValueError, "training records"):
            fit(CANDIDATES["utility_v1"], 10, [dict(rows[0], partition="validation")], text, {}, {})

    def test_weighting_and_scores_do_not_impose_routing_quotas(self):
        population = [example(i, "bm25" if i < 4 else "dense") for i in range(5)]
        weights = preferred_weights(population)
        self.assertGreater(weights[-1], weights[0])
        self.assertAlmostEqual(weights.mean(), 1)
        self.assertEqual(decisions(np.array([[0.1, 0.4, 0.3]] * 5)), ["bm25"] * 5)
        self.assertEqual(decisions(np.array([[0.2, 0.2, 0.1]])), ["dense"])

    def test_shortlist_is_determined_only_by_training_keys(self):
        grid = {"rr_v1": {"quality_key": (1,), "utility_key": (2,), "validation": 0},
                "rr_v2_tfidf": {"quality_key": (0,), "utility_key": (3,), "validation": 500},
                "matched_tree_v1": {"quality_key": (1000,), "utility_key": (1000,)}}
        self.assertEqual(shortlist(grid), {"quality": "rr_v1", "utility": "rr_v2_tfidf"})


class GuardrailTests(unittest.TestCase):
    def test_guardrail_flags_missed_opportunities_and_comparable_bias(self):
        rows = [example(i, "dense") for i in range(4)]
        predicted = np.asarray([[0.1, 0.3, 0.2]] * 4)
        result = guard_summary(rows, ["bm25"] * 4, predicted, "reciprocal_rank", GUARDS)
        self.assertTrue(result["bm25"]["flags"]["concentrated"])
        self.assertTrue(result["dense"]["flags"]["zero_selections"])
        self.assertTrue(result["dense"]["flags"]["never_selected_on_rr_unique"])
        self.assertTrue(result["dense"]["flags"]["systematic_bias"])
        self.assertTrue(result["dense"]["flags"]["excessive_strategy_regret"])
        self.assertIn("dense", pareto_options(rows[0]))
        margin = next(row for row in pairwise_margins(rows, predicted, "reciprocal_rank")
                      if row["left"] == "dense" and row["right"] == "bm25")
        self.assertEqual(margin["sign_accuracy_among_observed_non_ties"], 0.0)
        probabilities = guard_summary(rows, ["bm25"] * 4, predicted, "class_probability", GUARDS)
        self.assertIsNone(probabilities["dense"]["prediction_bias"])
