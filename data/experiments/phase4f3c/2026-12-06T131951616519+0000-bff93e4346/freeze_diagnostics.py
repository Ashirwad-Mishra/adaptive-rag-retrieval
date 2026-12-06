"""Freeze the selected diagnostic jobs, token envelopes, and review packet."""

from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
import os
import re
import sys

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint, text_sha256
from app.benchmark_data.processing import load_extraction
from app.benchmark_data.schema import read_json
from app.evaluation.diagnostic_protocol import STRATA, balanced_jobs
from app.evaluation.diagnostic_resume import CONTINGENCY_CAP, FIRST_STAGE_CAPS, TOTAL_CAP
from app.evaluation.e2e_prepared import ASSESS_SYSTEMS, ESCALATE_SYSTEMS, SYSTEMS
from app.evaluation.router_training_data import ingest

PILOT = Path("data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278")
CLEARANCE = Path("data/experiments/phase4f3b/groq-assessment-clearance-2026-12-06T123352582266+0000-b743aac518")
HOST = Path("data/experiments/phase4f3b/groq-verification-2026-12-06T115816305232+0000-f88c6f736e")
BASE = Path("data/benchmarks/academic-multidomain-v1")
FLAG_PATTERNS = {
    "figure_table_or_credit": r"(?im)(?:^|\n)\s*(?:figure|table)\s+\d|(?:credit:|courtesy\s+of|image\s+source:)",
    "example_or_quotation": r"(?i)(?:example question|video transcript|data sample|verbatim|[“”].{10,}?[“”]|(?:question|answer|query)\s*:)",
    "reuse_notice": r"(?i)(?:reproduced\s+(?:from|with)|adapted\s+from|reprinted\s+from|used\s+with\s+permission)",
}


def daily_waves(jobs, maximum_reservation):
    """Build ordered planning batches using policy ceilings, not measured headroom."""
    planning_tokens = 160000
    retry_pool = CONTINGENCY_CAP
    batches = []
    current = []
    first_tokens = 0
    first_attempts = 0
    for job in jobs:
        if current and first_tokens + job["token_envelope_estimate"] + 3 * maximum_reservation > planning_tokens:
            allocation = min(retry_pool, 3, (planning_tokens - first_tokens) // maximum_reservation)
            batches.append(batch(current, first_tokens, first_attempts, allocation, maximum_reservation))
            retry_pool -= allocation
            current, first_tokens, first_attempts = [], 0, 0
        current.append(job["job_id"])
        first_tokens += job["token_envelope_estimate"]
        first_attempts += sum(job["first_attempt_upper_bound"].values())
    if current:
        allocation = min(retry_pool, max(0, (planning_tokens - first_tokens) // maximum_reservation))
        batches.append(batch(current, first_tokens, first_attempts, allocation, maximum_reservation))
        retry_pool -= allocation
    return batches, retry_pool


def batch(ids, first_tokens, first_attempts, contingency, ceiling):
    return {"job_ids_in_order": ids, "first_attempt_token_envelope_estimate": first_tokens,
            "max_first_attempts": first_attempts, "contingency_attempts_planning_allocation": contingency,
            "planned_token_ceiling": first_tokens + contingency * ceiling,
            "verified_available_daily_headroom": None}


def make_jobs(screen, protocol):
    contexts = defaultdict(list)
    for row in screen["contexts"]:
        contexts[row["question_id"], row["system"]].append(row)
    selected = {row["question_id"]: row for row in screen["selected"]}
    jobs = []
    for job in balanced_jobs(selected, SYSTEMS, protocol["balance_seed"]):
        binding = selected[job["question_id"]]
        matter = contexts[job["question_id"], job["system"]]
        assert matter
        system = job["system"]
        potential_assessments = matter if system in ESCALATE_SYSTEMS else matter[:1] if system in ASSESS_SYSTEMS else []
        assessment_envelope = sum(ctx["request_reservations"]["assessment"]["token_envelope_estimate"]
                                  for ctx in potential_assessments)
        generation_envelope = max(ctx["request_reservations"]["generation"]["token_envelope_estimate"] for ctx in matter)
        job_id = fingerprint([protocol["version"], binding["question_version"], system])
        jobs.append({**job, "job_id": job_id, "question_version": binding["question_version"],
                     "stratum": binding["stratum"], "allowed_context_hashes": sorted({c["payload_sha256"] for c in matter}),
                     "first_attempt_upper_bound": {"assessment": len(potential_assessments), "generation": 1},
                     "token_envelope_estimate": assessment_envelope + generation_envelope})
    return jobs


def main(run):
    assert len(check_seal(PILOT)) == 13 and len(check_seal(CLEARANCE)) == 11 and len(check_seal(HOST)) == 6
    screen = read_json(run/"diagnostic-screening.json")
    policy = read_json(run/"selection-policy.json")
    pilot = read_json(run/"pilot-descriptive-analysis.json")
    frozen = HOST/"proposed-groq-config.json"
    cleared = read_json(CLEARANCE/"micro-pilot-execution-manifest.json")
    assert file_sha256(frozen) == cleared["configuration"]["sha256"]
    frozen_settings = read_json(frozen)
    v2runner = PILOT/"execute_micro_pilot.py"
    docs = {d["document_id"]: d for d in read_json(BASE/"corpus.json")["documents"]}
    _, raw_pages, _ = load_extraction(BASE)
    pages = {(p.document_id,p.page_number): p for p in raw_pages}
    inputs = ingest(Path.cwd())
    questions = []
    for chosen in screen["selected"]:
        qid = chosen["question_id"]
        entry = inputs.entries[qid]
        exact_question = entry["record"]["question"]
        assert inputs.phases[qid] == chosen["partition"] and chosen["partition"] in {"train","validation"}
        assert entry["question_version"] == chosen["question_version"] and text_sha256(exact_question) == chosen["query_sha256"]
        assert qid not in screen["excluded_micro_pilot_questions"]
        questions.append({**chosen, "question_text_local_only": exact_question,
                          "question_sharing_permission": "requires_consolidated_owner_confirmation"})
    evidence = []
    sources = {}
    per_doc = Counter()
    for eid, row in screen["spans"].items():
        s = row["source"]
        doc_id = s["document_id"]
        d = docs[doc_id]
        pdf = BASE/"source"/"pdfs"/d["local_filename"]
        if doc_id not in sources:
            assert file_sha256(pdf) == d["sha256"]
            sources[doc_id] = {
                "title": d["title"], "creators": d["authors"], "year": d["publication_year"],
                "citation_venue": "Proceedings of Machine Learning Research" if "PMLR" in d["license_or_access"] else "ACL Anthology",
                "original_url": d["source_url"], "license": "CC-BY-4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "publisher_policy_url": "https://proceedings.mlr.press/pmlr-license-agreement.html" if "PMLR" in d["license_or_access"]
                else "https://aclanthology.org/faq/copyright/",
                "pdf": pdf.as_posix(), "pdf_sha256": d["sha256"],
                "attribution_change_note": "Text excerpted with PDF extraction and line wrapping.",
            }
        page = pages[doc_id,s["page"]]
        text = page.text[s["start"]:s["end"]]
        assert text_sha256(text) == row["text_sha256"] and page.text_sha256 == row["page_text_sha256"]
        per_doc[doc_id] += 1
        evidence.append({"evidence_id": eid, "source": s, "text_sha256": row["text_sha256"], "page_text_sha256": page.text_sha256,
                         "exact_span_local_only": text, "flags_for_review": [name for name, pattern in FLAG_PATTERNS.items()
                                                                          if re.search(pattern,text)],
                         "local_source_license": d["license_or_access"],
                         "final_third_party_review": None})
    blocked = [r for r in screen["screened"] if r["stratum"] == "provisional_unanswerable" and r["first_blocked_span"]]
    rights_blockers = []
    for r in blocked:
        block = r["first_blocked_span"]
        d = docs[block["source"]["document_id"]]
        rights_blockers.append({"question_id": r["question_id"], "question_version": r["question_version"],
                                "reason": block["reason"], "source_title": d["title"], "source_url": d["source_url"],
                                "document_license": d["license_or_access"], "page": block["source"]["page"],
                                "offsets": [block["source"]["start"], block["source"]["end"]],
                                "span_sha256": block["text_sha256"]})
    original_pilot_review = os.path.relpath(PILOT/"human-review-packet.md",run).replace(os.sep,"/")
    atomic_json(run/"local-clearance-and-attribution.json", {
        "questions": questions, "spans": evidence, "source_attributions": sources,
        "document_policy_basis": "Archived acquisition license records plus verified exact original PDF, extraction and span hashes. CC BY applies to covered author material; flagged excerpts require explicit exclusion review.",
        "shortfall_first_blockers": rights_blockers, "contexts": screen["contexts"],
        "approval_state": "pending", "provider_calls": 0,
    })
    counts = Counter(q["stratum"] for q in questions)
    shortfall = {k: policy["target_per_stratum"]-counts[k] for k in STRATA if counts[k] < policy["target_per_stratum"]}
    jobs = make_jobs(screen, policy)
    max_request = max(r["token_envelope_estimate"] for ctx in screen["contexts"] for r in ctx["request_reservations"].values())
    min_request = min(r["token_envelope_estimate"] for ctx in screen["contexts"] for r in ctx["request_reservations"].values())
    batch_plan, carry = daily_waves(jobs, max_request)
    over_window = []
    for ctx in screen["contexts"]:
        feasible_stages = ["generation"]
        if ctx["system"] in ESCALATE_SYSTEMS or (ctx["system"] in ASSESS_SYSTEMS and ctx["round"] == 0):
            feasible_stages.append("assessment")
        for stage in feasible_stages:
            estimate = ctx["request_reservations"][stage]["token_envelope_estimate"]
            if estimate > 8000:
                over_window.append({"question_id": ctx["question_id"], "system": ctx["system"],
                                    "round": ctx["round"], "stage": stage, "token_envelope_estimate": estimate})
    counters = Counter(q["partition"] for q in questions)
    measured = pilot["usage"]
    observed_attempts = pilot["provider_attempts"]["reserved_attempts"]
    assert observed_attempts == 25 and measured["total_tokens"] == 78932
    primary = {"observed_jobs":16, "attempts": observed_attempts, "input_tokens": measured["prompt_tokens"],
               "completion_tokens": measured["completion_tokens"], "total_tokens": measured["total_tokens"]}
    resources = {
        "primary_micro_pilot_measurement": primary,
        "point_projection_80_jobs": {"first_attempts": 5*observed_attempts, "input_tokens": 5*measured["prompt_tokens"],
                                     "completion_tokens": 5*measured["completion_tokens"],
                                     "total_tokens": 5*measured["total_tokens"]},
        "point_projection_limitation": "Two pilot questions and different diagnostic strata. These are scaling estimates, not measured diagnostic demand.",
        "first_attempt_ceiling_mean_scaled_tokens": ceil(sum(FIRST_STAGE_CAPS.values())*measured["total_tokens"]/observed_attempts),
        "total_attempt_ceiling_mean_scaled_tokens": ceil(TOTAL_CAP*measured["total_tokens"]/observed_attempts),
        "planned_per_request_tokens": {"min_provisional_estimate": min_request, "max_provisional_estimate": max_request,
                                        "formula": "ceil(exact serialized outbound UTF-8 bytes / 2.35) + 150 framing + max completion tokens. This is a conservative estimate, not a tokenizer guarantee.",
                                        "max_provider_window_for_unfilled_slots_planning": 8000},
        "screened_job_first_attempt_stage_upper_bounds": dict(sum((Counter(j["first_attempt_upper_bound"]) for j in jobs),Counter())),
        "screened_job_token_envelope_estimate": sum(j["token_envelope_estimate"] for j in jobs),
        "provisional_daily_batches": batch_plan, "unassigned_contingency_attempts": carry,
        "internal_planning_ceiling_tokens_per_day": 160000,
        "daily_headroom_reported": None,
        "request_variants_requiring_tokenizer_or_admission_check": over_window,
        "full_target_daily_batch_bound": {"planning_envelope_tokens": TOTAL_CAP*8000,
                                          "estimated_minimum_batches_at_internal_ceiling": ceil(TOTAL_CAP*8000/160000),
                                          "qualification": "Ceiling envelope for the unfilled complete run; final balanced batches depend on two missing questions. Current organization quota can be lower. No quota was probed."},
        "phase4f3b_ledger": "Historical and unchanged",
        "phase4f3c_ledger": {"provider_attempts":0,"tokens":0,"cost_inr":0},
    }
    atomic_json(run/"resource-and-pacing-plan.json", resources)
    manifest = {
        "state": "blocked_incomplete_matched_population_and_clearance",
        "phase": "4F.3C", "provider_requests_authorized": False, "current_phase_provider_attempts": 0,
        "target_questions":10, "target_jobs":80, "provisionally_screened_questions":len(questions),
        "provisional_jobs":len(jobs), "shortfall": shortfall, "partition_counts": dict(counters),
        "selection_policy_sha256": file_sha256(run/"selection-policy.json"),
        "outbound_clearance_artifact_sha256": file_sha256(run/"local-clearance-and-attribution.json"),
        "provider_guard_sha256": file_sha256(v2runner),
        "pilot_source_seal_sha256": file_sha256(PILOT/"SHA256SUMS.txt"),
        "question_versions_and_query_hashes": [{k:v for k,v in q.items() if k!="question_text_local_only"} for q in questions],
        "frozen_runtime": {"provider_config": frozen.as_posix(), "provider_config_sha256": file_sha256(frozen),
                           "runtime": frozen_settings["runtime"], "model": frozen_settings["model"],
                           "prompt_versions": {stage:frozen_settings[stage]["prompt_version"] for stage in ("assessment","generation")},
                           "fingerprint_policy":"groq-receipt-guard-v2", "index_and_models": screen["input_hashes"]},
        "systems": list(SYSTEMS), "random_seed": policy["balance_seed"],
        "order": "Fixed Williams order per question, rotated by seeded system offsets, interleaved in eight seeded waves. Eight-question draft gives one of each system per wave. Re-freeze complete 80-job order once the missing stratum is filled.",
        "provisional_ordered_jobs": jobs,
        "attempt_budgets": {"stage_first_attempt_caps": FIRST_STAGE_CAPS,"max_first_attempts":150,
                            "contingency_attempts":CONTINGENCY_CAP,"combined_cap":TOTAL_CAP,"financial_cap_inr":0},
        "resumability": {
            "engine": "Existing PreparedRunner jobs and durable ProviderCheckpoint request slots",
            "phase_specific_gate": "app.evaluation.diagnostic_resume.dispatch_policy",
            "authorization_binding": ["sealed final manifest hash", "final approval", "exact version/system", "frozen configuration",
                                      "context and attribution hashes", "phase-specific SQLite identity"],
            "rules": ["Single worker. Open the same diagnostic SQLite journal and use the frozen order.",
                      "Replay completed whole jobs or exact request slots locally with no rate wait and no provider request.",
                      "For new slots, verify budget and observable quota before reservation. Persist a quota pause without reserving an attempt.",
                      "Resume untouched work after the provider window resets and recheck available limits. No synthetic quota probe authorized.",
                      "Keep completed requests even when a job is incomplete. Recompute the exact local context if needed and let request fingerprints prevent replay drift.",
                      "No reuse across systems or from micro-pilot. Uncertain or pending dispatch blocks retry. A certified pre-dispatch failure requires explicit allow_retry before using contingency.",
                      "HTTP 429, billing or permission errors and model mismatch pause execution without automatically resubmitting that slot."],
        },
        "timing_fields": {
            "retrieval": "Time initial and escalation backend execution separately; retain routing and packing timers.",
            "local_assessment_and_generation_preparation": "Stage prompt serialization, clearance and attribution rendering separately before the request. Log response parsing separately from preparation.",
            "provider_response": "HTTP send to response, with monotonic clocks; preserve provider-reported queue/compute timings separately.",
            "quota_pacing": "Time wait before actual provider call separately. Record quota-window suspension separately from active job wall time.",
            "checkpoint_overhead": "Time checkpoint wrapper, subtract nested transport callback duration and record job lookup/save separately. Report unavailable values as null.",
            "total": "Capture full initiated job wall time, active wall minus pacing, and across-window elapsed time when a job resumes.",
        },
        "approval_requirements":["Verify admission for provisional prompts whose conservative token envelope exceeds the published 8,000 TPM window without shrinking contexts.",
                                 "Resolve the missing provisional unanswerable stratum without changing ranking or filtering.",
                                 "Confirm exact draft question sharing, exact-span third-party exclusions and prepared attribution.",
                                 "Seal the resulting complete 80-job order, then obtain one execution authorization for the whole ten-question experiment."],
    }
    atomic_json(run/"execution-manifest.json",manifest)
    doc_lines = ["# Consolidated content and human-review packet", "",
                 "Phase 4F.3C has a two-question shortfall. The eight screened versions below are a local provisional set.", "",
                 "## Content clearance", "",
                 "Confirm that the exact draft questions and all attributed excerpts may be provided to Groq. Review highlighted references, examples and publisher exclusions against the source PDFs. Keep any unresolved item blocked.",
                 "", "| Stratum | Partition | Question ID suffix |", "| --- | --- | --- |"]
    for row in questions:
        doc_lines.append(f"| {row['stratum']} | {row['partition']} | {row['question_id'][-12:]} |")
    doc_lines.extend(["", f"[Exact questions, {len(evidence)} bound passages, sources, flags and blocked candidates](local-clearance-and-attribution.json)",
                     "", "All 17 remaining provisional unanswerable candidates were checked to their first blocker. "
                     "The packet records the exact source, page, offsets and hash of each first blocker. Any newly documented permission must be followed by screening the rest of that candidate's contexts.",
                     "", "## Semantic review", "",
                     f"The pilot contributes [actual system outputs and cited evidence]({original_pilot_review}) and "
                     "[deduplicated assessment and answer units with job mappings](semantic-review-units.json). "
                     "Keep answer and assessment judgments separate and leave decision fields blank until a human reviews them.",
                     "", "- Answer judgments cover correctness, claim-level citation entailment, completeness and appropriate abstention.",
                     "- Assessment judgments cover contextual sufficiency, rationale support and false sufficient or false insufficient decisions.",
                     "- Escalation review compares exact pre/post context sufficiency. Report additional retrieval, assessment, tokens, active latency and quota wait separately.",
                     "", "Deduplicate future units only by exact question version, exact response including status, ordered cited IDs and exact relevant supplied context. Keep all original system-job mappings.",
                     "", "## Execution authorization", "",
                     "After exact rights and question-sharing confirmation, a no-dispatch token admission check, and filling and sealing both missing question slots, the full ten-question experiment requires one execution authorization. This draft does not activate any job."])
    atomic_bytes(run/"human-approval-packet.md", ("\n".join(doc_lines)+"\n").encode("utf-8"))
    print("Provisional questions", len(questions), "jobs", len(jobs), "sources", len(sources), "shortfall", shortfall)
    print("Resource batches", len(batch_plan), "bound tokens", resources["screened_job_token_envelope_estimate"],
          "request estimate max", max_request)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
