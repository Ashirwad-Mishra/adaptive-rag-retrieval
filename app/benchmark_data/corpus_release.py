"""Export validated corpus records, checksums and nested scalability subsets."""

import csv
import io
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from app.benchmark_data.acquisition import (
    DOMAINS, DOMAIN_TARGET, Candidate, atomic_bytes, atomic_json,
)
from app.benchmark_data.corpus import validate_corpus
from app.benchmark_data.identifiers import document_id, file_sha256, fingerprint
from app.benchmark_data.schema import (
    SCHEMA_VERSION, CorpusManifest, DocumentRecord, Preprocessing, TextStatistics,
)

SUBSET_SEED = 20261205
SUBSET_SIZES = (10, 25, 50)
DOMAIN_LABELS = dict(zip(DOMAINS, (
    "NLP, LLMs and RAG", "Machine learning and deep learning",
    "Cybersecurity and privacy", "Distributed systems and cloud",
    "Computer networks and IoT",
), strict=True))


def nested_subsets(
    documents: list[dict], seed: int = SUBSET_SEED,
    sizes: tuple[int, ...] = SUBSET_SIZES,
) -> dict:
    """Hash-order within each domain and take prefixes of a round-robin order."""
    buckets = {
        domain: sorted(
            (row for row in documents if row["primary_domain"] == domain),
            key=lambda row: fingerprint([seed, row["document_id"]]),
        )
        for domain in DOMAINS
    }
    if sum(map(len, buckets.values())) != len(documents):
        raise ValueError("Cannot create subsets with an unknown domain")
    if len({row["document_id"] for row in documents}) != len(documents):
        raise ValueError("Cannot create subsets with duplicate document IDs")
    if tuple(sorted(set(sizes))) != sizes or any(size < 1 for size in sizes):
        raise ValueError("Subset sizes must be unique, increasing positive integers")
    result = []
    for index in range(max(map(len, buckets.values()), default=0)):
        result.extend(bucket[index] for bucket in buckets.values() if index < len(bucket))
    return {
        "seed": seed, "method": "SHA-256 ordering within domain, then round robin",
        "available_papers": len(result),
        "subsets": {
            size: {
                "requested_count": size,
                "actual_count": min(size, len(result)),
                "domain_counts": dict(Counter(
                    row["primary_domain"] for row in result[:size]
                )),
                "documents": result[:size],
            }
            for size in sizes
        },
    }


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    atomic_bytes(path, stream.getvalue().encode("utf-8"))


def make_document(candidate: Candidate, record: dict) -> DocumentRecord:
    """Translate actual extraction observations into the Phase 3A manifest."""
    return DocumentRecord(
        document_id=document_id(record["sha256"]), title=candidate.title,
        authors=candidate.authors, publication_year=candidate.publication_year,
        doi=candidate.doi, source_identifier=candidate.source_identifier,
        source_url=candidate.publication_url, acquired_on=record["acquired_on"],
        license_or_access=candidate.license_or_redistribution,
        local_filename=candidate.local_filename, sha256=record["sha256"],
        file_bytes=record["file_bytes"], page_count=record["page_count"],
        text_statistics=TextStatistics(**record["text_statistics"]),
        usable_page_count=record["usable_page_count"],
        extraction_status=record["extraction_status"], chunk_count=None,
        exclusion_reason=None,
    )


def export_release(release: Path, candidates: list[Candidate], state: dict) -> int:
    import pymupdf

    version = release.name
    records = state["records"]
    accepted = [(row, records[row.candidate_id]) for row in candidates
                if records.get(row.candidate_id, {}).get("status") == "accepted"]
    documents = [make_document(row, record) for row, record in accepted]
    preprocessing = Preprocessing(
        "PyMuPDF", pymupdf.VersionBind, "Page text with outer whitespace stripped",
        "Planned character windows", 800, 150, {"chunks_materialized": "false"},
    )
    manifest = CorpusManifest(SCHEMA_VERSION, version, preprocessing, documents)
    source = release / "source/pdfs"
    expected_names = {row.local_filename for row in documents}
    actual_names = {path.name for path in source.glob("*.pdf")}
    if actual_names != expected_names:
        raise ValueError("Accepted manifest does not match the local PDF inventory")
    findings = validate_corpus(manifest, source_dir=source)
    if any(finding.severity == "error" for finding in findings):
        raise ValueError(f"Corpus manifest has structural errors: {findings}")
    atomic_json(release / "corpus.json", asdict(manifest))

    inventory = [{
        **asdict(row), **record, "document_id": document.document_id,
    } for (row, record), document in zip(accepted, documents, strict=True)]
    failures = [{
        **asdict(row), **records[row.candidate_id],
    } for row in candidates if records.get(row.candidate_id, {}).get("status")
        in ("failed", "rejected")]
    atomic_json(release / "acquisition/rejected-documents.json", failures)
    atomic_json(release / "acquisition/pdf-validation.json", {
        "benchmark_version": version, "accepted": inventory,
        "estimated_chunk_unit": (
            "Per usable page: one window plus ceil(excess characters above 800 / 650). "
            "No chunks were materialized."
        ),
        "corpus_findings": [asdict(finding) for finding in findings],
    })
    index = [{
        "document_id": row["document_id"], "local_path": row["local_path"],
        "sha256": row["sha256"], "primary_domain": row["primary_domain"],
    } for row in inventory]
    subset_plan = nested_subsets(index)
    for size, subset in subset_plan["subsets"].items():
        atomic_json(release / "subsets" / f"corpus-{size}.json", {
            "schema_version": SCHEMA_VERSION, "benchmark_version": version,
            "seed": SUBSET_SEED, "selection": subset_plan["method"],
            "corpus_manifest_sha256": file_sha256(release / "corpus.json"),
            "common_query_policy": "All required gold evidence must be in the 10-paper subset.",
            **subset,
        })

    bibliography = []
    for row in inventory:
        entry = {
            "id": row["source_identifier"], "title": row["title"],
            "type": "report" if row["publication_status"] == "preprint" else "paper-conference",
            "issued": {"date-parts": [[row["publication_year"]]]},
            "container-title": row["venue"], "URL": row["publication_url"],
            "author": [{"literal": author} for author in row["authors"]],
        }
        if row["doi"]:
            entry["DOI"] = row["doi"]
        bibliography.append(entry)
    atomic_json(release / "references.csl.json", bibliography)
    fields = [
        "title", "publication_year", "venue", "primary_domain", "source_identifier",
        "doi", "publication_url", "publication_status", "local_path", "sha256",
        "file_bytes", "page_count", "usable_page_count", "estimated_chunks",
    ]
    write_csv(release / "selected-papers.csv", inventory, fields)
    write_csv(release / "rejected-papers.csv", failures, [
        "candidate_id", "title", "primary_domain", "publication_url", "pdf_url",
        "status", "reason", "local_path", "sha256",
    ])
    files = sorted(index, key=lambda row: row["local_path"])
    checksum = "".join(f"{row['sha256']}  {row['local_path']}\n" for row in files)
    atomic_bytes(release / "SHA256SUMS.txt", checksum.encode("utf-8"))
    summary = {
        "benchmark_version": version,
        "candidates_shortlisted": len(candidates),
        "primary_candidates": sum(row.selection == "selected" for row in candidates),
        "reserve_candidates": sum(row.selection == "reserve" for row in candidates),
        "pdfs_downloaded": sum(row.get("origin") == "downloaded" for row in records.values()),
        "accepted": len(inventory),
        "rejected_after_pdf_inspection": sum(row["status"] == "rejected" for row in failures),
        "failed_acquisitions": sum(row["status"] == "failed" for row in failures),
        "unused_candidates": len(candidates) - len(records),
        "historical_papers_reused": sum(row["origin"] == "historical_reuse" for row in inventory),
        "new_papers_downloaded_and_accepted": sum(row["origin"] == "downloaded" for row in inventory),
        "domain_counts": {domain: sum(row["primary_domain"] == domain for row in inventory)
                          for domain in DOMAINS},
        "publication_year_counts": dict(sorted(Counter(
            row["publication_year"] for row in inventory
        ).items())),
        "publication_status_counts": dict(Counter(
            row["publication_status"] for row in inventory
        )),
        "venue_counts": dict(sorted(Counter(row["venue"] for row in inventory).items())),
        "licensing_counts": dict(Counter(
            row["license_or_redistribution"] or "unknown" for row in inventory
        )),
        "pages": sum(row["page_count"] for row in inventory),
        "usable_pages": sum(row["usable_page_count"] for row in inventory),
        "empty_pages": sum(row["text_statistics"]["empty_pages"] for row in inventory),
        "extractable_characters": sum(row["text_statistics"]["characters"] for row in inventory),
        "estimated_chunks": sum(row["estimated_chunks"] for row in inventory),
        "pdf_bytes": sum(row["file_bytes"] for row in inventory),
        "papers_with_warnings": sum(bool(row["warning_counts"]) for row in inventory),
        "warning_counts": dict(sum((Counter(row["warning_counts"]) for row in inventory), Counter())),
        "subset_counts": {size: subset["actual_count"]
                          for size, subset in subset_plan["subsets"].items()},
    }
    atomic_json(release / "acquisition/summary.json", summary)
    write_csv(release / "domain-distribution.csv", [
        {"domain": key, "label": DOMAIN_LABELS[key], "target": DOMAIN_TARGET, "observed": count}
        for key, count in summary["domain_counts"].items()
    ], ["domain", "label", "target", "observed"])
    write_csv(release / "publication-year-distribution.csv", [
        {"year": year, "observed": count}
        for year, count in summary["publication_year_counts"].items()
    ], ["year", "observed"])
    write_report(release, summary, inventory, failures)
    return len(inventory)


def write_report(release: Path, summary: dict, rows: list[dict], failures: list[dict]) -> None:
    lines = [
        "# Expanded corpus acquisition report", "",
        f"Accepted **{summary['accepted']}** unique full-text PDFs from "
        f"**{summary['candidates_shortlisted']}** verified candidates.",
        "", f"The accepted corpus contains **{summary['pages']:,}** pages, "
        f"**{summary['usable_pages']:,}** usable pages and "
        f"**{summary['extractable_characters']:,}** extracted characters. "
        f"The planned window configuration estimates **{summary['estimated_chunks']:,}** "
        f"chunks from **{summary['pdf_bytes']:,} bytes** of PDFs. "
        "No chunks or indexes were built.", "",
        "The acquisition used official proceedings and an author-deposited preprint. "
        "PDF validation checked format, hashes, extraction, and the verified title. "
        "Document rights vary. Keep raw PDFs local unless redistribution terms allow it.",
        "", "## Domain distribution", "",
        "| Primary domain | Target | Accepted |", "| --- | ---: | ---: |",
    ]
    for domain, count in summary["domain_counts"].items():
        lines.append(f"| {DOMAIN_LABELS[domain]} | {DOMAIN_TARGET} | {count} |")
    lines.extend([
        "", "## Selected papers", "",
        "| Title | Year | Venue | Primary domain | Source identifier |",
        "| --- | ---: | --- | --- | --- |",
    ])
    for row in rows:
        title = row["title"].replace("|", "&#124;").replace("[", r"\[").replace("]", r"\]")
        lines.append(
            f"| [{title}]({row['publication_url']}) | {row['publication_year']} "
            f"| {row['venue']} | {DOMAIN_LABELS[row['primary_domain']]} "
            f"| {row['doi'] or row['source_identifier']} |"
        )
    lines.extend(["", "## Rejected or failed acquisitions", ""])
    if failures:
        lines.extend(f"- {row['title']} ({row['status']}). {row['reason']}"
                     for row in failures)
    else:
        lines.append("Every attempted acquisition passed validation.")
    lines.extend([
        "", "See [machine-readable totals](acquisition/summary.json), "
        "[per-PDF validation](acquisition/pdf-validation.json), "
        "[historical PDF review](historical-corpus-review.md), "
        "and [checksums](SHA256SUMS.txt). These are experimental corpus documents. "
        "Manuscript citation choices remain a separate editorial decision.", "",
    ])
    atomic_bytes(release / "acquisition-report.md", "\n".join(lines).encode("utf-8"))
