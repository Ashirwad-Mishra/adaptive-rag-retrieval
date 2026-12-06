"""Inspect and validate future benchmark data using local, read-only commands."""

import argparse
import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

from app.benchmark_data.corpus import inspect_pdf, source_path, validate_corpus
from app.benchmark_data.identifiers import fingerprint
from app.benchmark_data.schema import (
    SCHEMA_VERSION, ChunkRecord, CorpusManifest, ExtractedPage, QuestionRecord,
    SufficiencyRecord,
    read_json, read_manifest, read_records,
)
from app.benchmark_data.splitting import (
    DEFAULT_RATIOS, SPLITS, plan_split, split_fingerprint,
)
from app.benchmark_data.validation import validate_questions, validate_sufficiency

PROTOCOLS = ("fixed_corpus", "unseen_document")


def emit(payload: dict) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=True, allow_nan=False))


def corpus_binding(
    corpus: CorpusManifest, pages: list[ExtractedPage], chunks: list[ChunkRecord]
) -> str:
    manifest = asdict(corpus)
    manifest["documents"].sort(key=lambda row: row["document_id"])
    return fingerprint({
        "manifest": manifest,
        "page_hashes": sorted(
            (page.document_id, page.page_number, page.text_sha256)
            for page in pages
        ),
        "chunks": sorted((asdict(chunk) for chunk in chunks),
                         key=lambda row: row["chunk_id"]),
    })


def apply_split(
    rows: list[QuestionRecord], path: Path, protocol: str,
    version: str, expected_corpus: str,
) -> list[QuestionRecord]:
    """Apply a pinned split manifest to an in-memory view of the records."""
    split = read_json(path)
    expected = (
        SCHEMA_VERSION, version, protocol, expected_corpus, split_fingerprint(rows)
    )
    keys = ("schema_version", "benchmark_version", "protocol", "corpus_sha256",
            "question_sha256")
    if (not isinstance(split, dict) or type(split.get("schema_version")) is not int
            or tuple(split.get(key) for key in keys) != expected):
        raise ValueError("Split manifest does not match these benchmark inputs")
    allocations = split.get("splits")
    if not isinstance(allocations, dict) or set(allocations) != set(SPLITS):
        raise ValueError("Split manifest must contain train, validation and test")
    labels = {}
    for name in SPLITS:
        ids = allocations[name]["question_ids"]
        if not isinstance(ids, list) or not all(isinstance(qid, str) for qid in ids):
            raise ValueError(f"{name} question IDs must be a list of strings")
        for qid in ids:
            if qid in labels:
                raise ValueError(f"Repeated split assignment for {qid}")
            labels[qid] = name
    if labels.keys() != {row.question_id for row in rows}:
        raise ValueError("Split manifest must assign each input question exactly once")
    if any(row.split is not None and row.split != labels[row.question_id] for row in rows):
        raise ValueError("Split manifest conflicts with a stored question split")
    return [replace(row, split=labels[row.question_id]) for row in rows]


def check_directory(args: argparse.Namespace) -> int:
    directory = args.directory
    corpus = read_manifest(directory / "corpus.json")
    version = corpus.benchmark_version
    sources = directory / "source" / "pdfs"
    corpus_only = args.command == "check-corpus"
    pages_path = directory / "extracted" / "pages.json"
    chunks_path = directory / "extracted" / "chunks.json"
    pages = read_records(pages_path, ExtractedPage, version) if (
        not corpus_only or pages_path.exists()
    ) else None
    chunks = read_records(chunks_path, ChunkRecord, version) if (
        not corpus_only or chunks_path.exists()
    ) else None
    findings = validate_corpus(corpus, pages, chunks, sources)
    report = {"schema_version": SCHEMA_VERSION, "benchmark_version": version}

    if corpus_only and args.scan_pdfs:
        report["pdf_inspection"] = []
        existing_errors = {finding.record for finding in findings
                           if finding.severity == "error"}
        for document in corpus.documents:
            if document.local_filename not in existing_errors:
                result = inspect_pdf(
                    source_path(sources, document.local_filename), document.sha256
                )
                report["pdf_inspection"].append(asdict(result))
                findings.extend(result.findings)

    if not corpus_only:
        questions = read_records(
            directory / "annotations" / "questions.json", QuestionRecord, version
        )
        binding = corpus_binding(corpus, pages, chunks)
        planning = args.command == "plan-split"
        if planning and any(row.split is not None for row in questions):
            raise ValueError("Plan a split from unassigned question records")
        if not planning and args.split_manifest:
            questions = apply_split(
                questions, args.split_manifest, args.protocol, version, binding
            )
        findings.extend(validate_questions(
            questions, corpus, pages, chunks, args.protocol,
            require_splits=not planning,
        ))
        sufficiency = directory / "annotations" / "sufficiency.json"
        if sufficiency.exists():
            annotations = read_records(sufficiency, SufficiencyRecord, version)
            findings.extend(validate_sufficiency(annotations, questions, chunks, version))
            report["sufficiency_annotations"] = len(annotations)
        report["question_counts_by_answerability"] = dict(sorted(Counter(
            row.answerability for row in questions
        ).items()))
        rejected = {item.record for item in findings if item.severity == "error"}
        report["ordinary_retrieval_eligible"] = sum(
            row.answerability != "unanswerable"
            and row.annotation_status == "validated" and row.review.status == "approved"
            and bool(row.gold_evidence_groups)
            and row.question_id not in rejected
            for row in questions
        )
        report["approved_unanswerable_questions"] = sum(
            row.answerability == "unanswerable"
            and row.annotation_status == "validated" and row.review.status == "approved"
            and row.question_id not in rejected
            for row in questions
        )
        report["questions_awaiting_human_review"] = sum(
            row.review.status != "approved" for row in questions
        )
        if planning and not any(item.severity == "error" for item in findings):
            ratios = dict(zip(SPLITS, args.ratios, strict=True))
            report.update(plan_split(
                questions, chunks, args.protocol, seed=args.seed, ratios=ratios
            ))
            report["corpus_sha256"] = binding

    counts = Counter(item.severity for item in findings)
    report["finding_counts"] = dict(counts)
    report["findings"] = [asdict(item) for item in findings]
    report["validation_scope"] = "automated structural checks and review flags"
    emit(report)
    return int(bool(counts["error"]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pdf = commands.add_parser("inspect-pdf")
    pdf.add_argument("pdf", type=Path)
    pdf.add_argument("--sha256")
    corpus = commands.add_parser("check-corpus")
    corpus.add_argument("directory", type=Path)
    corpus.add_argument("--scan-pdfs", action="store_true")
    for name in ("validate", "plan-split"):
        subparser = commands.add_parser(name)
        subparser.add_argument("directory", type=Path)
        subparser.add_argument("--protocol", choices=PROTOCOLS, required=True)
        if name == "validate":
            subparser.add_argument("--split-manifest", type=Path)
        else:
            subparser.add_argument("--seed", type=int, default=42)
            subparser.add_argument("--ratios", nargs=3, type=float,
                                   default=[DEFAULT_RATIOS[key] for key in SPLITS])
    args = parser.parse_args()
    try:
        if args.command == "inspect-pdf":
            result = inspect_pdf(args.pdf, args.sha256)
            emit(asdict(result))
            return int(any(item.severity == "error" for item in result.findings))
        return check_directory(args)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        emit({"error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
