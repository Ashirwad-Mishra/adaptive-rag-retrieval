"""Separate single-reviewer intake built on the version-bound human review ledger."""

import argparse
import json
import shutil
import tempfile
from collections import Counter
from html import escape
from pathlib import Path
from typing import get_args

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import (
    ANSWERABILITY, ASSESS_FIELDS, ASSESSMENTS, AXES, ID_FIELDS, RATINGS,
    RECOMMENDATIONS, REV_FIELDS, SLOTS, answerability, has_review_support,
    identity, import_csv, workspace as original_workspace,
)
from app.benchmark_data.annotation_packet import (
    adjudication_template, human_template, make_html, queue_html, review_snapshot,
)
from app.benchmark_data.annotation_reports import METRIC_FIELDS, state_of
from app.benchmark_data.expansion import build_lock, check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import Category

VERSION = "single-review-v1"
FACTS_CONFIRMED = "Essential facts: confirmed"
TIERS = (
    "unreviewed", "single_reviewer_validated", "independently_validated",
    "independently_validated_and_adjudicated", "revision_required", "rejected", "unresolved",
)


def qualifying(review: dict, entry: dict) -> bool:
    if not has_review_support(review, entry):
        return False
    if answerability(entry) == "unanswerable":
        return any(line.strip() and line != FACTS_CONFIRMED for line in review["comments"].splitlines())
    return bool(review["evidence_refs"]) and FACTS_CONFIRMED in review["comments"].splitlines()


def validation_tier(entry: dict, pair: dict, decision: dict) -> str:
    state = state_of(entry, pair, decision)
    if state in {"rejected", "revision_required", "unresolved", "unreviewed"}:
        return state
    qualified = all(qualifying(review, entry) for review in pair.values())
    distinct = len({identity(review["reviewer_id"]) for review in pair.values()}) == len(pair)
    if state == "approved":
        return "independently_validated_and_adjudicated" if qualified and distinct else "unresolved"
    if len(pair) == 1:
        review = next(iter(pair.values()))
        if review["recommendation"] == "revise":
            return "revision_required"
        if review["recommendation"] == "reject":
            return "rejected"
        return "single_reviewer_validated" if qualified else "unresolved"
    if not distinct:
        return "unresolved"
    if state == "unanimous_approval" and qualified:
        return "independently_validated"
    if all(review["recommendation"] == "reject" for review in pair.values()) and all(
        len({review[field] for review in pair.values()}) == 1 for field in METRIC_FIELDS
    ):
        return "rejected"
    return "unresolved"


def report_for(entries: dict, reviews: dict, decisions: dict, corrections: dict,
               calibration: dict) -> dict:
    counts = dict.fromkeys(TIERS, 0)
    rows = {}
    queue = []
    conflicts = []
    for qid, entry in entries.items():
        version = entry["question_version"]
        pair = reviews.get((qid, version), {})
        decision = decisions.get((qid, version), {})
        tier = validation_tier(entry, pair, decision)
        counts[tier] += 1
        scope = answerability(entry)
        groups = entry["record"]["gold_evidence_groups"]
        reasons = []
        if scope in {"unanswerable", "partially_answerable"}:
            reasons.append(scope)
        if any(len(group["items"]) > 1 for group in groups):
            reasons.append("joint_evidence")
        correction = corrections.get(qid)
        resolution = entry.get("revision_authorization", {}).get("correction_action")
        if resolution in {"adopt", "decline"} or decision.get("correction_action") == "decline":
            correction = None
        disagreements = []
        if set(pair) == set(SLOTS):
            disagreements = [field for field in METRIC_FIELDS if pair["A"][field] != pair["B"][field]]
            if disagreements:
                conflicts.append({
                    "question_id": qid,
                    "fields": {field: {slot: pair[slot][field] for slot in SLOTS}
                               for field in disagreements},
                })
        row = {
            "question_id": qid, "question_version": version, "intake_key": entry["details"]["intake_key"],
            "state": tier, "answerability": scope, "review_count": len(pair),
            "prioritize_independent_review": reasons if len(pair) < 2 else [],
            "disagreement_fields": disagreements, "pending_correction": correction,
            "adjudication_id_to_supersede": decision.get("adjudication_id", ""),
        }
        rows[qid] = row
        if correction or tier in {"revision_required", "unresolved", "independently_validated"}:
            queue.append(row)
    priorities = [row for row in rows.values() if row["prioritize_independent_review"]]
    return {
        "protocol": VERSION, "tier_counts": counts, "candidates": rows,
        "without_current_judgment": sum(row["review_count"] == 0 for row in rows.values()),
        "current_human_judgments": sum(row["review_count"] for row in rows.values()),
        "independent_priority": [row["intake_key"] for row in priorities],
        "calibration_count": len(calibration["records"]), "adjudication_queue": queue,
        "split_assigned": False, "agreement_computed": False, "disagreements": conflicts,
    }


def put_html(target: Path, content: str) -> None:
    atomic_bytes(target, content.encode("utf-8"))


def browser_packet(
    entries: dict, statuses: dict, reviews: dict, *, blind: bool, suffix: str,
    calibration_catalog: dict | None = None,
) -> str:
    choices = {field: ASSESSMENTS for field in ASSESS_FIELDS}
    choices.update({field: RATINGS if field == "evidence_complexity" else RATINGS[:-1] for field in AXES})
    choices.update(observed_category=(*get_args(Category), "uncertain"), answerability=ANSWERABILITY,
                   recommendation=RECOMMENDATIONS)
    catalog = entries if calibration_catalog is None else calibration_catalog
    versions = [
        {"intake_key": entry["details"]["intake_key"], "question_id": qid,
             "question_version": entry["question_version"],
             "imported_slots": sorted(reviews.get((qid, entry["question_version"]), {}))}
        for qid, entry in catalog.items()
    ]
    config = {
        "header": [*ID_FIELDS, "intake_key", "review_slot", *REV_FIELDS],
        "rows": versions, "visible_ids": list(entries),
        "choices": choices, "facts": FACTS_CONFIRMED, "protocol": VERSION, "blind": blind,
    }
    data = json.dumps(config, ensure_ascii=True).replace("<", "\\u003c")
    page = make_html(entries, statuses, blind=blind, calibration=calibration_catalog is not None,
                     template_suffix=suffix)
    other = ('<a href="review.html">Reference packet</a>' if blind
             else '<a href="calibration-blind.html">Blinded calibration</a>')
    panel = (
        f'<p>{other} · <a href="progress.html">Review progress and priorities</a></p>'
        '<section id="single-review" aria-label="Local human judgment"></section>'
        f'<script type="application/json" id="single-review-config">{data}</script>'
    )
    page = page.replace("</nav>", "</nav>" + panel, 1)
    return page.replace("</html>", '<script src="single_review_ui.js"></script></html>')


def refresh(root: Path) -> dict:
    entries, reviews, decisions, events, corrections, calibration = review_snapshot(root)
    report = report_for(entries, reviews, decisions, corrections, calibration)
    report["ledger_event_count"] = len(events)
    statuses = {qid: row["state"] for qid, row in report["candidates"].items()}
    suffix = ""
    if any(entry.get("revision_authorization") for entry in entries.values()):
        suffix = "-" + fingerprint([row["question_version"] for row in entries.values()])[:12]
    initial = {row["question_id"]: entries[row["question_id"]] for row in calibration["records"]}
    for slot in SLOTS:
        for prefix, population in (("reviewer", entries), ("calibration", initial)):
            name = root / f"{prefix}-{slot.lower()}{suffix}.csv"
            if not name.exists():
                atomic_bytes(name, human_template(population, slot))
    queue = report["adjudication_queue"]
    name = "adjudication-" + fingerprint(queue)[:12] + ".csv"
    if not (root / name).exists():
        atomic_bytes(root / name, adjudication_template(queue))
    put_html(root / "review.html", browser_packet(entries, statuses, reviews, blind=False, suffix=suffix))
    put_html(root / "review-blind.html", browser_packet(entries, statuses, reviews, blind=True, suffix=suffix))
    put_html(root / "calibration-blind.html",
             browser_packet(initial, statuses, reviews, blind=True, suffix=suffix, calibration_catalog=entries))
    put_html(root / "adjudication-queue.html", queue_html(queue, report, name))
    rows = "".join(f"<li>{escape(tier.replace('_', ' '))} {count}</li>"
                   for tier, count in report["tier_counts"].items())
    priorities = ", ".join(report["independent_priority"])
    put_html(root / "progress.html", '<!doctype html><meta charset="utf-8"><title>Review progress</title>'
             '<h1>Single-review protocol progress</h1><p>Counts reflect imported current-version records.</p>'
             f'<ul>{rows}</ul><p>{report["without_current_judgment"]} awaiting a first judgment.</p>'
             f'<p>Priority for independent review: {escape(priorities) or "none"}</p>'
             '<p><a href="review-blind.html">Blinded review</a> · <a href="review.html">Reference packet</a>'
             ' · <a href="adjudication-queue.html">Adjudication queue</a></p>')
    atomic_json(root / "review-progress.json", report)
    atomic_bytes(root / "single_review_ui.js", Path(__file__).with_name("single_review_ui.js").read_bytes())
    return report


def initialize(release: Path) -> Path:
    original = original_workspace(release)
    destination = original.with_name(VERSION)
    if destination.exists():
        check_seal(destination / "inputs")
        return destination
    inherited = check_seal(original / "inputs")
    with tempfile.TemporaryDirectory(prefix=".single-review-init-", dir=destination.parent) as name:
        staged = Path(name) / VERSION
        staged.mkdir()
        shutil.copytree(original / "inputs", staged / "inputs")
        if check_seal(staged / "inputs") != inherited:
            raise ValueError("Annotation input copy differs from original")
        shutil.copyfile(Path(__file__).with_name("single_review_handbook.md"), staged / "handbook.md")
        atomic_json(staged / "protocol.json", {
            "version": VERSION, "inherits_inputs_from": original.name, "input_hashes": inherited,
            "input_inventory_sha256": file_sha256(original / "inputs" / "SHA256SUMS.txt"),
            "original_independent_policy_unchanged": True, "release_export_enabled": False,
        })
        refresh(staged)
        staged.rename(destination)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("init", "progress", "import-review", "import-adjudication"))
    parser.add_argument("release", type=Path)
    parser.add_argument("csv", type=Path, nargs="?")
    args = parser.parse_args()
    importing = args.command.startswith("import-")
    if importing != (args.csv is not None):
        parser.error("Provide a CSV path only for an import command")
    root = initialize(args.release)
    if importing:
        result = import_csv(root, args.release, args.csv, args.command.removeprefix("import-"))
        print(json.dumps(result))
    with build_lock(root):
        report = refresh(root)
    print(json.dumps({"workspace": str(root.resolve()), "tier_counts": report["tier_counts"],
                      "without_current_judgment": report["without_current_judgment"]}))


if __name__ == "__main__":
    main()
