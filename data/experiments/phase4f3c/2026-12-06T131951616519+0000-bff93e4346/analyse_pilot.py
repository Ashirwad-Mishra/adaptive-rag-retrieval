"""Describe the sealed pilot and retain separate semantic review units."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import sys

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.diagnostic_protocol import semantic_key

PILOT = Path("data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278")
CLEARANCE = Path("data/experiments/phase4f3b/groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518")


def add_unit(units, kind, row, exact, cited, payload_hash, locator):
    key = fingerprint(semantic_key(row["question_version"], exact, cited, payload_hash))
    unit = units[kind].setdefault(key, {"question_id": row["question_id"], "question_version": row["question_version"],
                                       "exact_output": exact, "cited_ids": cited,
                                       "context_payload_sha256": payload_hash, "mapped_jobs": []})
    unit["mapped_jobs"].append({"system": row["system"], "question_id": row["question_id"], **locator})


def main(run):
    assert len(check_seal(PILOT)) == 13 and len(check_seal(CLEARANCE)) == 11
    rows = read_json(PILOT / "matched-observations.json")["rows"]
    ledger = read_json(PILOT / "budget-ledger.json")
    events = read_json(PILOT / "provider-observations.json")["observations"]
    exact = read_json(CLEARANCE / "local-review-evidence.json")
    assert len(rows) == 16 and len(events) == 25
    assert all(row["job_status"] == "complete" and not row["errors"] for row in rows)
    question_lookup = {q["question_id"]: q for q in exact["research_questions"]}
    outcome = defaultdict(Counter)
    attribution_context_groups = defaultdict(list)
    units = {"answer_or_abstention": {}, "assessment": {}}
    timings = []
    escalation_rows = []
    for row in rows:
        qid = row["question_id"]
        answer = row["response"]
        outcome[qid][answer["status"]] += 1
        ctx = row["supplied_payload_sha256"]
        attribution_context_groups[qid, ctx].append(row["system"])
        exact_answer = {"status": answer["status"], "claims": answer["claims"], "unresolved": answer["unresolved"]}
        cited = [eid for claim in answer["claims"] for eid in claim["evidence_ids"]]
        add_unit(units, "answer_or_abstention", row, exact_answer, cited, ctx, {"provider_stage": "generation_or_policy"})
        for assessment, event in zip(row["assessment"], (e for e in row["provider_response_events"]
                                                         if e["stage"] == "assessment"), strict=True):
            fields = ("state", "rationale", "missing_information", "unresolved_requirements", "supporting_ids",
                      "contradictory_ids", "confidence")
            content = {k: assessment[k] for k in fields}
            assessment_ids = assessment["supporting_ids"] + assessment["contradictory_ids"]
            add_unit(units, "assessment", row, content, assessment_ids, event["payload_sha256"],
                     {"request_fingerprint": event["request_fingerprint"]})
        t = row["timings_ms"]
        timings.append({"question_id": qid, "system": row["system"], "retrieval_ms": t["retrieval_ms"],
                        "provider_http_ms": t["provider_http_ms"], "quota_pacing_ms": t["pacing_wait_ms"],
                        "end_to_end_ms": t["end_to_end_ms"],
                        "wall_less_pacing_ms": round(t["end_to_end_ms"] - t["pacing_wait_ms"], 2),
                        "local_preparation_and_checkpoint_separately_ms": None})
        if len(row["plans"]) > 1:
            escalation_rows.append({"question_id": qid, "system": row["system"], "plans": row["plans"],
                                    "assessment_states": [a["state"] for a in row["assessment"]],
                                    "contexts": [c["payload_sha256"] for c in row["supplied_contexts"]],
                                    "backend_calls": row["backend_calls"], "status": answer["status"],
                                    "retrieval_stop": row["retrieval_stop"]})
    q2 = exact["research_questions"][1]["question_id"]
    pairs = {r["system"]: r for r in rows if r["question_id"] == q2}
    strict = pairs["query_only_strict_abstention"]
    non_strict = pairs["query_only_escalation"]
    generation = [e for e in non_strict["provider_response_events"] if e["stage"] == "generation"]
    assert len(generation) == 1
    same = strict["supplied_payload_sha256"] == non_strict["supplied_payload_sha256"]
    strict_difference = {
        "question_id": q2, "comparison": "strict abstention vs query-only escalation",
        "same_final_context": same, "same_retrieval_backend_calls": strict["backend_calls"] == non_strict["backend_calls"],
        "generation_calls_avoided": 1,
        "non_strict_generation_usage": generation[0]["usage"],
        "non_strict_generation_provider_wall_ms": generation[0]["wall_ns"] / 1_000_000,
        "actual_net_reported_token_difference": non_strict["reported_usage"]["total_tokens"] - strict["reported_usage"]["total_tokens"],
        "limitations": "Independent assessment completions differ; the net comparison includes that variance. Policy abstention is not a human judgment.",
    }
    shared = [{"question_id": q, "context_sha256": sig, "systems": system_list}
              for (q,sig),system_list in attribution_context_groups.items() if len(system_list)>1]
    atomic_json(run/"pilot-descriptive-analysis.json", {
        "source_seal_sha256": file_sha256(PILOT/"SHA256SUMS.txt"),
        "outcomes": [{"draft": question_lookup[q]["draft_answerability"], "question_id": q, "counts": n}
                     for q,n in outcome.items()],
        "retrieval_backend_calls": dict(sum((Counter(r["backend_calls"]) for r in rows), Counter())),
        "provider_attempts": ledger["pilot_accounting"], "usage": ledger["pilot_reported_usage"],
        "per_system": [{"system": r["system"], "question_id": r["question_id"], "answer": r["response"]["status"],
                        "retrieval_backend_calls": r["backend_calls"], "attempts": r["actual_attempts_reserved"],
                        "usage": r["reported_usage"]} for r in rows],
        "strict_abstention": strict_difference, "shared_final_contexts": shared,
        "final_context_group_count": len(attribution_context_groups),
        "escalation": escalation_rows, "timing_rows": timings,
        "median_timing_ms": {field: median(t[field] for t in timings) for field in
                             ("retrieval_ms", "provider_http_ms", "quota_pacing_ms", "end_to_end_ms", "wall_less_pacing_ms")},
        "timing_limitation": "Provider HTTP, quota sleep, retrieval and total wall time are observed. Local request preparation, parsing and checkpoint overhead are inseparable in the pilot traces.",
        "fingerprints": dict(Counter(e["system_fingerprint"] for e in events)),
        "fingerprint_warning_count": sum(bool(e.get("fingerprint_warning")) for e in events),
        "human_judgments": 0,
    })
    atomic_json(run/"semantic-review-units.json", {
        "pilot_units": units,
        "diagnostic_status": "pending_future_provider_outputs",
        "deduplication": "Separate answer and assessment groups. Deduplicate only under identical question version, exact output including claim/decision text and status, ordered cited identifiers and relevant exact context hash. No shared inference or auto-labels.",
        "assessment_rubric": ["semantic sufficiency of supplied context", "false sufficient", "false insufficient",
                              "rationale support", "escalation benefit across exact pre/post contexts"],
        "answer_rubric": ["correctness", "claim-level citation entailment", "completeness", "appropriate abstention"],
        "escalation_overhead": "Report additional retrieval operations, assessment attempts, tokens and active/wall latency from machine traces separately.",
        "human_judgments": [],
    })
    print("Pilot review units", {kind: len(group) for kind,group in units.items()})
    print("Strict gate matched context:", same, "active latency median:", median(t["wall_less_pacing_ms"] for t in timings))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
