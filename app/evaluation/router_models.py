"""Compact, grouped training decisions for the Phase 4E comparison."""

from collections import Counter
from dataclasses import dataclass
from statistics import mean

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.model_selection import GroupKFold, StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

from app.adaptive.query_routing import ClassifierRouter
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_training_data import OBJECTIVES, TARGET_POLICIES, targets

SEED = 42051
CV_SEEDS = tuple(SEED + offset for offset in range(8))
FAMILIES = ("decision_tree", "logistic_regression", "random_forest", "gradient_boosting")
GRIDS = {
    "decision_tree": ({"max_depth": 2, "min_samples_leaf": 5}, {"max_depth": 3, "min_samples_leaf": 5},
                      {"max_depth": 4, "min_samples_leaf": 8}),
    "logistic_regression": ({"C": 0.1}, {"C": 0.5}, {"C": 2.0}),
    "random_forest": ({"max_depth": 3, "min_samples_leaf": 4}, {"max_depth": 5, "min_samples_leaf": 4},
                      {"max_depth": 5, "min_samples_leaf": 8}),
    "gradient_boosting": ({"max_depth": 1, "n_estimators": 35}, {"max_depth": 2, "n_estimators": 35},
                          {"max_depth": 2, "n_estimators": 60}),
    "ridge_utility": ({"alpha": 1.0}, {"alpha": 10.0}, {"alpha": 50.0}),
    "ridge_quality": ({"alpha": 1.0}, {"alpha": 10.0}, {"alpha": 50.0}),
}
OBJECTIVE_FIELDS = {
    "reciprocal_rank": ("reciprocal_rank",),
    "complete_evidence": ("complete_group",),
    "quality_first": ("complete_group", "partial_coverage", "reciprocal_rank", "-backend_calls", "-rounded_ms"),
    "quality_cost_utility": ("utility",),
}


def feature_matrix(rows: list[dict]) -> np.ndarray:
    return np.asarray([row["features"] for row in rows], dtype=float)


def grouped_folds(rows: list[dict], labels: list[str], groups_by_id: dict) -> tuple[list, dict]:
    groups = np.asarray([groups_by_id[row["question_id"]] for row in rows])
    encoded = np.asarray(labels)
    if len(labels) != len(rows) or any(row["partition"] != "train" or row["all_strategy_miss"] for row in rows):
        raise ValueError("Cross-validation requires informative training records only")
    classes = set(labels)
    if len(classes) < 2 or len(set(groups)) < 2:
        raise ValueError("Insufficient class or group support")
    limit = min(5, len(set(groups)), min(len(set(groups[encoded == label])) for label in classes))
    for n in range(limit, 1, -1):
        for seed in CV_SEEDS:
            splitter = StratifiedGroupKFold(n_splits=n, shuffle=True, random_state=seed)
            folds = list(splitter.split(encoded, encoded, groups))
            if all(set(encoded[a]) == classes and set(encoded[b]) == classes for a, b in folds):
                return folds, {"method": "StratifiedGroupKFold", "fold_count": n, "seed": seed,
                               "class_counts": dict(Counter(labels)),
                               "reason": "Largest tested fold count with every class represented in fit and score folds"}
    for n in range(min(5, len(set(groups))), 1, -1):
        folds = list(GroupKFold(n_splits=n).split(encoded, encoded, groups))
        if all(len(set(encoded[a])) >= 2 for a, _ in folds):
            return folds, {"method": "GroupKFold", "fold_count": n, "seed": None,
                           "class_counts": dict(Counter(labels)),
                           "reason": "No feasible strictly stratified split; score folds may omit rare classes"}
    raise ValueError("No group-separated folds with at least two training classes")


@dataclass
class RegressionChooser:
    regressor: object

    @property
    def n_features_in_(self) -> int:
        return self.regressor.n_features_in_

    def predict_values(self, matrix) -> np.ndarray:
        return self.regressor.predict(matrix)

    def predict(self, matrix) -> list[str]:
        values = self.predict_values(matrix)
        return [STRATEGIES[next(i for i, value in enumerate(row) if max(row) - value <= 1e-9)] for row in values]


def estimator(family: str, params: dict):
    if family == "decision_tree":
        return DecisionTreeClassifier(random_state=SEED, class_weight="balanced", **params)
    if family == "logistic_regression":
        return make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced",
                                                                   random_state=SEED, **params))
    if family == "random_forest":
        return RandomForestClassifier(random_state=SEED, n_estimators=48, class_weight="balanced",
                                      n_jobs=1, **params)
    if family == "gradient_boosting":
        return GradientBoostingClassifier(random_state=SEED, learning_rate=0.05, min_samples_leaf=5, **params)
    if family in ("ridge_utility", "ridge_quality"):
        return make_pipeline(StandardScaler(), Ridge(**params))
    raise ValueError("Unknown model family")


def primary_key(row: dict, action: str, objective: str) -> tuple:
    outcome = row["per_strategy"][action]
    values = {**outcome, "-backend_calls": -outcome["backend_calls"],
              "-rounded_ms": -round(outcome["retrieval_ms"])}
    return tuple(values[field] for field in OBJECTIVE_FIELDS[objective])


def fit_estimator(model, family: str, matrix, labels):
    model.fit(matrix, labels)
    return RegressionChooser(model) if family.startswith("ridge_") else model


def target_values(rows: list[dict], family: str, objective: str, labels: list[str]) -> np.ndarray:
    if not family.startswith("ridge_"):
        return np.asarray(labels)
    field = "utility" if objective == "quality_cost_utility" else "reciprocal_rank"
    return np.asarray([[row["per_strategy"][method][field] for method in STRATEGIES] for row in rows])


def cv_key(rows: list[dict], actions: list[str], objective: str) -> tuple:
    primary = [primary_key(row, action, objective) for row, action in zip(rows, actions, strict=True)]
    ties = [action in row["objectives"][objective]["preferred_strategies"]
            for row, action in zip(rows, actions, strict=True)]
    return (*tuple(round(mean(values), 12) for values in zip(*primary, strict=True)), round(mean(ties), 12))


def fit_grid(rows: list[dict], family: str, objective: str, policy: str, folds: list) -> tuple:
    x = feature_matrix(rows)
    labels = [targets(row, objective, policy) for row in rows]
    y = target_values(rows, family, objective, labels)
    candidates = []
    for index, params in enumerate(GRIDS[family]):
        predicted = [""] * len(rows)
        for learn, assess in folds:
            model = fit_estimator(estimator(family, params), family, x[learn], y[learn])
            for position, action in zip(assess, model.predict(x[assess]), strict=True):
                predicted[int(position)] = str(action)
        key = cv_key(rows, predicted, objective)
        candidates.append({"index": index, "params": params, "cv_key": key, "oof_predictions": predicted})
    chosen = max(candidates, key=lambda row: (row["cv_key"], -row["index"]))
    model = fit_estimator(estimator(family, chosen["params"]), family, x, y)
    model_id = f"{objective}__{policy}__{family}"
    adapter_family = family if family in FAMILIES[:3] else "other"
    return ClassifierRouter(model, adapter_family, model_id), chosen, candidates


def fit_comparisons(rows: list[dict], groups: dict) -> tuple[dict, dict, dict]:
    routers, outcomes, assignments = {}, {}, {}
    for objective in OBJECTIVES:
        for policy in TARGET_POLICIES:
            labels = [targets(row, objective, policy) for row in rows]
            folds, settings = grouped_folds(rows, labels, groups)
            key = f"{objective}__{policy}"
            settings["folds"] = [{"fit": [rows[i]["question_id"] for i in learn],
                                  "score": [rows[i]["question_id"] for i in assess]}
                                 for learn, assess in folds]
            assignments[key] = settings
            families = list(FAMILIES)
            if policy == "phase4d_order" and objective in {"reciprocal_rank", "quality_cost_utility"}:
                families.append("ridge_utility" if objective == "quality_cost_utility" else "ridge_quality")
            for family in families:
                router, chosen, grid = fit_grid(rows, family, objective, policy, folds)
                name = router.model_id
                routers[name] = router
                outcomes[name] = {"family": family, "objective": objective, "target_policy": policy,
                                  "parameters": chosen["params"], "cv_key": chosen["cv_key"], "grid": grid,
                                  "training_oof": chosen["oof_predictions"], "feature_scaling":
                                  "fold-fitted standardization" if family in {"logistic_regression", "ridge_utility",
                                                                             "ridge_quality"} else "none"}
    return routers, outcomes, assignments


def pick_live(models: dict) -> dict[str, str]:
    """Lock live choices using grouped training CV, independent of validation."""
    choices = {}
    for objective in ("quality_first", "quality_cost_utility"):
        names = sorted(name for name, row in models.items() if row["objective"] == objective
                       and row["family"] in FAMILIES)
        choices[objective + "_classifier"] = max(names, key=lambda name: models[name]["cv_key"])
    choices["utility_prediction"] = next(name for name, row in models.items() if row["family"] == "ridge_utility")
    return choices
