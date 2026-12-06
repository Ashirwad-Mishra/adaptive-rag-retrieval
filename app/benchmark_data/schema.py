"""Version 1 benchmark records and strict local JSON decoding."""

import json
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from types import UnionType
from typing import Literal, TypeVar, Union, get_args, get_origin, get_type_hints

SCHEMA_VERSION = 1
Split = Literal["train", "validation", "test"]
Protocol = Literal["fixed_corpus", "unseen_document"]
Category = Literal[
    "definition", "factual", "conceptual", "causal", "comparative",
    "procedural", "multi_hop",
]
Difficulty = Literal["easy", "medium", "hard"]
Answerability = Literal[
    "single_passage", "multiple_passages", "multiple_documents", "unanswerable"
]
ExtractionStatus = Literal[
    "pending", "ok", "partial", "no_usable_text", "empty", "corrupt",
    "encrypted", "failed",
]
AnnotationStatus = Literal["draft", "validated", "rejected"]
ReviewStatus = Literal["pending", "approved", "rejected", "disputed"]


@dataclass(frozen=True)
class Preprocessing:
    extractor: str
    extractor_version: str
    normalization: str
    chunker: str
    chunk_size: int
    chunk_overlap: int
    settings: dict[str, str]


@dataclass(frozen=True)
class TextStatistics:
    characters: int
    words: int
    empty_pages: int
    image_only_pages: int
    poor_extraction_pages: int
    metadata_or_reference_pages: int


@dataclass(frozen=True)
class DocumentRecord:
    document_id: str
    title: str | None
    authors: list[str] | None
    publication_year: int | None
    doi: str | None
    source_identifier: str | None
    source_url: str | None
    acquired_on: str | None
    license_or_access: str | None
    local_filename: str
    sha256: str
    file_bytes: int
    page_count: int | None
    text_statistics: TextStatistics | None
    usable_page_count: int | None
    extraction_status: ExtractionStatus
    chunk_count: int | None
    exclusion_reason: str | None


@dataclass(frozen=True)
class CorpusManifest:
    schema_version: int
    benchmark_version: str
    preprocessing: Preprocessing
    documents: list[DocumentRecord]


@dataclass(frozen=True)
class ExtractedPage:
    document_id: str
    page_number: int
    text: str
    text_sha256: str


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    document_id: str
    page_number: int
    start: int
    end: int
    text_sha256: str
    preprocessing_sha256: str


@dataclass(frozen=True)
class Provenance:
    method: Literal["human", "llm_assisted", "programmatic", "imported"]
    annotator_id: str
    annotator_role: str
    source: str
    recorded_at: str


@dataclass(frozen=True)
class Review:
    status: ReviewStatus
    reviewer_id: str | None
    reviewer_role: Literal["human"] | None
    reviewed_at: str | None


@dataclass(frozen=True)
class CandidateQuestion:
    question_id: str
    question: str
    family_id: str
    proposed_category: Category | None
    proposed_difficulty: Difficulty | None
    source_document_ids: list[str]
    provenance: Provenance


@dataclass(frozen=True)
class EvidenceItem:
    evidence_id: str
    document_id: str
    page_number: int
    chunk_id: str
    start: int
    end: int
    quote: str


@dataclass(frozen=True)
class EvidenceGroup:
    group_id: str
    items: list[EvidenceItem]


@dataclass(frozen=True)
class QuestionRecord:
    question_id: str
    question: str
    category: Category
    difficulty: Difficulty
    family_id: str
    reference_answer: str | None
    answerability: Answerability
    gold_evidence_groups: list[EvidenceGroup]
    source_document_ids: list[str]
    provenance: Provenance
    annotation_status: AnnotationStatus
    review: Review
    split: Split | None


@dataclass(frozen=True)
class RankedChunk:
    rank: int
    chunk_id: str


@dataclass(frozen=True)
class EvidenceCoverage:
    group_id: str
    covered_evidence_ids: list[str]
    missing_evidence_ids: list[str]


@dataclass(frozen=True)
class SufficiencyRecord:
    annotation_id: str
    question_id: str
    context_id: str
    ranked_chunks: list[RankedChunk]
    label: Literal["sufficient", "insufficient", "ambiguous", "disputed"]
    coverage: list[EvidenceCoverage]
    rationale: str
    provenance: Provenance
    review: Review
    model_verdict_status: Literal["well_formed", "malformed", "not_run"]


Record = TypeVar("Record")


def decode(value: object, expected: type[Record], path: str = "$") -> Record:
    """Decode the small set of types used by version 1, with exact field paths."""
    origin = get_origin(expected)
    args = get_args(expected)
    if origin is Literal:
        if any(type(value) is type(item) and value == item for item in args):
            return value
    elif origin in (Union, UnionType):
        if len(args) == 2 and type(None) in args:
            if value is None:
                return value
            non_null = next(kind for kind in args if kind is not type(None))
            return decode(value, non_null, path)
    elif origin is list and isinstance(value, list):
        return [
            decode(item, args[0], f"{path}[{index}]")
            for index, item in enumerate(value)
        ]
    elif origin is dict and isinstance(value, dict):
        return {
            decode(key, args[0], path): decode(item, args[1], f"{path}.{key}")
            for key, item in value.items()
        }
    elif is_dataclass(expected) and isinstance(value, dict):
        names = {field.name for field in fields(expected)}
        missing = sorted(names - value.keys())
        extra = sorted(value.keys() - names)
        if missing or extra:
            raise ValueError(f"{path}: missing fields {missing}, unknown fields {extra}")
        return expected(**{
            name: decode(value[name], kind, f"{path}.{name}")
            for name, kind in get_type_hints(expected).items()
        })
    elif origin is None and type(value) is expected:
        return value
    raise ValueError(f"{path}: expected {expected}")


def read_json(path: Path) -> object:
    """Reject duplicate JSON keys and nonstandard numeric constants."""
    def unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{path}: duplicate JSON key {key!r}")
            result[key] = value
        return result

    def invalid_constant(token: str) -> None:
        raise ValueError(f"{path}: invalid JSON constant {token}")

    return json.loads(path.read_bytes(), object_pairs_hook=unique_keys,
                      parse_constant=invalid_constant)


def read_manifest(path: Path) -> CorpusManifest:
    return decode(read_json(path), CorpusManifest, str(path))


def read_records(path: Path, record_type: type[Record], version: str) -> list[Record]:
    payload = read_json(path)
    keys = {"schema_version", "benchmark_version", "records"}
    if not isinstance(payload, dict) or set(payload) != keys:
        raise ValueError(f"{path}: expected a versioned record envelope")
    if type(payload["schema_version"]) is not int or payload["schema_version"] != 1:
        raise ValueError(f"{path}: unsupported schema_version")
    if payload["benchmark_version"] != version:
        raise ValueError(f"{path}: benchmark_version does not match corpus")
    return decode(payload["records"], list[record_type], f"{path}:records")


def relevant_chunk_ids(question: QuestionRecord) -> list[str]:
    """Return the union for retrieval metrics, without flattening sufficiency."""
    return sorted({
        item.chunk_id
        for group in question.gold_evidence_groups
        for item in group.items
    })


def relevant_pages(question: QuestionRecord) -> list[tuple[str, int]]:
    return sorted({
        (item.document_id, item.page_number)
        for group in question.gold_evidence_groups
        for item in group.items
    })


def relevant_document_ids(question: QuestionRecord) -> list[str]:
    return sorted({document for document, _ in relevant_pages(question)})
