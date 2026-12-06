"""Saved-ranking replay, routing accuracy, cost sensitivity and recovery summaries."""

from collections import Counter, defaultdict
from statistics import mean, median

from app.evaluation.exploratory_metrics import TOLERANCE, UTILITY, describe, paired_difference
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_models import primary_key
from app.evaluation.router_training_data import EXPANDED, OBJECTIVES, PRIMARY, repeated_latencies, targets


def distribution(strategy: str) -> dict[str, float]:
    return {name: float(name == strategy) for name in STRATEGIES}


def expectation(values: dict, probabilities: dict) -> float:
    return sum(probabilities[method] * values[method] for method in STRATEGIES)


def quality_fields(metric: dict) -> dict:
    top = metric["metrics"]["5"]
    return {"hit1": metric["metrics"]["1"]["chunk"]["hit"], "hit5": top["chunk"]["hit"],
            "recall5": top["chunk"]["recall"], "precision5": top["chunk"]["precision"],
            "mrr5": top["chunk"]["mrr"], "ndcg5": top["chunk"]["ndcg"],
            "complete_group5": top["span_complete_group"], "partial_coverage5": top["span_group_fraction"],
            "saved_backend_calls": metric["backend_calls"], "saved_retrieval_wall_ms": metric["retrieval_wall_ms"]}


def replay(inputs, row: dict, probabilities: dict) -> dict:
    if (set(probabilities) != set(STRATEGIES) or any(not 0 <= p <= 1 for p in probabilities.values())
            or abs(sum(probabilities.values()) - 1) > TOLERANCE):
        raise ValueError("Invalid action distribution")
    qid = row["question_id"]
    methods = {method: quality_fields(inputs.metrics[qid, PRIMARY, method]) for method in STRATEGIES}
    outcomes = row["per_strategy"]
    utility = expectation({method: values["utility"] for method, values in outcomes.items()}, probabilities)
    regret = None if row["all_strategy_miss"] else max(item["utility"] for item in outcomes.values()) - utility
    axes = {key: inputs.metrics[qid, PRIMARY, "dense"][key] for key in
            ("domain", "category", "difficulty", "evidence_composition")}
    return {**axes, **{key: row[key] for key in ("question_id", "question_version", "partition", "all_strategy_miss")},
            "selected": next((method for method, p in probabilities.items() if p == 1), None),
            "strategy_probabilities": probabilities, "quality": {
                key: expectation({method: methods[method][key] for method in STRATEGIES}, probabilities)
                for key in methods["dense"]}, "utility": utility, "utility_regret": regret}


def summarize(replays: list[dict]) -> dict:
    if not replays:
        return {"n": 0}
    return {"n": len(replays), "all_strategy_misses": sum(row["all_strategy_miss"] for row in replays),
            "all_strategy_miss_rate": mean(row["all_strategy_miss"] for row in replays),
            **{key: mean(row["quality"][key] for row in replays) for key in replays[0]["quality"]},
            "mean_utility": mean(row["utility"] for row in replays),
            "mean_utility_regret": describe([row["utility_regret"] for row in replays
                                             if row["utility_regret"] is not None])["mean"],
            **{"selected_" + method: sum(row["strategy_probabilities"][method] for row in replays)
               for method in STRATEGIES}}


def classification(inputs, replays: list[dict], objective: str, policy: str) -> dict:
    meaningful = [row for row in replays if not row["all_strategy_miss"]]
    confusion = {label: dict.fromkeys(STRATEGIES, 0.0) for label in STRATEGIES}
    correct = 0.0
    unique = []
    for row in meaningful:
        source = inputs.examples[row["question_id"]]
        allowed = source["objectives"][objective]["preferred_strategies"]
        probabilities = row["strategy_probabilities"]
        label = targets(source, objective, policy)
        correct += sum(probabilities[action] for action in allowed)
        if len(allowed) == 1:
            unique.append(probabilities[allowed[0]])
        for action, probability in probabilities.items():
            confusion[label][action] += probability
    n = len(meaningful)
    return {"informative_n": n, "unique_best_n": len(unique),
            "preferred_set_accuracy": correct / n if n else None,
            "exact_label_accuracy": sum(confusion[name][name] for name in STRATEGIES) / n if n else None,
            "unique_best_accuracy": mean(unique) if unique else None, "confusion": confusion}


def oracle(row: dict, objective: str) -> str:
    return max(STRATEGIES, key=lambda action: (primary_key(row, action, objective),
                                               -row["per_strategy"][action]["backend_calls"],
                                               -round(row["per_strategy"][action]["retrieval_ms"])))


def paired_controls(replays: dict[str, list], groups: dict) -> list[dict]:
    stats = []
    for model, rows in replays.items():
        if model.startswith("fixed_") or model.startswith("oracle_"):
            continue
        left = {row["question_id"]: row for row in rows}
        for baseline in ("fixed_bm25", "fixed_hybrid"):
            right = {row["question_id"]: row for row in replays[baseline]}
            for metric in ("mrr5", "complete_group5", "utility", "utility_regret"):
                a, b = {}, {}
                for qid, row in left.items():
                    other = right[qid]
                    x, y = ((row[metric], other[metric]) if metric in {"utility", "utility_regret"} else
                            (row["quality"][metric], other["quality"][metric]))
                    if x is not None and y is not None:
                        a[qid], b[qid] = x, y
                stats.append({"model": model, "control": baseline, "metric": metric,
                              **paired_difference(a, b, groups)})
    return stats


def utility_value(outcome: dict, multiplier: float = 1, latency: float | None = None) -> float:
    wall = outcome["retrieval_ms"] if latency is None else latency
    return (UTILITY["mrr"] * outcome["reciprocal_rank"] + UTILITY["complete_group"] * outcome["complete_group"]
            + UTILITY["span_fraction"] * outcome["partial_coverage"]
            - multiplier * (UTILITY["latency_per_100_ms"] * wall / 100
                            + UTILITY["backend_call"] * outcome["backend_calls"]))


def preferred_scores(scores: dict) -> list[str]:
    best = max(scores.values())
    return [method for method in STRATEGIES if best - scores[method] <= TOLERANCE]


def timing_sensitivity(inputs) -> tuple[list, list]:
    repeated = repeated_latencies(inputs)
    rows = []
    for qid, saved in repeated.items():
        row = inputs.examples[qid]
        methods = row["per_strategy"]
        medians = {method: median(durations) for method, durations in saved.items()}
        replacements = {method: {**outcome, "retrieval_ms": medians[method],
                                 "utility": utility_value(outcome, latency=medians[method])}
                        for method, outcome in methods.items()}
        updated = {**row, "per_strategy": replacements}
        for objective in OBJECTIVES:
            oneoff = row["objectives"][objective]["preferred_strategies"]
            replacement = [] if row["all_strategy_miss"] else [
                method for method in STRATEGIES
                if primary_key(updated, method, objective) == max(primary_key(updated, action, objective)
                                                                   for action in STRATEGIES)]
            if objective == "quality_cost_utility" and not row["all_strategy_miss"]:
                replacement = preferred_scores({method: value["utility"] for method, value in replacements.items()})
            adjusted = {**updated, "objectives": {**updated["objectives"],
                                                   objective: {"preferred_strategies": replacement}}}
            for policy in ("phase4d_order", "cost_secondary"):
                original = targets(row, objective, policy)
                revised = targets(adjusted, objective, policy)
                rows.append({"question_id": qid, "partition": row["partition"], "objective": objective,
                             "target_policy": policy, "all_strategy_miss": row["all_strategy_miss"],
                             "oneoff_ms": {method: methods[method]["retrieval_ms"] for method in STRATEGIES},
                             "replicate_ms": saved, "median_ms": medians, "oneoff_preferred": oneoff,
                             "median_preferred": replacement, "oneoff_label": original, "median_label": revised})
    summaries = []
    for partition in ("train", "validation", "combined"):
        for objective in OBJECTIVES:
            for policy in ("phase4d_order", "cost_secondary"):
                valid = [row for row in rows if row["objective"] == objective and row["target_policy"] == policy
                         and partition in (row["partition"], "combined") and not row["all_strategy_miss"]]
                summaries.append({"population": partition, "objective": objective, "target_policy": policy,
                                  "repeated_informative_n": len(valid),
                                  "preferred_set_changes": sum(row["oneoff_preferred"] != row["median_preferred"]
                                                               for row in valid),
                                  "label_changes": sum(row["oneoff_label"] != row["median_label"] for row in valid)})
    return rows, summaries


def weight_sensitivity(inputs, replays: dict[str, list], multipliers: list[float]) -> list[dict]:
    outcomes = []
    rows = inputs.records("validation")
    for multiplier in multipliers:
        scores = {row["question_id"]: {method: utility_value(row["per_strategy"][method], multiplier)
                                     for method in STRATEGIES} for row in rows}
        for model, predictions in replays.items():
            utilities, regrets = [], []
            for prediction in predictions:
                qid = prediction["question_id"]
                utility = expectation(scores[qid], prediction["strategy_probabilities"])
                utilities.append(utility)
                if not prediction["all_strategy_miss"]:
                    regrets.append(max(scores[qid].values()) - utility)
            outcomes.append({"cost_weight_multiplier": multiplier, "model": model, "n": len(utilities),
                             "mean_utility": mean(utilities), "informative_n": len(regrets),
                             "mean_regret": mean(regrets)})
        outcomes.append({"cost_weight_multiplier": multiplier, "model": "weight_specific_oracle", "n": len(rows),
                         "mean_utility": mean(max(values.values()) for values in scores.values()),
                         "informative_n": sum(not row["all_strategy_miss"] for row in rows), "mean_regret": 0.0})
    return outcomes


def recovery_flags(metric: dict, depth: int) -> tuple[bool, bool, bool]:
    cut = metric["metrics"][str(depth)]
    return bool(cut["span_any_support"] or cut["chunk"]["hit"]), bool(cut["span_complete_group"]), bool(
        cut["span_group_fraction"] > 0)


def recovery(inputs) -> tuple[list, list]:
    outcomes = []
    for row in inputs.examples.values():
        if not row["all_strategy_miss"]:
            continue
        qid = row["question_id"]
        for depth in (10, 20):
            flags = {method: recovery_flags(inputs.metrics[qid, EXPANDED, method], depth)
                     for method in STRATEGIES}
            flags["any_strategy"] = tuple(any(values[i] for values in flags.values()) for i in range(3))
            facet = inputs.metrics[qid, PRIMARY, "dense"]
            for method, (any_hit, complete, span) in flags.items():
                outcomes.append({"question_id": qid, "question_version": row["question_version"],
                                 "partition": row["partition"], "domain": facet["domain"],
                                 "evidence_composition": facet["evidence_composition"], "method": method,
                                 "cutoff": depth, "recovered_any": any_hit, "complete_group": complete,
                                 "partial_only": span and not complete, "remaining_unresolved": not any_hit,
                                 "full_group_unresolved": not complete})
    summary = []
    grouped = defaultdict(list)
    for row in outcomes:
        for axis in ("combined", "partition", "domain", "evidence_composition"):
            level = row[axis] if axis != "combined" else "all"
            grouped[row["cutoff"], row["method"], axis, level].append(row)
    for (cutoff, method, axis, level), rows in sorted(grouped.items()):
        summary.append({"cutoff": cutoff, "method": method, "axis": axis, "level": level, "n": len(rows),
                        **{field: sum(row[field] for row in rows) for field in
                           ("recovered_any", "complete_group", "partial_only", "remaining_unresolved",
                            "full_group_unresolved")}})
    return outcomes, summary
