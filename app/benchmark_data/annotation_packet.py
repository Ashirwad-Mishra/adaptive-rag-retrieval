"""Prepare the offline review packet, calibration, and annotation reports."""

import argparse
import json
import shutil
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from html import escape
from pathlib import Path
from urllib.parse import quote

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import (
    ADJ_FIELDS, ID_FIELDS, REV_FIELDS, SLOTS, VERSION, answerability, csv_content,
    import_csv, ledger, load_catalog, workspace,
)
from app.benchmark_data.annotation_reports import review_reports, split_feasibility
from app.benchmark_data.expansion import build_lock, check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.pilot import eligible_groups, review_html
from app.benchmark_data.processing import SIZES, envelope, load_extraction, manifest_inputs
from app.benchmark_data.schema import QuestionRecord, Review, decode, read_json
from app.benchmark_data.validation import validate_questions

SEED = "phase-3e1-calibration-v1"
CALIBRATION_STRATA = ("unresolved_answerability", "hard_multi_item", "easy_single", "breadth")


def calibration_batch(entries: dict) -> dict:
    """Pick four per domain by fixed strata and deterministic coverage tie-breaks."""
    domains = defaultdict(list)
    for qid, entry in entries.items():
        domains[entry["facets"]["domain"]].append(qid)
    used = set()
    category_counts = Counter()
    answers = Counter()
    selected = []
    for domain, ids in sorted(domains.items()):
        for stratum in CALIBRATION_STRATA:
            candidates = []
            for qid in ids:
                entry = entries[qid]
                scope = answerability(entry)
                row = entry["record"]
                matches = (
                    stratum == "breadth"
                    or (stratum == "unresolved_answerability" and scope != "fully_answerable")
                    or (stratum == "hard_multi_item" and scope == "fully_answerable"
                        and row["difficulty"] == "hard" and row["answerability"]
                        in {"multiple_passages", "multiple_documents"})
                    or (stratum == "easy_single" and row["difficulty"] == "easy"
                        and row["answerability"] == "single_passage")
                )
                if qid not in used and matches:
                    candidates.append(qid)
            if not candidates:
                raise ValueError(f"Calibration stratum {stratum} is empty in {domain}")
            key = min(candidates, key=lambda qid: (
                answers[answerability(entries[qid])] if stratum == "unresolved_answerability" else 0,
                category_counts[entries[qid]["record"]["category"]],
                fingerprint([SEED, domain, stratum, qid]),
            ))
            winner = entries[key]
            used.add(key)
            answers[answerability(winner)] += 1
            category_counts[winner["record"]["category"]] += 1
            selected.append({
                "question_id": key, "question_version": winner["question_version"],
                "source_release": winner["source_release"],
                "intake_key": winner["details"]["intake_key"], "domain": domain,
                "stratum": stratum, "category": winner["record"]["category"],
                "difficulty": winner["record"]["difficulty"], "answerability": answerability(winner),
                "reasoning_type": winner["facets"]["reasoning_type"],
                "untouched_test_eligible_if_used_for_calibration": False,
            })
    return {
        "selection_rule": (
            "Sort domains, select one unresolved-answerability, one fully answerable hard "
            "multi-item, one easy single-passage and one breadth item per domain. Favor "
            "underrepresented categories and, within absence cases, answerability subtypes. "
            "Resolve remaining ties using the SHA-256 fingerprint of seed, domain, stratum and ID."
        ),
        "seed": SEED, "retrieval_used": False, "human_judgments_recorded": False,
        "category_counts": dict(category_counts), "answerability_counts": dict(answers),
        "difficulty_counts": dict(Counter(row["difficulty"] for row in selected)),
        "domain_counts": dict(Counter(row["domain"] for row in selected)), "records": selected,
    }


def human_template(entries: dict, slot: str) -> bytes:
    header = (*ID_FIELDS, "intake_key", "review_slot", *REV_FIELDS)
    rows = [{
        "question_id": qid, "question_version": entry["question_version"],
        "intake_key": entry["details"]["intake_key"], "review_slot": slot,
    } for qid, entry in entries.items()]
    return csv_content(header, rows)


def adjudication_template(queue: list[dict]) -> bytes:
    return csv_content((*ID_FIELDS, "intake_key", *ADJ_FIELDS), [{
        "question_id": row["question_id"], "question_version": row["question_version"],
        "intake_key": row["intake_key"], "supersedes": row["adjudication_id_to_supersede"],
    } for row in queue])


def context_html(entry: dict, blind: bool) -> str:
    context = entry["context"]
    if not context:
        return ""
    chunks = []
    if context.get("supported_portion"):
        label = "Draft answer excerpt" if blind else "Supported portion"
        chunks.append(
            f'<h3>{label}</h3><p>{escape(context["supported_portion"])}</p>'
        )
        if not blind:
            chunks.append(f'<p><strong>Question remainder</strong> {escape(context["missing_portion"])}</p>')
        facts = context.get("supported_facts", [])
        if facts:
            chunks.append("<ul>" + "".join(f"<li>{escape(fact)}</li>" for fact in facts) + "</ul>")
    if not blind and context.get("interpretation"):
        chunks.append('<p><strong>AI-assisted search note</strong> '
                      f'{escape(context["interpretation"])}</p>')
    for item in context.get("evidence", []):
        filename = quote(item["source_filename"])
        href = f'../../source/pdfs/{filename}#page={item["page"]}'
        warnings = ", ".join(item.get("page_warnings", [])) or "No extraction warning"
        chunks.append(
            f'<figure><blockquote>{escape(item["quote"])}</blockquote><figcaption>'
            f'<a href="{escape(href)}">{escape(item["paper_title"])}</a>, '
            f'PDF page {item["page"]} · {escape(warnings)}'
            f'<br><code>{escape(item["evidence_id"])}</code></figcaption></figure>'
        )
    return "".join(chunks)


def evidence_identifiers(row: QuestionRecord) -> str:
    if not row.gold_evidence_groups:
        return ""
    rows = []
    for index, group in enumerate(row.gold_evidence_groups, 1):
        refs = ", ".join(escape(item.evidence_id) for item in group.items)
        rows.append(f'<li>Group {index} <code>{escape(group.group_id)}</code><br>'
                    f'<code>{refs}</code></li>')
    return "<details><summary>Evidence IDs for CSV references</summary><ul>" + "".join(rows) + "</ul></details>"


def make_html(
    entries: dict, statuses: dict, *, blind: bool, calibration: bool = False,
    template_suffix: str = "",
) -> str:
    rows = []
    extras = {}
    for qid, entry in entries.items():
        row = decode(entry["record"], QuestionRecord)
        local = dict(entry["details"])
        if blind:
            row = replace(row, category="first-pass", difficulty="unrated", answerability="unrated")
            local["construction_rationale"] = ""
            local["joint_support_explanation"] = None
            local["evidence"] = {
                key: {**value, "relevance": ""} for key, value in local["evidence"].items()
            }
        extras[qid] = local
        rows.append(row)
    template = review_html(rows, extras)
    title = ("Calibration" if calibration else "250-candidate review") + (
        " · Blinded first pass" if blind else " · Reference packet"
    )
    beginning = template.split("<main>", 1)[0].replace("Phase 3D.1 pilot review", escape(title))
    style = """
<style>
:root{color-scheme:light;--accent:#154983;--line:#d5dfe9}
body{background:#f7f9fc;color:#162e46;max-width:1120px}
main{margin:auto} h1{font-size:2rem} nav{border-bottom:1px solid var(--line);padding-bottom:1rem}
fieldset{border:1px solid var(--line);border-radius:7px;padding:1rem;display:flex;gap:.65rem;flex-wrap:wrap}
label{display:grid;gap:.2rem;font-size:.85rem}
input,select{padding:.4rem;background:white;color:#162e46;border:1px solid #8191a2;border-radius:4px;font:inherit}
article{background:white;border:1px solid var(--line);border-radius:7px;padding:1.4rem;margin:1.2rem 0}
article[hidden]{display:none} h2{margin-top:0} a{color:var(--accent)}
details{margin:.7rem 0} figcaption{font-size:.92rem} code{font-size:.86rem}
</style>
"""
    layout = [beginning, style, f'<main><h1>{escape(title)}</h1>']
    prefix = "calibration" if calibration else "reviewer"
    labels = tuple(f"{prefix}-{slot}{template_suffix}.csv" for slot in ("a", "b"))
    layout.append(
        '<nav><a href="handbook.md">Reviewer handbook</a> · '
        f'<a href="{labels[0]}">Reviewer A CSV</a> · <a href="{labels[1]}">Reviewer B CSV</a>'
        + ('' if blind else ' · <a href="progress.html">Progress</a> · <a href="review-blind.html">Blinded packet</a>')
        + '</nav>'
    )
    layout.append(
        "<p>Record your own judgments in your assigned CSV. "
        + ("AI ratings, AI rationales, and other reviewers’ decisions are omitted here."
           if blind else "Proposed labels and construction notes are AI-assisted. The displayed status is workflow metadata.")
        + "</p>"
    )
    facet_names = ("domain",) if blind else (
        "domain", "category", "difficulty", "answerability", "reasoning", "complexity", "status",
    )
    facet_labels = {
        "domain": "Domain", "category": "Category", "difficulty": "Difficulty",
        "answerability": "Answerability", "reasoning": "Reasoning type",
        "complexity": "Evidence complexity", "status": "Review status",
    }
    facets = {}
    for qid, entry in entries.items():
        data = entry["facets"]
        facets[qid] = {
            "domain": data["domain"], "category": data["category"], "difficulty": data["difficulty"],
            "answerability": answerability(entry), "reasoning": data["reasoning_type"],
            "complexity": str(data["difficulty_axes"]["evidence"] or "ungraded"),
            "status": statuses.get(qid, "unreviewed"),
        }
    layout.append('<fieldset><legend>Filter candidates</legend>'
                  '<label>Question or intake ID<input id="search" type="search"></label>')
    for field in facet_names:
        values = sorted({data[field] for data in facets.values()})
        layout.append(f'<label>{facet_labels[field]}<select data-facet="{field}"><option value="">All</option>')
        layout.extend(f'<option value="{escape(value)}">{escape(value.replace("_", " "))}</option>'
                      for value in values)
        layout.append("</select></label>")
    layout.append(f'</fieldset><p id="visible" role="status">{len(entries)} candidates</p>')
    for row in rows:
        qid = row.question_id
        entry = entries[qid]
        key = escape(entry["details"]["intake_key"])
        marker = f'<article id="q{key}">'
        start = template.index(marker)
        end = template.index("</article>", start)
        article = template[start + len(marker):end]
        headline, body = article.split("</h2>", 1)
        if blind:
            # Keep evidence, draft answer and factual extraction warnings. Drop the
            # renderer's leading proposal/status line as well as projected case labels.
            body = body[body.index("</p>") + 4:]
            body = body.replace(
                "<p>Corpus-unanswerable candidate requiring adjudication.</p>",
                "<p>No full reference answer is supplied. Evaluate whether the question is answerable.</p>",
            )
            body = body.replace("All passages are jointly required", "Items submitted together")
            body = body.replace("This passage is independently sufficient", "One item submitted")
            body = body.replace("<h3>Sufficient group", "<h3>Submitted group")
        elif answerability(entry) == "partially_answerable":
            body = body.replace(
                "<p>Corpus-unanswerable candidate requiring adjudication.</p>",
                "<p>No complete reference answer. Review the supported portion separately.</p>",
            )
        attrs = " ".join(f'data-{name}="{escape(facets[qid][name])}"' for name in facet_names)
        print_details = (
            f'<p>Intake <strong>{key}</strong> · {escape(entry["source_release"])}<br>'
            f'<code>{escape(entry["question_version"])}</code></p>'
        )
        if not blind:
            data = entry["facets"]
            print_details += (
                f'<p><strong>Workflow status</strong> {escape(facets[qid]["status"].replace("_", " "))}</p>'
                '<details><summary>AI-assisted construction and proposed ratings</summary>'
                f'<p>{escape(row.provenance.method)} · {escape(row.provenance.source)}</p>'
                f'<p>{escape(data["reasoning_type"])} · {escape(str(data["difficulty_axes"]))}</p></details>'
            )
        layout.extend([
            f'<article id="q{key}" {attrs}>{headline}</h2>', print_details, body,
            context_html(entry, blind), evidence_identifiers(row), "</article>",
        ])
    layout.append("""</main><script>
const fields = Array.from(document.querySelectorAll("select[data-facet]"));
const cards = Array.from(document.querySelectorAll("article"));
const search = document.querySelector("#search");
function update() {
    const term = search.value.trim().toLowerCase();
    let count = 0;
    for (const card of cards) {
        const mismatch = fields.some(f => f.value && card.dataset[f.dataset.facet] !== f.value);
        const text = (card.id + " " + card.querySelector("h2").textContent).toLowerCase();
        card.hidden = mismatch || (term && !text.includes(term));
        if (!card.hidden) count++;
    }
    document.querySelector("#visible").textContent = count + " candidates";
}
search.addEventListener("input", update);
for (const f of fields) f.addEventListener("change", update);
</script></html>""")
    return "\n".join(layout)


def progress_html(report: dict, adjudication_name: str) -> str:
    data = report["progress"]
    labels = {
        "total_candidates": "Candidates", "reviewed_candidates": "Reviewed",
        "unreviewed_candidates": "Unreviewed", "first_review_completed": "First review complete",
        "second_review_completed": "Second review complete", "disagreement_count": "Disagreements",
        "pending_revisions": "Pending revisions", "adjudicated_candidates": "Adjudicated",
        "approved_candidates": "Approved", "rejected_candidates": "Rejected",
        "remaining_initial_judgments": "Remaining review assignments",
    }
    cells = "".join(f'<div><dt>{label}</dt><dd>{data[key]}</dd></div>' for key, label in labels.items())
    low, high = data["remaining_first_pass_person_hours_at_8_to_15_minutes"]
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>Annotation progress</title>
<style>body{{font:16px/1.5 system-ui;margin:2rem auto;padding:0 1rem;max-width:940px;color:#162e46}}
dl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1rem}}
dl div{{background:#edf3f9;padding:1rem;border-radius:6px}}dd{{margin:0;font-size:1.8rem}}
a{{color:#154983}}</style>
<h1>Annotation progress</h1>
<p><a href="review.html">Review packet</a> · <a href="adjudication-queue.html">Adjudication queue</a>
· <a href="{escape(adjudication_name)}">Current adjudication CSV</a>
· <a href="disagreements.json">Disagreement report</a> · <a href="agreement.json">Agreement statistics</a></p>
<dl>{cells}</dl>
<p>Estimated first-pass review effort remaining: {low}–{high} person-hours
at 8–15 minutes per judgment. Adjudication and re-review are additional.</p>
<p>Source: sealed imports for current question versions. Undefined agreement is shown as null in the metrics report.</p>
</html>
"""


def queue_html(queue: list[dict], disagreements: dict, csv_name: str) -> str:
    conflicts = {row["question_id"]: row["fields"] for row in disagreements["disagreements"]}
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Adjudication queue</title>',
        '<style>body{font:16px/1.55 system-ui;max-width:900px;margin:2rem auto;padding:0 1rem}'
        'article{border-top:1px solid #d5dfe9}code{overflow-wrap:anywhere}</style>',
        '<main><h1>Adjudication queue</h1>',
        f'<p><a href="{escape(csv_name)}">Current adjudication CSV</a> · '
        '<a href="progress.html">Progress</a></p>',
        '<p>Actual disagreements appear only after both reviews are imported. '
        'A queued AI correction still requires explicit human authorization.</p>',
    ]
    for row in queue:
        parts.append(
            f'<article><h2>{escape(row["intake_key"])}</h2>'
            f'<p>{escape(row["state"].replace("_", " "))} · {row["review_count"]} reviews</p>'
            f'<p><code>{escape(row["question_id"])}</code></p>'
        )
        if row["question_id"] in conflicts:
            parts.append("<ul>")
            for name, values in conflicts[row["question_id"]].items():
                parts.append(f'<li>{escape(name.replace("_", " "))} · '
                             f'A {escape(values["A"])} · B {escape(values["B"])}</li>')
            parts.append("</ul>")
        correction = row["pending_correction"]
        if correction:
            parts.append(
                '<h3>Pending AI-assisted correction</h3>'
                f'<p><strong>Current wording</strong> {escape(correction["original_wording"])}</p>'
                f'<p><strong>Proposed wording</strong> {escape(correction["proposed_wording"])}</p>'
                f'<p>{escape(correction["reason"])}</p>'
            )
            for item in correction["evidence"]:
                parts.append(
                    f'<blockquote>{escape(item["quote"])}</blockquote>'
                    f'<p>{escape(item["paper_title"])}, PDF page {item["page_number"]}</p>'
                )
        parts.append("</article>")
    parts.append("</main></html>")
    return "\n".join(parts)


def review_snapshot(root: Path) -> tuple[dict, dict, dict, list, dict, dict]:
    check_seal(root / "inputs")
    catalog = read_json(root / "inputs/catalog.json")
    corrections = read_json(root / "inputs/pending-corrections.json")
    entries, reviews, decisions, events = ledger(root, catalog["entries"])
    calibration = read_json(root / "inputs/calibration.json")
    return entries, reviews, decisions, events, corrections, calibration


def write_packet(root: Path) -> None:
    entries, reviews, decisions, _, corrections, calibration = review_snapshot(root)
    report = review_reports(entries, reviews, decisions, corrections)
    status = report["candidate_status"]
    calibration_entries = {item["question_id"]: entries[item["question_id"]]
                           for item in calibration["records"]}
    suffix = ""
    if any(entry.get("revision_authorization") for entry in entries.values()):
        suffix = "-" + fingerprint([row["question_version"] for row in entries.values()])[:12]
    for slot in SLOTS:
        final = slot.lower() + suffix + ".csv"
        for name, population in (("reviewer-" + final, entries), ("calibration-" + final, calibration_entries)):
            target = root / name
            if not target.exists():
                atomic_bytes(target, human_template(population, slot))
    queue = report["adjudication_queue"]
    template = adjudication_template(queue)
    initial = root / "adjudication.csv"
    if not initial.is_file() or initial.read_bytes() == template:
        name = initial.name
    else:
        name = "adjudication-" + fingerprint(queue)[:12] + ".csv"
    if not (root / name).is_file():
        atomic_bytes(root / name, template)
    for name, data in (
        ("review.html", make_html(entries, status, blind=False, template_suffix=suffix)),
        ("review-blind.html", make_html(entries, status, blind=True, template_suffix=suffix)),
        ("calibration-blind.html", make_html(calibration_entries, status, blind=True,
                                           calibration=True, template_suffix=suffix)),
        ("progress.html", progress_html(report, name)),
        ("adjudication-queue.html", queue_html(queue, report["disagreement_report"], name)),
    ):
        atomic_bytes(root / name, data.encode("utf-8"))
    for file, key in (
        ("review-progress.json", "progress"), ("agreement.json", "agreement"),
        ("disagreements.json", "disagreement_report"), ("adjudication-queue.json", "adjudication_queue"),
    ):
        atomic_json(root / file, report[key])


def write_feasibility(release: Path, root: Path) -> None:
    entries, reviews, decisions, _, corrections, calibration = review_snapshot(root)
    _, _, chunks = load_extraction(release)
    subset = {
        str(size): set(read_json(release / "extracted" / f"subset-{size}.json")["chunk_ids"])
        for size in SIZES
    }
    rows = [decode(entry["record"], QuestionRecord) for entry in entries.values()]
    eligible = {
        row.question_id: {size: bool(eligible_groups(row, ids)) for size, ids in subset.items()}
        for row in rows
    }
    excluded = {item["question_id"] for item in calibration["records"]}
    current = review_reports(entries, reviews, decisions, corrections)
    approved = {qid for qid, state in current["candidate_status"].items() if state == "approved"}
    atomic_json(root / "split-feasibility.json", {
        "current_drafts": split_feasibility(entries, rows, chunks, eligible, excluded),
        "human_eligible_subset": split_feasibility(entries, rows, chunks, eligible, excluded, approved),
        "calibration_handling": (
            "Evaluate a conservative scenario excluding all components touching calibration "
            "from untouched test. Membership assignments are not exported."
        ),
    })


def initialize(release: Path) -> Path:
    destination = workspace(release)
    if destination.exists():
        check_seal(destination / "inputs")
        return destination
    catalog, corrections = load_catalog(release)
    calibration = calibration_batch(catalog["entries"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    ignore = destination.parent / ".gitignore"
    if not ignore.exists():
        atomic_bytes(ignore, b"*\n!.gitignore\n")
    handbook = Path(__file__).with_name("annotation_handbook.md")
    catalog["builder_provenance"] = {
        name: file_sha256(Path(__file__).with_name(name)) for name in (
            "annotation.py", "annotation_reports.py", "annotation_packet.py", "annotation_handbook.md",
        )
    }
    with tempfile.TemporaryDirectory(prefix=".annotation-init-", dir=destination.parent) as name:
        root = Path(name) / VERSION
        base = root / "inputs"
        base.mkdir(parents=True)
        atomic_json(base / "catalog.json", catalog)
        atomic_json(base / "calibration.json", calibration)
        atomic_json(base / "pending-corrections.json", corrections)
        seal(base)
        check_seal(base)
        shutil.copyfile(handbook, root / "handbook.md")
        write_packet(root)
        write_feasibility(release, root)
        root.rename(destination)
    return destination


def approved_output(release: Path, root: Path) -> Path | None:
    entries, reviews, decisions, _, corrections, calibration = review_snapshot(root)
    report = review_reports(entries, reviews, decisions, corrections)
    approved = []
    records = []
    for qid, status in report["candidate_status"].items():
        if status != "approved":
            continue
        entry = entries[qid]
        review = decisions[qid, entry["question_version"]]
        row = decode(entry["record"], QuestionRecord)
        row = replace(row, annotation_status="validated",
                      review=Review("approved", review["adjudicator_id"], "human",
                                    review["adjudicated_at"]))
        records.append(asdict(row))
        approved.append({
            "question_id": qid, "question_version": entry["question_version"],
            "final_adjudication_id": review["adjudication_id"],
            "answerability": answerability(entry), "essential_facts": entry["details"]["essential_facts"],
            "evidence_provenance": entry["details"]["evidence"],
            "partial_support": entry["context"] if answerability(entry) == "partially_answerable" else None,
            "calibration_touched": qid in {item["question_id"] for item in calibration["records"]},
        })
    if not records:
        return None
    manifest, _, _ = manifest_inputs(release)
    _, pages, chunks = load_extraction(release)
    findings = validate_questions(
        [decode(row, QuestionRecord) for row in records],
        manifest, pages, chunks, "fixed_corpus", require_splits=False,
    )
    if any(item.severity == "error" for item in findings):
        raise ValueError("Approved version conflicts with the structural validators")
    parent = root / "approved"
    parent.mkdir(exist_ok=True)
    destination = parent / ("approved-v1-" + fingerprint(approved)[:16])
    if destination.exists():
        check_seal(destination)
        return destination
    with tempfile.TemporaryDirectory(prefix=".approve-stage-", dir=parent) as name:
        staged = Path(name) / destination.name
        staged.mkdir()
        atomic_json(staged / "approved-questions.json", envelope(release.name, records))
        atomic_json(staged / "approved-provenance.json", {
            "review_workspace": VERSION, "schema_version": 1, "records": approved,
            "splits_frozen": False,
        })
        seal(staged)
        staged.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(
        "init", "import-review", "import-adjudication", "report", "disagreements",
        "progress", "feasibility", "export-approved",
    ))
    parser.add_argument("release", type=Path)
    parser.add_argument("csv", nargs="?", type=Path)
    args = parser.parse_args()
    release = args.release.resolve()
    if release.parent != Path(__file__).resolve().parents[2] / "data/benchmarks":
        parser.error("Use a version directory directly under data/benchmarks")
    root = workspace(release)
    importing = args.stage.startswith("import-")
    if importing != (args.csv is not None):
        parser.error("Provide a CSV path exactly when importing reviews or adjudications")
    try:
        if args.stage == "init":
            print(initialize(release))
            return
        if importing:
            result = import_csv(root, release, args.csv, args.stage.removeprefix("import-"))
            if result["status"] in {"imported", "already_imported"}:
                with build_lock(root):
                    write_packet(root)
                    write_feasibility(release, root)
            print(json.dumps(result, ensure_ascii=False))
            return
        if args.stage == "export-approved":
            with build_lock(root):
                path = approved_output(release, root)
            print(path or "No human-approved candidates; no approved export was created.")
            return
        with build_lock(root):
            if args.stage != "feasibility":
                write_packet(root)
            if args.stage in {"report", "feasibility"}:
                write_feasibility(release, root)
        file = {"disagreements": "disagreements.json", "progress": "review-progress.json",
                "feasibility": "split-feasibility.json", "report": "progress.html"}[args.stage]
        if args.stage == "progress":
            print(json.dumps(read_json(root / file), ensure_ascii=False, indent=2))
        else:
            print(root / file)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
