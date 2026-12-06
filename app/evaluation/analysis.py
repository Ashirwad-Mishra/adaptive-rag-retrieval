"""Query-level routing comparisons and paired retrieval statistics."""

from collections import Counter
from random import Random
from statistics import mean, stdev

import numpy as np

from app.adaptive.router import STRATEGIES
from app.evaluation.metrics import denominators, macro_average

RANDOM_SEEDS = tuple(range(5200, 5300))
BOOTSTRAP_SEED = 2027
BOOTSTRAP_RESAMPLES = 10_000
PRIMARY_METRICS = ("rr@5", "recall@5")
METHODS = (*STRATEGIES, "majority", "random", "adaptive", "oracle")


def majority_strategy(training_labels: list[str]) -> str:
    if not training_labels:
        raise ValueError("Majority routing requires training labels")
    return Counter(training_labels).most_common(1)[0][0]


def random_selections(query_count: int, seed: int) -> list[str]:
    generator = Random(seed)
    return [generator.choice(STRATEGIES) for _ in range(query_count)]


def random_expected(scores: dict[str, dict[str, float]]) -> dict[str, float]:
    return {
        metric: mean(scores[strategy][metric] for strategy in STRATEGIES)
        for metric in scores[STRATEGIES[0]]
    }


def routing_summary(rows: list[dict]) -> dict:
    """Describe adaptive routing under all requested accuracy definitions."""
    eligible = [row for row in rows if row["relevance_status"] == "eligible"]
    hits = [row for row in eligible if row["oracle_best_rr"] > 0]
    unique = [row for row in eligible if len(row["acceptable"]) == 1]

    def accuracy(subset: list[dict], exact: bool = False) -> dict:
        if exact:
            correct = sum(row["selected"] == row["preferred"] for row in subset)
        else:
            correct = sum(row["selected"] in row["acceptable"] for row in subset)
        total = len(subset)
        return {"correct": correct, "denominator": total,
                "accuracy": correct / total if total else None}

    matrix = {
        label: {prediction: 0 for prediction in STRATEGIES}
        for label in STRATEGIES
    }
    for row in eligible:
        matrix[row["preferred"]][row["selected"]] += 1
    return {
        "legacy_tie_aware": accuracy(rows),
        "tie_aware_among_any_hit": accuracy(hits),
        "exact_preferred": accuracy(eligible, exact=True),
        "unique_best": accuracy(unique),
        "all_strategy_misses": {
            "count": len(eligible) - len(hits),
            "denominator": len(eligible),
            "rate": 1 - len(hits) / len(eligible) if eligible else None,
        },
        "selected_distribution": dict(Counter(row["selected"] for row in rows)),
        "preferred_distribution": dict(Counter(row["preferred"] for row in rows)),
        "confusion_preferred_by_selected": matrix,
        "mean_oracle_regret": mean(row["regret"] for row in eligible) if eligible else None,
    }


def aggregate(rows: list[dict]) -> dict:
    eligible = [row for row in rows if row["relevance_status"] == "eligible"]
    return {
        "denominators": denominators(row["relevance_status"] for row in rows),
        "methods": {
            method: macro_average([row["metrics"][method] for row in eligible])
            for method in METHODS
        },
    }


def bootstrap_statistics(
    rows: list[dict], seed: int = BOOTSTRAP_SEED, resamples: int = BOOTSTRAP_RESAMPLES
) -> dict:
    eligible = [row for row in rows if row["relevance_status"] == "eligible"]
    if not eligible:
        return {"query_count": 0, "resamples": resamples, "seed": seed}
    generator = np.random.default_rng(seed)
    indices = generator.integers(0, len(eligible), (resamples, len(eligible)))

    def interval(values: np.ndarray) -> dict:
        bootstrap_means = values[indices].mean(axis=1)
        lo, hi = np.quantile(bootstrap_means, [0.025, 0.975])
        return {"estimate": float(values.mean()), "ci95": [float(lo), float(hi)]}

    confidence = {method: {} for method in METHODS}
    paired = {method: {} for method in STRATEGIES}
    for metric in PRIMARY_METRICS:
        name = "mrr@5" if metric == "rr@5" else metric
        values = {
            method: np.array([row["metrics"][method][metric] for row in eligible])
            for method in METHODS
        }
        for method in METHODS:
            confidence[method][name] = interval(values[method])
        for method in STRATEGIES:
            paired[method][name] = interval(values["adaptive"] - values[method])
    head_to_head = {}
    for metric in PRIMARY_METRICS:
        name = "mrr@5" if metric == "rr@5" else metric
        delta = [row["metrics"]["adaptive"][metric] - row["metrics"]["hybrid"][metric]
                 for row in eligible]
        head_to_head[name] = {
            "wins": sum(value > 0 for value in delta),
            "ties": sum(value == 0 for value in delta),
            "losses": sum(value < 0 for value in delta),
        }
    return {
        "query_count": len(eligible), "resamples": resamples, "seed": seed,
        "method_ci95": confidence, "adaptive_minus_fixed": paired,
        "adaptive_vs_hybrid": head_to_head,
    }


def random_trials(rows: list[dict], seeds: tuple[int, ...] = RANDOM_SEEDS) -> dict:
    eligible = [row for row in rows if row["relevance_status"] == "eligible"]
    trials = []
    for seed in seeds:
        selected = random_selections(len(rows), seed)
        scores = [
            row["metrics"][strategy] for row, strategy in zip(rows, selected, strict=True)
            if row["relevance_status"] == "eligible"
        ]
        trials.append({"seed": seed, "metrics": macro_average(scores)})
    keys = trials[0]["metrics"] if trials else {}
    return {
        "query_count": len(eligible), "trial_count": len(trials),
        "summary": {
            key: {
                "mean": mean(trial["metrics"][key] for trial in trials),
                "sample_sd": stdev(trial["metrics"][key] for trial in trials)
                if len(trials) > 1 else 0.0,
            }
            for key in keys
        },
        "trials": trials,
    }
