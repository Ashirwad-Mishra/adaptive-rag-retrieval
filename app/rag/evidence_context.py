"""Deterministic, bounded evidence packing using only document provenance."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite
from typing import Literal, Sequence

from app.adaptive.query_routing import Strategy
from app.rag.query_routed import Evidence, Hit


@dataclass(frozen=True)
class ContextLimits:
    max_items: int = 12
    max_characters: int = 16000

    def __post_init__(self) -> None:
        if (type(self.max_items) is not int or self.max_items < 1
                or type(self.max_characters) is not int or self.max_characters < 2):
            raise ValueError("Context needs a positive item limit and room for a JSON array")


@dataclass(frozen=True)
class Provenance:
    document_id: str | None
    filename: str | None
    page: int | None
    chunk_id: str | None
    start: int | None
    end: int | None

    @property
    def source_key(self) -> tuple[str, str | None, int | None]:
        if self.document_id is not None:
            return "document", self.document_id, self.page
        return "filename", self.filename, self.page


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    text: str
    source: Provenance
    strategy: Strategy
    retrieval_round: int
    rank: int
    score: float | None


@dataclass(frozen=True)
class Exclusion:
    evidence_id: str
    retrieval_round: int
    rank: int
    reason: Literal["empty_text", "duplicate", "item_limit", "character_limit"]
    duplicate_of: str | None = None


@dataclass(frozen=True)
class EvidenceContext:
    items: tuple[EvidenceItem, ...]
    retrieved_ids: tuple[str, ...]
    exclusions: tuple[Exclusion, ...]
    overlapping_pairs: tuple[tuple[str, str], ...]
    payload: str

    @property
    def supplied_ids(self) -> tuple[str, ...]:
        return tuple(item.evidence_id for item in self.items)

    @property
    def truncated(self) -> bool:
        return any(item.reason in {"item_limit", "character_limit"} for item in self.exclusions)


def json_data(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def evidence_item(hit: Hit, strategy: Strategy, round_number: int, rank: int) -> EvidenceItem:
    metadata = hit.document.metadata

    def string(key: str) -> str | None:
        value = metadata.get(key)
        return value if isinstance(value, str) and value else None

    def integer(key: str) -> int | None:
        value = metadata.get(key)
        return value if type(value) is int and value >= 0 else None

    filename = string("source") or string("document_name")
    if filename is not None:
        filename = filename.replace("\\", "/").rsplit("/", 1)[-1]
    page = integer("page_number")
    start, end = integer("start"), integer("end")
    if start is None or end is None or start >= end:
        start, end = None, None
    source = Provenance(string("document_id"), filename, page if page is not None else integer("page"),
                        string("chunk_id"), start, end)
    text = hit.document.page_content
    material = json_data([asdict(source), text])
    evidence_id = "ev_" + sha256(material.encode("ascii")).hexdigest()[:24]
    score = hit.score
    return EvidenceItem(
        evidence_id, text, source, strategy, round_number, rank,
        float(score) if isinstance(score, (int, float)) and not isinstance(score, bool)
        and isfinite(score) else None,
    )


def overlap(left: EvidenceItem, right: EvidenceItem) -> bool:
    a, b = left.source, right.source
    if (a.source_key != b.source_key or any(value is None for value in a.source_key[1:])
            or a.start is None or a.end is None or b.start is None or b.end is None):
        return False
    return min(a.end, b.end) > max(a.start, b.start)


def build_context(retrieved: Sequence[Evidence], limits: ContextLimits) -> EvidenceContext:
    """Interleave round rankings by rank and preserve nonidentical overlapping spans."""
    candidates = [
        evidence_item(hit, result.strategy, round_number, rank)
        for round_number, result in enumerate(retrieved)
        for rank, hit in enumerate(result.items, 1)
    ]
    candidates.sort(key=lambda item: (item.rank, item.retrieval_round))
    items: list[EvidenceItem] = []
    parts: list[str] = []
    exclusions: list[Exclusion] = []
    known_ids: dict[str, str] = {}
    known_text: dict[tuple, str] = {}
    size = 2
    for item in candidates:
        key = (item.source.source_key, item.text)
        duplicate = known_ids.get(item.evidence_id)
        if duplicate is None and all(value is not None for value in item.source.source_key[1:]):
            duplicate = known_text.get(key)
        encoded = json_data(asdict(item))
        added = len(encoded) + bool(parts)
        if not item.text.strip():
            reason = "empty_text"
        elif duplicate is not None:
            reason = "duplicate"
        elif len(items) >= limits.max_items:
            reason = "item_limit"
        elif size + added > limits.max_characters:
            reason = "character_limit"
        else:
            items.append(item)
            known_ids[item.evidence_id] = item.evidence_id
            known_text[key] = item.evidence_id
            parts.append(encoded)
            size += added
            continue
        exclusions.append(Exclusion(item.evidence_id, item.retrieval_round, item.rank, reason, duplicate))
    overlapping = tuple(
        (left.evidence_id, right.evidence_id)
        for index, right in enumerate(items) for left in items[:index] if overlap(left, right)
    )
    return EvidenceContext(tuple(items), tuple(item.evidence_id for item in candidates),
                           tuple(exclusions), overlapping, "[" + ",".join(parts) + "]")
