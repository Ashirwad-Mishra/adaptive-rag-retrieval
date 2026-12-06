"""Optional deterministic context packers. No benchmark annotations enter this module."""

from collections import Counter
from dataclasses import asdict
from typing import Sequence

from app.rag.evidence_context import (
    ContextLimits, EvidenceContext, EvidenceItem, Exclusion, build_context, evidence_item, json_data, overlap,
)
from app.rag.query_routed import Evidence

ORIGINAL = "phase4bc-interleave-v1"
PRESERVE = "preserve-context-v2"
DIVERSE = "rank-diversity-v2"
STICKY = "sticky-diversity-v2"
PACKERS = (ORIGINAL, PRESERVE, DIVERSE, STICKY)


def contained(item: EvidenceItem, retained: EvidenceItem) -> bool:
    first, second = item.source, retained.source
    return (first.source_key == second.source_key and first.source_key[1] is not None
            and first.page is not None and first.start is not None and first.end is not None
            and second.start is not None and second.end is not None
            and second.start <= first.start and first.end <= second.end
            and item.text in retained.text)


def saturated_persistence(profile: str, previous: EvidenceContext, limits: ContextLimits) -> bool:
    """Only complete ordered preservation at the exact item limit proves a pre-call no-op."""
    return profile == PRESERVE and len(previous.items) == limits.max_items


def context_signature(context: EvidenceContext) -> str:
    """Exact provider-facing payload; changes in evidence order or metadata matter."""
    from hashlib import sha256

    return sha256(context.payload.encode("utf-8")).hexdigest()


def pack(
    profile: str, retrieved: Sequence[Evidence], limits: ContextLimits, previous: EvidenceContext | None = None,
) -> EvidenceContext:
    if profile == ORIGINAL:
        return build_context(retrieved, limits)
    if profile not in PACKERS:
        raise ValueError("Unknown context packing profile")
    raw = [evidence_item(hit, evidence.strategy, stage, rank)
           for stage, evidence in enumerate(retrieved) for rank, hit in enumerate(evidence.items, 1)]
    raw.sort(key=lambda item: (item.rank, item.retrieval_round))
    oldest = {}
    for item in sorted(raw, key=lambda item: (item.retrieval_round, item.rank)):
        oldest.setdefault(item.evidence_id, item)
    sticky = []
    if previous is not None and profile in {PRESERVE, STICKY}:
        ordered = previous.items if profile == PRESERVE else previous.items[:4]
        sticky = [item for item in ordered if item.evidence_id in oldest]
    sticky_keys = {item.evidence_id for item in sticky}
    original_occurrences = {(item.retrieval_round, item.rank) for item in sticky}
    remaining = [item for item in raw if (item.retrieval_round, item.rank) not in original_occurrences]
    kept, parts, excluded = [], [], []
    source_counts = Counter()
    size = 2

    def consider(item):
        nonlocal size
        source = item.source.source_key
        duplicate = next((known for known in kept if known.evidence_id == item.evidence_id or (
            known.source.source_key == source and source[1] is not None and source[2] is not None
            and known.text == item.text)), None)
        enclosing = None
        if duplicate is None and profile in {DIVERSE, STICKY} and item.evidence_id not in sticky_keys:
            enclosing = next((known for known in kept if contained(item, known)), None)
        encoded = json_data(asdict(item))
        added = len(encoded) + bool(parts)
        if not item.text.strip():
            reason = "empty_text"
        elif duplicate is not None or enclosing is not None:
            # Use the established exclusion reason so existing ContextTrace readers retain compatibility.
            reason = "duplicate"
        elif len(kept) >= limits.max_items:
            reason = "item_limit"
        elif size + added > limits.max_characters:
            reason = "character_limit"
        else:
            kept.append(item)
            parts.append(encoded)
            source_counts[source[0], source[1]] += 1
            size += added
            return
        matching = duplicate or enclosing
        excluded.append(Exclusion(item.evidence_id, item.retrieval_round, item.rank, reason,
                                  matching.evidence_id if matching else None))

    for item in sticky:
        consider(item)
    while remaining:
        if profile in {DIVERSE, STICKY} and len(kept) < limits.max_items:
            # A bounded diversity penalty keeps a rank-1 passage ahead of much lower ranks.
            index = min(range(len(remaining)), key=lambda cursor: (
                remaining[cursor].rank + min(3, source_counts[remaining[cursor].source.source_key[:2]]),
                remaining[cursor].rank, remaining[cursor].retrieval_round, remaining[cursor].evidence_id))
        else:
            index = 0
        consider(remaining.pop(index))
    overlapping = tuple((left.evidence_id, right.evidence_id)
                        for i, right in enumerate(kept) for left in kept[:i] if overlap(left, right))
    return EvidenceContext(tuple(kept), tuple(item.evidence_id for item in raw),
                           tuple(excluded), overlapping, "[" + ",".join(parts) + "]")
