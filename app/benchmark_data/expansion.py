"""Build the first 100 extension drafts in ten verified, resumable checkpoints."""

import argparse
import csv
import shutil
import tempfile
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timezone
from difflib import SequenceMatcher
from html import escape
from io import StringIO
from itertools import combinations
from pathlib import Path
from urllib.parse import quote

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.identifiers import file_sha256, fingerprint, question_id
from app.benchmark_data.pilot import (
    check_prior_questions, create_candidate, eligible_groups, leakage_report,
    locate_evidence, pinned_tokenizer, review_html, search_missing_evidence,
    search_text, verify_pilot,
)
from app.benchmark_data.pilot_refinement import (
    HUMAN_FIELDS, check_pdf_pages, evidence_carriers, protect_phase3d1, validate_revision,
)
from app.benchmark_data.processing import INDEX_VERSION, SIZES, envelope, load_extraction, manifest_inputs
from app.benchmark_data.schema import QuestionRecord, decode, read_json, read_records
from app.benchmark_data.splitting import near_duplicate_pairs, normalized_question

VERSION = "first-100-v1"
SECOND_VERSION = "second-100-v1"
VERSIONS = (VERSION, SECOND_VERSION)
BATCH_SIZE = 10
BATCH_COUNT = 10
TARGETS = {
    "total": 100, "per_domain": 20,
    "category": {"definition": 13, "factual": 16, "conceptual": 17, "causal": 13,
                 "comparative": 11, "procedural": 11, "multi_hop": 19},
    "difficulty": {"easy": 30, "medium": 45, "hard": 25},
    "explicit_identifier_range": [25, 35],
    "fully_answerable_approximate": 90, "challenging_cases_approximate": 10,
    "smallest_subset_range": [35, 45],
}
SECOND_TARGETS = {
    **TARGETS,
    "category": {"definition": 13, "factual": 12, "conceptual": 20, "causal": 14,
                 "comparative": 12, "procedural": 8, "multi_hop": 21},
    "fully_answerable_range": [90, 92], "unresolved_answerability_range": [8, 10],
    "multi_hop_dependent_or_synthesis_minimum_percent": 70,
}


def keys_through(count: int, version: str = VERSION) -> list[str]:
    prefix = "B" if version == SECOND_VERSION else "A"
    return [f"{prefix}{index:03}" for index in range(1, count + 1)]


def inventory(directory: Path) -> dict[str, str]:
    return {
        file.relative_to(directory).as_posix(): file_sha256(file)
        for file in sorted(directory.rglob("*"))
        if file.is_file() and file != directory / "SHA256SUMS.txt"
    }


def seal(directory: Path) -> None:
    content = "".join(f"{digest}  {name}\n" for name, digest in inventory(directory).items())
    atomic_bytes(directory / "SHA256SUMS.txt", content.encode("utf-8"))


def check_seal(directory: Path) -> dict[str, str]:
    lines = (directory / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()
    items = [line.split("  ", 1) for line in lines]
    expected = {name: digest for digest, name in items}
    actual = inventory(directory)
    if expected != actual or len(items) != len(expected):
        raise ValueError(f"Checksum inventory differs: {directory}")
    return expected


@contextmanager
def build_lock(directory: Path):
    """An interrupted process releases the OS lock without removing any file."""
    import os

    with (directory / ".build.lock").open("a+b") as handle:
        handle.seek(0, 2)
        if handle.tell() == 0:
            handle.write(b"expansion-v1\n")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def load_completed(root: Path) -> list[dict]:
    """Accept only the contiguous prefix of checksum-verified publications."""
    parent = root / "checkpoints"
    completed = []
    if not parent.is_dir():
        return completed
    directories = sorted(path for path in parent.iterdir() if path.name.startswith("batch-"))
    for ordinal, path in enumerate(directories, start=1):
        if path.name != f"batch-{ordinal:02}" or ordinal > BATCH_COUNT:
            raise ValueError("Checkpoint gap or unknown checkpoint")
        check_seal(path)
        batch = read_json(path / "checkpoint.json")
        intake = root / "intake" / f"{path.name}.json"
        expected_keys = keys_through(ordinal * BATCH_SIZE, root.name)
        record_keys = [item["details"]["intake_key"] for item in batch["items"]]
        if (batch["batch"] != ordinal or batch["status"] != "validated"
                or batch["intake_sha256"] != file_sha256(intake)
                or record_keys != expected_keys[-BATCH_SIZE:]
                or batch["completed_keys"] != expected_keys
                or batch["remaining_keys"] != keys_through(100, root.name)[len(expected_keys):]):
            raise ValueError(f"Checkpoint inputs or completion state differ: {path}")
        completed.append(batch)
    return completed


def publish_checkpoint(root: Path, payload: dict) -> None:
    """Validate before calling this function, then atomically publish the directory."""
    parent = root / "checkpoints"
    parent.mkdir(exist_ok=True)
    final = parent / f'batch-{payload["batch"]:02}'
    if final.exists():
        raise FileExistsError(final)
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=parent) as work:
        temporary = Path(work) / final.name
        temporary.mkdir()
        atomic_json(temporary / "checkpoint.json", payload)
        seal(temporary)
        check_seal(temporary)
        temporary.rename(final)


def progress(root: Path, completed: list[dict]) -> dict:
    count = len(completed) * BATCH_SIZE
    data = {
        "schema_version": 1, "version": root.name if root.name in VERSIONS else VERSION,
        "status": "checkpoints_complete" if count == 100 else "in_progress",
        "completed_count": count, "remaining_count": 100 - count,
        "completed_keys": keys_through(count, root.name),
        "remaining_keys": keys_through(100, root.name)[count:],
        "checkpoints": [{
            "batch": item["batch"],
            "checksum_inventory_sha256": file_sha256(
                root / "checkpoints" / f'batch-{item["batch"]:02}' / "SHA256SUMS.txt"
            ),
        } for item in completed],
        "unfinished_stage_directories": sorted(
            path.name for path in (root / "checkpoints").glob(".staging-*")
        ),
        "latest_cumulative_statistics": completed[-1]["cumulative_statistics"] if completed else {},
    }
    state = root / "progress.json"
    if not state.is_file() or read_json(state) != data:
        atomic_json(state, data)
    return data


def row_objects(items: list[dict]) -> list[QuestionRecord]:
    return [decode(item["record"], QuestionRecord) for item in items]


def check_duplicate_rows(rows: list[QuestionRecord], baseline: list[QuestionRecord]) -> list:
    fingerprints = [normalized_question(row.question) for row in rows]
    prior = {normalized_question(row.question) for row in baseline}
    if len(set(fingerprints)) != len(fingerprints) or prior.intersection(fingerprints):
        raise ValueError("Exact normalized question reuse")
    if len({row.question_id for row in rows + baseline}) != len(rows) + len(baseline):
        raise ValueError("Question IDs must be distinct")
    ids = {row.question_id for row in rows}
    return [pair for pair in near_duplicate_pairs(rows + baseline)
            if ids.intersection(pair[:2])]


def score_counts(items: list[dict]) -> dict:
    rows = [item["record"] for item in items]
    return {
        "total": len(rows),
        "domains": dict(Counter(item["details"]["domain"] for item in items)),
        "categories": dict(Counter(row["category"] for row in rows)),
        "overall_difficulty": dict(Counter(row["difficulty"] for row in rows)),
        "difficulty_axes": {
            axis: dict(Counter(str(x["metadata"]["difficulty_axes"][axis]) for x in items))
            for axis in ("retrieval", "reasoning", "evidence")
        },
        "characteristics": dict(Counter(
            tag for item in items for tag in item["metadata"]["query_characteristics"]
        )),
        "answerability": dict(Counter(
            ("fully_answerable" if row["answerability"] != "unanswerable" else
             "partial_answer" if item["metadata"]["answerability_detail"] == "partial_answerability"
             else "provisionally_unanswerable")
            for item, row in zip(items, rows, strict=True)
        )),
        "answerability_detail": dict(Counter(item["metadata"]["answerability_detail"] for item in items)),
        "evidence_scope": dict(Counter(item["metadata"]["evidence_scope"] for item in items)),
        "reasoning_type": dict(Counter(item["metadata"]["reasoning_type"] for item in items)),
        "dependent": sum(item["metadata"]["dependent"] for item in items),
        "eligible": {
            str(size): sum(bool(item["eligibility"][str(size)]) for item in items)
            for size in SIZES
        },
    }


class Sources:
    """Load the pinned inputs once for any checkpoints that still need work."""

    def __init__(self, release: Path, version: str = VERSION):
        self.version = version
        self.manifest, subsets, _ = manifest_inputs(release)
        _, self.pages, self.chunks = load_extraction(release)
        self.documents = {row.document_id: row for row in self.manifest.documents}
        self.page_text = {(row.document_id, row.page_number): row.text for row in self.pages}
        self.by_page = defaultdict(list)
        for row in self.chunks:
            self.by_page[row.document_id, row.page_number].append(row)
        self.page_metadata = {
            (row["document_id"], row["page_number"]): row
            for row in read_json(release / "extracted/page-provenance.json")["records"]
        }
        self.domains = {d["document_id"]: d["primary_domain"] for d in subsets[50]["documents"]}
        self.subsets = {
            str(size): set(read_json(release / "extracted" / f"subset-{size}.json")["chunk_ids"])
            for size in SIZES
        }
        self.measure, self.tokenizer_metadata = pinned_tokenizer(release / "indexes" / INDEX_VERSION)
        self.normalized_pages = None
        self.timestamp = datetime.now(timezone.utc).isoformat()

    def author(self, draft: dict) -> tuple[QuestionRecord, dict]:
        selected = defaultdict(list)
        for group in draft.get("evidence_groups", []):
            for spec in group:
                location = spec["document_id"], spec["page_number"]
                chunks = [c for c in self.by_page[location] if c.start == spec["chunk_start"]]
                if len(chunks) != 1:
                    raise ValueError(f"Missing authoritative chunk: {draft['key']} {spec}")
                locate_evidence(spec, self.page_text[location], chunks)
                if chunks[0] not in selected[location]:
                    selected[location].append(chunks[0])
        try:
            return create_candidate(
                draft, self.page_text, selected, self.documents, self.domains,
                self.page_metadata, self.measure, self.timestamp,
            )
        except ValueError as error:
            raise ValueError(f"{draft['key']}: {error}") from error

    def absent(self, draft: dict, row: QuestionRecord, partial: dict | None) -> dict:
        if self.normalized_pages is None:
            self.normalized_pages = {
                k: search_text(text)[0] for k, text in self.page_text.items()
            }
        options = draft["absence"]
        sources = set(row.source_document_ids)
        return {
            "status": "pending_independent_adjudication",
            "mechanism": draft["answerability_detail"], "pages_scanned": len(self.pages),
            "interpretation": options["search_interpretation"],
            "hits": search_missing_evidence(
                options["search_terms"], self.normalized_pages, self.documents, sources,
            ),
            "supported_portion": partial,
        }

    def make_item(self, draft: dict) -> dict:
        key = draft["key"]
        marker = draft["answerability_detail"]
        absence = draft["absence"]
        qid = question_id(self.version, key)
        rationale = ("Source-grounded candidate drafted from inspected corpus passages. "
                     "The reviewer should verify each essential fact and evidence role.")
        partial = None
        if marker == "partial_answerability":
            supporting_row, evidence = self.author({**draft, "construction_rationale": rationale})
            partial = {
                "supported_answer": draft["reference_answer"],
                "supported_facts_and_pending_gap": draft["essential_facts"],
                "missing_portion": absence["search_interpretation"],
                "support_record": asdict(supporting_row),
                "support_details": evidence,
            }
        candidate_draft = {**draft, "construction_rationale": rationale}
        if absence:
            candidate_draft.update(
                anchor_documents=absence["anchor_documents"], evidence_groups=[],
                reference_answer=None, essential_facts=[],
            )
        row, details = self.author(candidate_draft)
        phase = "3D.3B" if self.version == SECOND_VERSION else "3D.3A"
        row = replace(
            row, question_id=qid,
            family_id=f"expansion-family-v1:{fingerprint([self.version, key])}",
            gold_evidence_groups=[
                replace(group, group_id=f"{qid}:g{i}")
                for i, group in enumerate(row.gold_evidence_groups, 1)
            ],
            provenance=replace(
                row.provenance, source=f"Phase {phase} local corpus / {self.version}/{key}",
            ),
        )
        details["question_id"] = qid
        for entry, group in zip(details["evidence_groups"], row.gold_evidence_groups, strict=True):
            entry["group_id"] = group.group_id
        if draft["category"] == "multi_hop":
            for group in draft["evidence_groups"]:
                if len(group) < 2 or any(
                    spec["relevance"] == "Supports the listed essential facts." for spec in group
                ):
                    raise ValueError(f"Missing joint evidence role: {key}")
        evidence_scope = (
            "partial_single_passage" if partial else row.answerability
        )
        return {
            "record": asdict(row), "details": details,
            "metadata": {
                "query_characteristics": draft["query_characteristics"],
                "difficulty_axes": {
                    "retrieval": draft["retrieval_difficulty"],
                    "reasoning": draft["reasoning_difficulty"],
                    "evidence": {"single_passage": 1, "multiple_passages": 2,
                                 "multiple_documents": 3, "unanswerable": None,
                                 "partial_single_passage": 1}[evidence_scope],
                },
                "answerability_detail": marker, "reasoning_type": draft["reasoning_type"],
                "evidence_scope": evidence_scope, "dependent": draft["dependent"],
                "ordinal_scores_provisional": True,
            },
            "eligibility": {size: eligible_groups(row, chunks) for size, chunks in self.subsets.items()},
            "absence_search": self.absent(draft, row, partial) if absence else None,
        }


def pilot_inputs(release: Path) -> tuple[list, list, dict]:
    v1 = release / "pilot/pilot-v1"
    v2 = release / "pilot/pilot-v2"
    protect_phase3d1(release)
    verify_pilot(v2)
    original = read_records(v1 / "candidate-questions.json", QuestionRecord, release.name)
    baseline = read_records(v2 / "candidate-questions.json", QuestionRecord, release.name)
    pilot_v2_hash = file_sha256(v2 / "SHA256SUMS.txt")
    meta = read_json(v2 / "revision-metadata.json")["records"]
    extra = {x["question_id"]: x for x in read_json(v2 / "evidence-provenance.json")["records"]}
    scales = read_json(v2 / "scalability-eligibility.json")["fully_answerable_groups_by_subset"]
    items = {}
    for row in baseline:
        record = meta[row.question_id]
        items[row.question_id] = {
            "record": asdict(row), "details": extra[row.question_id],
            "metadata": {**record, "reasoning_type": record["reasoning"]["type"],
                         "dependent": record["reasoning"]["depends"]},
            "eligibility": scales[row.question_id],
        }
    return original, baseline, {"items": items, "checksum_inventory_sha256": pilot_v2_hash}


def prior_collection(release: Path, version: str) -> tuple[list, list, dict]:
    original, baseline, prior = pilot_inputs(release)
    if version == VERSION:
        return original, baseline, prior
    first = release / "expansion" / VERSION
    check_seal(first)
    draft_root = first / "release"
    check_seal(draft_root)
    completed = load_completed(first)
    items = [item for checkpoint in completed for item in checkpoint["items"]]
    first_rows = read_records(
        draft_root / "candidate-questions.json", QuestionRecord, release.name,
    )
    if len(completed) != BATCH_COUNT or row_objects(items) != first_rows:
        raise ValueError("First expansion candidates differ from its completed checkpoints")
    prior["first_expansion"] = {
        "items": items, "rows": first_rows,
        "checksum_inventory_sha256": file_sha256(first / "SHA256SUMS.txt"),
        "leakage": read_json(draft_root / "leakage-analysis.json")["cumulative"],
    }
    prior["pilot_v2_rows"] = baseline
    return original, baseline + first_rows, prior


def previous_items(prior: dict) -> list[dict]:
    return [*prior["items"].values(), *prior.get("first_expansion", {}).get("items", [])]


def compile_batch(
    sources: Sources, root: Path, ordinal: int, existing: list[dict],
    original: list[QuestionRecord], baseline: list[QuestionRecord], pilot_items: list[dict],
) -> dict:
    intake_path = root / "intake" / f"batch-{ordinal:02}.json"
    intake = read_json(intake_path)
    keys = keys_through(ordinal * BATCH_SIZE, root.name)
    if (intake["schema_version"] != 1 or intake["batch"] != ordinal
            or [draft["key"] for draft in intake["rows"]] != keys[-BATCH_SIZE:]):
        raise ValueError(f"Unexpected keys or version in {intake_path}")
    items = [sources.make_item(draft) for draft in intake["rows"]]
    new = row_objects(existing + items)
    v2_near_pairs = check_duplicate_rows(new, baseline)
    v1_near_pairs = check_duplicate_rows(new, original)
    partial = [
        decode(item["absence_search"]["supported_portion"]["support_record"], QuestionRecord)
        for item in items if item["absence_search"] and item["absence_search"]["supported_portion"]
    ]
    findings = validate_revision(new, partial, sources.manifest, sources.pages, sources.chunks)
    candidate_rows = row_objects(items)
    originals_replayed = check_pdf_pages(
        root.parents[1], sources.documents, sources.page_text, candidate_rows + partial,
    )
    return {
        "schema_version": 1, "status": "validated", "batch": ordinal,
        "published_utc": datetime.now(timezone.utc).isoformat(),
        "intake_sha256": file_sha256(intake_path), "items": items,
        "completed_keys": keys, "remaining_keys": keys_through(100, root.name)[len(keys):],
        "batch_statistics": score_counts(items),
        "cumulative_statistics": score_counts(pilot_items + existing + items),
        "validation": findings,
        "potential_prior_near_pairs": {"pilot_v1": v1_near_pairs, "pilot_v2": v2_near_pairs},
        "selected_original_pdf_pages_replayed": originals_replayed,
    }


def fact_links(new: list[dict], prior: list[dict]) -> dict:
    """Report shared answer facts without merging distinct information needs."""
    similar = []
    facts = []
    prior_count = len(prior)
    for entry in prior + new:
        row = entry["record"]
        normalized = {
            normalized_question(fact) for fact in entry["details"]["essential_facts"]
        }
        facts.append((row["question_id"], {fact for fact in normalized if len(fact.split()) >= 4}))
    for (i, (left, a)), (j, (right, b)) in combinations(enumerate(facts), 2):
        if j < prior_count:
            continue
        overlaps = []
        for one in sorted(a):
            for two in sorted(b):
                similarity = SequenceMatcher(None, one.split(), two.split(), autojunk=False).ratio()
                if similarity >= 0.82:
                    overlaps.append({"left_fact": one, "right_fact": two,
                                     "match": "identical" if one == two else "lexically_similar",
                                     "similarity": similarity})
        if overlaps:
            similar.append({"left": left, "right": right, "shared_fact_signals": overlaps})
    return {"lexical_fact_review_queue": similar, "pilot_count": prior_count}


def coverage_report(rows: list[QuestionRecord], sources: Sources, carriers: list) -> dict:
    by_document = defaultdict(set)
    pages = Counter()
    occurrences = set()
    chunk_ids = set()
    for row in rows:
        for group in row.gold_evidence_groups:
            for item in group.items:
                by_document[item.document_id].add(row.question_id)
                pages[item.document_id, item.page_number] += 1
                occurrences.add(item.evidence_id)
                chunk_ids.add(item.chunk_id)
    return {
        "papers": len(by_document), "distinct_gold_pages": len(pages),
        "distinct_evidence_spans": len(occurrences), "distinct_canonical_chunks": len(chunk_ids),
        "gold_groups": sum(len(row.gold_evidence_groups) for row in rows),
        "alternative_groups_beyond_first": sum(max(0, len(r.gold_evidence_groups)-1) for r in rows),
        "questions_with_alternatives": sum(len(row.gold_evidence_groups) > 1 for row in rows),
        "gold_occurrences": len(carriers),
        "gold_occurrences_from_pdf_pages_3_and_later": sum(
            count for (_, page), count in pages.items() if page >= 3
        ),
        "occurrences_with_equivalent_overlapping_chunks": sum(
            bool(row["equivalent_overlapping_chunk_ids"]) for row in carriers
        ),
        "per_paper": [
            {"document_id": key, "title": sources.documents[key].title,
             "domain": sources.domains[key], "question_ids": sorted(qids)}
            for key, qids in sorted(by_document.items())
        ],
    }


def review_csv_v3(items: list[dict], *, adjudication: bool = False) -> bytes:
    target = StringIO(newline="")
    writer = csv.writer(target)
    human = ("reviewer_a", "reviewer_b", "fields_in_disagreement", "adjudicator_identity_or_role",
             "duration_minutes", "decision", "rationale", "adjudicated_evidence_groups"
             ) if adjudication else HUMAN_FIELDS
    writer.writerow(("question_id", "intake_key", "domain", "question", "reference_answer",
                     "category", "difficulty", "answerability", "reasoning_type",
                     "retrieval_difficulty", "reasoning_difficulty", "evidence_complexity",
                     "characteristics", *human))
    for item in items:
        row = item["record"]
        meta = item["metadata"]
        info = item["details"]
        dimensions = meta["difficulty_axes"]
        writer.writerow((
            row["question_id"], info["intake_key"], info["domain"], row["question"],
            row["reference_answer"], row["category"], row["difficulty"],
            meta["answerability_detail"], meta["reasoning_type"], dimensions["retrieval"],
            dimensions["reasoning"], dimensions["evidence"],
            "; ".join(meta["query_characteristics"]), *("" for _ in human),
        ))
    return target.getvalue().encode("utf-8-sig")


def review_html_v3(rows: list[QuestionRecord], items: list[dict], version: str = VERSION) -> str:
    extra = {item["record"]["question_id"]: item["details"] for item in items}
    phase = "3D.3B" if version == SECOND_VERSION else "3D.3A"
    html = review_html(rows, extra).replace("Phase 3D.1 pilot review", f"Phase {phase} candidate review")
    html = html.replace("../../source/pdfs/", "../../../source/pdfs/")
    html = html.replace(
        '<a href="review-template.csv">review CSV</a>',
        '<a href="reviewer-a.csv">reviewer A CSV</a>, '
        '<a href="reviewer-b.csv">reviewer B CSV</a>, or '
        '<a href="adjudication.csv">adjudication CSV</a>',
    )
    nav = ['<nav aria-label="Filter the candidate list">']
    options = {
        "domain": sorted({item["details"]["domain"] for item in items}),
        "category": sorted({row.category for row in rows}),
        "difficulty": ["easy", "medium", "hard"],
        "answerability": sorted({item["metadata"]["answerability_detail"] for item in items}),
    }
    for field, values in options.items():
        nav.append(f'<label>{field.title()} <select data-field="{field}"><option value="">All</option>')
        nav.extend(f'<option value="{escape(value)}">{escape(value.replace("_", " "))}</option>'
                   for value in values)
        nav.append("</select></label> ")
    nav.append('<p role="status" id="visible-count">100 candidates</p></nav>')
    html = html.replace("<main>", "<main>" + "".join(nav), 1)
    for row, item in zip(rows, items, strict=True):
        info = item["details"]
        meta = item["metadata"]
        key = info["intake_key"]
        attrs = {
            "domain": info["domain"], "category": row.category, "difficulty": row.difficulty,
            "answerability": meta["answerability_detail"],
        }
        data = " ".join(f'data-{f}="{escape(v)}"' for f, v in attrs.items())
        original = f'<article id="q{key}">'
        html = html.replace(original, f'<article id="q{key}" {data}>', 1)
        start = html.index(f'<article id="q{key}"')
        end = html.index("</article>", start)
        card = html[start:end]
        facts = ", ".join(meta["query_characteristics"])
        axes = ", ".join(f"{axis} {score if score is not None else 'ungraded'}"
                         for axis, score in meta["difficulty_axes"].items())
        details = (
            f'<p>AI-assisted drafting · {escape(row.provenance.source)}</p>'
            f'<p>{escape(facts)} · {escape(meta["reasoning_type"].replace("_", " "))}</p>'
            f'<p>Provisional difficulty · {escape(axes)}</p>'
        )
        if item["absence_search"]:
            absence = item["absence_search"]
            details += f'<p>{escape(absence["mechanism"].replace("_", " "))} · pending adjudication</p>'
            partial = absence["supported_portion"]
            if partial:
                card = card.replace("Corpus-unanswerable candidate requiring adjudication.",
                                    "Partial-answer candidate requiring adjudication.")
                details += f'<p>Supported portion · {escape(partial["supported_answer"])}</p>'
                details += f'<p>Unresolved portion · {escape(partial["missing_portion"])}</p>'
                for group in partial["support_record"]["gold_evidence_groups"]:
                    for evidence in group["items"]:
                        note = partial["support_details"]["evidence"][evidence["evidence_id"]]
                        link = (f'../../../source/pdfs/{quote(note["source_filename"])}'
                                f'#page={evidence["page_number"]}')
                        details += (
                            f'<figure><blockquote>{escape(evidence["quote"])}</blockquote>'
                            f'<figcaption><a href="{escape(link)}">{escape(note["paper_title"])}</a>'
                            f' · PDF page {evidence["page_number"]}</figcaption></figure>'
                        )
        card = card.replace("</h2>", "</h2>" + details, 1)
        html = html[:start] + card + html[end:]
    script = """<script>
const filters = Array.from(document.querySelectorAll('select[data-field]'));
const cards = Array.from(document.querySelectorAll('main article'));
function update() {
    let count = 0;
    for (const card of cards) {
        card.hidden = filters.some(f => f.value && card.dataset[f.dataset.field] !== f.value);
        if (!card.hidden) count++;
    }
    document.querySelector('#visible-count').textContent = count + ' candidates';
}
for (const menu of filters) menu.addEventListener('change', update);
</script>"""
    return html.replace("</html>", script + "</html>", 1)


def publish_release(root: Path, sources: Sources, completed: list[dict],
                    baseline: list[QuestionRecord], pilot: dict) -> Path:
    release = root.parents[1]
    version = root / "release"
    if version.exists():
        check_seal(version)
        manifest = read_json(version / "cumulative-manifest.json")
        if manifest["checkpoints"] != progress(root, completed)["checkpoints"]:
            raise ValueError("Published release differs from verified checkpoints")
        return version
    items = [item for batch in completed for item in batch["items"]]
    rows = row_objects(items)
    v2_items = list(pilot["items"].values())
    combined = previous_items(pilot) + items
    cumulative = baseline + rows
    findings = validate_revision(cumulative, [], sources.manifest, sources.pages, sources.chunks)
    new_report = leakage_report(rows, sources.chunks)
    cumulative_report = leakage_report(cumulative, sources.chunks)
    repo = Path(__file__).resolve().parents[2]
    historical = sorted((repo / "data/evaluation").glob("*.json"))
    diagnostic = release / "indexes" / INDEX_VERSION / "diagnostic-queries.json"
    prior_overlap = check_prior_questions(rows, historical + [diagnostic], repo)
    if prior_overlap["exact"]:
        raise ValueError("Candidate duplicates historical benchmark evidence prompt")
    old = read_json(release / "pilot/pilot-v1/evidence-provenance.json")["records"]
    old_rows = read_records(
        release / "pilot/pilot-v1/candidate-questions.json", QuestionRecord, release.name,
    )
    old_items = [{"record": asdict(row), "details": detail} for row, detail in zip(old_rows, old, strict=True)]
    details = {
        key: value for item in items for key, value in item["details"]["evidence"].items()
    }
    carriers = evidence_carriers(rows, sources.by_page, details, sources.page_text)
    coverage = coverage_report(rows, sources, carriers)
    v2_rows = pilot.get("pilot_v2_rows", baseline)
    v2_papers = {
        item.document_id for row in v2_rows for group in row.gold_evidence_groups
        for item in group.items
    }
    new_papers = {entry["document_id"] for entry in coverage["per_paper"]}
    baseline_papers = {
        item.document_id for row in baseline for group in row.gold_evidence_groups
        for item in group.items
    }
    coverage["new_gold_papers_absent_in_pilot_v2"] = len(new_papers - v2_papers)
    coverage["new_gold_papers_absent_in_previous_collection"] = len(new_papers - baseline_papers)
    coverage["cumulative_papers_with_gold"] = len(baseline_papers | new_papers)
    scores = score_counts(items)
    cumulative_scores = score_counts(combined)
    by_q = {item["record"]["question_id"]: item for item in items}
    multi = [row for row in rows if row.category == "multi_hop"]
    groups = [
        {"intake_key": by_q[row.question_id]["details"]["intake_key"],
         "question_id": row.question_id, **by_q[row.question_id]["metadata"],
         "joint_support_explanation": by_q[row.question_id]["details"]["joint_support_explanation"],
         "evidence_groups": by_q[row.question_id]["details"]["evidence_groups"]}
        for row in multi
    ]
    checkpoint_progress = progress(root, completed)
    manifest = {
        "version": root.name, "benchmark_version": release.name,
        "pilot_v2_count": len(v2_rows), "expansion_count": len(rows),
        "cumulative_count": len(cumulative), "human_approval_count": 0, "assigned_split_count": 0,
        "pilot_v2_sha256_inventory": pilot["checksum_inventory_sha256"],
        "pilot_v2_candidates": "../../../pilot/pilot-v2/candidate-questions.json",
        "expansion_candidates": "candidate-questions.json",
        "checkpoint_manifest": "../progress.json",
        "checkpoints": checkpoint_progress["checkpoints"],
        "question_ids_in_order": [row.question_id for row in cumulative],
    }
    outputs = {
        "candidate-questions.json": envelope(release.name, [asdict(row) for row in rows]),
        "cumulative-manifest.json": manifest,
        "evidence-provenance.json": [item["details"] for item in items],
        "candidate-metadata.json": {item["record"]["question_id"]: item["metadata"] for item in items},
        "distribution-report.json": {
            "targets": SECOND_TARGETS if root.name == SECOND_VERSION else TARGETS,
            "new": scores, "cumulative": cumulative_scores,
            "deviation_assessment": (
                "Direct source claims were classified according to the information need they "
                "support. We retained those claims and realistic engineering scenarios where "
                "the requested quotas would have required weaker or artificial evidence chains. "
                "Subset eligibility follows actual complete-group membership."
            ),
        },
        "coverage-report.json": coverage,
        "multi-hop-analysis.json": {
            "items": groups, "dependent_count": sum(g["dependent"] for g in groups),
            "dependent_or_synthesis_count": sum(
                g["dependent"] or g["reasoning_type"] == "cross_document_synthesis" for g in groups
            ),
            "semantic_review_status": "AI-assisted source-based review; independent review pending",
        },
        "alternative-evidence.json": {
            "method": "Inspect plausible prose alternatives and exact equivalent overlapping carriers.",
            "manually_added_complete_alternatives": [
                by_q[row.question_id]["details"]["intake_key"] for row in rows
                if len(row.gold_evidence_groups) > 1
            ],
            "carriers": carriers,
            "coverage_limit": "Unannotated equivalent or independently sufficient evidence may exist.",
        },
        "embedding-retention.json": {
            "configuration": sources.tokenizer_metadata,
            "gold_occurrences_inside_over_limit_chunks": sum(
                details[x["evidence_id"]]["chunk_exceeds_limit"] for x in carriers
            ),
            "gold_occurrence_token_status": dict(Counter(
                details[x["evidence_id"]]["evidence_token_status"] for x in carriers
            )),
        },
        "unanswerable-search.json": {
            "search_method": "Case-insensitive corpus-wide phrase searches over extracted pages.",
            "limitations": "Lexical absence is not conclusive. Context, figures and tables may be missed.",
            "candidates": [
                {"question_id": item["record"]["question_id"], "intake_key": item["details"]["intake_key"],
                 **item["absence_search"]} for item in items if item["absence_search"]
            ],
            "correctable_false_premises": [
                item["record"]["question_id"] for item in items
                if item["metadata"]["answerability_detail"] == "correctable_false_premise"
            ],
        },
        "leakage-analysis.json": {
            "new": new_report, "cumulative": cumulative_report,
            "prior_historical_and_diagnostic": prior_overlap,
            "new_vs_pilot_v1_near": check_duplicate_rows(rows, old_rows),
            "new_vs_pilot_v2_near": check_duplicate_rows(rows, v2_rows),
            "shared_essential_fact_signals_v1": fact_links(items, old_items),
            "shared_essential_fact_signals_v2": fact_links(items, v2_items),
            "manual_semantic_overlap_review": {
                "A024/A025": "Distribution shift dimensions versus latent augmentation and classifier reuse.",
                "A049/A050": "Hash reconstruction versus its aggregation complexity. Keep linked.",
                "A062/A065": "Shared GPU yielding mechanism; second adds suitability under a non-idempotence constraint.",
                "A067/A069": "Release obligations overlap; the second needs autonomous release offload evidence.",
                "A084/A085": "Shared visibility caveat; the second additionally distinguishes airtime from competition.",
                "A093/A091": "Topology constraints overlap; the former also requires hop-level timing error.",
            },
            "limitation": "Lexical and AI editorial review do not prove absence of semantic duplication.",
        },
        "subset-eligibility.json": {
            "criterion": "At least one entire sufficient group in the subset.",
            "new": scores["eligible"], "cumulative": cumulative_scores["eligible"],
            "groups": {item["record"]["question_id"]: item["eligibility"] for item in combined},
        },
        "structural-validation.json": {
            "status": "passed", "new": completed[-1]["validation"], "cumulative": findings,
            "checkpoint_validations": [item["validation"] for item in completed],
        },
    }
    if root.name == SECOND_VERSION:
        first = pilot["first_expansion"]
        manifest["first_100_candidates"] = "../../first-100-v1/release/candidate-questions.json"
        manifest["first_100_count"] = len(first["rows"])
        manifest["first_100_sha256_inventory"] = first["checksum_inventory_sha256"]
        manifest["pending_corrections"] = "../pending-corrections.json"
        leakage = outputs["leakage-analysis.json"]
        leakage["new_vs_first_100_near"] = check_duplicate_rows(rows, first["rows"])
        leakage["shared_essential_fact_signals_first_100"] = fact_links(items, first["items"])
        leakage["manual_semantic_overlap_review"] = read_json(root / "editorial-overlap.json")
        changes = {}
        for protocol, current in cumulative_report["protocols"].items():
            previous = first["leakage"]["protocols"][protocol]
            changes[protocol] = {
                "previous_component_count": len(previous["components"]),
                "current_component_count": len(current["components"]),
                "previous_largest_component": max(previous["component_sizes"]),
                "current_largest_component": max(current["component_sizes"]),
                "groups_at_least_10_questions": [
                    group for group in current["components"] if len(group) >= 10
                ],
            }
        leakage["previous_collection_comparison"] = changes
    with tempfile.TemporaryDirectory(prefix=".release-stage-", dir=root) as stage:
        parent = Path(stage) / "release"
        parent.mkdir()
        for file, data in outputs.items():
            atomic_json(parent / file, data)
        shutil.copyfile(root / "methodology.md", parent / "methodology.md")
        atomic_bytes(parent / "review.html", review_html_v3(rows, items, root.name).encode("utf-8"))
        review = review_csv_v3(items)
        atomic_bytes(parent / "reviewer-a.csv", review)
        atomic_bytes(parent / "reviewer-b.csv", review)
        atomic_bytes(parent / "adjudication.csv", review_csv_v3(items, adjudication=True))
        seal(parent)
        check_seal(parent)
        parent.rename(version)
    return version


def run(release: Path, until: int, version: str = VERSION) -> Path:
    if version not in VERSIONS:
        raise ValueError(f"Unknown expansion version: {version}")
    root = release / "expansion" / version
    with build_lock(root):
        original, baseline, pilot = prior_collection(release, version)
        completed = load_completed(root)
        progress(root, completed)
        if len(completed) == BATCH_COUNT and (root / "release").exists():
            check_seal(root / "release")
            saved = read_json(root / "release/cumulative-manifest.json")
            if saved["checkpoints"] != progress(root, completed)["checkpoints"]:
                raise ValueError("Published release differs from verified checkpoints")
            return root
        if len(completed) >= until and until < BATCH_COUNT:
            return root
        sources = Sources(release, version)
        existing = [item for batch in completed for item in batch["items"]]
        for ordinal in range(len(completed) + 1, until + 1):
            batch = compile_batch(
                sources, root, ordinal, existing, original, baseline, previous_items(pilot),
            )
            publish_checkpoint(root, batch)
            completed.append(batch)
            existing.extend(batch["items"])
            progress(root, completed)
            print(f"Checkpoint {ordinal:02}/10 validated and published", flush=True)
        if len(completed) == BATCH_COUNT:
            publish_release(root, sources, completed, baseline, pilot)
        return root


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("build", "verify"))
    parser.add_argument("release", type=Path)
    parser.add_argument("--version", choices=VERSIONS, default=VERSION)
    parser.add_argument("--until", type=int, choices=range(1, 11), default=10)
    args = parser.parse_args()
    release = args.release.resolve()
    repo = Path(__file__).resolve().parents[2]
    if release.parent != repo / "data/benchmarks":
        parser.error("Expected an existing local benchmark release")
    root = release / "expansion" / args.version
    if args.stage == "build":
        print(run(release, args.until, args.version))
    else:
        completed = load_completed(root)
        if (root / "SHA256SUMS.txt").is_file():
            check_seal(root)
        if (root / "release").exists():
            check_seal(root / "release")
        print(f"Verified {len(completed)} checkpoints, {len(completed) * BATCH_SIZE} candidates")


if __name__ == "__main__":
    main()
