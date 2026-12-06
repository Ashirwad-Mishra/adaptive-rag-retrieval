"""Metrics and routing labels for unreviewed retrieval evidence."""

from collections import defaultdict
from math import log2
from random import Random
from statistics import mean, median, quantiles, stdev

from app.adaptive.query_features import FEATURE_NAMES, FEATURE_SCHEMA, extract_query_features
from app.benchmark_data.annotation import answerability
from app.evaluation.local_retrieval import STRATEGIES

CUTOFFS = (1, 5, 10, 20)
UTILITY = {"mrr": 1.0, "complete_group": 1.0, "span_fraction": 0.5,
           "latency_per_100_ms": 0.10, "backend_call": 0.05}
TOLERANCE = 1e-9


def usable_groups(entry: dict, members: set[str]) -> list[list[dict]]:
    return [
        group["items"] for group in entry["record"]["gold_evidence_groups"] if group["items"]
        and all(item["chunk_id"] in members for item in group["items"])
    ]


def span_fraction(item: dict, ranked: list[dict]) -> float:
    left, right = item["start"], item["end"]
    clipped = sorted((max(left, row["start"]), min(right, row["end"])) for row in ranked
                     if (row["document_id"], row["page_number"]) == (item["document_id"], item["page_number"])
                     and min(right, row["end"]) > max(left, row["start"]))
    cursor = left
    covered = 0
    for start, end in clipped:
        covered += max(0, end - max(start, cursor))
        cursor = max(cursor, end)
    return covered / (right - left)


def conventional(ids: list[str], known: set[str], k: int) -> dict:
    matches = [identifier in known for identifier in ids[:k]]
    count = sum(matches)
    ideal = sum(1 / log2(rank + 1) for rank in range(1, min(len(known), k) + 1))
    dcg = sum(1 / log2(rank + 1) for rank, matched in enumerate(matches, 1) if matched)
    return {"hit": int(bool(count)), "recall": count / len(known), "precision": count / k,
            "mrr": next((1 / rank for rank, matched in enumerate(matches, 1) if matched), 0.0),
            "ndcg": dcg / ideal, "known_relevant_retrieved": count,
            "unjudged_retrieved": len(matches) - count}


def metric_row(observation: dict, entry: dict, members: set[str]) -> dict:
    job = observation["job"]
    scopes = answerability(entry)
    groups = usable_groups(entry, members)
    result = {key: job[key] for key in ("question_id", "question_version", "partition", "strategy",
                                       "configuration", "corpus")}
    kinds = {len(group) > 1 for group in groups}
    composition = ("mixed_alternatives" if len(kinds) == 2 else "joint_required" if True in kinds
                   else "single_item_sufficient" if groups else "no_complete_annotated_group")
    result.update({"domain": entry["facets"]["domain"], "category": entry["facets"]["category"],
                   "difficulty": entry["facets"]["difficulty"], "evidence_composition": composition,
                   "answerability": scopes, "eligible_groups": len(groups),
                   "retrieved_count": len(observation["ranked"]), "error": observation["error"],
                   "empty_result": observation["empty_result"], "metrics": {},
                   "backend_calls": observation["calls"]["dense"] + observation["calls"]["bm25"],
                   "retrieval_wall_ms": observation["timings_ns"]["retrieval_wall_ns"] / 1e6})
    if observation["error"]:
        result["evaluation_status"] = "retrieval_error"
        return result
    if scopes != "fully_answerable":
        result["evaluation_status"] = "descriptive_only"
        known = {item["chunk_id"] for group in groups for item in group}
        result["descriptive"] = {"known_canonical_hits": sum(row["chunk_id"] in known for row in observation["ranked"]),
                                 "retrieved_documents": len({row["document_id"] for row in observation["ranked"]})}
        return result
    if not groups:
        result["evaluation_status"] = "annotated_evidence_missing_from_corpus"
        return result
    result["evaluation_status"] = "scored"
    known = {item["chunk_id"] for group in groups for item in group}
    known_documents = {item["document_id"] for group in groups for item in group}
    result["known_canonical_chunks"] = len(known)
    result["canonical_scope"] = "single_gold" if len(known) == 1 else "multiple_gold"
    for k in CUTOFFS:
        if k > observation["requested_depth"]:
            break
        top = observation["ranked"][:k]
        chunk_ids = [row["chunk_id"] for row in top]
        chunk_set = set(chunk_ids)
        document_ids = list(dict.fromkeys(row["document_id"] for row in top))
        canonical_cover = [sum(item["chunk_id"] in chunk_set for item in group) / len(group) for group in groups]
        overlap = [[span_fraction(item, top) for item in group] for group in groups]
        result["metrics"][str(k)] = {
            "chunk": conventional(chunk_ids, known, k),
            "document": conventional(document_ids, known_documents, k),
            "canonical_group_fraction": max(canonical_cover),
            "canonical_complete_group": int(1 in canonical_cover),
            "span_group_fraction": max(mean(group) for group in overlap),
            "span_complete_group": int(any(all(fraction == 1 for fraction in group) for group in overlap)),
            "span_any_support": int(any(any(fraction > 0 for fraction in group) for group in overlap)),
        }
    return result


def routing_supervision(entry: dict, methods: dict) -> dict | None:
    if set(methods) != set(STRATEGIES):
        raise ValueError("Routing supervision requires each original strategy")
    if any(row["evaluation_status"] != "scored" or row["configuration"] != "independent-top5"
           or row["partition"] not in {"train", "validation"} for row in methods.values()):
        return None
    outcomes = {}
    for method in STRATEGIES:
        row = methods[method]
        metric = row["metrics"]["5"]
        quality = metric["chunk"]["mrr"]
        complete = metric["span_complete_group"]
        fraction = metric["span_group_fraction"]
        wall = row["retrieval_wall_ms"]
        calls = row["backend_calls"]
        utility = (UTILITY["mrr"] * quality + UTILITY["complete_group"] * complete
                   + UTILITY["span_fraction"] * fraction - UTILITY["latency_per_100_ms"] * wall / 100
                   - UTILITY["backend_call"] * calls)
        outcomes[method] = {"reciprocal_rank": quality, "complete_group": complete, "partial_coverage": fraction,
                            "retrieval_ms": wall, "backend_calls": calls, "utility": utility}
    all_miss = not any(item["partial_coverage"] > 0 or item["reciprocal_rank"] > 0 for item in outcomes.values())
    objectives = {
        "reciprocal_rank": lambda row: (row["reciprocal_rank"],),
        "complete_evidence": lambda row: (row["complete_group"],),
        "quality_first": lambda row: (row["complete_group"], row["partial_coverage"], row["reciprocal_rank"],
                                      -row["backend_calls"], -round(row["retrieval_ms"])),
        "quality_cost_utility": lambda row: (row["utility"],),
    }
    labels = {}
    for name, score in objectives.items():
        values = {method: score(item) for method, item in outcomes.items()}
        best = max(values.values())
        preferred = [] if all_miss else [method for method in STRATEGIES if all(
            abs(a - b) <= TOLERANCE for a, b in zip(values[method], best, strict=True))]
        labels[name] = {"preferred_strategies": preferred, "label": preferred[0] if preferred else None,
                        "tied": len(preferred) > 1}
    best_utility = max(row["utility"] for row in outcomes.values())
    first = methods[STRATEGIES[0]]
    return {"question_id": first["question_id"], "question_version": first["question_version"],
            "partition": first["partition"], "configuration": first["configuration"],
            "feature_schema": FEATURE_SCHEMA, "feature_names": FEATURE_NAMES,
            "features": extract_query_features(entry["record"]["question"]).values,
            "per_strategy": outcomes, "all_strategy_miss": all_miss, "objectives": labels,
            "utility_regret": {method: None if all_miss else best_utility - item["utility"]
                               for method, item in outcomes.items()}}


def describe(values: list[float]) -> dict:
    return {"n": len(values), "mean": mean(values) if values else None, "median": median(values) if values else None,
            "sample_sd": stdev(values) if len(values) > 1 else None,
            "p95": quantiles(values, n=100, method="inclusive")[94] if len(values) > 1 else values[0] if values else None,
            "min": min(values) if values else None, "max": max(values) if values else None}


def paired_difference(left: dict, right: dict, groups: dict, *, seed: int = 42044,
                      resamples: int = 1000, min_groups: int = 10) -> dict:
    if resamples < 2 or min_groups < 2 or set(left) != set(right) or not set(left) <= groups.keys():
        raise ValueError("Paired statistics require aligned observations and group IDs")
    paired = {qid: left[qid] - right[qid] for qid in sorted(left)}
    grouped = defaultdict(list)
    for qid, value in paired.items():
        grouped[groups[qid]].append(value)
    n_group = len(grouped)
    values = list(paired.values())
    ci = None
    if n_group >= min_groups:
        rng = Random(seed)
        blocks = list(grouped.values())
        estimates = sorted(mean(value for block in rng.choices(blocks, k=n_group) for value in block)
                           for _ in range(resamples))
        limits = quantiles(estimates, n=40, method="inclusive")
        ci = [limits[0], limits[-1]]
    return {"queries": len(paired), "groups": n_group, "mean_difference": mean(values) if values else None,
            "wins": sum(value > TOLERANCE for value in values),
            "ties": sum(abs(value) <= TOLERANCE for value in values),
            "losses": sum(value < -TOLERANCE for value in values),
            "bootstrap_95_ci": ci, "seed": seed, "resamples": resamples,
            "minimum_groups": min_groups}
