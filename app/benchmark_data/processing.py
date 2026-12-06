"""Preserve source text and produce versioned, offset-verified chunks."""

import json
import re
import tempfile
from collections import Counter, deque
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.corpus import inspect_page, validate_corpus
from app.benchmark_data.identifiers import file_sha256, fingerprint, make_chunk, make_page
from app.benchmark_data.schema import (
    SCHEMA_VERSION, ChunkRecord, CorpusManifest, ExtractedPage, Preprocessing,
    read_manifest, read_records,
)
from app.research_config import CHUNK_OVERLAP, CHUNK_SIZE

INDEX_VERSION = "retrieval-minilm-v1"
SEPARATORS = ("\n\n", "\n", " ", "")
SIZES = (10, 25, 50)
Span = tuple[int, int]


def normalized_span(text: str, start: int, end: int) -> Span:
    """Map an outer-whitespace trim to a half-open Unicode character span."""
    block = text[start:end]
    left = start + len(block) - len(block.lstrip())
    return left, max(left, start + len(block.rstrip()))


def recursive_spans(text: str, size: int = CHUNK_SIZE,
                    overlap: int = CHUNK_OVERLAP) -> list[Span]:
    """Track the offsets of the pinned LangChain recursive splitting rules."""
    if not 0 <= overlap < size:
        raise ValueError("Expected 0 <= overlap < chunk size")

    def merge(parts: list[Span]) -> list[Span]:
        window = deque()
        spans = []
        length = 0

        def emit() -> None:
            if window:
                left, right = normalized_span(text, window[0][0], window[-1][1])
                if left < right:
                    spans.append((left, right))

        for start, end in parts:
            part_length = end - start
            if length + part_length > size and window:
                emit()
                while window and (length > overlap or length + part_length > size):
                    first, last = window.popleft()
                    length -= last - first
            window.append((start, end))
            length += part_length
        emit()
        return spans

    def split(start: int, end: int, separators: tuple[str, ...]) -> list[Span]:
        current = text[start:end]
        for index, separator in enumerate(separators):
            if not separator or separator in current:
                break
        remaining = separators[index + 1:]
        if separator:
            cuts = [start]
            cuts.extend(start + match.start()
                        for match in re.finditer(re.escape(separator), current))
            cuts.append(end)
        else:
            cuts = range(start, end + 1)
        spans = []
        small = []
        for left, right in zip(cuts, cuts[1:]):
            if left == right:
                continue
            if right - left < size:
                small.append((left, right))
            else:
                spans.extend(merge(small))
                small.clear()
                if remaining:
                    spans.extend(split(left, right, remaining))
                else:
                    spans.append((left, right))
        spans.extend(merge(small))
        return spans

    return split(0, len(text), SEPARATORS)


def process_page(
    document_id: str, filename: str, number: int, raw: str, images: int,
    config: Preprocessing, reference_splitter,
) -> tuple[ExtractedPage, dict, list[ChunkRecord]]:
    left, right = normalized_span(raw, 0, len(raw))
    text = raw[left:right]
    page = make_page(document_id, number, text)
    quality = inspect_page(number, text, images)
    spans = recursive_spans(text, config.chunk_size, config.chunk_overlap)
    if [text[start:end] for start, end in spans] != reference_splitter.split_text(text):
        raise ValueError(f"Chunk text differs from the historical splitter: {filename} page {number}")
    records = [make_chunk(page, start, end, config) for start, end in spans]
    provenance = {
        "document_id": document_id, "source_filename": filename,
        "page_number": number, "original_text": raw, "original_characters": len(raw),
        "normalized_characters": len(text), "normalized_text_sha256": page.text_sha256,
        "normalization": "Strip leading and trailing Python Unicode whitespace only",
        "original_start": left, "original_end": right,
        "extraction_status": "empty" if not text else
        ("flagged" if quality.flags else "ok"),
        "warnings": quality.flags, "usable_by_inspection_heuristic": quality.usable_by_heuristic,
        "chunk_count": len(records),
    }
    return page, provenance, records


def manifest_inputs(release: Path) -> tuple[CorpusManifest, dict[int, dict], dict]:
    manifest = read_manifest(release / "corpus.json")
    source = release / "source/pdfs"
    if manifest.benchmark_version != release.name:
        raise ValueError("Release directory and benchmark version differ")
    findings = validate_corpus(manifest, source_dir=source)
    if any(row.severity == "error" for row in findings):
        raise ValueError(f"Source corpus verification failed: {findings}")
    ids = {item.document_id for item in manifest.documents}
    subsets = {}
    for number in SIZES:
        path = release / "subsets" / f"corpus-{number}.json"
        record = json.loads(path.read_bytes())
        members = record["documents"]
        document_ids = [item["document_id"] for item in members]
        if (record["benchmark_version"] != release.name
                or record["corpus_manifest_sha256"] != file_sha256(release / "corpus.json")
                or len(set(document_ids)) != number or not set(document_ids) <= ids):
            raise ValueError(f"Invalid subset manifest: {path}")
        by_id = {row.document_id: row for row in manifest.documents}
        for item in members:
            doc = by_id[item["document_id"]]
            if (item["sha256"] != doc.sha256
                    or item["local_path"] != f"source/pdfs/{doc.local_filename}"):
                raise ValueError(f"Subset source identity differs: {doc.document_id}")
        subsets[number] = record
    for smaller, larger in zip(SIZES, SIZES[1:]):
        if subsets[smaller]["documents"] != subsets[larger]["documents"][:smaller]:
            raise ValueError("Corpus subsets are not exact nested prefixes")
    if set(item["document_id"] for item in subsets[50]["documents"]) != ids:
        raise ValueError("Largest subset does not contain the whole corpus")
    return manifest, subsets, {doc.document_id: doc.sha256 for doc in manifest.documents}


def filter_chunks(chunks: list[ChunkRecord], document_ids: set[str]) -> list[ChunkRecord]:
    return [chunk for chunk in chunks if chunk.document_id in document_ids]


def envelope(benchmark_version: str, records: list) -> dict:
    return {"schema_version": SCHEMA_VERSION, "benchmark_version": benchmark_version,
            "records": [asdict(item) if not isinstance(item, dict) else item
                        for item in records]}


def processing_config() -> Preprocessing:
    return Preprocessing(
        "PyMuPDF page.get_text()", version("PyMuPDF"), "Unicode edge trim only",
        "LangChain recursive character rules with tracked offsets", CHUNK_SIZE, CHUNK_OVERLAP,
        {"langchain_text_splitters": version("langchain-text-splitters"),
         "separators": repr(SEPARATORS), "keep_separator": "start",
         "strip_whitespace": "true", "length_function": "Unicode character count",
         "span_algorithm_version": "1", "ocr": "disabled", "table_conversion": "disabled"},
    )


def extract_release(release: Path) -> Path:
    """Publish a single corpus extraction after page and chunk validation."""
    import pymupdf
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    target = release / "extracted"
    work = release / "indexes"
    if target.exists():
        raise FileExistsError(f"Extraction is already published: {target}")
    work.mkdir(exist_ok=True)
    (work / ".gitignore").write_text("*\n!.gitignore\n", encoding="utf-8")
    source_manifest, subsets, pdf_hashes = manifest_inputs(release)
    config = processing_config()
    reference = RecursiveCharacterTextSplitter(
        chunk_size=config.chunk_size, chunk_overlap=config.chunk_overlap
    )
    pages, provenance, chunks = [], [], []
    began = perf_counter()
    by_doc = {item.document_id: item for item in source_manifest.documents}
    domain = {item["document_id"]: item["primary_domain"]
              for item in subsets[50]["documents"]}
    for document_id in sorted(by_doc):
        doc = by_doc[document_id]
        path = release / "source/pdfs" / doc.local_filename
        with pymupdf.open(path) as pdf:
            if len(pdf) != doc.page_count or pdf.needs_pass:
                raise ValueError(f"Unexpected PDF page count or encryption: {path}")
            for number, source_page in enumerate(pdf, 1):
                page, mapping, page_chunks = process_page(
                    document_id, doc.local_filename, number, source_page.get_text(),
                    len(source_page.get_image_info()), config, reference,
                )
                pages.append(page)
                provenance.append(mapping)
                chunks.extend(page_chunks)
        if file_sha256(path) != pdf_hashes[document_id]:
            raise ValueError(f"PDF changed during extraction: {path}")
    validation_manifest = CorpusManifest(
        SCHEMA_VERSION, release.name, config, source_manifest.documents
    )
    findings = validate_corpus(validation_manifest, pages, chunks)
    if any(finding.severity == "error" for finding in findings):
        raise ValueError(f"Extracted corpus did not pass validation: {findings}")
    lengths = [chunk.end - chunk.start for chunk in chunks]
    doc_counts = Counter(chunk.document_id for chunk in chunks)
    stage = Path(tempfile.mkdtemp(prefix=".extraction-", dir=work))
    (stage / ".gitignore").write_text("*\n!.gitignore\n", encoding="utf-8")
    atomic_json(stage / "pages.json", envelope(release.name, pages))
    atomic_json(stage / "page-provenance.json", envelope(release.name, provenance))
    atomic_json(stage / "chunks.json", envelope(release.name, chunks))
    canonical_sha = file_sha256(stage / "chunks.json")
    subset_counts, previous_ids = {}, set()
    for size, subset in subsets.items():
        members = {row["document_id"] for row in subset["documents"]}
        filtered = filter_chunks(chunks, members)
        chunk_ids = [chunk.chunk_id for chunk in filtered]
        if (not previous_ids.issubset(chunk_ids) or
                {chunk.document_id for chunk in filtered} != members):
            raise ValueError(f"Subset filter dropped evidence in corpus-{size}")
        previous_ids = set(chunk_ids)
        subset_counts[size] = len(filtered)
        atomic_json(stage / f"subset-{size}.json", {
            "benchmark_version": release.name, "subset_size": size,
            "authoritative_chunks_sha256": canonical_sha, "chunk_ids": chunk_ids,
            "chunk_ids_sha256": fingerprint(chunk_ids),
        })
    hashes = {path.name: file_sha256(path) for path in sorted(stage.glob("*.json"))}
    report = {
        "benchmark_version": release.name, "schema_version": SCHEMA_VERSION,
        "preprocessing": asdict(config),
        "source_manifest_sha256": file_sha256(release / "corpus.json"),
        "source_subset_hashes": {str(size): file_sha256(release / "subsets" / f"corpus-{size}.json")
                                 for size in SIZES},
        "document_count": len(doc_counts), "pages": len(pages),
        "heuristically_usable_pages": sum(row["usable_by_inspection_heuristic"]
                                         for row in provenance),
        "empty_pages": sum(not page.text for page in pages),
        "text_bearing_pages": sum(bool(page.text) for page in pages),
        "pages_with_warnings": sum(bool(row["warnings"]) for row in provenance),
        "warning_counts": dict(Counter(flag for row in provenance for flag in row["warnings"])),
        "excluded_pages": [f"{row['source_filename']} p{row['page_number']}"
                           for row in provenance if not row["chunk_count"]],
        "chunks": len(chunks), "subset_chunks": subset_counts,
        "unique_chunk_texts": len({chunk.text_sha256 for chunk in chunks}),
        "chunks_from_flagged_pages": sum(row["chunk_count"] for row in provenance
                                        if row["warnings"]),
        "chunks_per_document": [
            {"document_id": key, "filename": value.local_filename,
             "domain": domain[key], "chunks": doc_counts[key]}
            for key, value in by_doc.items()
        ],
        "chunks_per_domain": dict(Counter(domain[chunk.document_id] for chunk in chunks)),
        "chunk_length": {"min": min(lengths), "max": max(lengths), "mean": mean(lengths),
                         "median": median(lengths)},
        "historical_text_parity_pages": len(pages),
        "content_hashes": hashes, "processing_seconds": perf_counter() - began,
        "validation_status": "passed",
    }
    atomic_json(stage / "processing-manifest.json", report)
    stage.rename(target)
    return target


def load_extraction(release: Path) -> tuple[dict, list[ExtractedPage], list[ChunkRecord]]:
    path = release / "extracted"
    report = json.loads((path / "processing-manifest.json").read_bytes())
    for name, digest in report["content_hashes"].items():
        if file_sha256(path / name) != digest:
            raise ValueError(f"Extracted artifact changed: {name}")
    if report["source_manifest_sha256"] != file_sha256(release / "corpus.json"):
        raise ValueError("Extraction source manifest changed")
    pages = read_records(path / "pages.json", ExtractedPage, release.name)
    chunks = read_records(path / "chunks.json", ChunkRecord, release.name)
    return report, pages, chunks
