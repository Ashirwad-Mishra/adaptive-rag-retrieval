"""Build a separately versioned, reviewable refinement of the Phase 3D.1 pilot."""

import argparse
import csv
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from datetime import datetime, timezone
from html import escape
from io import StringIO
from pathlib import Path
from urllib.parse import quote

import pymupdf

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.identifiers import file_sha256, fingerprint, question_id
from app.benchmark_data.pilot import (
    REVIEW_FIELDS, check_prior_questions, create_candidate, eligible_groups,
    leakage_report, pinned_tokenizer, review_html, search_missing_evidence,
    search_text, verify_pilot,
)
from app.benchmark_data.processing import (
    INDEX_VERSION, SIZES, envelope, load_extraction, manifest_inputs,
)
from app.benchmark_data.schema import EvidenceGroup, QuestionRecord, read_json, read_records
from app.benchmark_data.validation import validate_questions

VERSION = "pilot-v2"
CONTENT_FIELDS = (
    "category", "difficulty", "question", "reference_answer", "essential_facts",
    "construction_rationale", "evidence_groups",
)
COMPLEXITY = {"single_passage": 1, "multiple_passages": 2,
              "multiple_documents": 3, "unanswerable": None}
HUMAN_FIELDS = (*REVIEW_FIELDS, "review_duration_minutes", "evidence_group_comments",
                "disagreement_flag", "disagreement_notes", "adjudication_required")


def apply_edit(draft: dict, edit: dict) -> dict:
    revised = {**draft, **{field: edit[field] for field in CONTENT_FIELDS if field in edit}}
    if "alternative_groups" in edit:
        revised["evidence_groups"] = [
            *revised["evidence_groups"], *edit["alternative_groups"],
        ]
    return revised


def stamp_identity(row: QuestionRecord, details: dict, original: QuestionRecord,
                   key: str, replacement: bool) -> tuple[QuestionRecord, dict]:
    qid = question_id(VERSION, key) if replacement else original.question_id
    family = f"pilot-family-v2:{fingerprint([VERSION, key])}" if replacement else original.family_id
    groups = {}
    for index, group in enumerate(row.gold_evidence_groups, 1):
        groups[group.group_id] = replace(group, group_id=f"{qid}:g{index}")
    row = replace(row, question_id=qid, family_id=family,
                  gold_evidence_groups=list(groups.values()),
                  provenance=replace(row.provenance, source=f"Phase 3D.2 local review/{key}"))
    details["question_id"] = qid
    for group in details["evidence_groups"]:
        group["group_id"] = groups[group["group_id"]].group_id
    return row, details


def check_pdf_pages(release: Path, documents: dict, pages: dict,
                    annotated: list[QuestionRecord]) -> int:
    """Independently match selected original PDF pages and all selected quotes."""
    by_document = defaultdict(set)
    for row in annotated:
        for group in row.gold_evidence_groups:
            for item in group.items:
                key = item.document_id, item.page_number
                if pages[key][item.start:item.end] != item.quote:
                    raise ValueError(f"Quote differs from its source page: {item.evidence_id}")
                by_document[item.document_id].add(item.page_number)
    for document, page_numbers in by_document.items():
        pdf = release / "source/pdfs" / documents[document].local_filename
        with pymupdf.open(pdf) as source:
            for number in page_numbers:
                original = source[number - 1].get_text()
                if original.strip() != pages[document, number]:
                    raise ValueError(f"Original PDF text replay differs: {pdf.name} p{number}")
    return sum(map(len, by_document.values()))


def evidence_carriers(annotated: list[QuestionRecord], by_page: dict,
                      details: dict, page_text: dict) -> list[dict]:
    results = []
    for row in annotated:
        for group in row.gold_evidence_groups:
            for item in group.items:
                if item.evidence_id in details:
                    roles = details[item.evidence_id]
                else:
                    raise ValueError(f"Evidence has no contribution: {item.evidence_id}")
                key = item.document_id, item.page_number
                equivalent = sorted(
                    chunk.chunk_id for chunk in by_page[key]
                    if chunk.chunk_id != item.chunk_id
                    and chunk.start <= item.start < item.end <= chunk.end
                )
                surface, mapping = search_text(page_text[key])
                cleaned, _ = search_text(item.quote)
                same_page_occurrences = [
                    [mapping[match.start()], mapping[match.end() - 1] + 1]
                    for match in re.finditer(re.escape(cleaned), surface)
                ]
                results.append({
                    "question_id": row.question_id, "group_id": group.group_id,
                    "evidence_id": item.evidence_id, "canonical_chunk_id": item.chunk_id,
                    "equivalent_overlapping_chunk_ids": equivalent,
                    "same_page_normalized_quote_occurrences": same_page_occurrences,
                    "contributes": roles["relevance"],
                })
    return results


def classify(row: QuestionRecord, annotation: dict, edit: dict) -> dict:
    absence = edit.get("absence_mechanism")
    if row.answerability == "unanswerable":
        default = "partial_answer" if absence == "partial_answerability" else "absence_adjudication"
    else:
        default = "single_passage"
    reasoning = annotation.get("reasoning", {
        "type": default, "depends": False,
        "why": "Use the annotated passage or adjudicate the missing evidence separately.",
    })
    if len(row.gold_evidence_groups) and row.answerability != "single_passage":
        if "reasoning" not in annotation:
            raise ValueError(f"Multi-item evidence requires an explicit reasoning label: {row.question_id}")
    levels = [annotation["retrieval_difficulty"], annotation["reasoning_difficulty"]]
    if any(level not in (1, 2, 3) for level in levels):
        raise ValueError("Difficulty axes must use the ordinal rubric")
    evidence = COMPLEXITY[row.answerability]
    if default == "partial_answer":
        evidence = 1
    return {
        "query_characteristics": annotation["query_characteristics"],
        "reasoning": reasoning,
        "evidence_scope": "partial_single_passage" if default == "partial_answer"
        else row.answerability,
        "phase3a_answerability": row.answerability,
        "difficulty_axes": dict(zip(("retrieval", "reasoning", "evidence"),
                                    [*levels, evidence], strict=True)),
        "difficulty_is_provisional": True,
        "answerability_detail": absence or "fully_answerable",
    }


def change_record(key: str, old: QuestionRecord, new: QuestionRecord, edit: dict,
                  evidence_info: dict, context: dict | None, old_info: dict) -> dict:
    comparison = {
        "question": [old.question, new.question],
        "reference_answer": [old.reference_answer, new.reference_answer],
        "category": [old.category, new.category], "difficulty": [old.difficulty, new.difficulty],
        "evidence_scope": [old.answerability, new.answerability],
        "essential_facts": [old_info["essential_facts"], evidence_info["essential_facts"]],
        "evidence_groups": [
            [[item.evidence_id for item in group.items] for group in record.gold_evidence_groups]
            for record in (old, new)
        ],
    }
    if edit.get("absence_mechanism"):
        comparison["answerability_detail"] = ["unanswerable", edit["absence_mechanism"]]
    if edit.get("replacement"):
        disposition = "replaced"
    elif edit and any(a != b for a, b in comparison.values()):
        disposition = "refined"
    else:
        disposition = "retained"
    evidence = [
        {"quote": item.quote, "page": item.page_number, "chunk_id": item.chunk_id,
         "paper_title": evidence_info["evidence"][item.evidence_id]["paper_title"]}
        for group in new.gold_evidence_groups for item in group.items
    ]
    if context:
        evidence.extend(context["evidence"])
    return {
        "intake_key": key, "original_question_id": old.question_id,
        "current_question_id": new.question_id,
        "replacement_id": new.question_id if disposition == "replaced" else None,
        "original_family_id": old.family_id, "current_family_id": new.family_id,
        "disposition": disposition,
        "reason": edit.get("reason", "Retain original wording, answer and evidence."),
        "changed_fields": [key for key, (a, b) in comparison.items() if a != b],
        "original_question": old.question, "revised_question": new.question,
        "original_reference_answer": old.reference_answer,
        "revised_reference_answer": new.reference_answer,
        "field_comparison": comparison, "supporting_evidence": evidence,
        "recommendation_author": "Codex AI-assisted editorial review",
        "human_status": "pending",
    }


def draft_csv(rows: list[QuestionRecord], changes: dict, annotations: dict,
              *, adjudication: bool = False) -> bytes:
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    human = (
        "reviewer_a_record", "reviewer_b_record", "fields_in_disagreement",
        "adjudicator_id_or_role", "adjudication_duration_minutes", "adjudication_decision",
        "adjudication_rationale", "final_evidence_group_ids",
    ) if adjudication else HUMAN_FIELDS
    writer.writerow((
        "question_id", "original_question_id", "intake_key", "original_question",
        "revised_question", "revision_reason", "category", "overall_difficulty",
        "query_characteristics", "reasoning_type", "retrieval_difficulty",
        "reasoning_difficulty", "evidence_complexity", "provisional_answerability",
        "evidence_group_ids", "ai_recommendation", *human,
    ))
    for row in rows:
        c = changes[row.question_id]
        a = annotations[row.question_id]
        axes = a["difficulty_axes"]
        writer.writerow((
            row.question_id, c["original_question_id"], c["intake_key"],
            c["original_question"], row.question, c["reason"], row.category, row.difficulty,
            "; ".join(a["query_characteristics"]), a["reasoning"]["type"],
            axes["retrieval"], axes["reasoning"], axes["evidence"], a["answerability_detail"],
            "; ".join(g.group_id for g in row.gold_evidence_groups), c["disposition"],
            *("" for _ in human),
        ))
    return stream.getvalue().encode("utf-8-sig")


def refined_html(rows: list[QuestionRecord], extras: dict, changes: dict,
                 annotations: dict, contexts: dict) -> str:
    page = review_html(rows, extras)
    page = page.replace("Phase 3D.1 pilot review", "Phase 3D.2 refined pilot review")
    page = page.replace(
        '<a href="review-template.csv">review CSV</a>',
        '<a href="review-template.csv">reviewer A CSV</a>, '
        '<a href="reviewer-b.csv">reviewer B CSV</a>, or '
        '<a href="adjudication.csv">adjudication CSV</a>',
    )
    for row in rows:
        c = changes[row.question_id]
        a = annotations[row.question_id]
        axes = a["difficulty_axes"]
        marker = f'<article id="q{c["intake_key"]}"><h2>'
        cut = page.index("</h2>", page.index(marker)) + len("</h2>")
        annotation = (
            f'<p>Query characteristics · {escape(", ".join(a["query_characteristics"]))}</p>'
            f'<p>Reasoning · {escape(a["reasoning"]["type"])}. '
            f'{escape(a["reasoning"]["why"])}</p>'
            f'<p>Ordinal difficulty · retrieval {axes["retrieval"]} · '
            f'reasoning {axes["reasoning"]} · evidence {axes["evidence"] or "ungraded"}</p>'
            '<details><summary>Original wording and AI-assisted recommendation</summary>'
            f'<p>{escape(c["original_question"])}</p>'
            f'<p>Original ID <code>{escape(c["original_question_id"])}</code></p>'
            f'<p>{escape(c["disposition"])} · {escape(c["reason"])}</p></details>'
            '<p>Independent human decision pending. Record review time, disagreement, '
            'and any adjudication in the separate CSV sheets.</p>'
        )
        if row.question_id in contexts:
            context = contexts[row.question_id]
            annotation += f'<h3>{escape(a["answerability_detail"].replace("_", " "))}</h3>'
            if context["supported_portion"]:
                annotation += (
                    f'<p>Supported portion · {escape(context["supported_portion"])}</p>'
                    f'<p>Missing portion · {escape(context["missing_portion"])}</p>'
                )
            for item in context["evidence"]:
                href = f'../../source/pdfs/{quote(item["source_filename"])}#page={item["page"]}'
                annotation += (
                    f'<figure><blockquote>{escape(item["quote"])}</blockquote>'
                    f'<figcaption><a href="{escape(href)}">{escape(item["paper_title"])}</a>, '
                    f'PDF page {item["page"]} · {escape(context["role"])}</figcaption></figure>'
                )
        remaining = page[cut:]
        if a["answerability_detail"] == "partial_answerability":
            end = remaining.index("</article>")
            legacy_label = "<p>Corpus-unanswerable candidate requiring adjudication.</p>"
            revised_label = "<p>Only the supported portion has annotated evidence.</p>"
            remaining = remaining[:end].replace(legacy_label, revised_label) + remaining[end:]
        page = page[:cut] + annotation + remaining
    return page


def changed_markdown(changes: dict) -> str:
    lines = ["# Pilot v2 question-level changes", "",
             "Every recommendation below was produced by AI-assisted editorial review.", ""]
    for c in changes.values():
        if c["disposition"] == "retained":
            continue
        lines.extend([
            f'## Q{c["intake_key"]} · {c["disposition"]}', "",
            f'Original ID `{c["original_question_id"]}`', "",
            f'Current ID `{c["current_question_id"]}`', "",
            f'**Original**  {c["original_question"]}', "",
            f'**Revised**  {c["revised_question"]}', "",
            c["reason"], "",
        ])
        if c["revised_reference_answer"]:
            lines.extend([f'**Draft answer**  {c["revised_reference_answer"]}', ""])
        if c["supporting_evidence"]:
            lines.extend(["**Supporting or adjudication evidence**", ""])
            for e in c["supporting_evidence"]:
                lines.extend([
                    f'- *{e["paper_title"]}*, PDF page {e["page"]}. '
                    f'“{" ".join(e["quote"].split())}”',
                ])
            lines.append("")
    return "\n".join(lines) + "\n"


def support_context(
    draft: dict, edit: dict, row: QuestionRecord, author,
) -> tuple[QuestionRecord, dict]:
    """Validate absence context without treating it as full-answer gold."""
    context_draft = {
        **draft, "category": "factual", "reference_answer": (
            edit.get("supported_portion") or "Evidence for human adjudication."
        ), "essential_facts": ["Source context for adjudication."],
        "evidence_groups": edit["context_groups"],
    }
    support, details = author(context_draft)
    quotes = [
        {"quote": item.quote, "page": item.page_number, "chunk_id": item.chunk_id,
         "evidence_id": item.evidence_id, "document_id": item.document_id,
         "normalized_page_start": item.start, "normalized_page_end": item.end,
         **details["evidence"][item.evidence_id]}
        for group in support.gold_evidence_groups for item in group.items
    ]
    context = {
        "status": "pending_human_adjudication", "role": edit["context_role"],
        "supported_portion": edit.get("supported_portion"),
        "missing_portion": edit.get("missing_portion"),
        "question_id": row.question_id, "evidence": quotes,
        "context_groups": [[item.evidence_id for item in group.items]
                           for group in support.gold_evidence_groups],
    }
    return support, context


def protect_phase3d1(release: Path) -> dict:
    directory = release / "pilot/pilot-v1"
    verify_pilot(directory)
    provenance = read_json(directory / "provenance.json")
    repo = Path(__file__).resolve().parents[2]
    protected = {
        "builder": (repo / "app/benchmark_data/pilot.py", provenance["builder_sha256"]),
        "intake": (directory.parent / "construction-intake-v1.json",
                   provenance["intake_sha256"]),
        "methodology": (directory.parent / "methodology-v1.md",
                        file_sha256(directory / "methodology.md")),
    }
    for path, digest in protected.values():
        if file_sha256(path) != digest:
            raise ValueError(f"Protected Phase 3D.1 file differs: {path}")
    return {path.name: file_sha256(path) for path in sorted(directory.iterdir())}


def validate_revision(rows: list[QuestionRecord], context_rows: list,
                      manifest, pages, chunks) -> dict:
    protocols = ("fixed_corpus", "unseen_document")
    findings = {
        protocol: [asdict(item) for item in validate_questions(
            rows, manifest, pages, chunks, protocol, require_splits=False,
        )] for protocol in protocols
    }
    for row in context_rows:
        errors = validate_questions(
            [row], manifest, pages, chunks, "fixed_corpus", require_splits=False,
        )
        if any(item.severity == "error" for item in errors):
            raise ValueError(f"Invalid absence evidence: {errors}")
    if any(item["severity"] == "error" for group in findings.values() for item in group):
        raise ValueError(f"Invalid pilot revision: {findings}")
    if any(row.split is not None or row.review.status != "pending"
           or row.annotation_status != "draft" for row in rows):
        raise ValueError("Refinement must preserve the pending, unsplit review status")
    return findings


def build_refinement(release: Path) -> Path:
    start_hashes = protect_phase3d1(release)
    pilot = release / "pilot"
    directory = pilot / VERSION
    if directory.exists():
        raise FileExistsError(f"Refinement already published: {directory}")
    previous = pilot / "pilot-v1"
    old_rows = read_records(previous / "candidate-questions.json", QuestionRecord, release.name)
    old_meta = read_json(previous / "evidence-provenance.json")["records"]
    intake = read_json(previous / "construction-intake.json")["records"]
    plan_file = pilot / "refinement-intake-v2.json"
    plan = read_json(plan_file)
    if plan["schema_version"] != 1 or plan["pilot_version"] != VERSION:
        raise ValueError("Unsupported refinement version")
    if {row["key"] for row in intake} != set(plan["annotations"]):
        raise ValueError("Every draft needs v2 annotation metadata")

    manifest, subsets, _ = manifest_inputs(release)
    _, pages, chunks = load_extraction(release)
    documents = {doc.document_id: doc for doc in manifest.documents}
    by_location = {(page.document_id, page.page_number): page.text for page in pages}
    by_page = defaultdict(list)
    for chunk in chunks:
        by_page[chunk.document_id, chunk.page_number].append(chunk)
    extracted = release / "extracted"
    page_details = {
        (record["document_id"], record["page_number"]): record
        for record in read_json(extracted / "page-provenance.json")["records"]
    }
    domains = {item["document_id"]: item["primary_domain"] for item in subsets[50]["documents"]}
    index = release / "indexes" / INDEX_VERSION
    measure, tokenizer = pinned_tokenizer(index)
    timestamp = datetime.now(timezone.utc).isoformat()

    def author(draft: dict) -> tuple:
        return create_candidate(
            draft, by_location, by_page, documents, domains, page_details, measure, timestamp,
        )

    rows = []
    contexts = {}
    contexts_for_validation = []
    changes = {}
    extras = {}
    metadata = {}
    missing = []
    locations = {}
    normalized = {
        location: search_text(text)[0] for location, text in by_location.items()
    }
    for old, baseline, original_draft in zip(old_rows, old_meta, intake, strict=True):
        key = original_draft["key"]
        edit = plan["edits"].get(key, {})
        if old.question_id != question_id("pilot-v1", key) or baseline["intake_key"] != key:
            raise ValueError("Pilot v1 row order or identity does not match intake")
        draft = apply_edit(original_draft, edit)
        row, details = author(draft)
        row, details = stamp_identity(row, details, old, key, edit.get("replacement", False))
        annotation = classify(row, plan["annotations"][key], edit)
        context = None
        if row.answerability == "unanswerable":
            support, context = support_context(draft, edit, row, author)
            contexts_for_validation.append(support)
            contexts[row.question_id] = context
            candidate = {
                "question_id": row.question_id, "intake_key": key,
                "mechanism": edit["absence_mechanism"], "question": row.question,
                "interpretation": edit["search_interpretation"], "review_status": "pending",
                "search": search_missing_evidence(
                    edit["search_terms"], normalized, documents, set(row.source_document_ids),
                ), "context": context,
            }
            missing.append(candidate)
        rows.append(row)
        extras[row.question_id] = details
        metadata[row.question_id] = annotation
        locations.update(details["evidence"])
        changes[row.question_id] = change_record(key, old, row, edit, details, context, baseline)

    findings = validate_revision(rows, contexts_for_validation, manifest, pages, chunks)
    original_pages = check_pdf_pages(release, documents, by_location,
                                     rows + contexts_for_validation)
    alternatives = evidence_carriers(rows, by_page, locations, by_location)
    leakage = leakage_report(rows, chunks)
    repo = Path(__file__).resolve().parents[2]
    prior = sorted((repo / "data/evaluation").glob("*.json")) + [index / "diagnostic-queries.json"]
    leakage["prior_question_overlap"] = check_prior_questions(rows, prior, repo)
    if (leakage["prior_question_overlap"]["exact"] or leakage["prior_question_overlap"]["near"]
            or leakage["exact_normalized_duplicate_count"]):
        raise ValueError("Detected potential question reuse")
    subset_membership = {
        size: set(read_json(extracted / f"subset-{size}.json")["chunk_ids"])
        for size in SIZES
    }
    eligibility = {
        row.question_id: {size: eligible_groups(row, subset_membership[size]) for size in SIZES}
        for row in rows
    }
    scope = Counter(row.answerability for row in rows)
    answerability = Counter(
        "partial" if meta["answerability_detail"] == "partial_answerability"
        else "fully_answerable" if row.answerability != "unanswerable"
        else "provisionally_unanswerable"
        for row in rows for meta in (metadata[row.question_id],)
    )
    gold = {item.chunk_id for row in rows for group in row.gold_evidence_groups for item in group.items}
    counts = {
        "total": len(rows),
        "change_counts": dict(Counter(c["disposition"] for c in changes.values())),
        "categories": dict(Counter(row.category for row in rows)),
        "overall_difficulty": dict(Counter(row.difficulty for row in rows)),
        "difficulty_axes": {
            axis: dict(Counter(str(item["difficulty_axes"][axis]) for item in metadata.values()))
            for axis in ("retrieval", "reasoning", "evidence")
        },
        "reasoning_types": dict(Counter(a["reasoning"]["type"] for a in metadata.values())),
        "reasoning_dependency_count": sum(a["reasoning"]["depends"] for a in metadata.values()),
        "evidence_scope": dict(Counter(a["evidence_scope"] for a in metadata.values())),
        "phase3a_evidence_projection": dict(scope), "answerability": dict(answerability),
        "domains": dict(Counter(x["domain"] for x in extras.values())),
        "query_characteristics": dict(Counter(
            tag for a in metadata.values() for tag in a["query_characteristics"]
        )),
        "eligible_fully_answerable": {
            size: sum(bool(by_size[size]) for by_size in eligibility.values()) for size in SIZES
        },
        "source_papers_with_gold": len({
            item.document_id for row in rows for group in row.gold_evidence_groups
            for item in group.items
        }),
        "gold_groups": sum(len(row.gold_evidence_groups) for row in rows),
        "gold_occurrences": len(alternatives), "distinct_canonical_gold_chunks": len(gold),
        "questions_with_alternatives": sum(len(row.gold_evidence_groups) > 1 for row in rows),
        "gold_occurrences_with_equivalent_overlapping_chunks": sum(
            bool(row["equivalent_overlapping_chunk_ids"]) for row in alternatives
        ),
        "gold_occurrences_in_over_limit_chunks": sum(
            locations[e["evidence_id"]]["chunk_exceeds_limit"] for e in alternatives
        ),
        "gold_token_statuses": dict(Counter(
            locations[e["evidence_id"]]["evidence_token_status"] for e in alternatives
        )),
    }
    if len(rows) != 50 or sorted(counts["domains"].values()) != [10] * 5:
        raise ValueError("Pilot refinement must preserve candidate and domain totals")
    if len({item["mechanism"] for item in missing}) != 5:
        raise ValueError("The five provisional absence mechanisms must stay distinct")

    alternative_analysis = {
        "scope": "Full-answer evidence only; absence contexts are recorded separately.",
        "questions_with_multiple_sufficient_groups": [
            details["intake_key"] for row in rows for details in (extras[row.question_id],)
            if len(row.gold_evidence_groups) > 1
        ],
        "reviewed_proposals": {
            "Q02": "Existing two passages retained. Short duplicate stat mentions alone do not preserve scope.",
            "Q06": "Page 2 describes both ideas but splits the rationale across windows; the existing complete passage is retained.",
            "Q12": "Add the comparable-performance and task list claim in the introduction.",
            "Q15": "Add the methods passage on splitting feed-forward blocks and combining the new experts.",
            "Q22": "Add the abstract passage with both filters and the numerator; the result paragraph alone omits the sale/sharing filter.",
            "Q42": "Keep the existing complete comparison on page 3; the abstract statement crosses a chunk boundary.",
            "Q49": "Keep separate optimizer and field-result passages. The field summary alone does not identify Optuna and GNPy.",
        },
        "audit_method": (
            "Scan all annotated spans for overlapping full-quote carriers and reoccurrence "
            "on their source page. Manually inspect plausible alternatives where noted. "
            "Only independently sufficient groups are added."
        ),
        "gold_evidence_carriers": alternatives,
    }

    outputs = {
        "candidate-questions.json": envelope(release.name, [asdict(row) for row in rows]),
        "question-changes.json": {"pilot_version": VERSION, "records": list(changes.values())},
        "revision-metadata.json": {"schema_version": 1, "records": metadata},
        "evidence-provenance.json": {"schema_version": 1, "records": list(extras.values())},
        "distribution-report.json": counts,
        "scalability-eligibility.json": {"fully_answerable_groups_by_subset": eligibility},
        "potential-leakage.json": leakage,
        "alternative-evidence.json": alternative_analysis,
        "unanswerable-search.json": {
            "scope": "Provisional. No held-out judgments or definitive absence labels.",
            "method": "Case-insensitive substring search after line-break joining across all pages.",
            "papers_scanned": len(documents), "pages_scanned": len(pages), "candidates": missing,
        },
        "structural-validation.json": {
            "status": "passed", "findings": findings, "source_pdf_pages_replayed": original_pages,
            "context_records_validated_separately": len(contexts_for_validation),
            "human_approval_count": 0, "split_count": 0,
        },
        "provenance.json": {
            "schema_version": 1, "pilot_version": VERSION, "benchmark_version": release.name,
            "index_version": INDEX_VERSION, "recorded_at": timestamp,
            "builder_sha256": file_sha256(Path(__file__)), "plan_sha256": file_sha256(plan_file),
            "pilot_v1_sha256": start_hashes, "tokenizer": tokenizer,
        },
    }
    with tempfile.TemporaryDirectory(prefix=".pilot-v2-", dir=pilot) as temp:
        stage = Path(temp) / VERSION
        stage.mkdir()
        for filename, value in outputs.items():
            atomic_json(stage / filename, value)
        shutil.copyfile(plan_file, stage / "refinement-intake.json")
        shutil.copyfile(pilot / "methodology-v2.md", stage / "methodology.md")
        atomic_bytes(stage / "question-changes.md", changed_markdown(changes).encode("utf-8"))
        atomic_bytes(stage / "review.html",
                     refined_html(rows, extras, changes, metadata, contexts).encode("utf-8"))
        reviewer = draft_csv(rows, changes, metadata)
        atomic_bytes(stage / "review-template.csv", reviewer)
        atomic_bytes(stage / "reviewer-b.csv", reviewer)
        atomic_bytes(stage / "adjudication.csv",
                     draft_csv(rows, changes, metadata, adjudication=True))
        checksums = "".join(
            f"{file_sha256(path)}  {path.name}\n" for path in sorted(stage.iterdir())
        )
        atomic_bytes(stage / "SHA256SUMS.txt", checksums.encode("utf-8"))
        verify_pilot(stage)
        if protect_phase3d1(release) != start_hashes:
            raise ValueError("Phase 3D.1 inventory changed during refinement")
        stage.rename(directory)
    return directory


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "verify"))
    parser.add_argument("release", type=Path)
    args = parser.parse_args()
    release = args.release.resolve()
    parent = Path(__file__).resolve().parents[2] / "data/benchmarks"
    if release.parent != parent:
        parser.error("Expected a version directory under data/benchmarks")
    if args.stage == "build":
        print(build_refinement(release))
    else:
        destination = release / "pilot" / VERSION
        verify_pilot(destination)
        print(f"Verified {destination}")


if __name__ == "__main__":
    main()
