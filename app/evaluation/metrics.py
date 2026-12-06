"""Binary ranked retrieval metrics with explicit eligibility and rank positions."""

from collections import Counter
from collections.abc import Iterable, Sequence
from math import log2
from statistics import mean

CUTOFFS = (1, 5)


def relevance_status(question: dict) -> str:
    """Distinguish absent chunk judgments from an explicitly empty gold set."""
    if question.get("relevant_chunks") is None:
        return "missing_annotations"
    chunks = question["relevant_chunks"]
    if not isinstance(chunks, list) or any(
        not isinstance(chunk, str) or not chunk for chunk in chunks
    ):
        raise ValueError("relevant_chunks must be a list of nonempty chunk IDs")
    return "eligible" if chunks else "empty_relevance"


def retrieval_metrics(
    ranking: Sequence[str | None], gold: Iterable[str], k: int
) -> dict[str, float]:
    """Credit the first occurrence of each gold ID at its original rank."""
    if k < 1:
        raise ValueError("k must be positive")
    relevant = set(gold)
    if not relevant:
        raise ValueError("Retrieval metrics require a nonempty gold set")
    hits = []
    for rank, chunk_id in enumerate(ranking[:k], start=1):
        if chunk_id in relevant and chunk_id not in ranking[:rank - 1]:
            hits.append(rank)
    dcg = sum(1 / log2(rank + 1) for rank in hits)
    ideal_dcg = sum(1 / log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return {
        f"hit@{k}": float(bool(hits)),
        f"recall@{k}": len(hits) / len(relevant),
        f"precision@{k}": len(hits) / k,
        f"rr@{k}": 1 / hits[0] if hits else 0.0,
        f"dcg@{k}": float(dcg),
        f"ndcg@{k}": dcg / ideal_dcg,
    }


def score_ranking(sources: Sequence[dict], question: dict) -> dict[str, float] | None:
    if relevance_status(question) != "eligible":
        return None
    ranking = [source.get("chunk_id") for source in sources]
    gold = question["relevant_chunks"]
    metrics = {}
    for k in CUTOFFS:
        metrics.update(retrieval_metrics(ranking, gold, k))
    return metrics


def macro_average(scores: Sequence[dict[str, float]]) -> dict[str, float]:
    """Macro-average eligible query results, naming mean RR as MRR."""
    if not scores:
        return {}
    return {
        key.replace("rr@", "mrr@") if key.startswith("rr@") else key:
        mean(row[key] for row in scores)
        for key in scores[0]
    }


def denominators(statuses: Iterable[str]) -> dict[str, int]:
    counts = Counter(statuses)
    return {
        "total": sum(counts.values()),
        "eligible": counts["eligible"],
        "missing_annotations": counts["missing_annotations"],
        "empty_relevance": counts["empty_relevance"],
    }
