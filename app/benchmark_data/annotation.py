"""Versioned human review for the 250 immutable benchmark candidates."""

import argparse
import csv
import io
import math
import re
import tempfile
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import build_lock, check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.pilot import verify_pilot
from app.benchmark_data.pilot_refinement import protect_phase3d1
from app.benchmark_data.processing import load_extraction, manifest_inputs
from app.benchmark_data.schema import Category, EvidenceGroup, QuestionRecord, decode, read_json, read_records
from app.benchmark_data.validation import dated_timestamp, validate_questions

VERSION = "human-review-v1"
SLOTS = ("A", "B")
RECOMMENDATIONS = ("approve", "revise", "reject", "uncertain")
ASSESSMENTS = ("yes", "no", "uncertain", "na")
RATINGS = ("1", "2", "3", "uncertain", "na")
ANSWERABILITY = ("fully_answerable", "partially_answerable", "unanswerable", "uncertain")
REV_FIELDS = (
    "reviewer_id", "reviewer_role", "reviewed_at", "duration_minutes",
    "question_validity", "question_clarity", "reference_answer_correctness",
    "evidence_relevance", "evidence_sufficiency", "evidence_necessity",
    "alternative_evidence_validity", "category_correctness", "observed_category",
    "retrieval_difficulty", "reasoning_difficulty", "evidence_complexity",
    "answerability", "recommendation", "evidence_refs", "comments",
)
AXES = ("retrieval_difficulty", "reasoning_difficulty", "evidence_complexity")
ASSESS_FIELDS = ("question_validity", "question_clarity", "reference_answer_correctness",
                 "evidence_relevance", "evidence_sufficiency", "evidence_necessity",
                 "alternative_evidence_validity", "category_correctness")
ADJ_FIELDS = (
    "adjudicator_id", "adjudicator_role", "adjudicated_at", "decision", "authorization",
    "rationale", "evidence_refs", "revision_filename", "correction_action", "supersedes",
)
ADJ_DECISIONS = ("approve", "revision_required", "authorize_revision", "reject", "unresolved")
ID_FIELDS = ("question_id", "question_version")
EVENT_NAME = re.compile(r"^event-(\d{5})-[0-9a-f]{12}$")


def workspace(release: Path) -> Path:
    return release / "annotation" / VERSION


def packet_version(entry: dict) -> str:
    """Version the authored question, annotation context and review rubric together."""
    return f"annotation-question-v1:{fingerprint(entry)}"


def answerability(entry: dict) -> str:
    detail = entry["facets"]["answerability_detail"]
    if detail == "partial_answerability":
        return "partially_answerable"
    if entry["record"]["answerability"] == "unanswerable":
        return "unanswerable"
    return "fully_answerable"


def absence_context(source: dict | None) -> dict:
    """Normalize v2 and expansion absence context without promoting it to gold."""
    if source is None:
        return {}
    if "context" in source:
        return {
            "interpretation": source["interpretation"],
            **source["context"],
        }
    result = {"interpretation": source["interpretation"], "evidence": []}
    partial = source["supported_portion"]
    if not partial:
        return result
    groups = partial["support_record"]["gold_evidence_groups"]
    info = partial["support_details"]
    evidence = []
    for group in groups:
        for item in group["items"]:
            note = info["evidence"][item["evidence_id"]]
            evidence.append({**item, **note, "page": item["page_number"]})
    return {
        **result, "role": "partial_support", "evidence": evidence,
        "supported_portion": partial["supported_answer"],
        "missing_portion": partial["missing_portion"],
        "supported_facts": info["essential_facts"],
        "context_groups": [
            [item["evidence_id"] for item in group["items"]] for group in groups
        ],
        "support_record": partial["support_record"],
    }


def load_catalog(release: Path) -> tuple[dict, dict]:
    """Verify the released cohorts and bind their current records into one packet."""
    pilot = release / "pilot/pilot-v2"
    first = release / "expansion/first-100-v1"
    second = release / "expansion/second-100-v1"
    protect_phase3d1(release)
    verify_pilot(pilot)
    check_seal(first)
    check_seal(second)
    cohort_specs = [
        ("pilot-v2", pilot, pilot, 50),
        ("first-100-v1", first / "release", first, 100),
        ("second-100-v1", second / "release", second, 100),
    ]
    entries = {}
    digests = {}
    for cohort, folder, sealed_root, expected in cohort_specs:
        rows = read_records(folder / "candidate-questions.json", QuestionRecord, release.name)
        if len(rows) != expected:
            raise ValueError(f"Unexpected row count for {cohort}")
        raw_details = read_json(folder / "evidence-provenance.json")
        details_rows = raw_details["records"] if cohort == "pilot-v2" else raw_details
        details = {item["question_id"]: item for item in details_rows}
        facets = (read_json(folder / "revision-metadata.json")["records"]
                  if cohort == "pilot-v2" else read_json(folder / "candidate-metadata.json"))
        search_file = folder / "unanswerable-search.json"
        searches = {r["question_id"]: r for r in read_json(search_file)["candidates"]}
        for row in rows:
            qid = row.question_id
            if (qid in entries or row.split is not None or row.review.status != "pending"
                    or row.annotation_status != "draft"):
                raise ValueError(f"Duplicate or non-draft source question: {qid}")
            sidecar = facets[qid]
            raw_reasoning = sidecar.get("reasoning", {})
            source_info = details[qid]
            info = {**source_info}
            if cohort == "pilot-v2":
                info["intake_key"] = f'P{source_info["intake_key"]}'
            entry = {
                "source_release": cohort, "record": asdict(row), "details": info,
                "facets": {
                    "domain": info["domain"], "category": row.category,
                    "difficulty": row.difficulty,
                    "reasoning_type": sidecar.get("reasoning_type") or raw_reasoning["type"],
                    "difficulty_axes": sidecar["difficulty_axes"],
                    "answerability_detail": sidecar["answerability_detail"],
                },
                "context": absence_context(searches.get(qid)),
                "absence_search_file": search_file.relative_to(release).as_posix()
                if qid in searches else None,
            }
            entries[qid] = {**entry, "question_version": packet_version(entry)}
        digests[cohort] = {
            "candidate_count": expected,
            "candidate_file": (folder / "candidate-questions.json").relative_to(release).as_posix(),
            "candidate_sha256": file_sha256(folder / "candidate-questions.json"),
            "inventory_sha256": file_sha256(sealed_root / "SHA256SUMS.txt"),
        }
    manifest = read_json(second / "release/cumulative-manifest.json")
    if list(entries) != manifest["question_ids_in_order"]:
        raise ValueError("The unified collection differs from the frozen cumulative manifest")
    correction = read_json(second / "pending-corrections.json")["records"]
    if (len(correction) != 1 or correction[0]["key"] != "A050"
            or correction[0]["incorporated_in_cumulative_release"]
            or entries[correction[0]["question_id"]]["record"]["reference_answer"]
            != correction[0]["original_wording"]):
        raise ValueError("The authoritative A050 answer or correction state differs")
    return {
        "schema_version": 1, "workspace_version": VERSION,
        "benchmark_version": release.name, "cohorts": digests,
        "cumulative_manifest_sha256": file_sha256(second / "release/cumulative-manifest.json"),
        "entries": entries,
    }, {record["question_id"]: record for record in correction}


def csv_content(headers: tuple[str, ...], rows: list[dict]) -> bytes:
    """Write a small, interoperable UTF-8 CSV without interpreting cell content."""
    target = io.StringIO(newline="")
    writer = csv.DictWriter(target, fieldnames=headers)
    writer.writeheader()
    writer.writerows(rows)
    return target.getvalue().encode("utf-8-sig")


def parse_csv(data: bytes, fields: tuple[str, ...]) -> list[tuple[int, dict]]:
    try:
        reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
        if reader.fieldnames is None or len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError("CSV must provide unique headers")
        if set(fields) != set(reader.fieldnames):
            raise ValueError("CSV headers differ from the workspace template")
        rows = []
        for raw in reader:
            if None in raw or any(value is None for value in raw.values()):
                raise ValueError(f"CSV line {reader.line_num} has a wrong number of fields")
            rows.append((reader.line_num, {key: value.strip() for key, value in raw.items()}))
        return rows
    except (UnicodeDecodeError, csv.Error) as error:
        raise ValueError("The template must be saved as a valid UTF-8 CSV") from error


def identity(value: str) -> str:
    return " ".join(value.split()).casefold()


def refs(entry: dict) -> set[str]:
    groups = entry["record"]["gold_evidence_groups"]
    result = {group["group_id"] for group in groups}
    result.update(item["evidence_id"] for group in groups for item in group["items"])
    result.update(item["evidence_id"] for item in entry["context"].get("evidence", []))
    return result


def check_refs(record: dict, entry: dict) -> None:
    values = [value.strip() for value in record["evidence_refs"].split(";") if value.strip()]
    if set(values) - refs(entry) or len(values) != len(set(values)):
        raise ValueError("Unknown or repeated evidence/group reference")
    record["evidence_refs"] = values


def current_entry(record: dict, entries: dict) -> dict:
    entry = entries.get(record["question_id"])
    if entry is None:
        raise ValueError("Unknown question ID")
    if record["question_version"] != entry["question_version"]:
        raise ValueError("Question version differs from the current authorized review text")
    return entry


def validate_review(record: dict, entry: dict) -> dict:
    from typing import get_args

    if (record["review_slot"] not in SLOTS or not identity(record["reviewer_id"])
            or record["reviewer_role"] != "human_reviewer"
            or not dated_timestamp(record["reviewed_at"])):
        raise ValueError("A human reviewer ID, role, slot and timezone-aware timestamp are required")
    try:
        duration = float(record["duration_minutes"])
    except ValueError as error:
        raise ValueError("Review duration must be a positive number of minutes") from error
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Review duration must be a finite positive number")
    if record["recommendation"] not in RECOMMENDATIONS:
        raise ValueError("Recommendation must be approve, revise, reject or uncertain")
    if record["observed_category"] not in (*get_args(Category), "uncertain"):
        raise ValueError("Reviewer category must be a schema category or uncertain")
    if record["answerability"] not in ANSWERABILITY:
        raise ValueError("Unknown reviewer answerability")
    for field in ASSESS_FIELDS:
        if record[field] not in ASSESSMENTS:
            raise ValueError(f"{field} must be yes, no, uncertain or na")
    for field in AXES:
        if record[field] not in RATINGS or (field != "evidence_complexity" and record[field] == "na"):
            raise ValueError(f"Invalid ordinal rating in {field}")
    if record["recommendation"] != "approve" and not record["comments"]:
        raise ValueError("A non-approval recommendation requires an explanation")
    clean = {**record, "duration_minutes": duration}
    check_refs(clean, entry)
    return clean


def has_review_support(review: dict, entry: dict) -> bool:
    """Apply the conservative rules for claiming that a specific draft is approved."""
    scope = answerability(entry)
    positive = ["question_validity", "question_clarity", "category_correctness"]
    if scope != "unanswerable":
        positive.extend(("reference_answer_correctness", "evidence_relevance",
                         "evidence_sufficiency", "evidence_necessity"))
    if len(entry["record"]["gold_evidence_groups"]) > 1:
        positive.append("alternative_evidence_validity")
    unused = set(ASSESS_FIELDS) - set(positive)
    for field in unused:
        allowed = {"yes", "na"}
        if review[field] not in allowed:
            return False
    return (review["recommendation"] == "approve" and review["answerability"] == scope
            and review["observed_category"] == entry["record"]["category"]
            and all(review[field] == "yes" for field in positive)
            and all(review[field] in {"1", "2", "3"} for field in AXES[:2])
            and (review["evidence_complexity"] in {"1", "2", "3"}
                 if scope != "unanswerable" else review["evidence_complexity"] == "na"))


def ledger(root: Path, initial: dict) -> tuple[dict, dict, dict, list]:
    """Read and verify all completed import events, retaining earlier-version judgments."""
    entries = dict(initial)
    reviews = defaultdict(dict)
    decisions = {}
    completed = []
    events = root / "events"
    if not events.exists():
        return entries, reviews, decisions, completed
    for ordinal, path in enumerate(sorted(events.glob("event-*")), 1):
        match = EVENT_NAME.fullmatch(path.name)
        if not match or int(match.group(1)) != ordinal:
            raise ValueError("Missing or malformed annotation import event")
        check_seal(path)
        payload = read_json(path / "event.json")
        if (payload["ordinal"] != ordinal or payload["source_sha256"][:12] != path.name[-12:]
                or payload["source_sha256"] != file_sha256(path / "source.csv")):
            raise ValueError(f"Annotation event provenance differs: {path.name}")
        for filename, digest in payload["revision_source_sha256"].items():
            if not re.fullmatch(r"r-[0-9a-f]{20}\.json", filename) or file_sha256(
                path / filename
            ) != digest:
                raise ValueError(f"Revision source provenance differs: {path.name}")
        for record in payload["records"]:
            key = record["question_id"], record["question_version"]
            current_entry(record, entries)
            if payload["kind"] == "review":
                check_independence(record, reviews[key])
                reviews[key][record["review_slot"]] = record
            elif payload["kind"] == "adjudication":
                expected = decisions.get(key, {}).get("adjudication_id", "")
                if record["supersedes"] != expected:
                    raise ValueError("Adjudication history is out of order")
                decisions[key] = record
                if record.get("revision"):
                    entries[record["question_id"]] = record["revision"]
            else:
                raise ValueError("Unknown annotation event kind")
        completed.append(payload)
    return entries, reviews, decisions, completed


def check_independence(record: dict, pair: dict) -> None:
    if record["review_slot"] in pair:
        raise ValueError("Duplicate or conflicting judgment for this question version and slot")
    if any(identity(record["reviewer_id"]) == identity(review["reviewer_id"])
           for review in pair.values()):
        raise ValueError("The two reviews must have different human reviewers")


def publish_event(root: Path, kind: str, completed: list, payload: bytes, digest: str,
                  records: list[dict], support: dict[str, bytes]) -> str:
    events = root / "events"
    events.mkdir(exist_ok=True)
    ordinal = len(completed) + 1
    name = f"event-{ordinal:05}-{digest[:12]}"
    with tempfile.TemporaryDirectory(prefix=".stage-", dir=events) as path:
        stage = Path(path) / "event"
        stage.mkdir()
        atomic_bytes(stage / "source.csv", payload)
        for filename, content in support.items():
            atomic_bytes(stage / filename, content)
        atomic_json(stage / "event.json", {
            "schema_version": 1, "ordinal": ordinal, "kind": kind, "source_sha256": digest,
            "imported_at": datetime.now(timezone.utc).isoformat(), "records": records,
            "revision_source_sha256": {
                filename: sha256(content).hexdigest() for filename, content in sorted(support.items())
            },
        })
        seal(stage)
        check_seal(stage)
        stage.rename(events / name)
    return name


def evidence_details(release: Path, row: QuestionRecord, measure) -> dict:
    """Replay new authorization evidence against frozen extraction and tokenizer state."""
    from app.benchmark_data.pilot import pinned_tokenizer
    from app.benchmark_data.processing import INDEX_VERSION

    manifest, _, _ = manifest_inputs(release)
    _, pages, chunks = load_extraction(release)
    findings = validate_questions(
        [row], manifest, pages, chunks, "fixed_corpus", require_splits=False,
    )
    if any(item.severity == "error" for item in findings):
        raise ValueError(f"Authorized revision has invalid evidence: {[x.code for x in findings]}")
    if not row.gold_evidence_groups:
        return {}
    if measure is None:
        measure, _ = pinned_tokenizer(release / "indexes" / INDEX_VERSION)
    by_page = {(page.document_id, page.page_number): page.text for page in pages}
    by_chunk = {chunk.chunk_id: chunk for chunk in chunks}
    papers = {doc.document_id: doc for doc in manifest.documents}
    source = {
        (item["document_id"], item["page_number"]): item
        for item in read_json(release / "extracted/page-provenance.json")["records"]
    }
    result = {}
    for group in row.gold_evidence_groups:
        for item in group.items:
            location = item.document_id, item.page_number
            page = source[location]
            result[item.evidence_id] = {
                "relevance": "Passage submitted in the human-authorized revision",
                "paper_title": papers[item.document_id].title,
                "source_filename": page["source_filename"], "page_warnings": page["warnings"],
                "original_page_start": page["original_start"] + item.start,
                "original_page_end": page["original_start"] + item.end,
                **measure(by_chunk[item.chunk_id], by_page[location], item),
            }
    return result


def authorize_revision(release: Path, entry: dict, payload: dict, decision: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Revision file must contain a JSON object")
    editable = {"question", "reference_answer", "gold_evidence_groups", "source_document_ids",
                "category", "difficulty", "answerability"}
    added = {"essential_facts", "reasoning_type", "difficulty_axes", "partial"}
    if not payload or set(payload) - editable - added:
        raise ValueError("Revision file contains unknown fields or no changes")
    record = {**entry["record"], **{k: v for k, v in payload.items() if k in editable}}
    row = decode(record, QuestionRecord)
    if row.gold_evidence_groups and (
        not isinstance(row.reference_answer, str) or not row.reference_answer.strip()
    ):
        raise ValueError("Annotated gold requires an answer")
    if payload.get("reference_answer", entry["record"]["reference_answer"]) != entry["record"]["reference_answer"]:
        if "essential_facts" not in payload and row.reference_answer is not None:
            raise ValueError("A changed reference answer requires updated essential facts")
    essential = payload.get("essential_facts", entry["details"]["essential_facts"])
    if not isinstance(essential, list) or any(
        not isinstance(fact, str) or not fact.strip() for fact in essential
    ):
        raise ValueError("Essential facts must be a list of nonblank strings")
    if bool(essential) != bool(row.reference_answer):
        raise ValueError("Full-answer essential facts must match the answer projection")
    if "difficulty_axes" in payload:
        axes = payload["difficulty_axes"]
        if (not isinstance(axes, dict) or set(axes) != {"retrieval", "reasoning", "evidence"}
                or any(type(axes[field]) is not int or axes[field] not in (1, 2, 3)
                       for field in ("retrieval", "reasoning"))
                or (axes["evidence"] is not None and (
                    type(axes["evidence"]) is not int or axes["evidence"] not in (1, 2, 3)))):
            raise ValueError("Difficulty axes must follow the ordinal rubric")
    if "reasoning_type" in payload and payload["reasoning_type"] not in {
        "single_passage", "dependent_evidence_reasoning", "cross_document_synthesis",
        "independent_multi_passage_aggregation", "absence_adjudication", "partial_answer",
    }:
        raise ValueError("Unknown reasoning type")
    if not any(
        value != entry["record"].get(key) for key, value in payload.items() if key in editable
    ) and not any(
        payload[key] != (entry["details"]["essential_facts"] if key == "essential_facts"
                         else entry["facets"].get(key))
        for key in ("essential_facts", "reasoning_type", "difficulty_axes") if key in payload
    ) and "partial" not in payload:
        raise ValueError("A revision must change at least one reviewable field")

    evidence = evidence_details(release, row, None)
    context = dict(entry["context"]) if row.answerability == "unanswerable" else {}
    if "partial" in payload:
        partial = payload["partial"]
        if partial is None:
            context = {}
        else:
            if row.answerability != "unanswerable" or not isinstance(partial, dict):
                raise ValueError("Partial support requires the no-full-answer Phase 3A projection")
            required = {"supported_portion", "missing_portion", "supported_facts", "groups"}
            if set(partial) != required:
                raise ValueError("Partial support needs supported and missing portions, facts and groups")
            for key in ("supported_portion", "missing_portion"):
                if not isinstance(partial[key], str) or not partial[key].strip():
                    raise ValueError(f"Partial revision needs nonblank {key}")
            if not isinstance(partial["supported_facts"], list) or not partial["supported_facts"] or any(
                not isinstance(fact, str) or not fact.strip() for fact in partial["supported_facts"]
            ):
                raise ValueError("Partial revision needs nonblank supported facts")
            groups = decode(partial["groups"], list[EvidenceGroup])
            if not groups:
                raise ValueError("Partial revision needs at least one supporting group")
            first = groups[0].items
            scope = ("single_passage" if len(first) == 1 else
                     "multiple_passages" if len({item.document_id for item in first}) == 1 else
                     "multiple_documents")
            support = replace(row, reference_answer=partial["supported_portion"],
                              gold_evidence_groups=groups, answerability=scope)
            notes = evidence_details(release, support, None)
            context = {
                "supported_portion": partial["supported_portion"],
                "missing_portion": partial["missing_portion"],
                "supported_facts": partial["supported_facts"],
                "role": "partial_support",
                "context_groups": [[item.evidence_id for item in group.items] for group in groups],
                "evidence": [{**asdict(item), **notes[item.evidence_id], "page": item.page_number}
                             for group in groups for item in group.items],
                "support_record": asdict(support),
            }
    facets = {**entry["facets"], "category": row.category, "difficulty": row.difficulty}
    if context.get("supported_portion"):
        facets["answerability_detail"] = "partial_answerability"
    elif row.answerability == "unanswerable":
        facets["answerability_detail"] = "unanswerable"
    elif facets["answerability_detail"] != "correctable_false_premise":
        facets["answerability_detail"] = "fully_answerable"
    for key in ("reasoning_type", "difficulty_axes"):
        if key in payload:
            facets[key] = payload[key]
    revision = {
        **{key: val for key, val in entry.items() if key != "question_version"},
        "record": record, "facets": facets, "context": context,
        "details": {**entry["details"], "essential_facts": essential, "evidence": evidence,
                    "joint_support_explanation": None,
                    "construction_rationale": "Revision submitted and authorized for re-review"},
        "revision_authorization": {
            "previous_question_version": entry["question_version"],
            "adjudicator_id": decision["adjudicator_id"],
            "authorized_at": decision["adjudicated_at"],
            "correction_action": decision["correction_action"],
        },
    }
    return {**revision, "question_version": packet_version(revision)}


def read_revision(source: Path, name: str) -> tuple[bytes, dict]:
    path = source.parent / name
    if (not name or Path(name).name != name or path.suffix.lower() != ".json"
            or path.resolve().parent != source.resolve().parent):
        raise ValueError("Revision filename must name a JSON file beside the adjudication CSV")
    # Keep the exact bytes that were decoded as well as their hash in the event.
    content = path.read_bytes()
    import json

    def unique_object(pairs: list[tuple[str, object]]) -> dict:
        output = dict(pairs)
        if len(output) != len(pairs):
            raise ValueError("Revision JSON contains a repeated field")
        return output

    def invalid_constant(value: str) -> None:
        raise ValueError(f"Unsupported JSON constant in revision: {value}")

    try:
        payload = json.loads(content.decode("utf-8-sig"), object_pairs_hook=unique_object,
                             parse_constant=invalid_constant)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Revision file is not valid UTF-8 JSON") from error
    return content, payload


def adjudicate(
    release: Path, source: Path, record: dict, entry: dict, pair: dict,
    previous: dict, correction: dict | None,
) -> tuple[dict, dict]:
    action = record["decision"]
    if action not in ADJ_DECISIONS or record["authorization"] != "authorize":
        raise ValueError("Adjudication requires a permitted decision and explicit authorization")
    if (not identity(record["adjudicator_id"]) or record["adjudicator_role"] != "human_adjudicator"
            or not dated_timestamp(record["adjudicated_at"]) or not record["rationale"]):
        raise ValueError("Human adjudicator identity, role, timestamp and rationale are mandatory")
    if not pair:
        raise ValueError("Adjudication requires actual review of the current version")
    if any(identity(record["adjudicator_id"]) == identity(j["reviewer_id"]) for j in pair.values()):
        raise ValueError("The adjudicator must be independent of both reviewers")
    if record["supersedes"] != previous.get("adjudication_id", ""):
        raise ValueError("Use the current adjudication ID when superseding an earlier decision")
    if action == "approve" and (
        set(pair) != set(SLOTS) or any(not has_review_support(r, entry) for r in pair.values())
    ):
        raise ValueError("Final approval requires two qualifying reviews of this exact version")
    correction_action = record["correction_action"]
    if correction_action not in ("", "adopt", "decline") or (correction_action and not correction):
        raise ValueError("Invalid correction action for this candidate")
    if correction_action == "adopt" and action != "authorize_revision":
        raise ValueError("Adopting a correction requires an explicitly authorized separate revision")
    if correction_action == "decline" and action not in ("approve", "reject", "authorize_revision"):
        raise ValueError("Record a correction decline with a concrete adjudication decision")
    carried_action = entry.get("revision_authorization", {}).get("correction_action")
    adopted = correction and entry["record"]["reference_answer"] == correction["proposed_wording"]
    if (action == "approve" and correction and not adopted
            and correction_action != "decline" and carried_action != "decline"):
        raise ValueError("Resolve the pending correction explicitly before approval")
    clean = dict(record)
    check_refs(clean, entry)
    support = {}
    if action == "authorize_revision":
        data, revision = read_revision(source, record["revision_filename"])
        if correction_action == "adopt" and (
            not isinstance(revision, dict)
            or revision.get("reference_answer") != correction["proposed_wording"]
        ):
            raise ValueError("Adopted correction must match the exact proposed answer")
        clean["revision"] = authorize_revision(release, entry, revision, record)
        name = f"r-{sha256(data).hexdigest()[:20]}.json"
        clean["revision_source_copy"] = name
        support[name] = data
    elif record["revision_filename"]:
        raise ValueError("A revision file can only accompany authorize_revision")
    clean["adjudication_id"] = f"adjudication-v1:{fingerprint(clean)}"
    return clean, support


def import_csv(root: Path, release: Path, source: Path, kind: str) -> dict:
    if kind not in ("review", "adjudication"):
        raise ValueError("Unknown type of annotation import")
    check_seal(root / "inputs")
    catalog = read_json(root / "inputs/catalog.json")
    corrections = read_json(root / "inputs/pending-corrections.json")
    data = source.read_bytes()
    digest = sha256(data).hexdigest()
    common = (*ID_FIELDS, "intake_key")
    fields = (*common, "review_slot", *REV_FIELDS) if kind == "review" else (*common, *ADJ_FIELDS)
    checked = []
    support = {}
    errors = []
    with build_lock(root):
        entries, reviews, decisions, events = ledger(root, catalog["entries"])
        if any(event["kind"] == kind and event["source_sha256"] == digest for event in events):
            return {"status": "already_imported", "source_sha256": digest, "records": 0}
        for line, record in parse_csv(data, fields):
            editable = REV_FIELDS if kind == "review" else tuple(
                key for key in ADJ_FIELDS if key != "supersedes"
            )
            if not any(record[field] for field in editable):
                continue
            try:
                entry = current_entry(record, entries)
                if record["intake_key"] != entry["details"]["intake_key"]:
                    raise ValueError("Intake label does not match question ID")
                key = record["question_id"], record["question_version"]
                if kind == "review":
                    accepted = validate_review(record, entry)
                    check_independence(accepted, reviews[key])
                    reviews[key][accepted["review_slot"]] = accepted
                else:
                    accepted, additional = adjudicate(
                        release, source, record, entry, reviews[key], decisions.get(key, {}),
                        corrections.get(record["question_id"]),
                    )
                    decisions[key] = accepted
                    if accepted.get("revision"):
                        entries[record["question_id"]] = accepted["revision"]
                    if any(name in support and support[name] != content
                           for name, content in additional.items()):
                        raise ValueError("Revision copy name collision")
                    support.update(additional)
                checked.append(accepted)
            except (ValueError, OSError) as error:
                errors.append(f"line {line}: {error}")
        if errors:
            raise ValueError("CSV rejected; no records imported\n" + "\n".join(errors))
        if not checked:
            return {"status": "no_judgments", "source_sha256": digest, "records": 0}
        name = publish_event(root, kind, events, data, digest, checked, support)
    return {"status": "imported", "event": name, "source_sha256": digest, "records": len(checked)}
