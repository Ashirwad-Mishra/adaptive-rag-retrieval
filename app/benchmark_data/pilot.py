"""Build and inspect the local Phase 3D.1 pilot without running retrieval."""

import argparse
import csv
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import asdict, replace
from datetime import datetime, timezone
from html import escape
from io import StringIO
from itertools import combinations
from pathlib import Path
from urllib.parse import quote

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.embeddings_local import CACHE_FILE, offline_environment, read_cache
from app.benchmark_data.identifiers import file_sha256, fingerprint, question_id
from app.benchmark_data.processing import (
    INDEX_VERSION, SIZES, envelope, load_extraction, manifest_inputs,
)
from app.benchmark_data.schema import (
    ChunkRecord, CorpusManifest, EvidenceGroup, EvidenceItem, Provenance, QuestionRecord, Review,
    read_json, read_records,
)
from app.benchmark_data.splitting import (
    connected_questions, near_duplicate_pairs, normalized_question,
)
from app.benchmark_data.validation import validate_questions

VERSION = "pilot-v1"
PROTOCOLS = ("fixed_corpus", "unseen_document")
REVIEW_FIELDS = (
    "question_correctness", "answer_correctness", "evidence_sufficiency",
    "evidence_necessity", "category_correctness", "difficulty_correctness",
    "answerability_correctness", "decision", "reviewer_comments",
    "reviewer_id_or_role",
)
DEHYPHENATE = re.compile(r"(?<=\w)-[ \t]*\n[ \t]*(?=\w)")
TARGETS = {
    "category": {"definition": 6, "factual": 9, "conceptual": 9, "causal": 7,
                 "comparative": 5, "procedural": 6, "multi_hop": 8},
    "difficulty": {"easy": 15, "medium": 22, "hard": 13},
    "answerability": {"answerable": 45, "unanswerable": 5},
}


def search_text(text: str) -> tuple[str, list[int]]:
    """Make whitespace-flexible authoring anchors and retain exact page offsets."""
    removed = set()
    for match in DEHYPHENATE.finditer(text):
        removed.update(range(match.start(), match.end()))
    characters = []
    mapping = []
    for index, character in enumerate(text):
        if index in removed:
            continue
        if character.isspace():
            if not characters or characters[-1] == " ":
                continue
            character = " "
        characters.append(character)
        mapping.append(index)
    return "".join(characters), mapping


def locate_evidence(
    item: dict, text: str, chunks: list[ChunkRecord],
) -> tuple[EvidenceItem, ChunkRecord]:
    """Resolve one exact quotation and choose its containing chunk by margin."""
    normalized, mapping = search_text(text)
    candidates = {}
    closing = re.compile(re.escape(item["closing"]), re.IGNORECASE)
    for first in re.finditer(re.escape(item["opening"]), normalized, re.IGNORECASE):
        last = closing.search(normalized, first.start())
        if last is None:
            continue
        start = mapping[first.start()]
        end = mapping[last.end() - 1] + 1
        covering = [
            chunk for chunk in chunks
            if chunk.start <= start < end <= chunk.end
        ]
        if covering:
            candidates[start, end] = covering
    if len(candidates) != 1:
        raise ValueError(f"Evidence requires one identifiable indexed span: {item}")
    (start, end), covering = next(iter(candidates.items()))
    chunk = min(covering, key=lambda row: (
        -min(start - row.start, row.end - end), row.start, row.chunk_id,
    ))
    digest = fingerprint([chunk.document_id, chunk.page_number, start, end])
    return EvidenceItem(
        f"pilot-evidence-v1:{digest}", chunk.document_id, chunk.page_number,
        chunk.chunk_id, start, end, text[start:end],
    ), chunk


def eligible_groups(question: QuestionRecord, chunk_ids: set[str]) -> list[str]:
    return [
        group.group_id for group in question.gold_evidence_groups
        if all(item.chunk_id in chunk_ids for item in group.items)
    ]


def truncation_status(
    full: list[tuple[int, int]], retained: list[tuple[int, int]],
    start: int, end: int,
) -> str:
    overlapping = {
        (left, right) for left, right in full
        if left < right and max(left, start) < min(right, end)
    }
    observed = overlapping.intersection(retained)
    if not overlapping:
        return "no_content_tokens"
    if not observed:
        return "beyond_truncation"
    if observed == overlapping:
        return "fully_retained"
    return "partially_truncated"


def pinned_tokenizer(directory: Path) -> tuple[Callable, dict]:
    """Load only the pinned tokenizer and cross-check its counts with the cache."""
    offline_environment()
    from huggingface_hub.constants import HF_HUB_CACHE
    from transformers import AutoTokenizer

    manifest = read_json(directory / "embedding-manifest.json")
    configuration = manifest["configuration"]
    model = configuration["model"]
    revision = configuration["model_revision"]
    snapshot = Path(HF_HUB_CACHE) / ("models--" + model.replace("/", "--"))
    snapshot = snapshot / "snapshots" / revision
    for name in ("tokenizer.json", "tokenizer_config.json", "config.json",
                 "vocab.txt", "special_tokens_map.json"):
        recorded = configuration["snapshot_artifact_sha256"].get(name)
        if recorded is not None and file_sha256(snapshot / name) != recorded:
            raise ValueError(f"Tokenizer input differs from embedding snapshot: {name}")
    tokenizer = AutoTokenizer.from_pretrained(snapshot, local_files_only=True, use_fast=True)
    if not tokenizer.is_fast or tokenizer.truncation_side != "right":
        raise ValueError("Pinned tokenizer requires fast offsets and right truncation")
    cache_path = directory / CACHE_FILE
    if file_sha256(cache_path) != manifest["cache_sha256"]:
        raise ValueError("Embedding cache hash differs from Phase 3C")
    _, counts = read_cache(cache_path, manifest["configuration_fingerprint"])
    limit = configuration["max_sequence_tokens_including_special_tokens"]

    def measure(chunk: ChunkRecord, text: str, item: EvidenceItem) -> dict:
        model_input = text[chunk.start:chunk.end].replace("\n", " ")
        full = tokenizer(model_input, truncation=False, add_special_tokens=True,
                         return_offsets_mapping=True, verbose=False)
        retained = tokenizer(model_input, truncation=True, max_length=limit,
                             add_special_tokens=True, return_offsets_mapping=True)
        tokens = len(full["input_ids"])
        if tokens != counts[chunk.text_sha256]:
            raise ValueError(f"Tokenizer count differs for {chunk.chunk_id}")
        full_spans = full["offset_mapping"]
        retained_spans = retained["offset_mapping"]
        status = truncation_status(
            full_spans, retained_spans, item.start - chunk.start, item.end - chunk.start,
        )
        return {
            "chunk_tokens_with_special_tokens": tokens,
            "retained_tokens_with_special_tokens": len(retained["input_ids"]),
            "token_limit": limit, "chunk_exceeds_limit": tokens > limit,
            "evidence_token_status": status,
            "retained_content_end_in_chunk": max(end for _, end in retained_spans),
        }

    return measure, {"model": model, "revision": revision, "token_limit": limit,
                     "embedding_cache_sha256": manifest["cache_sha256"]}


def search_missing_evidence(
    terms: list[str], pages: dict, documents: dict, anchors: set[str],
) -> list[dict]:
    """Scan all extracted pages; retain all matching locations and focal context."""
    results = []
    for term in terms:
        hits = []
        pattern = re.compile(re.escape(term), re.IGNORECASE)
        for (document, page), text in pages.items():
            matches = list(pattern.finditer(text))
            if not matches:
                continue
            focal = document in anchors
            matches_to_quote = matches if focal else matches[:1]
            excerpts = [
                text[max(0, match.start() - 55):match.end() + 85]
                for match in matches_to_quote
            ]
            hits.append({
                "document_id": document, "title": documents[document].title,
                "page_number": page, "occurrences": len(matches),
                "anchor_document": focal, "excerpts": excerpts,
            })
        hits.sort(key=lambda match: (
            not match["anchor_document"], match["title"], match["page_number"],
        ))
        results.append({
            "term": term, "page_hits": len(hits),
            "papers_with_hits": len({hit["document_id"] for hit in hits}), "hits": hits,
        })
    return results


def create_candidate(
    draft: dict, by_location: dict, by_page: dict, documents: dict, domains: dict,
    page_details: dict, measure: Callable, recorded_at: str,
) -> tuple[QuestionRecord, dict]:
    key = draft["key"]
    qid = question_id(VERSION, key)
    evidence = {}
    groups = []
    sources = set(draft.get("anchor_documents", []))
    for ordinal, specs in enumerate(draft.get("evidence_groups", []), start=1):
        resolved = []
        for spec in specs:
            location = spec["document_id"], spec["page_number"]
            text = by_location[location]
            item, chunk = locate_evidence(spec, text, by_page[location])
            extraction = page_details[location]
            if "poor_extraction" in extraction["warnings"]:
                raise ValueError(f"Draft uses poorly extracted evidence: {key}")
            resolved.append(item)
            sources.add(item.document_id)
            evidence[item.evidence_id] = {
                "relevance": spec["relevance"],
                "paper_title": documents[item.document_id].title,
                "source_filename": extraction["source_filename"],
                "page_warnings": extraction["warnings"],
                "original_page_start": extraction["original_start"] + item.start,
                "original_page_end": extraction["original_start"] + item.end,
                **measure(chunk, text, item),
            }
        groups.append(EvidenceGroup(f"{qid}:g{ordinal}", resolved))

    primary_domains = {domains[doc] for doc in sources}
    if len(primary_domains) != 1:
        raise ValueError(f"Draft {key} requires one declared primary domain")
    scopes = set()
    for group in groups:
        if len(group.items) == 1:
            scopes.add("single_passage")
        elif len({item.document_id for item in group.items}) == 1:
            scopes.add("multiple_passages")
        else:
            scopes.add("multiple_documents")
    if len(scopes) > 1 or bool(scopes) != (draft["reference_answer"] is not None):
        raise ValueError(f"Evidence scopes or answerability disagree: {key}")
    answerability = next(iter(scopes), "unanswerable")

    provenance = Provenance(
        "llm_assisted", "codex-session", "candidate author",
        f"Phase 3D.1, local PDF text and intake {VERSION}/{key}", recorded_at,
    )
    review = Review("pending", None, None, None)
    row = QuestionRecord(
        qid, draft["question"], draft["category"], draft["difficulty"],
        f"pilot-family-v1:{fingerprint([VERSION, draft.get('family_key', key)])}",
        draft["reference_answer"], answerability, groups, sorted(sources), provenance,
        "draft", review, None,
    )
    if bool(draft["essential_facts"]) != (answerability != "unanswerable"):
        raise ValueError(f"Essential answer facts must match answerability: {key}")

    gold_groups = [
        {"group_id": group.group_id, "members": [
            {"evidence_id": item.evidence_id, "jointly_required": len(group.items) > 1}
            for item in group.items
        ]}
        for group in groups
    ]
    extras = {
        "question_id": qid, "intake_key": key, "domain": next(iter(primary_domains)),
        "essential_facts": draft["essential_facts"],
        "construction_rationale": draft["construction_rationale"],
        "joint_support_explanation": " ".join(
            evidence[item.evidence_id]["relevance"] for item in groups[0].items
        ) if groups and len(groups[0].items) > 1 else None,
        "human_adjudication_required": answerability == "unanswerable",
        "evidence": evidence, "evidence_groups": gold_groups,
    }
    return row, extras


def review_csv(rows: list[QuestionRecord], extras: dict) -> bytes:
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(("question_id", "intake_key", "question", *REVIEW_FIELDS))
    for row in rows:
        writer.writerow((row.question_id, extras[row.question_id]["intake_key"],
                         row.question, *("" for _ in REVIEW_FIELDS)))
    return buffer.getvalue().encode("utf-8-sig")


def review_html(rows: list[QuestionRecord], extras: dict) -> str:
    def esc(value: object) -> str:
        return escape(str(value), quote=True)

    parts = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Phase 3D.1 pilot review</title>
<style>
body{font:16px/1.55 system-ui,sans-serif;max-width:980px;margin:2rem auto;padding:0 1rem}
article{border-top:1px solid #b8bec8;padding:1.4rem 0}
h1,h2,h3{line-height:1.25} h2{font-size:1.25rem}
blockquote{background:#f1f4f8;margin:0;padding:1rem;white-space:pre-wrap}
code{overflow-wrap:anywhere} figure{margin:1rem 0} li{margin:.2rem 0}
a{color:#174681} a:focus-visible{outline:3px solid #275eb0}
</style>
<main><h1>Phase 3D.1 pilot review</h1>
<p>All candidates are pending independent human review. Use the
<a href="review-template.csv">review CSV</a> to record correctness of the question,
answer, category, difficulty and answerability, and judge evidence sufficiency and
necessity. Record a decision of approve, revise, reject, or uncertain, with reviewer
identity or role and comments. Use comments for evidence-item or alternative-group
decisions and missed sources. Leave the reference answer blank for unanswerable
candidates and verify them against the full corpus before approval.</p>
<p><a href="unanswerable-search.json">Corpus search records for unanswerable candidates</a></p>
"""]
    for row in rows:
        info = extras[row.question_id]
        key = esc(info["intake_key"])
        parts.append(
            f'<article id="q{key}"><h2>{key}. {esc(row.question)}</h2>'
            f'<p>{esc(info["domain"])} · {esc(row.category)} · {esc(row.difficulty)} · '
            f'{esc(row.answerability)} · pending review</p>'
            f'<p><code>{esc(row.question_id)}</code></p>'
            f'<p>{esc(info["construction_rationale"])}</p>'
        )
        if row.reference_answer is None:
            parts.append("<p>Corpus-unanswerable candidate requiring adjudication.</p>")
        else:
            parts.append(f"<p><strong>Reference answer</strong> {esc(row.reference_answer)}</p>")
            parts.append("<h3>Essential facts</h3><ul>")
            parts.extend(f"<li>{esc(fact)}</li>" for fact in info["essential_facts"])
            parts.append("</ul>")
        if info["joint_support_explanation"]:
            parts.append(f'<p>{esc(info["joint_support_explanation"])}</p>')
        for ordinal, group in enumerate(row.gold_evidence_groups, 1):
            requirement = ("All passages are jointly required" if len(group.items) > 1
                           else "This passage is independently sufficient")
            parts.append(f"<h3>Sufficient group {ordinal}</h3><p>{requirement}</p>")
            for item in group.items:
                note = info["evidence"][item.evidence_id]
                filename = quote(note["source_filename"])
                href = f"../../source/pdfs/{filename}#page={item.page_number}"
                warnings = ", ".join(note["page_warnings"]) or "No extraction warning"
                token_status = note["evidence_token_status"].replace("_", " ")
                parts.append(
                    f'<figure><blockquote>{esc(item.quote)}</blockquote><figcaption>'
                    f'<a href="{esc(href)}">{esc(note["paper_title"])}</a>, '
                    f'PDF page {item.page_number}, normalized offsets [{item.start}, {item.end})'
                    f'<br><code>{esc(item.chunk_id)}</code><br>{esc(note["relevance"])}'
                    f'<br>{esc(warnings)} · '
                    f'{note["chunk_tokens_with_special_tokens"]} chunk tokens / '
                    f'{note["token_limit"]} limit · {esc(token_status)}'
                    f'</figcaption></figure>'
                )
        parts.append("</article>")
    parts.append("</main></html>\n")
    return "\n".join(parts)


def source_questions(payload: object) -> list[str]:
    if isinstance(payload, list):
        return [question for item in payload for question in source_questions(item)]
    if isinstance(payload, dict):
        direct = payload.get("question", payload.get("query"))
        local = [direct] if isinstance(direct, str) else []
        return local + [
            question for value in payload.values() if isinstance(value, (list, dict))
            for question in source_questions(value)
        ]
    return []


def check_prior_questions(
    rows: list[QuestionRecord], files: list[Path], root: Path,
) -> dict:
    seen = {}
    for path in files:
        for question in source_questions(read_json(path)):
            seen.setdefault(normalized_question(question), set()).add(
                path.relative_to(root).as_posix()
            )
    exact = []
    near = []
    for row in rows:
        normalized = normalized_question(row.question)
        if normalized in seen:
            exact.append({"question_id": row.question_id, "sources": sorted(seen[normalized])})
        # Only compare each pilot to prior prompts, avoiding prior/prior comparisons.
        for index, question in enumerate(sorted(seen)):
            prior = replace(row, question_id=f"prior-{index}", question=question)
            for _, _, similarity in near_duplicate_pairs([row, prior]):
                near.append({
                    "question_id": row.question_id, "prior_question": prior.question,
                    "sources": sorted(seen[prior.question]), "similarity": similarity,
                })
    return {"distinct_prior_questions": len(seen), "exact": exact, "near": near}


def leakage_report(rows: list[QuestionRecord], chunks: list[ChunkRecord]) -> dict:
    near = near_duplicate_pairs(rows)
    candidates = near_duplicate_pairs(rows, threshold=0.64)
    cross_question_quote_pairs = []
    shared_chunks = []
    overlapping_spans = []
    for left, right in combinations(rows, 2):
        left_items = [item for group in left.gold_evidence_groups for item in group.items]
        right_items = [item for group in right.gold_evidence_groups for item in group.items]
        pairs = [(a, b) for a in left_items for b in right_items]
        question_ids = [left.question_id, right.question_id]
        if any(a.quote == b.quote for a, b in pairs):
            cross_question_quote_pairs.append(question_ids)
        if any(a.chunk_id == b.chunk_id for a, b in pairs):
            shared_chunks.append(question_ids)
        if any(a.document_id == b.document_id and a.page_number == b.page_number
               and max(a.start, b.start) < min(a.end, b.end) for a, b in pairs):
            overlapping_spans.append(question_ids)
    protocols = {}
    for protocol in PROTOCOLS:
        groups, links = connected_questions(rows, chunks, protocol, near)
        groups = sorted(groups, key=lambda group: (-len(group), group))
        protocols[protocol] = {
            "component_sizes": [len(group) for group in groups],
            "components": groups, "link_rule_counts": links,
        }

    families = defaultdict(list)
    for row in rows:
        families[row.family_id].append(row.question_id)
    return {
        "protocols": protocols, "phase3a_near_duplicates": near,
        "lexical_review_queue_at_0.64": candidates,
        "exact_normalized_duplicate_count": len(rows) - len({
            normalized_question(row.question) for row in rows
        }),
        "identical_quotation_pairs": cross_question_quote_pairs,
        "shared_chunk_pairs": shared_chunks,
        "overlapping_exact_evidence_span_pairs": overlapping_spans,
        "families": dict(families),
        "cross_document_question_ids": [
            row.question_id for row in rows if row.answerability == "multiple_documents"
        ],
        "semantic_review": (
            "Candidate-author review compared intended information needs and partial "
            "answer overlap. The lexical detector does not establish absence of paraphrases. "
            "Independent human review is pending."
        ),
        "split_assignments_created": False,
    }


def verify_pilot(path: Path) -> None:
    entries = (path / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    expected = {}
    for entry in entries:
        digest, filename = entry.split("  ", 1)
        if Path(filename).name != filename or filename in expected:
            raise ValueError(f"Invalid or duplicate pilot checksum entry: {filename}")
        expected[filename] = digest
    actual = {
        item.name: file_sha256(item) for item in path.iterdir()
        if item.is_file() and item.name != "SHA256SUMS.txt"
    }
    if actual != expected:
        raise ValueError("Pilot file inventory or digests differ")
    provenance = read_json(path / "provenance.json")
    rows = read_records(path / "candidate-questions.json", QuestionRecord,
                        provenance["benchmark_version"])
    with (path / "review-template.csv").open(encoding="utf-8-sig", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    if [entry["question_id"] for entry in csv_rows] != [row.question_id for row in rows]:
        raise ValueError("Review template and candidate IDs differ")
    if any(entry[field] for entry in csv_rows for field in REVIEW_FIELDS):
        raise ValueError("Review fields must be blank in the published template")


def analyze_pilot(release: Path, intake_path: Path) -> tuple:
    intake = read_json(intake_path)
    if intake["schema_version"] != 1 or intake["pilot_version"] != VERSION:
        raise ValueError("Unsupported pilot intake")
    manifest, subsets, _ = manifest_inputs(release)
    _, pages, chunks = load_extraction(release)
    documents = {doc.document_id: doc for doc in manifest.documents}
    by_location = {(page.document_id, page.page_number): page.text for page in pages}
    page_details = {
        (record["document_id"], record["page_number"]): record
        for record in read_json(release / "extracted/page-provenance.json")["records"]
    }
    by_page = defaultdict(list)
    for chunk in chunks:
        by_page[chunk.document_id, chunk.page_number].append(chunk)
    domains = {rec["document_id"]: rec["primary_domain"] for rec in subsets[50]["documents"]}
    chunks_by_subset = {}
    for size, subset in subsets.items():
        member_documents = {row["document_id"] for row in subset["documents"]}
        chunks_by_subset[size] = {
            chunk.chunk_id for chunk in chunks if chunk.document_id in member_documents
        }
        published = read_json(release / "extracted" / f"subset-{size}.json")
        if chunks_by_subset[size] != set(published["chunk_ids"]):
            raise ValueError(f"Subset {size} authoritative chunks differ")

    index = release / "indexes" / INDEX_VERSION
    measure, tokenizer = pinned_tokenizer(index)
    recorded_at = datetime.now(timezone.utc).isoformat()
    rows = []
    extras = {}
    eligibility = {}
    missing = []
    normalized_pages = {}
    coverage = defaultdict(set)
    for draft in intake["records"]:
        row, additional = create_candidate(
            draft, by_location, by_page, documents, domains, page_details,
            measure, recorded_at,
        )
        rows.append(row)
        extras[row.question_id] = additional
        groups_by_subset = {
            str(size): eligible_groups(row, chunks_by_subset[size]) for size in SIZES
        }
        eligibility[row.question_id] = {
            "intake_key": draft["key"],
            "answerable": row.answerability != "unanswerable",
            "eligible": {size: bool(groups) for size, groups in groups_by_subset.items()},
            "available_sufficient_groups": groups_by_subset,
        }
        for group in row.gold_evidence_groups:
            for item in group.items:
                coverage[item.document_id].add(row.question_id)
        if row.answerability == "unanswerable":
            if not normalized_pages:
                normalized_pages = {
                    location: search_text(text)[0] for location, text in by_location.items()
                }
            missing.append({
                "question_id": row.question_id, "question": row.question,
                "intake_key": draft["key"], "review_status": "pending",
                "anchor_documents": row.source_document_ids,
                "interpretation": draft["search_interpretation"],
                "lexical_search": search_missing_evidence(
                    draft["search_terms"], normalized_pages, documents,
                    set(row.source_document_ids),
                ),
            })
    return rows, extras, eligibility, missing, coverage, manifest, pages, chunks, tokenizer


def resource_report(rows: list[QuestionRecord], extras: dict, eligibility: dict,
                    coverage: dict, manifest: CorpusManifest) -> tuple[dict, dict, dict]:
    scope_counts = Counter(row.answerability for row in rows)
    distributions = {
        "total": len(rows), "category": dict(Counter(row.category for row in rows)),
        "difficulty": dict(Counter(row.difficulty for row in rows)),
        "domain": dict(Counter(extras[row.question_id]["domain"] for row in rows)),
        "answerability": {"answerable": len(rows) - scope_counts["unanswerable"],
                          "unanswerable": scope_counts["unanswerable"]},
        "evidence_scope": dict(scope_counts),
        "evidence_document_count": len(coverage),
        "evidence_document_coverage": [
            {"document_id": doc.document_id, "title": doc.title,
             "questions": sorted(coverage[doc.document_id])}
            for doc in manifest.documents if doc.document_id in coverage
        ],
        "targets": TARGETS,
        "multi_hop_cross_document_target_minimum": 3, "coverage_target_minimum": 20,
        "smallest_subset_answerable_target_approximate": 20,
        "gold_evidence_groups": sum(len(row.gold_evidence_groups) for row in rows),
        "questions_with_alternatives": sum(len(row.gold_evidence_groups) > 1 for row in rows),
        "gold_evidence_item_occurrences": sum(
            len(group.items) for row in rows for group in row.gold_evidence_groups
        ),
        "unique_gold_evidence_items": len({
            item.evidence_id for row in rows for group in row.gold_evidence_groups
            for item in group.items
        }),
        "unique_gold_chunks": len({
            item.chunk_id for row in rows for group in row.gold_evidence_groups
            for item in group.items
        }),
    }
    for axis, expected in TARGETS.items():
        if distributions[axis] != expected:
            raise ValueError(f"{axis} distribution differs: {distributions[axis]}")
    if len(rows) != 50 or sorted(distributions["domain"].values()) != [10] * 5:
        raise ValueError("The pilot must cover five domains with 10 candidates each")
    scales = {
        "definition": "At least one entire sufficient group is present.",
        "eligible_answerable_counts": {
            str(size): sum(row["eligible"][str(size)] for row in eligibility.values())
            for size in SIZES
        },
        "questions": eligibility,
    }
    if (len(coverage) < 20 or scope_counts["multiple_documents"] < 3
            or scales["eligible_answerable_counts"]["50"] != 45):
        raise ValueError("Pilot coverage, cross-paper or corpus membership requirement failed")
    evidence = [item for row in extras.values() for item in row["evidence"].values()]
    token_status = Counter(item["evidence_token_status"] for item in evidence)
    truncation = {
        "gold_evidence_occurrences": len(evidence),
        "occurrences_in_chunks_above_limit": sum(item["chunk_exceeds_limit"] for item in evidence),
        "token_status_counts": dict(token_status),
        "question_ids_with_omitted_tokens": [
            qid for qid, row in extras.items() if any(
                item["evidence_token_status"] in {"partially_truncated", "beyond_truncation"}
                for item in row["evidence"].values()
            )
        ],
        "page_warning_counts_across_gold_occurrences": dict(Counter(
            warning for item in evidence for warning in item["page_warnings"]
        )),
    }
    return distributions, scales, truncation


def build_pilot(release: Path) -> Path:
    repo = Path(__file__).resolve().parents[2]
    intake = release / "pilot" / "construction-intake-v1.json"
    destination = intake.parent / VERSION
    if destination.exists():
        raise FileExistsError(f"Pilot version already exists: {destination}")
    rows, extras, eligibility, missing, coverage, manifest, pages, chunks, tokenizer = (
        analyze_pilot(release, intake)
    )
    validation = {
        protocol: [
            asdict(item) for item in validate_questions(
                rows, manifest, pages, chunks, protocol, require_splits=False,
            )
        ] for protocol in PROTOCOLS
    }
    if any(item["severity"] == "error" for report in validation.values() for item in report):
        errors = [item for item in validation["fixed_corpus"] if item["severity"] == "error"]
        raise ValueError(f"Structural validation failed: {errors or validation}")
    prior_files = sorted((repo / "data/evaluation").glob("*.json"))
    prior_files.append(release / "indexes" / INDEX_VERSION / "diagnostic-queries.json")
    leakage = leakage_report(rows, chunks)
    leakage["prior_question_overlap"] = check_prior_questions(rows, prior_files, repo)
    if leakage["prior_question_overlap"]["exact"] or leakage["prior_question_overlap"]["near"]:
        raise ValueError("Potential reuse of a prior question or diagnostic")
    distributions, scales, truncation = resource_report(
        rows, extras, eligibility, coverage, manifest,
    )
    provenance = {
        "schema_version": 1, "pilot_version": VERSION, "benchmark_version": release.name,
        "status": "draft_pending_human_review",
        "recorded_at": rows[0].provenance.recorded_at,
        "index_version": INDEX_VERSION,
        "tokenizer": tokenizer, "intake_sha256": file_sha256(intake),
        "builder_sha256": file_sha256(Path(__file__)),
        "input_sha256": {
            path: file_sha256(release / path) for path in (
                "corpus.json", "SHA256SUMS.txt", "extracted/processing-manifest.json",
                "subsets/corpus-10.json", "subsets/corpus-25.json", "subsets/corpus-50.json",
                f"indexes/{INDEX_VERSION}/embedding-manifest.json",
                f"indexes/{INDEX_VERSION}/integrity-report.json",
            )
        },
    }
    outputs = {
        "candidate-questions.json": envelope(release.name, [asdict(row) for row in rows]),
        "provenance.json": provenance,
        "distribution-report.json": distributions,
        "potential-leakage.json": leakage,
        "scalability-eligibility.json": scales,
        "embedding-truncation.json": truncation,
        "evidence-provenance.json": {"schema_version": 1, "pilot_version": VERSION,
                                     "records": list(extras.values())},
        "unanswerable-search.json": {
            "pages_scanned": len(pages), "papers_scanned": len(manifest.documents),
            "method": "Case-insensitive substring scan of whitespace-folded, line-break-joined text.",
            "limitation": "A lexical scan cannot rule out paraphrases, figures, or other evidence.",
            "candidates": missing,
        },
        "structural-validation.json": {
            "status": "passed", "checks": validation,
            "question_ids_recomputed_from_intake_keys": True, "split_validation_required": False,
            "independent_review_completed": False,
        },
    }
    with tempfile.TemporaryDirectory(prefix=".pilot-build-", dir=intake.parent) as temp:
        stage = Path(temp) / VERSION
        stage.mkdir()
        for name, value in outputs.items():
            atomic_json(stage / name, value)
        shutil.copyfile(intake, stage / "construction-intake.json")
        shutil.copyfile(intake.parent / "methodology-v1.md", stage / "methodology.md")
        atomic_bytes(stage / "review.html", review_html(rows, extras).encode("utf-8"))
        atomic_bytes(stage / "review-template.csv", review_csv(rows, extras))
        checksums = "".join(
            f"{file_sha256(path)}  {path.name}\n" for path in sorted(stage.iterdir())
        )
        atomic_bytes(stage / "SHA256SUMS.txt", checksums.encode("utf-8"))
        verify_pilot(stage)
        stage.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "verify"))
    parser.add_argument("release", type=Path)
    arguments = parser.parse_args()
    release = arguments.release.resolve()
    expected_root = Path(__file__).resolve().parents[2] / "data/benchmarks"
    if release.parent != expected_root:
        parser.error("Expected a version directory directly under data/benchmarks")
    if arguments.stage == "build":
        print(build_pilot(release))
    else:
        path = release / "pilot" / VERSION
        verify_pilot(path)
        print(f"Verified {path}")


if __name__ == "__main__":
    main()
