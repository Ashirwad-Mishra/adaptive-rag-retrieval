"""Descriptive dense/fusion associations and matched quality-cost frontiers."""

from collections import Counter, defaultdict
import re
from statistics import mean, median

from app.adaptive.query_features import FEATURE_NAMES
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.router_training_data import PRIMARY

TERM = re.compile(r"[^\W_]+")
TITLECASE = re.compile(r"\b[A-Z][a-z]+(?:[- ][A-Z][a-z]+)?\b")


def dense_fusion(inputs, live_metadata: dict) -> tuple[list, list]:
    primary = {(obs["job"]["question_id"], obs["job"]["strategy"]): [hit["chunk_id"] for hit in obs["ranked"]]
               for obs in inputs.observations if obs["job"]["corpus"] == 50 and obs["job"]["purpose"] == "ranking"
               and obs["job"]["configuration"] == PRIMARY}
    tokens = live_metadata["query_tokens"]
    token_limit = live_metadata["embedding_model"]["max_sequence_tokens_including_special_tokens"]
    records = []
    for qid, example in inputs.examples.items():
        row = inputs.entries[qid]
        query = row["record"]["question"]
        details = row["details"]["evidence"].values()
        groups = row["record"]["gold_evidence_groups"]
        reference = " ".join(item["quote"] for group in groups for item in group["items"])
        query_terms, reference_terms = set(TERM.findall(query.casefold())), set(TERM.findall(reference.casefold()))
        overlap = len(query_terms & reference_terms) / len(query_terms)
        feature = dict(zip(FEATURE_NAMES, example["features"], strict=True))
        method = {name: example["per_strategy"][name]["reciprocal_rank"] for name in STRATEGIES}
        flags = {
            "explicit_technical_orthography": bool(feature["technical_token_count"]),
            "acronym_present": bool(feature["acronym_count"]),
            "entity_surface_proxy": bool(TITLECASE.search(query.partition(" ")[2])),
            "low_gold_lexical_overlap_proxy": overlap < 0.25,
            "numeric_expression": bool(feature["numeric_expression_count"]),
            "query_length": "under_15" if feature["token_count"] < 15 else
                            "15_to_29" if feature["token_count"] < 30 else "30_plus",
            "query_above_embedding_limit": tokens[qid] > token_limit,
            "annotated_span_partially_truncated": any(item.get("evidence_token_status") != "fully_retained"
                                                       for item in details),
            "annotated_chunk_over_token_limit": any(item.get("chunk_exceeds_limit") for item in details),
            "multi_evidence": any(len(group["items"]) > 1 for group in groups),
            "strong_bm25": method["bm25"] >= 0.5,
        }
        lexical = primary[qid, "bm25"]
        fusion = primary[qid, "hybrid"]
        dense = primary[qid, "dense"]
        shared = set(lexical) & set(fusion)
        records.append({"question_id": qid, "question_version": row["question_version"], "partition": example["partition"],
                        "domain": row["facets"]["domain"], "category": row["facets"]["category"],
                        "difficulty": row["facets"]["difficulty"], "query_embedding_tokens": tokens[qid],
                        "query_gold_lexical_overlap": overlap, **flags,
                        **{"mrr5_" + key: value for key, value in method.items()},
                        "bm25_top1_retained_by_hybrid": lexical[0] in fusion,
                        "bm25_hybrid_top5_shared": len(shared),
                        "dense_hybrid_top5_shared": len(set(dense) & set(fusion)),
                        "shared_chunk_rank_changes": {key: fusion.index(key) - lexical.index(key) for key in sorted(shared)},
                        "hybrid_minus_bm25_rr": method["hybrid"] - method["bm25"],
                        "dense_minus_bm25_rr": method["dense"] - method["bm25"]})
    output = []
    for partition in ("train", "validation", "combined"):
        allowed = [row for row in records if partition in (row["partition"], "combined")]
        for flag in (*flags, "domain", "category", "difficulty"):
            for value in sorted({row[flag] for row in allowed}):
                group = [row for row in allowed if row[flag] == value]
                signs = Counter("improved" if row["hybrid_minus_bm25_rr"] > 0 else
                                "degraded" if row["hybrid_minus_bm25_rr"] < 0 else "unchanged" for row in group)
                output.append({"population": partition, "factor": flag, "level": value, "n": len(group),
                               **{"mrr5_" + name: mean(row["mrr5_" + name] for row in group) for name in STRATEGIES},
                               "mean_query_gold_lexical_overlap": mean(row["query_gold_lexical_overlap"] for row in group),
                               "mean_bm25_hybrid_top5_shared": mean(row["bm25_hybrid_top5_shared"] for row in group),
                               "hybrid_wins_vs_bm25": signs["improved"], "hybrid_ties_vs_bm25": signs["unchanged"],
                               "hybrid_losses_vs_bm25": signs["degraded"]})
    return records, output


def dominates(left: dict, right: dict) -> bool:
    dimensions = ("mrr5", "complete_group5", "minus_backend_calls", "minus_median_initial_ms")
    vector_a = [left[key] for key in dimensions]
    vector_b = [right[key] for key in dimensions]
    return (all(a >= b - 1e-9 for a, b in zip(vector_a, vector_b, strict=True))
            and any(a > b + 1e-9 for a, b in zip(vector_a, vector_b, strict=True)))


def pareto(live: list[dict], predictions: dict) -> list[dict]:
    groups = defaultdict(list)
    for row in live:
        if row["repetition"] >= 0:
            for scope in ("combined", row["partition"]):
                groups[scope, row["model"]].append(row)
    result = []
    for (population, model), selected in sorted(groups.items()):
        ids = {row["question_id"] for row in selected}
        replay = {row["question_id"]: row for row in predictions[model] if row["question_id"] in ids}
        if set(replay) != ids or any(replay[row["question_id"]]["selected"] != row["strategy"] for row in selected):
            raise ValueError("Live action changes relative to saved-ranking replay")
        for field in ("mrr5", "complete_group5"):
            if not all(field in row["quality"] for row in replay.values()):
                raise ValueError("Live comparison has missing matched endpoint")
        latency = median(row["timings_ns"]["total_ns"] / 1e6 for row in selected)
        calls = mean(row["dense_calls"] + row["bm25_calls"] for row in selected)
        result.append({"population": population, "model": model, "n_queries": len(ids),
                       "measurements": len(selected), "mrr5": mean(row["quality"]["mrr5"] for row in replay.values()),
                       "complete_group5": mean(row["quality"]["complete_group5"] for row in replay.values()),
                       "backend_calls": calls, "median_initial_ms": latency,
                       "minus_backend_calls": -calls, "minus_median_initial_ms": -latency})
    for row in result:
        row["dominated_by"] = ";".join(other["model"] for other in result if other["population"] == row["population"]
                                     and dominates(other, row))
        row["pareto"] = not bool(row["dominated_by"])
    return result
