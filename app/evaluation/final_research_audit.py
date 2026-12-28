"""Prediction-free verification for the frozen final research cohort."""

from collections import Counter
from hashlib import sha256
import re

from app.benchmark_data.annotation import answerability
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import ChunkRecord, QuestionRecord, decode, read_json
from app.benchmark_data.splitting import connected_questions, near_duplicate_pairs, normalized_question
from app.evaluation.exploratory_metrics import usable_groups

FREEZE = "docs/final-research/phase-1/freeze-manifest.json"
BENCHMARK = "data/benchmarks/academic-multidomain-v1"
INDEX = BENCHMARK + "/indexes/retrieval-minilm-v1/corpus-50"
F1B = "data/experiments/phase4f1b/2026-12-06T075938443230+0000-8b3787ff94"
RIDGE_COMPARATOR = F1B + "/models/matched_ridge_retrieval.joblib"


def verified_inputs(project):
    freeze_path = project / FREEZE
    freeze = read_json(freeze_path)
    for name, expected in freeze["source_sha256"].items():
        if file_sha256(project / name) != expected:
            raise ValueError(f"Frozen source changed: {name}")
    for name, item in freeze["verified_saved_run_inventories"].items():
        inventory = project / name
        if file_sha256(inventory) != item["sha256"] or len(check_seal(inventory.parent)) != item["entries_verified"]:
            raise ValueError(f"Frozen inventory changed: {name}")
    for name, expected in freeze["package_sha256"].items():
        if file_sha256(freeze_path.parent / name) != expected:
            raise ValueError(f"Phase 1 package changed: {name}")
    for name, expected in freeze["verified_archived_index_files"].items():
        if file_sha256(project / INDEX / name) != expected:
            raise ValueError(f"Archived index changed: {name}")
    split = read_json(project / freeze["holdout"]["membership"])
    entries = read_json(project / freeze["holdout"]["catalog"])["entries"]
    ids = split["splits"]["test"]["question_ids"]
    frozen = [(item["question_id"], item["question_version"]) for item in freeze["holdout"]["ordered_questions"]]
    partitions = {qid: name for name, data in split["splits"].items() for qid in data["question_ids"]}
    if (len(ids) != 49 or len(set(ids)) != 49 or len(partitions) != 250 or set(partitions) != set(entries)
            or any(partitions[qid] != "test" for qid in ids)
            or frozen != [(qid, entries[qid]["question_version"]) for qid in ids]):
        raise ValueError("Frozen holdout membership or question version failed verification")
    return freeze, split, entries, ids, partitions


def text_digest(value):
    return sha256(value.encode("utf-8")).hexdigest()


def check_span(item, pages, chunks):
    doc = item["document_id"]
    page = item.get("page_number", item.get("page"))
    left = item.get("start", item.get("normalized_page_start"))
    right = item.get("end", item.get("normalized_page_end"))
    key = (doc, page)
    chunk = chunks[item["chunk_id"]]
    source = pages[key]
    return (chunk.document_id == doc and chunk.page_number == page
            and 0 <= chunk.start <= left < right <= chunk.end <= len(source["text"])
            and source["text"][left:right] == item["quote"]
            and text_digest(source["text"]) == source["text_sha256"]
            and text_digest(source["text"][chunk.start:chunk.end]) == chunk.text_sha256)


def benchmark_audit(project, split, entries, ids, partitions):
    root = project / BENCHMARK
    extracted = root / "extracted"
    records = [decode(row["record"], QuestionRecord) for row in entries.values()]
    chunks = {row["chunk_id"]: ChunkRecord(**row) for row in read_json(extracted / "chunks.json")["records"]}
    pages = {(row["document_id"], row["page_number"]): row for row in read_json(extracted / "pages.json")["records"]}
    filenames = {(row["document_id"], row["page_number"]): row["source_filename"]
                 for row in read_json(extracted / "page-provenance.json")["records"]}
    near = near_duplicate_pairs(records)
    recomputed, link_counts = connected_questions(records, list(chunks.values()), "fixed_corpus", near)
    component_match = sorted(map(sorted, recomputed)) == sorted(map(sorted, split["components"]))
    crossing = [group for group in recomputed if len({partitions[qid] for qid in group}) > 1]
    group_of = {qid: min(group) for group in split["components"] for qid in group}
    index = read_json(project / INDEX / "index-manifest.json")
    if not component_match or crossing:
        raise ValueError("Fixed-corpus split components no longer isolate the holdout")
    owners = {}
    for qid, row in entries.items():
        if partitions[qid] != "test":
            for document in row["record"]["source_document_ids"]:
                owners.setdefault(document, set()).add(partitions[qid])
    verified = {}
    findings = []
    for qid in ids:
        entry = entries[qid]
        record = entry["record"]
        groups = record["gold_evidence_groups"]
        support = [item for group in groups for item in group["items"]]
        background = entry["context"].get("evidence", [])
        for item in support + background:
            doc = item["document_id"]
            page = item.get("page_number", item.get("page"))
            relative = f"source/pdfs/{filenames[doc, page]}"
            if doc not in verified:
                verified[doc] = file_sha256(root / relative)
            if verified[doc] != index["pdf_sha256"][relative] or not check_span(item, pages, chunks):
                raise ValueError(f"PDF provenance or exact span mismatch: {qid}")
        flags = []
        scope = answerability(entry)
        eligible = (scope == "fully_answerable" and entry["facets"]["answerability_detail"] == "fully_answerable"
                    and bool(usable_groups(entry, chunks.keys())))
        if len(normalized_question(record["question"]).split()) < 5 or not record["question"].endswith("?"):
            flags.append("question_form_requires_review")
        if not (record["reference_answer"] or "").strip():
            flags.append("missing_reference_text")
        if not eligible:
            flags.append("no_fully_answerable_complete_reference_group")
        if entry["facets"]["answerability_detail"] == "correctable_false_premise":
            flags.append("archived_correctable_false_premise")
        reference_numbers = set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%", record["reference_answer"] or ""))
        evidence_numbers = set(re.findall(r"(?<!\w)\d+(?:\.\d+)?%", " ".join(item["quote"] for item in support)))
        unmatched = sorted(reference_numbers - evidence_numbers) if eligible else []
        if unmatched:
            flags.append("reference_percentage_not_literal_in_gold_text")
        content = {word for word in normalized_question(record["reference_answer"] or "").split() if len(word) >= 5}
        source_terms = set(normalized_question(" ".join(item["quote"] for item in support)).split())
        if eligible and len(content) >= 8 and len(content & source_terms) / len(content) < 0.5:
            flags.append("reference_low_literal_overlap")
        findings.append({"question_id": qid, "question_version": entry["question_version"],
                         "domain": entry["facets"]["domain"], "category": record["category"],
                         "difficulty": record["difficulty"], "component": group_of[qid],
                         "archived_answerability": entry["facets"]["answerability_detail"],
                         "eligible": eligible, "groups": len(groups), "support_spans": len(support),
                         "background_spans": len(background), "flags": flags,
                         "unmatched_literal_percentages": unmatched,
                         "shared_source_documents": sorted(set(record["source_document_ids"]) & owners.keys()),
                         "semantic_verdict": None})
    return {"rows": findings, "flag_counts": dict(Counter(flag for row in findings for flag in row["flags"])),
            "split_component_count": len(recomputed), "holdout_components": len({group_of[qid] for qid in ids}),
            "cross_partition_components": len(crossing), "all_partition_link_counts": link_counts,
            "all_partition_near_duplicate_pairs": len(near), "verified_source_pdfs": len(verified),
            "semantic_scope": "Deterministic screening only. Ambiguity, entailment, contradictions, reference completeness and corpus-wide absence remain semantically unverified."}
