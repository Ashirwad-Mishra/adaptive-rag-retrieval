"""Synthetic contracts for group-safe training and saved-ranking evaluation."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

import joblib
import numpy as np

from app.adaptive.query_features import FEATURE_NAMES, QueryFeatures, extract_query_features
from app.adaptive.query_routing import ClassifierRouter
from app.evaluation.exploratory_metrics import paired_difference
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_diagnostics import dominates
from app.evaluation.router_live import check_backend_counts
from app.evaluation.router_models import estimator, fit_estimator, fit_grid, grouped_folds, pick_live
from app.evaluation.router_training_data import EXPANDED, OBJECTIVES, PRIMARY, guarded_partition, targets
from app.evaluation.router_validation import classification, distribution, recovery, utility_value


def example(index, label="dense", *, split="train", miss=False, preferred=None):
    acceptable = ([] if miss else [label]) if preferred is None else preferred
    record = {
        "question_id": f"q{index}", "question_version": f"v{index}", "partition": split, "all_strategy_miss": miss,
        "features": (float(index),) + (0.0,) * (len(FEATURE_NAMES) - 1),
        "objectives": {key: {"preferred_strategies": acceptable} for key in OBJECTIVES},
        "per_strategy": {method: {"reciprocal_rank": float(method == label and not miss),
                                  "complete_group": int(method == label and not miss),
                                  "partial_coverage": float(method == label and not miss),
                                  "backend_calls": 2 if method == "hybrid" else 1,
                                  "retrieval_ms": (4 if method == "bm25" else 20),
                                  "utility": float(method == label and not miss)} for method in STRATEGIES},
    }
    return record


class TrainingTests(unittest.TestCase):
    def test_grouped_folds_and_heldout_exclusion(self):
        rows = [example(i, STRATEGIES[(i // 2) % 3]) for i in range(36)]
        labels = [targets(row, "reciprocal_rank", "phase4d_order") for row in rows]
        groups = {row["question_id"]: i // 2 for i, row in enumerate(rows)}
        folds, config = grouped_folds(rows, labels, groups)
        self.assertEqual(config["fold_count"], 5)
        self.assertEqual(sorted(int(i) for _, test in folds for i in test), list(range(len(rows))))
        for train, test in folds:
            self.assertFalse({groups[rows[i]["question_id"]] for i in train}
                             & {groups[rows[i]["question_id"]] for i in test})
        with self.assertRaisesRegex(ValueError, "held out"):
            guarded_partition("withheld", "train", {"allowed": "train"})
        rows[-1]["partition"] = "validation"
        with self.assertRaisesRegex(ValueError, "training records"):
            grouped_folds(rows, labels, groups)

    def test_training_only_scaling_and_serialization(self):
        x = np.asarray([example(i)["features"] for i in (1, 2, 3, 4)])
        training, held = x[:3], x[3:]
        model = fit_estimator(estimator("logistic_regression", {"C": 0.1}), "logistic_regression",
                              training, np.asarray(["dense", "bm25", "bm25"]))
        self.assertEqual(model.named_steps["standardscaler"].mean_[0], 2.0)
        self.assertNotEqual(model.named_steps["standardscaler"].mean_[0], x[:, 0].mean())
        router = ClassifierRouter(model, "logistic_regression", "synthetic")
        with TemporaryDirectory() as temp:
            artifact = Path(temp) / "model.joblib"
            joblib.dump(model, artifact)
            other = ClassifierRouter(joblib.load(artifact), "logistic_regression", "synthetic")
            self.assertEqual(router.select(QueryFeatures(tuple(held[0]))), other.select(QueryFeatures(tuple(held[0]))))
        with self.assertRaisesRegex(ValueError, "schema"):
            router.select(QueryFeatures((1.0,), "wrong"))
        self.assertEqual(tuple(extract_query_features("Which sample contains zinc?").as_mapping()), FEATURE_NAMES)

    def test_utility_prediction_and_deterministic_grid(self):
        rows = [example(i, STRATEGIES[i % 3]) for i in range(30)]
        labels = [targets(row, "quality_cost_utility", "phase4d_order") for row in rows]
        folds, _ = grouped_folds(rows, labels, {row["question_id"]: i for i, row in enumerate(rows)})
        first, selected, _ = fit_grid(rows, "ridge_utility", "quality_cost_utility", "phase4d_order", folds)
        _, repeated, _ = fit_grid(rows, "ridge_utility", "quality_cost_utility", "phase4d_order", folds)
        self.assertEqual(selected, repeated)
        self.assertEqual(first.classifier.predict_values([rows[0]["features"]]).shape, (1, 3))
        self.assertIn(first.select(QueryFeatures(rows[0]["features"])).value, STRATEGIES)
        candidates = {"q1": {"family": "decision_tree", "objective": "quality_first", "cv_key": (1,)},
                      "q0": {"family": "random_forest", "objective": "quality_first", "cv_key": (1,)},
                      "cost": {"family": "decision_tree", "objective": "quality_cost_utility", "cv_key": (2,)},
                      "ridge": {"family": "ridge_utility", "objective": "quality_cost_utility", "cv_key": (3,)}}
        self.assertEqual(pick_live(candidates)["quality_first_classifier"], "q0")


class ValidationTests(unittest.TestCase):
    def test_tie_policy_and_miss_classification_denominators(self):
        tied = example(1, preferred=["dense", "bm25"])
        unique = example(2, "hybrid")
        miss = example(3, miss=True)
        self.assertEqual(targets(tied, "reciprocal_rank", "phase4d_order"), "dense")
        self.assertEqual(targets(tied, "reciprocal_rank", "cost_secondary"), "bm25")
        self.assertIsNone(targets(miss, "reciprocal_rank", "cost_secondary"))
        inputs = SimpleNamespace(examples={row["question_id"]: row for row in (tied, unique, miss)})
        predictions = [{**row, "strategy_probabilities": distribution("bm25")} for row in (tied, unique, miss)]
        scores = classification(inputs, predictions, "reciprocal_rank", "phase4d_order")
        self.assertEqual(scores["informative_n"], 2)
        self.assertEqual(scores["preferred_set_accuracy"], 0.5)
        self.assertEqual(scores["unique_best_accuracy"], 0.0)
        self.assertEqual(scores["exact_label_accuracy"], 0.0)

    def test_live_calls_and_pareto(self):
        check_backend_counts("dense", 1, 0)
        check_backend_counts("bm25", 0, 1)
        check_backend_counts("hybrid", 1, 1)
        with self.assertRaisesRegex(ValueError, "action"):
            check_backend_counts("dense", 1, 1)
        winner = {"mrr5": 0.5, "complete_group5": 0.3, "minus_backend_calls": -1, "minus_median_initial_ms": -10}
        self.assertTrue(dominates(winner, {**winner, "mrr5": 0.4}))
        self.assertFalse(dominates(winner, {**winner, "minus_backend_calls": 0}))
        source = example(2)["per_strategy"]["dense"]
        self.assertGreater(utility_value(source, 0.0), utility_value(source, 1.0))

    def test_deeper_recovery_separates_partial_and_complete(self):
        source = example(1, miss=True)
        missing = {"span_any_support": 0, "span_complete_group": 0, "span_group_fraction": 0, "chunk": {"hit": 0}}
        partial = {**missing, "span_any_support": 1, "span_group_fraction": 0.5}
        complete = {**partial, "span_group_fraction": 1, "span_complete_group": 1}
        metrics = {("q1", EXPANDED, method): {"metrics": {"10": partial if method == "dense" else missing,
                                                          "20": complete if method == "dense" else missing}}
                   for method in STRATEGIES}
        metrics["q1", PRIMARY, "dense"] = {"domain": "synthetic", "evidence_composition": "joint_required"}
        _, counts = recovery(SimpleNamespace(examples={"q1": source}, metrics=metrics))
        rows = {item["cutoff"]: item for item in counts if item["method"] == "any_strategy" and item["axis"] == "combined"}
        self.assertEqual(rows[10]["partial_only"], 1)
        self.assertEqual(rows[20]["complete_group"], 1)
        self.assertEqual(rows[20]["remaining_unresolved"], 0)
        a, b = {"x": 0.2, "y": 0.4}, {"x": 0.1, "y": 0.4}
        stats = paired_difference(a, b, {"x": 1, "y": 1})
        self.assertEqual((stats["groups"], stats["wins"], stats["ties"]), (1, 1, 1))
        self.assertIsNone(stats["bootstrap_95_ci"])
