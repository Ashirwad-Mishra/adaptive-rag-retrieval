"""Descriptive opportunity, prediction-bias and selection-concentration diagnostics."""

from itertools import combinations
from statistics import mean

import numpy as np

from app.adaptive.query_features import FEATURE_NAMES
from app.evaluation.exploratory_metrics import TOLERANCE, describe
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_training_data import OBJECTIVES


def summarize_values(values) -> dict:
    return describe(list(map(float, values)))


def pareto_options(row: dict) -> set[str]:
    metrics = row["per_strategy"]
    def vector(method):
        values = metrics[method]
        return (values["reciprocal_rank"], values["complete_group"], values["partial_coverage"],
                -values["backend_calls"], -values["retrieval_ms"])
    def beats(left, right):
        comparisons = [a - b for a, b in zip(vector(left), vector(right), strict=True)]
        return min(comparisons) >= -TOLERANCE and max(comparisons) > TOLERANCE
    return {method for method in STRATEGIES if not any(beats(other, method) for other in STRATEGIES)}


def training_opportunity(rows: list[dict]) -> list[dict]:
    result = []
    for population, pool in (("all_training", rows),
                             ("informative_training", [row for row in rows if not row["all_strategy_miss"]])):
        for method in STRATEGIES:
            outcomes = [row["per_strategy"][method] for row in pool]
            scores = {
                "scope": population, "n": len(pool), "method": method,
                "pareto_count": sum(method in pareto_options(row) for row in pool),
                "mean_rr": mean(row["reciprocal_rank"] for row in outcomes),
                "complete_group_rate": mean(row["complete_group"] for row in outcomes),
                "mean_partial_coverage": mean(row["partial_coverage"] for row in outcomes),
                "mean_utility": mean(row["utility"] for row in outcomes),
                "mean_saved_backend_calls": mean(row["backend_calls"] for row in outcomes),
                "median_saved_retrieval_ms": summarize_values(row["retrieval_ms"] for row in outcomes)["median"],
            }
            scores["pairwise_comparisons"] = {}
            for competitor in (other for other in STRATEGIES if other != method):
                scores["pairwise_comparisons"][competitor] = {}
                for key in ("reciprocal_rank", "complete_group", "utility", "retrieval_ms"):
                    differences = [row["per_strategy"][method][key] - row["per_strategy"][competitor][key]
                                   for row in pool]
                    scores["pairwise_comparisons"][competitor][key] = {
                        "mean_difference": mean(differences),
                        "lower_count": sum(value < -TOLERANCE for value in differences),
                        "higher_count": sum(value > TOLERANCE for value in differences),
                        "tie_count": sum(abs(value) <= TOLERANCE for value in differences),
                    }
            for objective in OBJECTIVES:
                preferred = [row["objectives"][objective]["preferred_strategies"] for row in pool]
                scores[objective + "_unique"] = sum(chosen == [method] for chosen in preferred)
                scores[objective + "_tied"] = sum(len(chosen) > 1 and method in chosen for chosen in preferred)
            result.append(scores)
    return result


def guard_summary(rows: list[dict], actions: list[str], scores, domain: str, thresholds: dict) -> dict:
    if not rows or len(actions) != len(rows) or not set(actions) <= set(STRATEGIES):
        raise ValueError("Diagnostics require aligned query rows and supported actions")
    if scores is not None and np.asarray(scores).shape != (len(rows), len(STRATEGIES)):
        raise ValueError("Diagnostics require aligned three-strategy scores")
    frontier = [pareto_options(row) for row in rows]
    report = {}
    for index, method in enumerate(STRATEGIES):
        selected = sum(action == method for action in actions)
        preferred = [row["objectives"]["reciprocal_rank"]["preferred_strategies"] for row in rows]
        chosen_rr = [i for i, options in enumerate(preferred) if options == [method]]
        chosen_cost = [i for i, row in enumerate(rows) if
                       row["objectives"]["quality_cost_utility"]["preferred_strategies"] == [method]]
        missed_rr = sum(actions[i] != method for i in chosen_rr)
        missed_cost = sum(actions[i] != method for i in chosen_cost)
        utility_regret = [rows[i]["per_strategy"][method]["utility"]
                          - rows[i]["per_strategy"][actions[i]]["utility"] for i in chosen_cost]
        regret = summarize_values(utility_regret)
        probability = selected / len(rows)
        metric = "utility" if domain == "nominal_utility" else domain
        bias = None
        predicted = None
        observed = None
        if scores is not None:
            predicted = summarize_values(scores[:, index])
            if metric in {"utility", "reciprocal_rank"}:
                target = np.asarray([row["per_strategy"][method][metric] for row in rows], dtype=float)
                observed = summarize_values(target)
                bias = summarize_values(scores[:, index] - target)
        report[method] = {
            "n": len(rows), "selected": selected, "selection_fraction": probability,
            "selected_and_pareto": sum(action == method and method in options
                                       for action, options in zip(actions, frontier, strict=True)),
            "rr_unique_n": len(chosen_rr), "rr_unique_missed": missed_rr,
            "utility_unique_n": len(chosen_cost), "utility_unique_missed": missed_cost,
            "strategy_specific_regret_on_utility_unique": regret,
            "score_domain": domain, "predicted": predicted, "observed": observed, "prediction_bias": bias,
            "flags": {"zero_selections": selected == 0,
                      "concentrated": probability >= thresholds["concentration_fraction"],
                      "never_selected_on_rr_unique": len(chosen_rr) >= thresholds["unique_opportunity_n"]
                      and missed_rr == len(chosen_rr),
                      "never_selected_on_utility_unique": len(chosen_cost) >= thresholds["unique_opportunity_n"]
                      and missed_cost == len(chosen_cost),
                      "systematic_bias": bias is not None and abs(bias["mean"]) >= thresholds["prediction_mean_bias"],
                      "excessive_strategy_regret": regret["n"] >= thresholds["unique_opportunity_n"]
                      and regret["mean"] >= thresholds["strategy_specific_mean_regret"]},
        }
    return report


def ridge_parameters(router) -> dict:
    pipe = router.classifier.regressor
    scorer = pipe.named_steps["ridge"]
    scaler = pipe.named_steps["standardscaler"]
    raw = scorer.coef_ / scaler.scale_
    raw_intercept = scorer.intercept_ - raw @ scaler.mean_
    return {"feature_names": FEATURE_NAMES, "selected_alpha": scorer.alpha,
            "fit_scaler_mean": scaler.mean_.tolist(), "fit_scaler_scale": scaler.scale_.tolist(),
            "strategy_parameters": {method: {
                "standardized_intercept": float(scorer.intercept_[i]), "raw_intercept": float(raw_intercept[i]),
                "standardized_coefficients": dict(zip(FEATURE_NAMES, map(float, scorer.coef_[i]), strict=True)),
                "raw_feature_coefficients": dict(zip(FEATURE_NAMES, map(float, raw[i]), strict=True))}
                for i, method in enumerate(STRATEGIES)},
            "pairwise_standardized_coefficients": {f"{left}-{right}": {
                "intercept_difference": float(scorer.intercept_[i] - scorer.intercept_[j]),
                "weights": dict(zip(FEATURE_NAMES, map(float, scorer.coef_[i] - scorer.coef_[j]), strict=True))}
                for (i, left), (j, right) in combinations(enumerate(STRATEGIES), 2)}}


def pairwise_margins(rows: list[dict], scores: np.ndarray, domain: str) -> list[dict]:
    relevant = "utility" if domain == "nominal_utility" else domain
    comparisons = []
    for (i, a), (j, b) in combinations(enumerate(STRATEGIES), 2):
        predicted = scores[:, i] - scores[:, j]
        result = {"left": a, "right": b, "score_domain": domain,
                  "predicted_margin": summarize_values(predicted),
                  "observed_rr_margin": summarize_values(row["per_strategy"][a]["reciprocal_rank"]
                                                        - row["per_strategy"][b]["reciprocal_rank"] for row in rows),
                  "observed_utility_margin": summarize_values(row["per_strategy"][a]["utility"]
                                                             - row["per_strategy"][b]["utility"] for row in rows),
                  "predicted_left_count": int(np.sum(predicted > TOLERANCE)),
                  "predicted_right_count": int(np.sum(predicted < -TOLERANCE))}
        if relevant in {"reciprocal_rank", "utility"}:
            observed = np.asarray([row["per_strategy"][a][relevant] - row["per_strategy"][b][relevant] for row in rows])
            non_tied = abs(observed) > TOLERANCE
            result["observed_non_tied"] = int(non_tied.sum())
            result["sign_accuracy_among_observed_non_ties"] = (
                float(np.mean(np.sign(predicted[non_tied]) == np.sign(observed[non_tied])))
                if non_tied.any() else None)
        comparisons.append(result)
    return comparisons
