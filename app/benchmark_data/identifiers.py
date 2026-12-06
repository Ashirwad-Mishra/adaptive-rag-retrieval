"""Path-independent content and location identifiers for future benchmarks."""

import json
import re
from dataclasses import asdict
from hashlib import file_digest, sha256
from pathlib import Path

from app.benchmark_data.schema import (
    ChunkRecord, ExtractedPage, Preprocessing, RankedChunk,
)


def valid_sha256(value: str) -> bool:
    return re.fullmatch(r"[0-9a-f]{64}", value) is not None


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def text_sha256(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def fingerprint(payload: object) -> str:
    compact = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False)
    return text_sha256(compact)


def document_id(file_hash: str) -> str:
    if not valid_sha256(file_hash):
        raise ValueError("Expected a lowercase SHA-256 file digest")
    return f"doc-v1:{file_hash}"


def preprocessing_sha256(config: Preprocessing) -> str:
    return fingerprint(asdict(config))


def make_page(document: str, number: int, text: str) -> ExtractedPage:
    if number < 1:
        raise ValueError("Page numbers are one-based")
    return ExtractedPage(document, number, text, text_sha256(text))


def make_chunk(
    page: ExtractedPage, start: int, end: int, config: Preprocessing
) -> ChunkRecord:
    """Identify one exact half-open span of the persisted page text."""
    if not 0 <= start < end <= len(page.text):
        raise ValueError("Chunk span is outside its page")
    content = page.text[start:end]
    if not content.strip():
        raise ValueError("A chunk must contain nonwhitespace text")
    payload = {
        "document_id": page.document_id,
        "page_number": page.page_number,
        "start": start,
        "end": end,
        "text_sha256": text_sha256(content),
        "preprocessing_sha256": preprocessing_sha256(config),
    }
    return ChunkRecord(chunk_id=f"chunk-v1:{fingerprint(payload)}", **payload)


def question_id(namespace: str, source_key: str) -> str:
    """Use an immutable intake key so review edits do not change identity."""
    if not namespace.strip() or not source_key.strip():
        raise ValueError("Question namespace and source key are required")
    return f"question-v1:{fingerprint([namespace, source_key])}"


def context_id(
    benchmark_version: str, question: str, ranked_chunks: list[RankedChunk]
) -> str:
    payload = [benchmark_version, question, [asdict(item) for item in ranked_chunks]]
    return f"context-v1:{fingerprint(payload)}"
