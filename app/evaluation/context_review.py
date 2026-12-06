"""Prepare probability-sampled, deduplicated context review without human labels."""

from collections import defaultdict
from hashlib import sha256
from random import Random

from app.adaptive.query_routing import Strategy
from app.benchmark_data.identifiers import fingerprint
from app.evaluation.exploratory_metrics import span_fraction, usable_groups
from app.rag.evidence_context import ContextLimits, build_context
from app.rag.query_routed import Evidence, Hit

CONTEXT_SCHEMA = "exploratory-context-review-v1"
SAMPLE_SEED = 42045
PRIORITIES = ("coverage_disagreement_or_unresolved", "joint_evidence", "other")


def review_contexts(observations: list[dict], entries: dict, documents: dict, metrics: dict) -> list[dict]:
    unique = {}
    disagreement = defaultdict(set)
    for row in metrics.values():
        if row["metrics"]:
            disagreement[row["question_id"]].add(row["metrics"]["5"]["span_complete_group"])
    for observation in observations:
        job = observation["job"]
        if (job["purpose"], job["corpus"], job["configuration"]) != ("ranking", 50, "independent-top5"):
            continue
        if observation["error"] or job["partition"] not in {"train", "validation"}:
            continue
        qid = job["question_id"]
        entry = entries[qid]
        retrieved = Evidence(Strategy(job["strategy"]), tuple(
            Hit(documents[hit["chunk_id"]], hit["score"]) for hit in observation["ranked"]))
        context = build_context((retrieved,), ContextLimits())
        identifier = fingerprint([CONTEXT_SCHEMA, qid, job["question_version"], context.supplied_ids])
        scores = metrics[qid, job["strategy"]]
        auto_complete = scores["metrics"].get("5", {}).get("span_complete_group")
        groups = usable_groups(entry, documents.keys())
        supplied_rows = [documents[item.source.chunk_id].metadata for item in context.items]
        supplied_complete = (any(all(span_fraction(item, supplied_rows) == 1 for item in group)
                                 for group in groups) if auto_complete is not None else None)
        payload_hash = sha256(context.payload.encode()).hexdigest()
        priority = "other"
        if (len(disagreement[qid]) > 1 or not supplied_complete or context.truncated
                or entry["facets"]["answerability_detail"] != "fully_answerable"):
            priority = PRIORITIES[0]
        elif any(len(group["items"]) > 1 for group in entry["record"]["gold_evidence_groups"]):
            priority = PRIORITIES[1]
        if identifier not in unique:
            unique[identifier] = {
                "context_id": identifier, "context_schema": CONTEXT_SCHEMA, "question_id": qid,
                "question_version": job["question_version"], "partition": job["partition"],
                "domain": entry["facets"]["domain"], "priority": priority, "query": entry["record"]["question"],
                "supplied_ids": context.supplied_ids, "representative_payload": context.payload,
                "representative_payload_sha256": payload_hash,
                "variants": [],
            }
        unique[identifier]["variants"].append({
            "observation": observation["job_id"], "strategy": job["strategy"],
            "payload_sha256": payload_hash, "automated_retrieved_group_complete": auto_complete,
            "automated_supplied_group_complete": supplied_complete,
            "supplied_context_truncated": context.truncated,
        })
    return sorted(unique.values(), key=lambda row: row["context_id"])


def sample_review(pool: list[dict], *, representative_n: int = 20, supplemental_n: int = 10) -> tuple[list, dict]:
    indexes = {row["context_id"]: row for row in pool}
    if len(indexes) != len(pool) or representative_n < 0 or supplemental_n < 0:
        raise ValueError("Review sample requires a deduplicated pool and valid sample sizes")
    if any(row["partition"] not in {"train", "validation"} or row["priority"] not in PRIORITIES for row in pool):
        raise ValueError("Review sample contains held-out queries or unknown strata")
    base_size = min(representative_n, len(pool))
    global_sample = set(Random(SAMPLE_SEED).sample(sorted(indexes), base_size))
    strata = {}
    supplements = set()
    for idx, label in enumerate(PRIORITIES, 1):
        ids = sorted(qid for qid, row in indexes.items() if row["priority"] == label)
        take = min(len(ids), supplemental_n) if label != "other" else 0
        supplements.update(Random(SAMPLE_SEED + idx).sample(ids, take))
        strata[label] = {"population": len(ids), "draw_size": take}
    sampled = []
    for cid in sorted(global_sample | supplements):
        source = indexes[cid]
        counts = strata[source["priority"]]
        stratum_p = counts["draw_size"] / counts["population"]
        probability = 1 - (1 - base_size / len(pool)) * (1 - stratum_p)
        sampled.append({**source, "representative_draw": cid in global_sample,
                        "supplemental_draw": cid in supplements, "inclusion_probability": probability})
    return sampled, {"schema": CONTEXT_SCHEMA, "pool_size": len(pool), "representative_draw_size": base_size,
                     "unique_sample_size": len(sampled), "seed": SAMPLE_SEED, "strata": strata,
                     "judgments_populated": 0}
