"""Group-safe, quota-free mitigation and matched architecture controls."""

from dataclasses import dataclass
from itertools import combinations
from statistics import mean

import numpy as np
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.tree import DecisionTreeClassifier

from app.adaptive.query_features_v2 import QueryRepresentation
from app.evaluation.exploratory_metrics import TOLERANCE, UTILITY
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_training_data import targets

SEED = 42071
PAIRS = tuple(combinations(range(len(STRATEGIES)), 2))


@dataclass(frozen=True)
class Candidate:
    profile: str
    learning: str
    grid: tuple[float, ...]
    all_training: bool = False
    control: bool = False


CANDIDATES = {
    "matched_tree_retrieval": Candidate("retrieval_aware", "historical_tree", (3,), control=True),
    "matched_tree_v1": Candidate("v1", "historical_tree", (3,), control=True),
    "matched_ridge_retrieval": Candidate("retrieval_aware", "rr", (10,), control=True),
    "matched_ridge_v1": Candidate("v1", "rr", (10,), control=True),
    "rr_v1": Candidate("v1", "rr", (10, 50)),
    "rr_v2_numeric": Candidate("v2_numeric", "rr", (10, 50)),
    "rr_v2_tfidf": Candidate("v2_tfidf", "rr", (10, 50)),
    "weighted_rr_v1": Candidate("v1", "weighted_rr", (10, 50)),
    "weighted_rr_v2": Candidate("v2_tfidf", "weighted_rr", (10, 50)),
    "class_balanced_v2": Candidate("v2_tfidf", "balanced", (0.2, 0.8)),
    "tie_aware_v2": Candidate("v2_tfidf", "tie", (0.2, 0.8)),
    "utility_v1": Candidate("v1", "utility", (10, 50), all_training=True),
    "utility_v2": Candidate("v2_tfidf", "utility", (10, 50), all_training=True),
    "pairwise_v2": Candidate("v2_tfidf", "pairwise", (10, 50)),
    "cost_components_v2": Candidate("v2_tfidf", "components", (10, 50), all_training=True),
}
OUTPUT_DOMAIN = {
    "historical_tree": "class_probability", "balanced": "class_probability", "tie": "class_probability",
    "rr": "reciprocal_rank", "weighted_rr": "reciprocal_rank", "pairwise": "pairwise_vote",
    "utility": "nominal_utility", "components": "nominal_utility",
}


@dataclass
class FittedRouter:
    representation: QueryRepresentation
    estimator: object
    learning: str

    @property
    def score_domain(self) -> str:
        return OUTPUT_DOMAIN[self.learning]

    def score_matrix(self, transformed) -> np.ndarray:
        if self.score_domain == "class_probability":
            probabilities = self.estimator.predict_proba(transformed)
            result = np.zeros((probabilities.shape[0], len(STRATEGIES)))
            for index, label in enumerate(self.estimator.classes_):
                result[:, STRATEGIES.index(label)] = probabilities[:, index]
            return result
        values = self.estimator.predict(transformed)
        if self.learning == "pairwise":
            result = np.zeros_like(values)
            for index, (left, right) in enumerate(PAIRS):
                result[:, left] += values[:, index]
                result[:, right] -= values[:, index]
            return result
        if self.learning == "components":
            rr, complete, partial, cost_ms = np.split(values, 4, axis=1)
            return (UTILITY["mrr"] * np.clip(rr, 0, 1) + UTILITY["complete_group"] * np.clip(complete, 0, 1)
                    + UTILITY["span_fraction"] * np.clip(partial, 0, 1)
                    - UTILITY["latency_per_100_ms"] * np.maximum(cost_ms, 0)
                    - UTILITY["backend_call"] * np.asarray([1, 1, 2]))
        return values

    def score(self, values) -> np.ndarray:
        return self.score_matrix(self.representation.transform(values))


def decisions(scores: np.ndarray) -> list[str]:
    if scores.ndim != 2 or scores.shape[1] != len(STRATEGIES) or not np.isfinite(scores).all():
        raise ValueError("Invalid finite strategy score matrix")
    return [next(method for method, value in zip(STRATEGIES, row, strict=True)
                 if max(row) - value <= TOLERANCE) for row in scores]


def outcomes(rows: list[dict], field: str) -> np.ndarray:
    return np.asarray([[row["per_strategy"][method][field] for method in STRATEGIES] for row in rows], dtype=float)


def preferred_weights(rows: list[dict]) -> np.ndarray:
    fractions = np.zeros((len(rows), len(STRATEGIES)))
    for row_index, row in enumerate(rows):
        preferred = row["objectives"]["reciprocal_rank"]["preferred_strategies"]
        if not preferred:
            raise ValueError("Weighted RR needs informative outcomes")
        for method in preferred:
            fractions[row_index, STRATEGIES.index(method)] = 1 / len(preferred)
    mass = fractions.sum(axis=0)
    raw = fractions @ (len(rows) / len(STRATEGIES) / np.maximum(mass, 1))
    bounded = np.clip(raw, 0.5, 3.0)
    return bounded / bounded.mean()


def model_values(rows: list[dict], profile: str, text: dict, aware: dict) -> list:
    source = aware if profile == "retrieval_aware" else text
    return [source[row["question_id"]] for row in rows]


def fit(candidate: Candidate, parameter: float, rows: list[dict], text: dict, aware: dict,
        original_labels: dict) -> tuple[FittedRouter, list[str]]:
    if not rows or any(row["partition"] != "train" for row in rows):
        raise ValueError("Only training records may fit a mitigation model")
    rows = [row for row in rows if candidate.all_training or not row["all_strategy_miss"]]
    if not rows:
        raise ValueError("Missing eligible training rows")
    ids = [row["question_id"] for row in rows]
    values = model_values(rows, candidate.profile, text, aware)
    representation = QueryRepresentation(candidate.profile, scale=candidate.learning != "historical_tree").fit(values)
    x = representation.transform(values)
    learning = candidate.learning
    if learning == "historical_tree":
        estimator = DecisionTreeClassifier(max_depth=3, random_state=13)
        estimator.fit(x, [original_labels[qid] for qid in ids])
    elif learning in {"balanced", "tie"}:
        estimator = LogisticRegression(C=parameter, max_iter=1000, random_state=SEED,
                                       class_weight="balanced" if learning == "balanced" else None)
        if learning == "balanced":
            estimator.fit(x, [targets(row, "reciprocal_rank", "phase4d_order") for row in rows])
        else:
            indices, labels, weights = [], [], []
            for index, row in enumerate(rows):
                preferred = row["objectives"]["reciprocal_rank"]["preferred_strategies"]
                for method in preferred:
                    indices.append(index)
                    labels.append(method)
                    weights.append(1 / len(preferred))
            estimator.fit(x[indices], labels, sample_weight=weights)
    else:
        estimator = Ridge(alpha=parameter, solver="lsqr", tol=1e-7)
        y = outcomes(rows, "reciprocal_rank")
        if learning == "utility":
            y = outcomes(rows, "utility")
        elif learning == "pairwise":
            y = np.column_stack([np.sign(y[:, a] - y[:, b]) for a, b in PAIRS])
        elif learning == "components":
            y = np.hstack([y, outcomes(rows, "complete_group"), outcomes(rows, "partial_coverage"),
                           outcomes(rows, "retrieval_ms") / 100])
        if learning == "weighted_rr":
            estimator.fit(x, y, sample_weight=preferred_weights(rows))
        else:
            estimator.fit(x, y)
    return FittedRouter(representation, estimator, learning), ids


def common_folds(rows: list[dict], groups: dict) -> tuple[list, dict]:
    if any(row["partition"] != "train" for row in rows):
        raise ValueError("Validation cannot enter CV")
    labels = np.asarray([targets(row, "reciprocal_rank", "phase4d_order") or "miss_stratum" for row in rows])
    joined = np.asarray([groups[row["question_id"]] for row in rows])
    classes = set(labels)
    for count in range(min(5, len(set(joined)), min(sum(labels == label) for label in classes)), 1, -1):
        for seed in range(SEED, SEED + 8):
            folds = list(StratifiedGroupKFold(n_splits=count, shuffle=True, random_state=seed).split(labels, labels, joined))
            if all(set(labels[a]) == classes and set(labels[b]) == classes for a, b in folds):
                return folds, {"splitter": "StratifiedGroupKFold", "seed": seed, "n": count}
    count = min(5, len(set(joined)))
    folds = list(GroupKFold(n_splits=count).split(labels, labels, joined))
    return folds, {"splitter": "GroupKFold", "seed": None, "n": count}


def score_key(rows: list[dict], actions: list[str], utility_first: bool = False) -> tuple:
    chosen = [row["per_strategy"][action] for row, action in zip(rows, actions, strict=True)]
    rr, group, utility, calls = tuple(round(mean(item[key] for item in chosen), 12) for key in
                                     ("reciprocal_rank", "complete_group", "utility", "backend_calls"))
    return (utility, rr, group, -calls) if utility_first else (rr, group, utility, -calls)


def all_models(rows, folds, text, aware, original_labels) -> tuple[dict, dict]:
    fitted, comparisons = {}, {}
    for name, candidate in CANDIDATES.items():
        grid = []
        for index, parameter in enumerate(candidate.grid):
            scores = np.zeros((len(rows), len(STRATEGIES)))
            for fit_ix, score_ix in folds:
                model, _ = fit(candidate, parameter, [rows[i] for i in fit_ix], text, aware, original_labels)
                values = model_values([rows[i] for i in score_ix], candidate.profile, text, aware)
                scores[score_ix] = model.score(values)
            actions = decisions(scores)
            grid.append({"parameter": parameter, "index": index, "score_domain": model.score_domain,
                         "quality_key": score_key(rows, actions), "utility_key": score_key(rows, actions, True),
                         "actions": actions, "scores": scores.tolist()})
        key = "utility_key" if candidate.learning in {"utility", "components"} else "quality_key"
        best = max(grid, key=lambda result: (result[key], -result["index"]))
        model, fitted_ids = fit(candidate, best["parameter"], rows, text, aware, original_labels)
        fitted[name] = model
        comparisons[name] = {"grid": grid, "selected": best["index"], "fit_ids": fitted_ids,
                             "quality_key": best["quality_key"], "utility_key": best["utility_key"]}
    return fitted, comparisons


def shortlist(comparison: dict) -> dict:
    names = sorted(name for name in comparison if not CANDIDATES[name].control)
    quality = max(names, key=lambda name: comparison[name]["quality_key"])
    cost = max(names, key=lambda name: comparison[name]["utility_key"])
    return {"quality": quality, "utility": cost}
