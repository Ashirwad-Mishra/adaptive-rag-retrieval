"""Training-locked offline replay of Phase 4F.2 contexts and backend operations."""

from collections import Counter, defaultdict
from statistics import mean
from time import perf_counter_ns

from app.adaptive.query_routing import Strategy
from app.evaluation.escalation_study_metrics import gold_groups, span_cover
from app.evaluation.escalation_study_runtime import context_span
from app.evaluation.exploratory_metrics import describe, paired_difference
from app.generation.structured import estimate_tokens
from app.rag.context_policies_v2 import ORIGINAL, PACKERS, context_signature, pack, saturated_persistence
from app.rag.evidence_context import ContextLimits
from app.rag.query_routed import Evidence, Hit

LIMITS = ContextLimits()
SELECTION = (
    "Maximize complete group coverage on the 138 eligible training cases.",
    "Then maximize mean best-group annotated span fraction, then minimize mean serialized characters.",
    "Exact ties use the declared packer order. Validation observes original and the locked winner once.",
)


def reconstruct(observation: dict, documents: dict) -> list:
    # Archived deeper rankings do not contain score values. All alternatives
    # get the same score=null representation, and original parity is audited.
    return [Evidence(Strategy(round_["plan"]["strategy"]), tuple(
        Hit(documents[hit["chunk_id"]], None) for hit in round_["ranked"])) for round_ in observation["rounds"]]


def score_context(context, groups: list) -> dict:
    spans = [context_span(item) for item in context.items]
    return span_cover(groups, spans)


def replay_profile(profile: str, ranks: list, raw: list, groups: list) -> dict:
    old = None
    output = []
    saturation_after = None
    exact_repeat_after = None
    for i, observed in enumerate(raw):
        start = perf_counter_ns()
        current = pack(profile, ranks[:i + 1], LIMITS, old)
        elapsed = perf_counter_ns() - start
        if old is not None and context_signature(old) == context_signature(current) and exact_repeat_after is None:
            exact_repeat_after = i
        if saturated_persistence(profile, current, LIMITS) and saturation_after is None:
            saturation_after = i
        output.append({"round": i, "coverage": score_context(current, groups), "pack_ns": elapsed,
                       "characters": len(current.payload), "estimated_tokens": estimate_tokens(current.payload),
                       "items": len(current.items), "ids": list(current.supplied_ids),
                       "losses": dict(Counter(item.reason for item in current.exclusions)),
                       "lost_previous_ids": sorted(set(old.supplied_ids) - set(current.supplied_ids)) if old else [],
                       "archived_ids_match": list(current.supplied_ids) == [row["evidence_id"] for row in observed["supplied"]]})
        old = current
    # Do not claim any spend avoided by already-observed repeated context after the final retrieval.
    stops = [i for i in (saturation_after, exact_repeat_after) if i is not None]
    stop = min(stops) if stops else len(raw) - 1
    later = output[stop + 1:]
    same_context_every_later = all(entry["ids"] == output[stop]["ids"] for entry in later)
    # Repeated payload alone cannot prove a different, deeper plan would yield the same context.
    provable = saturation_after is not None and stop == saturation_after and same_context_every_later
    return {"profile": profile, "rounds": output, "earliest_payload_repeat_after_round": exact_repeat_after,
            "earliest_saturation_round": saturation_after, "full_path_calls": sum(r["new_backend_calls"] for r in raw),
            "provably_avoidable_calls": sum(r["new_backend_calls"] for r in raw[stop + 1:]) if provable else 0,
            "saturating_prefix_equivalent_on_recorded_path": provable,
            "original_cached_operations": sum(r["cache_hits"] for r in raw)}


def explain_losses(observation: dict, ranks: list, groups: list) -> list:
    result = []
    previous = None
    all_retrieved = []
    for i, recorded in enumerate(observation["rounds"]):
        all_retrieved += recorded["ranked"]
        supplied = span_cover(groups, recorded["supplied"])
        pool = span_cover(groups, all_retrieved)
        if pool["complete"] and not supplied["complete"]:
            relaxations = {
                "items_only": ContextLimits(1000, LIMITS.max_characters),
                "characters_only": ContextLimits(LIMITS.max_items, 1_000_000),
                "both_limits": ContextLimits(1000, 1_000_000),
            }
            counterfactual = {name: score_context(pack(ORIGINAL, ranks[:i + 1], limits), groups)
                              for name, limits in relaxations.items()}
            blocked = [row for row in recorded["packing_exclusions"] if row["reason"] != "duplicate"]
            active = set(row["chunk_id"] for row in recorded["supplied"])
            lost = sorted(set(row["chunk_id"] for row in previous["supplied"]) - active) if previous else []
            result.append({"question_id": observation["question_id"], "partition": observation["partition"],
                           "round": i, "final_round": i == len(observation["rounds"]) - 1,
                           "archived_items": len(recorded["supplied"]), "archived_characters": recorded["context_characters"],
                           "archived_exclusion_reasons": dict(Counter(row["reason"] for row in recorded["packing_exclusions"])),
                           "old_chunks_displaced": lost, "previously_complete": bool(previous and
                               span_cover(groups, previous["supplied"])["complete"]),
                           "counterfactual_coverage": counterfactual, "blocking_exclusions": blocked})
        previous = recorded
    return result


def summarize(rows: list, profile: str, partition: str) -> dict:
    last = [row["rounds"][-1] for row in rows]
    measurements = [stage["pack_ns"] / 1e6 for row in rows for stage in row["rounds"]]
    return {"profile": profile, "partition": partition, "n": len(rows),
            "complete_count": sum(row["coverage"]["complete"] for row in last),
            "mean_complete": mean(row["coverage"]["complete"] for row in last),
            "mean_fraction": mean(row["coverage"]["fraction"] for row in last),
            "mean_context_items": mean(row["items"] for row in last),
            "mean_context_characters": mean(row["characters"] for row in last),
            "mean_context_estimated_tokens": mean(row["estimated_tokens"] for row in last),
            "pack_wall_ms": describe(measurements), "backend_calls_in_recorded_path": sum(
                row["full_path_calls"] for row in rows),
            "provably_avoidable_backend_calls": sum(row["provably_avoidable_calls"] for row in rows),
            "exact_payload_repeat_requests": sum(row["earliest_payload_repeat_after_round"] is not None for row in rows),
            "archived_context_order_matches": sum(sum(stage["archived_ids_match"] for stage in row["rounds"]) for row in rows)}


def evaluate_packing(traces: list, inputs, documents: dict, lock_selection) -> tuple[list, list, list, dict]:
    eligible = {part: {row["question_id"] for row in inputs.records(part)} for part in ("train", "validation")}
    observed = {part: [row for row in traces if row["partition"] == part and row["question_id"] in eligible[part]
                       and row["policy"] == "ridge_unconditional" and not row["warmup"]]
                for part in eligible}
    if any(len(observed[part]) != len(eligible[part]) for part in eligible):
        raise ValueError("Packing replay population differs")
    all_rows, summaries, losses = [], [], []
    winner = None
    for part in ("train", "validation"):
        profiles = PACKERS if part == "train" else tuple(dict.fromkeys((ORIGINAL, winner)))
        grouped = defaultdict(list)
        for row in observed[part]:
            qid = row["question_id"]
            groups = gold_groups(inputs.entries[qid])
            ranks = reconstruct(row, documents)
            losses.extend(explain_losses(row, ranks, groups))
            for name in profiles:
                result = {"question_id": qid, "question_version": row["question_version"], "partition": part,
                          **replay_profile(name, ranks, row["rounds"], groups)}
                grouped[name].append(result)
                all_rows.append(result)
        measures = [summarize(grouped[name], name, part) for name in profiles]
        summaries.extend(measures)
        if part == "train":
            winner = max(measures, key=lambda x: (x["mean_complete"], x["mean_fraction"],
                                                 -x["mean_context_characters"]))["profile"]
            lock_selection({"selected_profile": winner, "rule": SELECTION, "training_summaries": measures,
                            "validation_selected_using_outcomes": False})
    baseline, alternative = {}, {}
    for row in all_rows:
        if row["partition"] == "validation":
            if row["profile"] == ORIGINAL:
                baseline[row["question_id"]] = row["rounds"][-1]["coverage"]["complete"]
            if row["profile"] == winner:
                alternative[row["question_id"]] = row["rounds"][-1]["coverage"]["complete"]
    validation = paired_difference(alternative, baseline, inputs.groups)
    return all_rows, summaries, losses, {"winner": winner, "validation_delta": validation}
