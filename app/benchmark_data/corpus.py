"""Validate corpus manifests and inspect local PDFs without modifying them."""

import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path, PureWindowsPath

from app.benchmark_data.identifiers import (
    document_id, file_sha256, make_chunk, text_sha256, valid_sha256,
)
from app.benchmark_data.schema import (
    SCHEMA_VERSION, ChunkRecord, CorpusManifest, DocumentRecord, ExtractedPage,
    TextStatistics,
)


@dataclass(frozen=True)
class Finding:
    severity: str
    code: str
    record: str
    detail: str


def safe_filename(name: str) -> bool:
    return (bool(name.strip()) and name not in (".", "..")
            and not any(c in name for c in ("/", "\\", ":", "\x00"))
            and not PureWindowsPath(name).drive
            and Path(name).suffix.lower() == ".pdf")


def normalized_doi(doi: str) -> str:
    return re.sub(
        r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi.strip(),
        flags=re.IGNORECASE,
    ).casefold()


def duplicate_documents(records: list[DocumentRecord]) -> list[Finding]:
    keys = defaultdict(list)
    for row in records:
        keys["sha256", row.sha256].append(row.local_filename)
        if row.doi and normalized_doi(row.doi):
            keys["doi", normalized_doi(row.doi)].append(row.local_filename)
        if row.source_identifier and row.source_identifier.strip():
            key = ("source_identifier", row.source_identifier.strip().casefold())
            keys[key].append(row.local_filename)
    return [
        Finding("error", "duplicate_document", kind, ", ".join(sorted(names)))
        for (kind, _), names in sorted(keys.items()) if len(names) > 1
    ]


def source_path(directory: Path, filename: str) -> Path:
    if not safe_filename(filename):
        raise ValueError("Expected a plain PDF filename")
    base = directory.resolve()
    path = (base / filename).resolve()
    if path.parent != base:
        raise ValueError("PDF resolves outside its source directory")
    return path


def validate_corpus(
    manifest: CorpusManifest,
    pages: list[ExtractedPage] | None = None,
    chunks: list[ChunkRecord] | None = None,
    source_dir: Path | None = None,
) -> list[Finding]:
    """Validate identities, source hashes and, when present, exact page spans."""
    findings = duplicate_documents(manifest.documents)

    def error(code: str, row: str, detail: str) -> None:
        findings.append(Finding("error", code, row, detail))

    if manifest.schema_version != SCHEMA_VERSION:
        error("schema_version", "corpus", "Unsupported manifest schema version")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}",
                        manifest.benchmark_version):
        error("benchmark_version", "corpus", "Expected a safe version name")
    config = manifest.preprocessing
    if (not 0 <= config.chunk_overlap < config.chunk_size
            or not all(item.strip() for item in (
                config.extractor, config.extractor_version, config.normalization,
                config.chunker,
            ))):
        error("preprocessing", "corpus", "Incomplete or invalid preprocessing")
    documents = {row.document_id: row for row in manifest.documents}
    names = Counter(row.local_filename.casefold() for row in manifest.documents)
    for row in manifest.documents:
        name = row.local_filename
        if not safe_filename(name) or names[name.casefold()] > 1:
            error("filename", name, "Unsafe or duplicate local PDF name")
        if not valid_sha256(row.sha256) or row.document_id != document_id(row.sha256):
            error("document_id", name, "ID must match the file SHA-256")
        counts = (row.page_count, row.usable_page_count, row.chunk_count)
        if row.file_bytes < 0 or any(n is not None and n < 0 for n in counts):
            error("invalid_counts", name, "File/page/chunk counts must be nonnegative")
        if (row.usable_page_count is not None and row.page_count is not None
                and row.usable_page_count > row.page_count):
            error("invalid_counts", name, "Usable page count exceeds page count")
        if row.text_statistics is not None and any(
            item < 0 for item in asdict(row.text_statistics).values()
        ):
            error("invalid_counts", name, "Text statistics must be nonnegative")
        if row.publication_year is not None and not 1 <= row.publication_year <= 9999:
            error("publication_year", name, "Expected a valid year or null")
        if row.doi is not None and not re.fullmatch(
            r"10\.\d{4,9}/\S+", normalized_doi(row.doi)
        ):
            error("invalid_doi", name, "Expected a DOI or null")
        if row.acquired_on is not None:
            try:
                date.fromisoformat(row.acquired_on)
            except ValueError:
                error("acquired_on", name, "Expected an ISO date or null")
        missing = [
            key for key in ("title", "authors", "publication_year", "source_url",
                            "acquired_on", "license_or_access")
            if not getattr(row, key)
        ]
        if not (row.doi or row.source_identifier):
            missing.append("doi/source_identifier")
        if missing:
            findings.append(Finding("warning", "missing_source_metadata", name,
                                    ", ".join(missing)))
        if source_dir is not None and safe_filename(name):
            try:
                path = source_path(source_dir, name)
                if file_sha256(path) != row.sha256:
                    error("unexpected_hash", name, "File SHA-256 differs from manifest")
                if path.stat().st_size != row.file_bytes:
                    error("unexpected_size", name, "File size differs from manifest")
            except (OSError, ValueError) as exc:
                error("source_file", name, str(exc))

    page_by_location = {}
    for page in pages or []:
        key = (page.document_id, page.page_number)
        row = documents.get(page.document_id)
        if key in page_by_location:
            error("duplicate_page", str(key), "Page location occurs twice")
        if (row is None or page.page_number < 1 or
                (row.page_count is not None and page.page_number > row.page_count)):
            error("invalid_page", str(key), "Page outside known document")
        if text_sha256(page.text) != page.text_sha256:
            error("page_content_changed", str(key), "Stored text hash differs")
        page_by_location[key] = page

    seen_chunks = set()
    chunk_counts = Counter()
    for chunk in chunks or []:
        if chunk.chunk_id in seen_chunks:
            error("duplicate_chunk", chunk.chunk_id, "Chunk ID occurs twice")
        seen_chunks.add(chunk.chunk_id)
        chunk_counts[chunk.document_id] += 1
        page = page_by_location.get((chunk.document_id, chunk.page_number))
        if page is None:
            error("invalid_chunk_page", chunk.chunk_id, "No matching extracted page")
            continue
        try:
            expected = make_chunk(page, chunk.start, chunk.end, config)
        except ValueError as exc:
            error("invalid_chunk_span", chunk.chunk_id, str(exc))
            continue
        if chunk != expected:
            error("chunk_identity_changed", chunk.chunk_id,
                  "Location, text or preprocessing fingerprint differs")
    if chunks is not None:
        for row in manifest.documents:
            if (row.chunk_count is not None
                    and chunk_counts[row.document_id] != row.chunk_count):
                error("chunk_count", row.document_id, "Manifest count differs from chunks")
    return findings


@dataclass(frozen=True)
class PageInspection:
    page_number: int
    characters: int
    words: int
    displayed_images: int
    flags: list[str]
    usable_by_heuristic: bool


@dataclass(frozen=True)
class PDFInspection:
    local_filename: str
    sha256: str | None
    file_bytes: int | None
    page_count: int | None
    usable_page_count: int | None
    extraction_status: str
    text_statistics: TextStatistics | None
    pages: list[PageInspection]
    findings: list[Finding]


def inspect_pdf(path: Path, expected_hash: str | None = None) -> PDFInspection:
    """Report extraction and review signals using the existing local PDF library."""
    import pymupdf

    findings = []
    pages = []
    digest = None
    file_bytes = None
    page_count = None
    status = "failed"
    try:
        digest = file_sha256(path)
        file_bytes = path.stat().st_size
        if expected_hash is not None and digest != expected_hash:
            findings.append(Finding("error", "unexpected_hash", path.name,
                                    "File SHA-256 differs from expected hash"))
        with pymupdf.open(path) as pdf:
            if not pdf.is_pdf:
                raise ValueError("Container is not a PDF")
            page_count = len(pdf)
            if pdf.is_repaired:
                findings.append(Finding("warning", "pdf_repaired_in_memory", path.name,
                                        "Parser recovered malformed PDF structure"))
            if pdf.needs_pass:
                status = "encrypted"
            elif not page_count:
                status = "empty"
            else:
                for index, page in enumerate(pdf, start=1):
                    text = page.get_text().strip()
                    images = len(page.get_image_info())
                    pages.append(inspect_page(index, text, images))
                usable = sum(page.usable_by_heuristic for page in pages)
                status = "ok" if usable == page_count else (
                    "partial" if usable else "no_usable_text"
                )
    except pymupdf.EmptyFileError as exc:
        status = "empty"
        findings.append(Finding("error", "empty_pdf", path.name, str(exc)))
    except (pymupdf.FileDataError, ValueError) as exc:
        status = "corrupt"
        findings.append(Finding("error", "invalid_pdf", path.name, str(exc)))
    except (OSError, RuntimeError) as exc:
        findings.append(Finding("error", "extraction_failed", path.name, str(exc)))

    if status != "ok":
        findings.append(Finding("warning", f"pdf_{status}", path.name,
                                "Review the source and extracted pages manually"))
    for page in pages:
        for flag in page.flags:
            findings.append(Finding("warning", flag, str(page.page_number), path.name))
    flags = Counter(flag for page in pages for flag in page.flags)
    complete = page_count is not None and len(pages) == page_count and status not in (
        "encrypted", "failed", "corrupt",
    )
    statistics = TextStatistics(
        sum(page.characters for page in pages), sum(page.words for page in pages),
        flags["empty_text"], flags["image_only"], flags["poor_extraction"],
        flags["metadata_or_references"],
    ) if complete else None
    return PDFInspection(
        path.name, digest, file_bytes, page_count,
        sum(page.usable_by_heuristic for page in pages) if complete else None,
        status, statistics, pages, findings,
    )


def inspect_page(number: int, text: str, images: int) -> PageInspection:
    flags = []
    words = re.findall(r"\w+", text)
    if not text:
        flags.append("empty_text")
        if images:
            flags.append("image_only")
    elif len(text) < 120:
        flags.append("short_text")
    if text and (sum(char.isalpha() for char in text) / len(text) < 0.25
                 or text.count("\ufffd") / len(text) > 0.02):
        flags.append("poor_extraction")
    boilerplate = re.search(
        r"(?m)^\s*(?:references|bibliography|copyright notice)\s*$", text, re.I
    )
    reference_lines = re.findall(r"(?m)^\s*\[\d+\]\s+.+", text)
    starts_references = bool(re.match(
        r"^\s*(?:references|bibliography)\s*(?:\n|$)", text, re.I
    ))
    if (len(reference_lines) >= 5 or starts_references
            or (boilerplate and len(text) < 500)):
        flags.append("metadata_or_references")
    usable = len(text) >= 40 and "poor_extraction" not in flags
    return PageInspection(number, len(text), len(words), images, flags, usable)
