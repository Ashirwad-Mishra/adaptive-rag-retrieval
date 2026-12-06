"""Join provider receipts to local jobs and produce the experimental handoff."""

import csv
from io import StringIO
from pathlib import Path
import sqlite3
from statistics import median
import sys

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.e2e_prepared import SYSTEMS
from app.evaluation.phase4d import run_git
from app.evaluation.run_manifest import utc_timestamp

PARENT = Path("data/experiments/phase4f3b/groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518")
TOTALED_USAGE = ("prompt_tokens", "completion_tokens", "total_tokens")


def sum_usage(events):
    recorded = [event["usage"] for event in events if isinstance(event.get("usage"), dict)]
    reasoning = [event["reasoning_tokens"] for event in events if type(event.get("reasoning_tokens")) is int]
    return {**{name: sum(a[name] for a in recorded if type(a.get(name)) is int) for name in TOTALED_USAGE},
            "reasoning_tokens_included_in_completion": sum(reasoning) if reasoning else None,
            "requests_with_reported_usage": len(recorded)}


def milliseconds(n):
    return round(n / 1_000_000, 2)


def review_packet(rows, exact, run):
    questions = exact["research_questions"]
    evidence = {row["evidence_id"]: row for row in exact["exact_spans"]}
    unique_citations = set()
    result = ["# Groq micro-pilot human review", "",
              "Review answer correctness, citation entailment, completeness and semantic sufficiency independently. "
              "Schema checks are machine observations. Human judgment fields are blank.", "",
              "The second draft question is provisionally unanswerable. This study does not establish corpus-wide absence.", ""]
    for q_no, question in enumerate(questions, start=1):
        result.extend([f"## Question {q_no} · {question['draft_answerability']}", "", question["question"], ""])
        for row in rows:
            if row["question_id"] != question["question_id"]:
                continue
            response = row.get("response", {})
            result.extend([f"### {row['system']} · {response.get('status', row['job_status'])}", ""])
            for claim in response.get("claims", []):
                ids = claim["evidence_ids"]
                unique_citations.update(ids)
                citations = ", ".join(f"[{i}](#evidence-{i})" for i in ids)
                result.append(f"- {claim['text']} ({citations})")
            if not response.get("claims"):
                reason = "; ".join(response.get("unresolved", [])) or response.get("reason") or row.get("stop")
                result.append(f"- {reason or 'No answer available.'}")
            context = row.get("supplied_contexts", [])
            if context:
                result.append(f"- Final context SHA-256 `{context[-1]['payload_sha256']}`.")
            result.extend(["", "| Correctness | Citation entailment | Completeness | Semantic sufficiency |",
                           "| --- | --- | --- | --- |", "| | | | |", ""])
    result.extend(["## Cited excerpts", ""])
    for eid in sorted(unique_citations):
        record = evidence[eid]
        source = record["source"]
        attribution = exact["attributions"][source["document_id"]]
        result.extend([f'<a id="evidence-{eid}"></a>', f"### {eid}", "",
                       f"{attribution['title']} · PDF page {source['page']} · offsets {source['start']}–{source['end']}.",
                       "", f"[Original PMLR paper]({attribution['publication_url']}) · "
                       f"[CC BY 4.0]({attribution['license_url']})", "",
                       *[f"> {line}" for line in record["exact_text_local_review_only"].splitlines()], ""])
    atomic_bytes(run / "human-review-packet.md", ("\n".join(result).strip() + "\n").encode("utf-8"))


def finalise(run):
    assert len(check_seal(PARENT)) == 11
    prior_manifest = read_json(PARENT / "run-manifest.json")
    assert file_sha256(PARENT.parent / "groq-synthetic-v2-2026-12-06T122138073172+0000-b491df8cba" / "SHA256SUMS.txt") == prior_manifest["prior_seal_sha256"]
    exact = read_json(PARENT / "local-review-evidence.json")
    contract = read_json(PARENT / "micro-pilot-execution-manifest.json")
    ledger = read_json(run / "budget-ledger.json")
    raw = read_json(run / "per-job-observations.json")["rows"]
    observations = run / "provider-observations.json"
    events = read_json(observations)["observations"] if observations.exists() else []
    planned = read_json(run / "authorized-execution.json")["planned"]
    assert len(planned) == len(raw) == 16
    assert all((job["question_id"], job["system"]) == (row["question_id"], row["system"])
               for job, row in zip(planned, raw, strict=True))
    assert ledger["cumulative_attempts"] <= 34 and ledger["contingency_attempts_used"] == 0
    assert sum_usage(events)["total_tokens"] == ledger["pilot_reported_usage"]["total_tokens"]
    with sqlite3.connect((run / "checkpoint.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as db:
        assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert db.execute("SELECT count(*) FROM attempts").fetchone() == (ledger["pilot_accounting"]["reserved_attempts"],)
    rows = []
    for row in raw:
        marks = [events[i] for i in row.get("provider_event_ordinals", [])]
        for mark in marks:
            assert (mark["question_id"], mark["system"]) == (row["question_id"], row["system"])
            assert mark["payload_sha256"] in {ctx["payload_sha256"] for ctx in contract["scope"]["context_allowlist_candidate"]
                                              if ctx["question_id"] == row["question_id"] and ctx["system"] == row["system"]}
        calls = {stage: [e for e in marks if e["stage"] == stage] for stage in ("assessment", "generation")}
        errors = row.get("errors", [])
        stages = row.get("timings_ns", {})
        metrics = {"retrieval_ms": milliseconds(stages.get("initial_retrieval_ns", 0) + stages.get("escalation_retrieval_ns", 0)),
                   "assessment_ms": milliseconds(stages.get("assessment_ns", 0)),
                   "generation_ms": milliseconds(stages.get("generation_ns", 0)),
                   "end_to_end_ms": milliseconds(stages["total_ns"]) if "total_ns" in stages else None,
                   "pacing_wait_ms": round(1000 * sum(e.get("pacing_wait_seconds", 0) for e in marks), 2),
                   "provider_http_ms": milliseconds(sum(e["wall_ns"] for e in marks))}
        row.update({"provider_response_events": marks, "reported_usage": sum_usage(marks), "timings_ms": metrics,
                    "structured_generation_valid": ("invalid_generation_output" not in errors and
                        row.get("response", {}).get("status") != "generation_error") if calls["generation"] and "response" in row else None,
                    "structured_assessment_valid": [a["state"] != "assessment_error" for a in row.get("assessment", [])]})
        rows.append(row)
    atomic_json(run / "matched-observations.json", {"rows": rows})
    comparisons = []
    for system in SYSTEMS:
        group = [row for row in rows if row["system"] == system]
        finished = [row for row in group if row["job_status"].startswith("complete")]
        statuses = [row.get("response", {}).get("status") for row in finished]
        event_subset = [event for row in group for event in row["provider_response_events"]]
        timings = [row["timings_ms"]["end_to_end_ms"] for row in finished if row["timings_ms"]["end_to_end_ms"] is not None]
        comparisons.append({
            "system": system, "planned_jobs": len(group), "completed_jobs": len(finished),
            "answered": statuses.count("answered"), "abstained": statuses.count("abstained"),
            "assessment_requests_http": sum(e["stage"] == "assessment" and e.get("http_status") is not None for e in event_subset),
            "escalated_jobs": sum(len(row.get("plans", [])) > 1 for row in finished),
            "retrieval_backend_calls": sum(sum(row.get("backend_calls", {}).values()) for row in finished),
            "provider_attempts": sum(row.get("actual_attempts_reserved", 0) for row in group),
            "valid_generated_outputs": sum(row["structured_generation_valid"] is True for row in finished),
            "generation_requests_http": sum(e["stage"] == "generation" and e.get("http_status") is not None for e in event_subset),
            "valid_citation_identifiers": sum((row.get("candidate_citation_audit") or {}).get("valid") or 0 for row in finished),
            "citation_identifiers_checked": sum((row.get("candidate_citation_audit") or {}).get("total") or 0 for row in finished),
            **sum_usage(event_subset),
            "median_end_to_end_ms": round(median(timings), 2) if timings else None,
        })
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=list(comparisons[0]))
    writer.writeheader()
    writer.writerows(comparisons)
    atomic_bytes(run / "eight-system-comparison.csv", stream.getvalue().encode("utf-8"))
    atomic_json(run / "assessment-escalation-traces.json", {"rows": [
        {"question_id": row["question_id"], "system": row["system"], "initial_strategy": row.get("initial_strategy"),
         "assessment": row.get("assessment", []), "escalation_plans": row.get("plans", []),
         "stop": row.get("retrieval_stop"), "errors": row.get("errors", []),
         "provider_events": row["provider_response_events"]} for row in rows]})
    review_packet(rows, exact, run)
    complete = sum(row["job_status"].startswith("complete") for row in rows)
    runtime_errors = sum(bool(row.get("errors")) for row in rows)
    by_sys = ["| System | Finished | Answered | Abstained | Escalated | Backend calls | Provider attempts | Input | Completion | Median E2E (ms) |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in comparisons:
        latency = row["median_end_to_end_ms"] if row["median_end_to_end_ms"] is not None else "—"
        by_sys.append(f"| {row['system']} | {row['completed_jobs']}/2 | {row['answered']} | {row['abstained']} | "
                      f"{row['escalated_jobs']} | {row['retrieval_backend_calls']} | {row['provider_attempts']} | "
                      f"{row['prompt_tokens']} | {row['completion_tokens']} | {latency} |")
    usage = ledger["pilot_reported_usage"]
    atomic_bytes(run / "summary.md", ("\n".join([
        "# Groq two-question matched micro-pilot", "",
        f"{complete}/16 jobs finished. {runtime_errors} jobs reported runtime errors. "
        f"{ledger['pilot_accounting']['reserved_attempts']} pilot attempts and {ledger['cumulative_attempts']} cumulative attempts were reserved.",
        f"Groq reported {usage['prompt_tokens']} input and {usage['completion_tokens']} completion tokens "
        f"for {usage['total_tokens']} total. Reported reasoning tokens are included in completion usage.", "",
        *by_sys, "", "End-to-end timings include quota pacing and sequential run order. The comparison is descriptive and uses two training questions.",
        "The second question is provisionally unanswerable. No corpus-wide absence determination or human semantic judgments were made.",
        "The reported citation check validates identifiers and leaves entailment for human review.", "",
        "[Human review packet](human-review-packet.md) · [Machine observations](matched-observations.json)",
    ]) + "\n").encode("utf-8"))
    atomic_json(run / "run-manifest.json", {
        "schema": "phase4f3b-groq-research-micro-pilot-v1", "recorded_utc": utc_timestamp(),
        "clearance_run": PARENT.as_posix(), "clearance_sha256": file_sha256(PARENT / "SHA256SUMS.txt"),
        "approved_question_versions": contract["scope"]["questions"], "frozen_configuration": contract["configuration"],
        "index_and_models": read_json(PARENT / "licensing-screening.json")["input_hashes"],
        "checkpoint_integrity": "ok", "git": run_git(Path.cwd()),
        "job_status_counts": {status: sum(r["job_status"] == status for r in rows) for status in sorted({r["job_status"] for r in rows})},
        "backend_fingerprints": sorted({e["system_fingerprint"] for e in events if e.get("system_fingerprint")}),
        "backend_fingerprint_warnings": sum(bool(e.get("fingerprint_warning")) for e in events),
        "human_judgments": 0, "held_out_queries_executed": 0, "ten_query_experiment_executed": False,
    })
    seal(run)
    print("sealed", len(check_seal(run)), "files; finished", complete, "of", len(rows))
    print("budget", ledger["pilot_accounting"], "usage", usage)
    print("\n".join(by_sys))


if __name__ == "__main__":
    finalise(Path(sys.argv[1]))
