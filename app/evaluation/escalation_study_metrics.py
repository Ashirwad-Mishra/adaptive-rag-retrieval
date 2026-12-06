"""Offline evidence analysis of already completed runtime traces."""

from collections import Counter, defaultdict
from statistics import mean, median

from app.benchmark_data.annotation import answerability
from app.evaluation.exploratory_metrics import conventional, describe, paired_difference, span_fraction
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_validation import preferred_scores, utility_value

ORACLE = "offline_coverage_oracle"


def gold_groups(entry: dict) -> list[list[dict]]:
    return [group["items"] for group in entry["record"]["gold_evidence_groups"] if group["items"]]


def span_cover(groups: list, evidence: list[dict]) -> dict:
    coverage = [[span_fraction(item, evidence) for item in group] for group in groups]
    fraction = max((mean(group) for group in coverage), default=0.0)
    return {"fraction": fraction, "complete": int(fraction == 1), "any_span": int(fraction > 0)}


def ordered_union(rows: list[dict], newer: list[dict]) -> list[dict]:
    # A repeated chunk has one canonical location, including across search depths.
    return list({row["chunk_id"]: row for row in (*rows, *newer)}.values())


def new_attribution(groups: list, supplied: list, previous: list, seen: set, rounds: list) -> dict:
    novel = [row for row in supplied if row["chunk_id"] not in seen]
    increments = {}
    for passage in novel:
        support = any(span_fraction(item, previous + [passage]) > span_fraction(item, previous)
                      for group in groups for item in group)
        if not support:
            continue
        origin = rounds[passage["retrieval_round"]]
        chunk = passage["chunk_id"]
        member = [backend for backend, ids in origin["backend_candidate_ids"].items() if chunk in ids]
        if not member:
            raise ValueError("Selected evidence cannot be attributed to a real candidate backend")
        increments[chunk] = {"strategy": origin["plan"]["strategy"], "member_backends": member,
                             "origin_round": passage["retrieval_round"]}
    return {"new_supplied_chunks": len(novel), "annotated_new_chunks": increments,
            "new_dense_candidates": sum("dense" in entry["member_backends"] for entry in increments.values()),
            "new_bm25_candidates": sum("bm25" in entry["member_backends"] for entry in increments.values()),
            "new_dense_exclusive": sum(set(entry["member_backends"]) == {"dense"} for entry in increments.values()),
            "new_bm25_exclusive": sum(set(entry["member_backends"]) == {"bm25"} for entry in increments.values()),
            "new_hybrid_output": sum(entry["strategy"] == "hybrid" for entry in increments.values())}


def score_request(row: dict, entry: dict) -> dict:
    scope = answerability(entry)
    groups = gold_groups(entry)
    scored = scope == "fully_answerable" and bool(groups)
    known = {item["chunk_id"] for group in groups for item in group}
    rounds = []
    seen = set()
    previous = []
    cumulative = []
    calls = 0
    cached = 0
    for recorded in row["rounds"]:
        actual = recorded["ranked"]
        supplied = recorded["supplied"]
        cumulative = ordered_union(cumulative, actual)
        native = recorded["plan"]["cutoff"]
        calls += recorded["new_backend_calls"]
        cached += recorded["cache_hits"]
        record = {"index": recorded["round"], "strategy": recorded["plan"]["strategy"], "native_depth": native,
                  "candidate_dense_k": recorded["plan"]["dense_k"], "candidate_bm25_k": recorded["plan"]["bm25_k"],
                  "packing_exclusion_count": len(recorded["packing_exclusions"]),
                  "context_truncated": recorded["context_truncated"], "context_size": len(supplied),
                  "context_characters": recorded["context_characters"], "context_tokens": recorded["estimated_context_tokens"],
                  "calls": recorded["new_backend_calls"], "cached": recorded["cache_hits"],
                  "cumulative_calls": calls, "cumulative_cache_hits": cached,
                  "budget_exclusions": sum(item["reason"] in {"item_limit", "character_limit"}
                                           for item in recorded["packing_exclusions"]),
                  "dense_attempts": sum(op["component"] == "dense" and not op["cache_reused"]
                                        for op in recorded["operations"]),
                  "bm25_attempts": sum(op["component"] == "bm25" and not op["cache_reused"]
                                       for op in recorded["operations"])}
        if scored:
            raw_ids = [item["chunk_id"] for item in actual]
            supplied_ids = [item["chunk_id"] for item in supplied]
            raw_coverage = span_cover(groups, cumulative)
            supplied_coverage = span_cover(groups, supplied)
            record.update({"native_metrics": conventional(raw_ids, known, native),
                           "ranked_hit5_prefix": conventional(raw_ids, known, 5)["hit"],
                           "supplied_hit5_prefix": conventional(supplied_ids, known, 5)["hit"],
                           "all_retrieved_coverage": raw_coverage, "supplied_coverage": supplied_coverage,
                           "packing_lost_complete": int(raw_coverage["complete"] and not supplied_coverage["complete"]),
                           "packing_fraction_loss": raw_coverage["fraction"] - supplied_coverage["fraction"]})
        record.update(new_attribution(groups if scored else [], supplied, previous, seen, row["rounds"]))
        seen.update(item["chunk_id"] for item in supplied)
        previous = supplied
        rounds.append(record)
    trace = row["trace"]
    initial = rounds[0] if rounds else None
    return {**{key: row[key] for key in ("question_id", "question_version", "partition", "policy", "warmup")},
            "answerability": scope, "coverage_eligible": scored and bool(rounds),
            "rounds": rounds, "stop_reason": trace["retrieval_stop_reason"], "errors": trace["errors"],
            "timings_ns": trace["timing"], "escalation_attempt_wall_ns": sum(row["escalation_wall_ns_by_attempt"]),
            "initial_bm25_evidence_miss": bool(scored and initial and initial["strategy"] == "bm25"
                                               and not initial["supplied_coverage"]["any_span"]
                                               and not initial["supplied_hit5_prefix"])}


def offline_oracle(scored: dict) -> dict | None:
    """An upper bound on group coverage over one already executed path, never a runtime policy."""
    if not scored["coverage_eligible"]:
        return None
    rounds = scored["rounds"]
    selected = max(range(len(rounds)), key=lambda index: (rounds[index]["supplied_coverage"]["complete"],
                   rounds[index]["supplied_coverage"]["fraction"], -rounds[index]["cumulative_calls"], -index))
    return {**scored, "policy": ORACLE, "rounds": rounds[:selected + 1], "stop_reason": "offline_optimal_prefix",
            "timings_ns": None, "escalation_attempt_wall_ns": None,
            "errors": [], "oracle_horizon": len(rounds), "oracle_prefix": selected}


def policy_results(scored: list[dict]) -> tuple[list, list, list]:
    by_policy = defaultdict(list)
    for row in scored:
        if not row["warmup"]:
            for population in ("combined", row["partition"]):
                by_policy[population, row["policy"]].append(row)
    summaries, contributions, depths = [], [], []
    for (population, policy), rows in sorted(by_policy.items()):
        valid = [row for row in rows if row["coverage_eligible"]]
        primary = [row["rounds"][0] for row in valid]
        ends = [row["rounds"][-1] for row in valid]
        initial_miss = [row for row in valid if not row["rounds"][0]["supplied_coverage"]["complete"]]
        backend_misses = [row for row in valid if row["initial_bm25_evidence_miss"]]
        summary = {"population": population, "policy": policy, "requests": len(rows), "scored": len(valid),
                   "descriptive_only": sum(row["answerability"] != "fully_answerable" for row in rows),
                   "execution_errors": sum(bool(row["errors"]) for row in rows),
                   "initial_raw_hit5": mean(item["ranked_hit5_prefix"] for item in primary) if primary else None,
                   "final_raw_hit5_prefix": mean(item["ranked_hit5_prefix"] for item in ends) if ends else None,
                   "final_supplied_hit5_prefix": mean(item["supplied_hit5_prefix"] for item in ends) if ends else None,
                   "initial_complete": mean(item["supplied_coverage"]["complete"] for item in primary) if primary else None,
                   "final_complete": mean(item["supplied_coverage"]["complete"] for item in ends) if ends else None,
                   "final_partial_fraction": mean(item["supplied_coverage"]["fraction"] for item in ends) if ends else None,
                   "final_partial_only_rate": mean(bool(item["supplied_coverage"]["any_span"])
                                                    and not item["supplied_coverage"]["complete"]
                                                    for item in ends) if ends else None,
                   "escalated_scored": sum(len(row["rounds"]) > 1 for row in valid),
                   "escalation_rate_scored": mean(len(row["rounds"]) > 1 for row in valid) if valid else None,
                   "incomplete_initial_count": len(initial_miss),
                   "complete_recoveries": sum(row["rounds"][-1]["supplied_coverage"]["complete"] for row in initial_miss),
                   "initial_bm25_evidence_misses": len(backend_misses),
                   "bm25_misses_dense_exclusive_recovery": sum(any(item["new_dense_exclusive"] for item in row["rounds"][1:])
                                                               for row in backend_misses),
                   "no_evidence_rate": 1 - mean(item["supplied_coverage"]["any_span"] for item in ends) if ends else None,
                   "unresolved_rate": 1 - mean(item["supplied_coverage"]["complete"] for item in ends) if ends else None,
                   "mean_backend_calls": mean(item["cumulative_calls"] for item in ends) if ends else None,
                   "mean_cache_hits": mean(item["cumulative_cache_hits"] for item in ends) if ends else None,
                   "mean_context_size": mean(item["context_size"] for item in ends) if ends else None,
                   "mean_context_estimated_tokens": mean(item["context_tokens"] for item in ends) if ends else None,
                   "final_packing_lost_complete": sum(item["packing_lost_complete"] for item in ends)}
        summary["recovery_rate"] = summary["complete_recoveries"] / len(initial_miss) if initial_miss else None
        for field in ("total_ns", "retrieval_ns", "assessment_ns", "context_ns", "escalation_ns"):
            summary[f"median_{field.removesuffix('_ns')}_ms"] = describe(
                [row["timings_ns"][field] / 1e6 for row in valid if row["timings_ns"] is not None]
            )["median"]
        summary["median_escalation_policy_plus_search_wall_ms"] = describe([
            row["escalation_attempt_wall_ns"] / 1e6 for row in valid if row["escalation_attempt_wall_ns"] is not None
        ])["median"]
        summaries.append(summary)
        all_rounds = [(row, item) for row in valid for item in row["rounds"]]
        extra = [item for _, item in all_rounds if item["index"] > 0]
        initial_count = Counter(item["strategy"] for item in primary)
        extra_count = Counter(item["strategy"] for item in extra)
        contributions.append({"population": population, "policy": policy, "scored": len(valid),
                              **{"initial_" + method: initial_count[method] for method in STRATEGIES},
                              **{"escalation_" + method: extra_count[method] for method in STRATEGIES},
                              "dense_participation_rounds": sum(item["candidate_dense_k"] is not None
                                                               for _, item in all_rounds),
                              "dense_inside_hybrid_rounds": sum(item["strategy"] == "hybrid" for _, item in all_rounds),
                              "dense_only_rounds": sum(item["strategy"] == "dense" for _, item in all_rounds),
                              "dense_backend_attempts": sum(item["dense_attempts"] for _, item in all_rounds),
                              "bm25_backend_attempts": sum(item["bm25_attempts"] for _, item in all_rounds),
                              "new_chunk_dense_candidates": sum(item["new_dense_candidates"] for item in extra),
                              "new_chunk_bm25_candidates": sum(item["new_bm25_candidates"] for item in extra),
                              "new_chunk_dense_exclusive": sum(item["new_dense_exclusive"] for item in extra),
                              "new_chunk_bm25_exclusive": sum(item["new_bm25_exclusive"] for item in extra),
                              "new_chunk_hybrid_output": sum(item["new_hybrid_output"] for item in extra),
                              "calls_in_rounds_without_novel_supplied_chunks":
                              sum(item["calls"] for item in extra if not item["new_supplied_chunks"]),
                              "calls_in_rounds_without_annotated_coverage_gain": sum(
                                  item["calls"] for row, item in all_rounds if item["index"] > 0
                                  and item["supplied_coverage"]["fraction"]
                                  <= row["rounds"][item["index"] - 1]["supplied_coverage"]["fraction"]),
                              "cache_reused_operations": sum(item["cached"] for _, item in all_rounds),
                              "packing_budget_exclusions": sum(item["budget_exclusions"] for _, item in all_rounds)})
        bins = defaultdict(list)
        for _, item in all_rounds:
            bins[item["strategy"], item["native_depth"], item["candidate_dense_k"], item["candidate_bm25_k"]].append(item)
        for (strategy, k, dense_k, bm25_k), items in sorted(bins.items()):
            depths.append({"population": population, "policy": policy, "strategy": strategy, "native_depth": k,
                           "dense_candidates": dense_k, "bm25_candidates": bm25_k, "n": len(items),
                           "native_recall": mean(item["native_metrics"]["recall"] for item in items),
                           "native_mrr": mean(item["native_metrics"]["mrr"] for item in items),
                           "raw_hit5_prefix": mean(item["ranked_hit5_prefix"] for item in items)})
    return summaries, contributions, depths


def repeated_opportunities(inputs, observed: list, expected: set, repetitions: int) -> tuple[list, list, dict]:
    matched = defaultdict(dict)
    for row in observed:
        job = row["job"]
        if job["repetition"] < 0:
            continue
        if job["question_id"] not in expected or job["partition"] != "train" or row["error"]:
            raise ValueError("Targeted timing contains an unexpected or failed job")
        slot = matched[job["question_id"], job["strategy"]]
        if job["repetition"] in slot:
            raise ValueError("Repeated timing has duplicate job IDs")
        slot[job["repetition"]] = row["timings_ns"]["retrieval_wall_ns"] / 1e6
    table = []
    for qid in sorted(expected):
        costs = {method: matched[qid, method] for method in STRATEGIES}
        if any(set(values) != set(range(repetitions)) for values in costs.values()):
            raise ValueError("Dense opportunity replicate plan is incomplete")
        outcomes = inputs.examples[qid]["per_strategy"]
        live_ms = {method: median(values.values()) for method, values in costs.items()}
        recalculated = {method: utility_value(outcomes[method], latency=live_ms[method]) for method in STRATEGIES}
        table.append({"question_id": qid, "question_version": inputs.examples[qid]["question_version"],
                      "prior_preferred": ["dense"], "repeated_preferred": preferred_scores(recalculated),
                      "one_off_ms": {method: outcomes[method]["retrieval_ms"] for method in STRATEGIES},
                      "repeat_ms": {key: dict(sets) for key, sets in costs.items()},
                      "median_ms": live_ms, "median_cost_utility": recalculated,
                      "complete_group": {method: outcomes[method]["complete_group"] for method in STRATEGIES}})
    comparison = []
    for other in ("bm25", "hybrid"):
        left = {row["question_id"]: row["median_cost_utility"]["dense"] for row in table}
        right = {row["question_id"]: row["median_cost_utility"][other] for row in table}
        comparison.append({"comparison": "dense_minus_" + other, **paired_difference(left, right, inputs.groups)})
    counts = {"queries": len(table), "dense_still_unique": sum(row["repeated_preferred"] == ["dense"] for row in table),
              "dense_in_a_tie": sum("dense" in row["repeated_preferred"] and len(row["repeated_preferred"]) > 1
                                    for row in table),
              "preferred_set_distribution": dict(Counter("+".join(row["repeated_preferred"]) for row in table))}
    return table, comparison, counts
