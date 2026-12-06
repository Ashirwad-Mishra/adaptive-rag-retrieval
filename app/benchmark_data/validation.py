"""Structural checks for questions, leakage, and human sufficiency annotations."""

from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from typing import get_args

from app.benchmark_data.corpus import Finding
from app.benchmark_data.identifiers import context_id, valid_sha256
from app.benchmark_data.schema import (
    Answerability, Category, ChunkRecord, CorpusManifest, Difficulty, EvidenceItem,
    ExtractedPage, Protocol, Provenance, QuestionRecord, Review, SufficiencyRecord,
)
from app.benchmark_data.splitting import (
    SPLITS, connected_questions, near_duplicate_pairs, normalized_question,
    question_documents,
)


def dated_timestamp(value: str | None) -> bool:
    if not value:
        return False
    try:
        return datetime.fromisoformat(value).utcoffset() is not None
    except ValueError:
        return False


def check_provenance(
    provenance: Provenance, review: Review, record: str
) -> list[Finding]:
    findings = []
    if (not all(value.strip() for value in (
            provenance.annotator_id, provenance.annotator_role, provenance.source))
            or not dated_timestamp(provenance.recorded_at)):
        findings.append(Finding("error", "provenance", record,
                                "Require actor, role, source and offset-aware timestamp"))
    if review.status != "pending" and (
        not review.reviewer_id or not review.reviewer_id.strip()
        or review.reviewer_role != "human"
        or not dated_timestamp(review.reviewed_at)
    ):
        findings.append(Finding("error", "review_provenance", record,
                                "Reviewed records need a human reviewer and timestamp"))
    if review.status == "approved" and review.reviewer_id == provenance.annotator_id:
        findings.append(Finding("error", "independent_review", record,
                                "Approval requires a distinct reviewer"))
    return findings


def _overlap(left: EvidenceItem, right: EvidenceItem) -> bool:
    return (left.document_id == right.document_id
            and left.page_number == right.page_number
            and max(left.start, right.start) < min(left.end, right.end))


def _one_chunk_covers(items: list[EvidenceItem], by_page: dict) -> bool:
    locations = {(item.document_id, item.page_number) for item in items}
    if len(locations) != 1:
        return False
    start = min(item.start for item in items)
    end = max(item.end for item in items)
    return any(
        chunk.start <= start < end <= chunk.end
        for chunk in by_page.get(next(iter(locations)), [])
    )


def validate_questions(
    questions: list[QuestionRecord], manifest: CorpusManifest,
    pages: list[ExtractedPage], chunks: list[ChunkRecord], protocol: Protocol,
    *, require_splits: bool = True,
) -> list[Finding]:
    if protocol not in ("fixed_corpus", "unseen_document"):
        raise ValueError(f"Unknown split protocol {protocol!r}")
    findings = []
    documents = {row.document_id for row in manifest.documents}
    page_by_location = {
        (page.document_id, page.page_number): page for page in pages
    }
    by_chunk = {chunk.chunk_id: chunk for chunk in chunks}
    chunks_by_page = defaultdict(list)
    for chunk in chunks:
        chunks_by_page[chunk.document_id, chunk.page_number].append(chunk)
    id_counts = Counter(row.question_id for row in questions)

    def error(code: str, question_id: str, detail: str) -> None:
        findings.append(Finding("error", code, question_id, detail))

    for row in questions:
        qid = row.question_id
        prefix, _, digest = qid.partition(":")
        if prefix != "question-v1" or not valid_sha256(digest):
            error("invalid_question_id", qid, "Expected a versioned question ID")
        if id_counts[qid] > 1:
            error("duplicate_question_id", qid, "Question ID occurs more than once")
        if not normalized_question(row.question) or not row.family_id.strip():
            error("question_text_or_family", qid, "Question text and family ID are required")
        if row.category not in get_args(Category):
            error("invalid_category", qid, "Unknown or missing category")
        if row.difficulty not in get_args(Difficulty):
            error("invalid_difficulty", qid, "Unknown or missing difficulty")
        if row.answerability not in get_args(Answerability):
            error("invalid_answerability", qid, "Unknown answerability label")
        if (row.split is None and require_splits) or (
            row.split is not None and row.split not in SPLITS
        ):
            error("invalid_split", qid, "Expected a valid split")
        if not row.source_document_ids:
            error("missing_source_documents", qid, "Identify provenance documents")
        if set(row.source_document_ids) - documents:
            error("invalid_document", qid, "Source document is absent from manifest")
        findings.extend(check_provenance(row.provenance, row.review, qid))
        if row.annotation_status == "validated" and row.review.status != "approved":
            error("missing_human_review", qid, "Validated questions need approval")

        if row.category == "multi_hop" and row.answerability not in (
            "multiple_passages", "multiple_documents"
        ):
            error("multi_hop_scope", qid, "Multi-hop requires distinct evidence units")
        if row.answerability == "unanswerable":
            if row.reference_answer is not None or row.gold_evidence_groups:
                error("unanswerable_gold", qid,
                      "Unanswerable items require null answer and no gold evidence")
        else:
            if not row.reference_answer or not row.reference_answer.strip():
                error("missing_reference_answer", qid, "Answerable row requires an answer")
            if not row.gold_evidence_groups:
                error("missing_gold", qid, "Answerable row requires a gold evidence set")

        evidence_ids = {}
        group_ids = set()
        signatures = set()
        for group in row.gold_evidence_groups:
            if not group.group_id.strip() or group.group_id in group_ids:
                error("invalid_group_id", qid, "Evidence group IDs must be unique")
            group_ids.add(group.group_id)
            items = group.items
            group_docs = {item.document_id for item in items}
            locations = {
                (item.document_id, item.page_number, item.start, item.end)
                for item in items
            }
            signature = frozenset(locations)
            if not items or len(locations) != len(items) or signature in signatures:
                error("invalid_group", qid, "Empty or duplicate evidence within groups")
            signatures.add(signature)
            if row.answerability == "single_passage" and len(items) != 1:
                error("single_passage", qid, "Each sufficient set needs one passage")
            if row.answerability in ("multiple_passages", "multiple_documents"):
                if (len({item.chunk_id for item in items}) < 2
                        or any(_overlap(a, b) for a, b in combinations(items, 2))):
                    error("distinct_evidence", qid,
                          "Each set needs at least two distinct, nonoverlapping units")
                if row.answerability == "multiple_documents" and len(group_docs) < 2:
                    error("multiple_documents", qid, "Each set needs multiple documents")
                if row.answerability == "multiple_passages" and len(group_docs) != 1:
                    error("multiple_passages", qid, "Use multiple_documents for cross-paper sets")
                if len(items) > 1 and _one_chunk_covers(items, chunks_by_page):
                    error("one_chunk_covers_group", qid,
                          "One indexed chunk contains all annotated evidence in this set")

            if len({item.evidence_id for item in items}) != len(items):
                error("duplicate_evidence_id", qid, "Evidence IDs repeat within a group")
            for item in items:
                previous = evidence_ids.setdefault(item.evidence_id, item)
                if not item.evidence_id.strip() or previous != item:
                    error("invalid_evidence_id", qid, "Evidence IDs must identify one exact item")
                if item.document_id not in documents:
                    error("invalid_document", qid, item.document_id)
                page = page_by_location.get((item.document_id, item.page_number))
                chunk = by_chunk.get(item.chunk_id)
                if page is None:
                    error("invalid_page", qid, item.evidence_id)
                if chunk is None:
                    error("invalid_chunk", qid, item.chunk_id)
                elif (chunk.document_id != item.document_id
                      or chunk.page_number != item.page_number
                      or not chunk.start <= item.start < item.end <= chunk.end):
                    error("evidence_location", qid, item.evidence_id)
                if page is not None and (
                    not 0 <= item.start < item.end <= len(page.text)
                    or not item.quote.strip()
                    or page.text[item.start:item.end] != item.quote
                ):
                    error("quotation_mismatch", qid, item.evidence_id)

    normalized = defaultdict(list)
    family_splits = defaultdict(set)
    chunk_splits = defaultdict(set)
    document_splits = defaultdict(set)
    for row in questions:
        key = normalized_question(row.question)
        if key:
            normalized[key].append(row.question_id)
        if row.split not in SPLITS:
            continue
        family_splits[row.family_id].add(row.split)
        for document in sorted(question_documents(row)):
            document_splits[document].add(row.split)
        for group in row.gold_evidence_groups:
            for item in group.items:
                chunk_splits[item.chunk_id].add(row.split)
    for ids in normalized.values():
        if len(ids) > 1:
            error("exact_duplicate_question", ids[0], ", ".join(sorted(ids)))
    checked = [("shared_family", family_splits), ("shared_evidence", chunk_splits)]
    if protocol == "unseen_document":
        checked.append(("document_overlap", document_splits))
    for code, groups in checked:
        for key, splits in sorted(groups.items()):
            if len(splits) > 1:
                error(code, key, ", ".join(sorted(splits)))

    near_pairs = near_duplicate_pairs(questions)
    for left, right, similarity in near_pairs:
        findings.append(Finding("warning", "potential_near_duplicate", left,
                                f"{right} shares lexical similarity {similarity:.3f}"))
    has_source_groups = all(row.source_document_ids for row in questions)
    if len(id_counts) == len(questions) and (protocol == "fixed_corpus" or has_source_groups):
        groups, _ = connected_questions(questions, chunks, protocol, near_pairs)
        by_id = {row.question_id: row for row in questions}
        for group in groups:
            splits = {by_id[qid].split for qid in group if by_id[qid].split in SPLITS}
            if len(splits) > 1:
                error("cross_split_component", group[0],
                      f"Connected group of {len(group)} spans {', '.join(sorted(splits))}")
    findings.extend(balance_findings(questions))
    return findings


def balance_findings(questions: list[QuestionRecord]) -> list[Finding]:
    findings = []
    global_categories = Counter(row.category for row in questions)
    if len(questions) >= len(get_args(Category)):
        missing = sorted(set(get_args(Category)) - global_categories.keys())
        if missing:
            findings.append(Finding("warning", "category_coverage", "dataset",
                                    f"Missing categories: {', '.join(missing)}"))
    for split in SPLITS:
        rows = [row for row in questions if row.split == split]
        if len(rows) < 5:
            continue
        categories = Counter(row.category for row in rows)
        largest_delta = max(
            abs(categories[category] / len(rows) - count / len(questions))
            for category, count in global_categories.items()
        )
        if largest_delta > 0.20:
            findings.append(Finding("warning", "category_imbalance", split,
                                    f"Maximum category share deviation {largest_delta:.1%}"))
        shares = Counter(doc for row in rows for doc in question_documents(row))
        if shares:
            document, largest_count = shares.most_common(1)[0]
            if largest_count / len(rows) > 0.40:
                findings.append(Finding("warning", "document_imbalance", split,
                                        f"{document} covers {largest_count}/{len(rows)} questions"))
    return findings


def validate_sufficiency(
    annotations: list[SufficiencyRecord], questions: list[QuestionRecord],
    chunks: list[ChunkRecord], version: str,
) -> list[Finding]:
    """Check human annotation records and coverage against retrieved spans."""
    findings = []
    by_question = {row.question_id: row for row in questions}
    by_chunk = {chunk.chunk_id: chunk for chunk in chunks}
    ids = Counter(row.annotation_id for row in annotations)
    approved = defaultdict(set)

    def error(code: str, record: str, detail: str) -> None:
        findings.append(Finding("error", code, record, detail))

    for row in annotations:
        key = row.annotation_id
        if not key.strip() or ids[key] > 1:
            error("annotation_id", key, "Annotation IDs must be nonempty and unique")
        question = by_question.get(row.question_id)
        if question is None:
            error("unknown_question", key, row.question_id)
            continue
        expected = context_id(version, row.question_id, row.ranked_chunks)
        if row.context_id != expected:
            error("context_id", key, "Context fingerprint differs from ranked contents")
        ranks = [hit.rank for hit in row.ranked_chunks]
        if ranks != list(range(1, len(ranks) + 1)):
            error("context_rank", key, "Expected contiguous one-based ranks")
        retrieved = []
        for hit in row.ranked_chunks:
            if hit.chunk_id not in by_chunk:
                error("invalid_retrieved_chunk", key, hit.chunk_id)
            else:
                retrieved.append(by_chunk[hit.chunk_id])
        findings.extend(check_provenance(row.provenance, row.review, key))
        if row.provenance.method != "human" or not row.rationale.strip():
            error("human_sufficiency", key, "A human label and rationale are required")
        if row.review.status == "approved":
            approved[row.context_id].add(row.label)
        coverage = {item.group_id: item for item in row.coverage}
        group_ids = {group.group_id for group in question.gold_evidence_groups}
        if len(coverage) != len(row.coverage) or coverage.keys() != group_ids:
            error("coverage_groups", key, "Coverage must enumerate every gold group once")
        complete_groups = []
        for group in question.gold_evidence_groups:
            if group.group_id not in coverage:
                continue
            annotated = coverage[group.group_id]
            present = {
                item.evidence_id for item in group.items
                if any(chunk.document_id == item.document_id
                       and chunk.page_number == item.page_number
                       and chunk.start <= item.start < item.end <= chunk.end
                       for chunk in retrieved)
            }
            all_ids = {item.evidence_id for item in group.items}
            if (sorted(annotated.covered_evidence_ids) != sorted(present)
                    or sorted(annotated.missing_evidence_ids) != sorted(all_ids - present)):
                error("coverage_items", key, f"Coverage differs from {group.group_id}")
            if present == all_ids and all_ids:
                complete_groups.append(group.group_id)
        if row.label == "sufficient" and not complete_groups:
            findings.append(Finding("warning", "sufficiency_without_gold_group", key,
                                    "Adjudicate the label or annotate new valid evidence"))
        if row.label == "insufficient" and complete_groups:
            findings.append(Finding("warning", "covered_group_but_insufficient", key,
                                    "Adjudicate coverage versus answer sufficiency"))
    for context, labels in approved.items():
        if {"sufficient", "insufficient"} <= labels:
            findings.append(Finding("warning", "conflicting_approved_labels", context,
                                    "Conflicting labels need human adjudication"))
    return findings
