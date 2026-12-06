"""Resume a verified acquisition plan without touching the historical corpus."""

import argparse
import json
import os
import re
import tempfile
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

from app.benchmark_data.corpus import inspect_pdf, normalized_doi, safe_filename
from app.benchmark_data.downloads import (
    AcquisitionError, PaperDownloader, paper_host, validate_payload,
)
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import SCHEMA_VERSION, decode, read_json

DOMAIN_TARGET = 10
DOMAINS = (
    "nlp_llm_rag", "machine_learning", "cybersecurity_privacy",
    "distributed_cloud", "networks_iot",
)


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    title: str
    authors: list[str]
    publication_year: int
    venue: str
    publication_status: str
    primary_domain: str
    secondary_domains: list[str]
    doi: str | None
    source_identifier: str
    publication_url: str
    pdf_url: str
    access_status: str
    license_or_redistribution: str | None
    selection_rationale: str
    verification_source: str
    selection: str
    acquisition_status: str
    local_filename: str


def local_date() -> str:
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date().isoformat()


def title_key(title: str) -> str:
    decomposed = unicodedata.normalize("NFKD", title).casefold()
    letters = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", letters))


def validate_plan(plan: dict) -> list[Candidate]:
    if plan["schema_version"] != SCHEMA_VERSION:
        raise ValueError("Unsupported candidate schema version")
    rows = decode(plan["candidates"], list[Candidate])
    seen = {"candidate": set(), "title": set(), "source": set(),
            "doi": set(), "filename": set()}
    for row in rows:
        if row.primary_domain not in DOMAINS or row.selection not in ("selected", "reserve"):
            raise ValueError(f"Invalid domain or selection for {row.candidate_id}")
        if (row.publication_status not in ("peer_reviewed", "preprint")
                or not row.title.strip() or not row.authors
                or not all(author.strip() for author in row.authors)
                or not 1900 <= row.publication_year <= 2100
                or not row.venue.strip() or not row.source_identifier.strip()):
            raise ValueError(f"Incomplete publication metadata for {row.candidate_id}")
        if not safe_filename(row.local_filename):
            raise ValueError(f"Unsafe PDF filename for {row.candidate_id}")
        if (urlsplit(row.publication_url).scheme != "https"
                or urlsplit(row.verification_source).scheme != "https"):
            raise ValueError(f"Invalid verification URL for {row.candidate_id}")
        paper_host(row.pdf_url)
        keys = {
            "candidate": row.candidate_id, "title": title_key(row.title),
            "source": row.source_identifier.casefold(),
            "doi": normalized_doi(row.doi) if row.doi else None,
            "filename": row.local_filename.casefold(),
        }
        for kind, key in keys.items():
            if key is None:
                continue
            if key in seen[kind]:
                raise ValueError(f"Duplicate {kind} in plan: {key}")
            seen[kind].add(key)
    return rows


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()


def atomic_json(path: Path, value: object) -> None:
    atomic_bytes(path, (json.dumps(value, indent=2, ensure_ascii=False)
                        + "\n").encode("utf-8"))


def title_matches(path: Path, title: str) -> bool:
    import pymupdf

    with pymupdf.open(path) as pdf:
        text = " ".join(pdf[index].get_text()[:5500]
                        for index in range(min(2, len(pdf))))
    text = re.sub(r"[-\u00ad]\n", "", text)
    signature = set(title_key(title).split())
    observed = set(title_key(text).split())
    return bool(signature) and len(signature & observed) / len(signature) >= 0.80


def chunk_estimate(characters: int) -> int:
    if not characters:
        return 0
    return 1 + max(0, (characters - 800 + 649) // 650)


def evaluate_file(path: Path, candidate: Candidate, hashes: dict[str, str]) -> dict:
    result = inspect_pdf(path)
    digest = result.sha256
    if digest in hashes:
        reason = f"Identical PDF bytes to accepted candidate {hashes[digest]}"
    elif (result.extraction_status not in ("ok", "partial")
          or result.page_count is None or result.page_count < 5
          or result.usable_page_count is None
          or result.usable_page_count / result.page_count < 0.70
          or result.text_statistics is None or result.text_statistics.characters < 8000):
        reason = "PDF failed the page count, usable-page share or extracted-text threshold"
    elif not title_matches(path, candidate.title):
        reason = "PDF text did not match at least 80% of the verified title tokens"
    else:
        reason = None
    return {
        "status": "rejected" if reason else "accepted",
        "reason": reason,
        "duplicate_status": "duplicate_bytes" if digest in hashes else "unique_bytes",
        "sha256": digest,
        "file_bytes": result.file_bytes,
        "page_count": result.page_count,
        "usable_page_count": result.usable_page_count,
        "extraction_status": result.extraction_status,
        "text_statistics": asdict(result.text_statistics) if result.text_statistics else None,
        "warning_counts": dict(sorted(Counter(
            item.code for item in result.findings
        ).items())),
        "estimated_chunks": sum(
            chunk_estimate(page.characters) for page in result.pages
            if page.usable_by_heuristic
        ),
    }


def acquire_one(
    release: Path, row: Candidate, downloader: PaperDownloader, hashes: dict[str, str]
) -> dict:
    accepted = release / "source/pdfs" / row.local_filename
    staged = release / "acquisition/staging" / row.local_filename
    rejected = release / "acquisition/rejected-pdfs" / row.local_filename
    locations = [path for path in (accepted, staged, rejected) if path.is_file()]
    if len(locations) > 1:
        raise ValueError(f"Multiple local copies for {row.candidate_id}; review manually")
    origin = "existing_local"
    resolved_url = None
    if locations:
        local = locations[0]
    else:
        data, resolved_url = downloader.fetch(row.pdf_url)
        validate_payload(data)
        atomic_bytes(staged, data)
        local = staged
        origin = "downloaded"
    validation = evaluate_file(local, row, hashes)
    target = accepted if validation["status"] == "accepted" else rejected
    if target != local:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise ValueError(f"Refusing to overwrite {target}")
        local.replace(target)
    return {
        **validation, "origin": origin, "resolved_pdf_url": resolved_url,
        "local_path": target.relative_to(release).as_posix(),
        "acquired_on": local_date() if origin == "downloaded" else None,
        "validated_on": local_date(),
    }


def run_acquisition(
    release: Path, downloader: PaperDownloader, *, retry_failed: bool = False
) -> tuple[list[Candidate], dict]:
    manifest = release / "candidate-manifest.json"
    plan = read_json(manifest)
    rows = validate_plan(plan)
    journal = release / "acquisition/state.json"
    lock = journal.with_name("acquisition.lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    with lock.open("x", encoding="utf-8") as handle:
        handle.write(str(os.getpid()))
    try:
        if journal.exists():
            state = read_json(journal)
            if state["candidate_manifest_sha256"] != file_sha256(manifest):
                raise ValueError("Acquisition state belongs to a different manifest")
        else:
            state = {
                "schema_version": SCHEMA_VERSION,
                "candidate_manifest_sha256": file_sha256(manifest), "records": {},
            }
        records = state["records"]
        hashes = {}
        counts = {domain: 0 for domain in DOMAINS}
        by_id = {row.candidate_id: row for row in rows}
        for key, result in records.items():
            if result["status"] in ("accepted", "rejected"):
                if file_sha256(release / result["local_path"]) != result["sha256"]:
                    raise ValueError(f"Verified PDF changed since acquisition: {key}")
            if result["status"] == "accepted":
                if result["sha256"] in hashes:
                    raise ValueError(f"Duplicate accepted file in acquisition state: {key}")
                hashes[result["sha256"]] = key
                counts[by_id[key].primary_domain] += 1
        for row in sorted(rows, key=lambda item: item.selection != "selected"):
            key = row.candidate_id
            previous = records.get(key)
            if previous and (previous["status"] != "failed" or not retry_failed):
                continue
            if counts[row.primary_domain] >= DOMAIN_TARGET:
                continue
            try:
                result = acquire_one(release, row, downloader, hashes)
            except AcquisitionError as exc:
                result = {"status": "failed", "reason": str(exc),
                          "attempted_on": local_date()}
            records[key] = result
            if result["status"] == "accepted":
                counts[row.primary_domain] += 1
                hashes[result["sha256"]] = key
            atomic_json(journal, state)
            print(f"{result['status']:8} {key} ({sum(counts.values())}/50)", flush=True)
        atomic_json(journal, state)
        return rows, state
    finally:
        lock.unlink()


def main() -> int:
    from app.benchmark_data.corpus_release import export_release

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path)
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[2]
    release = args.release.resolve()
    if release.parent != repository / "data/benchmarks":
        parser.error("The release must be a direct child of this repository's benchmark directory")
    rows, state = run_acquisition(release, PaperDownloader(), retry_failed=args.retry_failed)
    count = export_release(release, rows, state)
    print(f"Accepted {count} unique papers. Reports: {release}", flush=True)
    return 0 if count == DOMAIN_TARGET * len(DOMAINS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
