"""Prepare and seal offline-only Phase 4F.3A deliverables."""

import argparse
from collections import Counter, defaultdict
import os
from pathlib import Path
from random import Random
from statistics import mean
from uuid import uuid4

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import workspace
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.retrieval_indexes import BM25_FILE, load_bm25
from app.benchmark_data.schema import read_json
from app.evaluation.context_packing_study import LIMITS, SELECTION, evaluate_packing
from app.evaluation.e2e_prepared import SYSTEMS, prompt_catalog
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f2_review import load_workload, review_root
from app.evaluation.router_training_data import ingest, lines
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp
from app.rag.context_policies_v2 import ORIGINAL, PACKERS

PARENT = "2026-12-06T081442811111+0000-c03d528b43"
SEED = 42101


def preparation_budget(inputs) -> dict:
    rng = Random(SEED)
    populations = {phase: sorted(qid for qid, label in inputs.phases.items() if phase == label)
                   for phase in ("train", "validation")}
    ordered = {key: rng.sample(ids, len(ids)) for key, ids in populations.items()}
    cases = {}
    for name, train_n, val_n in (("small", 5, 5), ("medium", 20, 20),
                                ("full", len(ordered["train"]), len(ordered["validation"]))):
        n = train_n + val_n
        assessment = 4.4 * n
        generation = 7.6 * n
        cases[name] = {"question_ids": {"train": ordered["train"][:train_n], "validation": ordered["validation"][:val_n]},
                       "train_n": train_n, "validation_n": val_n, "systems": len(SYSTEMS), "maximum_job_count": 8 * n,
                       "expected_assessment_requests": round(assessment), "expected_generation_requests": round(generation),
                       "expected_total_requests": round(assessment + generation),
                       "attempt_budget": {"total": 15 * n, "assessment": 7 * n, "generation": 8 * n},
                       "estimated_input_tokens": round(assessment * 2200 + generation * 2400),
                       "estimated_output_tokens": round(assessment * 180 + generation * 450),
                       "planning_envelope_input_tokens": 15 * n * 5000,
                       "conditional_output_cap_tokens": 7 * n * 384 + 8 * n * 768,
                       "estimated_sequential_seconds": [round((assessment + generation) * rate + 0.48 * n)
                                                        for rate in (1, 5)],
                       "maximum_answer_review_units_before_dedup": 8 * n,
                       "expected_produced_answer_review_units_at_most": round(generation),
                       "review_person_minutes_before_dedup": [16 * n, 40 * n]}
    return {"schema": "phase4f3a-proposed-budget-v1", "activated": False, "sample_seed": SEED, "systems": SYSTEMS,
            "assumptions": {"assessment_per_query": "1 + 1.7 + 1.7 assumed across three assessed systems",
                            "generation_per_query": "7 + 0.6 assumed; strict gate may suppress more",
                            "input_tokens": "planning estimates only, 2200 assessment and 2400 generation",
                            "output_tokens": "planning estimates only, 180 assessment and 450 generation",
                            "input_envelope": "Illustrative 5000 per request, not a tokenizer-enforced maximum",
                            "output_cap": "Conditional on provider enforcing assessment 384 and generation 768",
                            "seconds": "assumes 1-5 seconds per provider request and 60 ms local per job",
                            "human_minutes": "2-5 minutes per answer review, excludes the existing 39-context workload",
                            "retry_charge": "Every reserved attempt consumes the hard budget. No pricing estimate."},
            "cases": cases}


def consolidated_review(inputs, release, previous, docs) -> tuple[dict, dict]:
    contexts = load_workload(inputs, release, docs)
    dense = lines(previous / "dense-verification-packets.jsonl")
    catalog = read_json(workspace(release) / "inputs/catalog.json")["entries"]
    links = {qid: {"question_id": qid, "question_version": entry["question_version"],
                   "intake_key": entry["details"]["intake_key"], "benchmark_judgment": "candidate_review",
                   "semantic_contexts": [], "dense_target": None, "source_units": []} for qid, entry in catalog.items()}
    sources = defaultdict(list)

    def link(qid, passage, owner):
        key = fingerprint(passage)
        sources[key].append(owner)
        links[qid]["source_units"].append(key)

    def source_tuple(provenance, text):
        return [provenance["document_id"], provenance["page"], provenance["start"], provenance["end"], text]

    for qid, entry in catalog.items():
        for group in entry["record"]["gold_evidence_groups"]:
            for item in group["items"]:
                link(qid, [item["document_id"], item["page_number"], item["start"], item["end"], item["quote"]],
                     {"type": "candidate_source", "question_id": qid, "evidence_id": item["evidence_id"]})
    for cid, unit in contexts.items():
        qid = unit.packet["question_id"]
        links[qid]["semantic_contexts"].append(cid)
        for item in unit.packet["passages"]:
            link(qid, source_tuple(item["source"], item["text"]),
                 {"type": "semantic_source", "context_id": cid, "evidence_id": item["evidence_id"]})
    for packet in dense:
        qid = packet["question_id"]
        links[qid]["dense_target"] = packet["dense_context_id"]
        for item in packet["dense_passages"]:
            link(qid, source_tuple(item["source"], item["text"]),
                 {"type": "dense_source", "question_id": qid, "evidence_id": item["evidence_id"]})
    for row in links.values():
        row["source_units"] = sorted(set(row["source_units"]))
    return {"question_versions": list(links.values()), "exact_source_unit_references": sources,
            "future_answer_unit": ["question_version", "supplied_payload_sha256", "answer_judgment_key"],
            "source_key_definition": "SHA256 over document ID, page, offsets and exact text"}, {
        "questions": len(links), "semantic_contexts": len(contexts), "dense_cases": len(dense),
        "exact_unique_source_units": len(sources), "repeated_source_units": sum(len(rows) > 1 for rows in sources.values()),
        "human_judgments_added": 0}


def prepare(project: Path, run: Path) -> None:
    inputs = ingest(project)
    previous = project / "data/experiments/phase4f2" / PARENT
    check_seal(previous)
    old = read_json(previous / "run-manifest.json")
    if old["parent_seals_sha256"]["4d"] != inputs.parent_seal:
        raise ValueError("Previous phase has another authorized benchmark")
    release = project / "data/benchmarks/academic-multidomain-v1"
    atomic_json(run / "analysis-protocol.json", {"schema": "phase4f3a-offline-packing-study-v1",
                "parent_4f2_seal": file_sha256(previous / "SHA256SUMS.txt"), "profiles": PACKERS,
                "context_limits": vars(LIMITS), "selection": SELECTION, "provider_active": False,
                "score_representation": "null for all replay packers, because deeper archives omitted scores",
                "authorized_coverage_scoring": {"train": 138, "validation": 45, "test": 0}})
    resource = load_bm25(release / "indexes/retrieval-minilm-v1/corpus-50" / BM25_FILE)
    documents = {doc.metadata["chunk_id"]: doc for doc in resource.documents}
    traces = lines(previous / "local-policy-traces.jsonl")
    replay, summaries, failures, findings = evaluate_packing(
        traces, inputs, documents, lambda result: atomic_json(run / "packing-selection-lock.json", result))
    json_lines(run / "packing-replay.jsonl", replay)
    json_lines(run / "packing-loss-attribution.jsonl", failures)
    write_table(run / "packing-summary.csv", summaries)
    atomic_json(run / "packing-validation-comparison.json", findings)
    efficiency(run, replay, traces)
    atomic_json(run / "versioned-prompts-and-schemas.json", prompt_catalog())
    atomic_json(run / "proposed-experiment-budgets.json", preparation_budget(inputs))
    registry, counts = consolidated_review(inputs, release, previous, documents)
    atomic_json(run / "review-join-manifest.json", registry)
    atomic_json(run / "review-workload.json", counts)
    relative = lambda path: os.path.relpath(path, run).replace(os.sep, "/")
    handoff = f"""# Consolidated human review

Use the [benchmark candidate review]({relative(release / 'annotation/single-review-v1/review.html')}) for question wording and source evidence.
Use the [sealed 39-context workload]({relative(review_root(inputs) / 'review-packets.jsonl')}) and
[Phase 4F.2 import instructions]({relative(previous / 'human-review-handoff.md')}) for semantic sufficiency.
Use the [21 Dense cases]({relative(previous / 'dense-verification-packets.jsonl')}) for targeted source checks.

The join manifest maps 250 exact question versions and source fragments. Exact source checks can be carried forward when
document, page, offsets and text match. Verifying a source fragment does not settle a different context or a future answer.
Semantic sufficiency is keyed by exact supplied context. Future generated-answer judgment binds question version,
supplied payload hash, answer key, judge identity and provenance. Keep original candidate review, semantic context review,
and generated-answer correctness in their separate records. Label model-assisted judgments separately from genuine human judgments.
No answer or human judgment has been fabricated or imported.
"""
    atomic_bytes(run / "human-review-handoff.md", handoff.encode())
    atomic_bytes(run / "summary.md", summary_text(summaries, failures, findings, counts).encode())
    atomic_json(run / "environment.json", {"python_hardware": hardware_info(), "dependencies": installed_versions(),
                "git": run_git(project), "embedding_used": False, "new_retrieval_calls": 0, "provider_calls": 0,
                "workload_seal": inputs.workload_seal})
    print(f"Locked {findings['winner']}; prepared 138 training and 45 validation offline comparisons", flush=True)


def efficiency(run, replay, traces):
    counts = defaultdict(Counter)
    for row in traces:
        if row["warmup"] or row["policy"] not in {"ridge_unconditional", "ridge_lexical_guided"}:
            continue
        target = counts[row["policy"], row["partition"]]
        target["requests"] += 1
        cache = set()
        for round_ in row["rounds"]:
            for operation in round_["operations"]:
                if operation["component"] == "fusion":
                    continue
                key = operation["component"], operation["cutoff"]
                if bool(operation["cache_reused"]) != (key in cache):
                    raise ValueError("Exact-depth cache contract failed")
                target["cache_hits" if operation["cache_reused"] else "backend_calls"] += 1
                cache.add(key)
        target["repeated_plan_stops"] += row["trace"]["retrieval_stop_reason"] == "repeated_plan"
        target["same_set_stops"] += row["trace"]["retrieval_stop_reason"] == "unchanged_context"
    atomic_json(run / "escalation-efficiency.json", {
        "observed": [{"policy": policy, "partition": part, **totals} for (policy, part), totals in sorted(counts.items())],
        "offline_optimization": [
            {"partition": part, "profile": policy, "requests": len(group),
             "provably_avoidable_calls": sum(row["provably_avoidable_calls"] for row in group),
             "same_payload_requests": sum(row["earliest_payload_repeat_after_round"] is not None for row in group)}
            for part in ("train", "validation") for policy in PACKERS if (
                group := [row for row in replay if row["partition"] == part and row["profile"] == policy])],
        "limits": "Only exact cache reuse already executed live. Saturation savings are computed from archived paths; "
                  "they depend on immutable ordered retention and are not new measured latency savings.",
    })


def summary_text(summaries, failures, findings, workload):
    result = ["# Phase 4F.3A preparation and packing study", "",
              "Offline packing replay using existing Phase 4F.2 retrieval traces. No live provider or generation experiment.",
              "", "| Split | Profile | Complete | Mean span fraction | Mean items | Mean estimated tokens | Median pack ms |",
              "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in summaries:
        result.append(f"| {row['partition']} | {row['profile']} | {row['complete_count']}/{row['n']} | "
                      f"{row['mean_fraction']:.4f} | {row['mean_context_items']:.2f} | "
                      f"{row['mean_context_estimated_tokens']:.0f} | {row['pack_wall_ms']['median']:.3f} |")
    lost = [row for row in failures if row["partition"] == "validation" and row["final_round"]]
    recovered_items = sum(row["counterfactual_coverage"]["items_only"]["complete"] for row in lost)
    recovered_chars = sum(row["counterfactual_coverage"]["characters_only"]["complete"] for row in lost)
    result += ["", f"The training-only selection was **{findings['winner']}**. There were {len(lost)} original "
               f"terminal validation packing losses; removing only the item limit rescued {recovered_items}, and removing "
               f"only the character limit rescued {recovered_chars}. See the loss attribution for ordering and displacement.",
               "", f"The consolidated index links {workload['questions']} benchmark versions, "
               f"{workload['semantic_contexts']} sealed semantic contexts and {workload['dense_cases']} Dense checks.",
               "", "The evaluation runner is ready for synthetic dry runs. A real study still requires an authorized, "
               "explicitly configured provider transport, a locked budget and the actual human or separately labeled "
               "model-assisted evaluation judgments. No generation or human judgments were executed here."]
    return "\n".join(result) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "seal"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    project = Path.cwd()
    root = project / "data/experiments/phase4f3a"
    if args.command == "prepare" and args.run is None:
        label = utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10]
        run = root / label
        run.mkdir(parents=True)
        print(f"Run: {run}", flush=True)
        prepare(project, run)
    elif args.command == "seal" and args.run is not None:
        run = args.run.resolve()
        if run.parent != root.resolve() or not (run / "protected-verification.json").is_file():
            parser.error("Select a Phase 4F.3A run with final verification")
        if (run / "SHA256SUMS.txt").exists():
            check_seal(run)
            raise ValueError("Already sealed")
        atomic_json(run / "run-manifest.json", {"schema": "phase4f3a-preparation-v1", "prepared_utc": utc_timestamp(),
                    "git": run_git(project), "mode": "offline preparation only",
                    "parent_4f2_seal": read_json(run / "analysis-protocol.json")["parent_4f2_seal"],
                    "source_sha256": read_json(run / "protected-verification.json")["created_source_sha256"]})
        seal(run)
        print(f"Verified {len(check_seal(run))} sealed files in {run}")
    else:
        parser.error("prepare creates a unique run; seal requires --run")


if __name__ == "__main__":
    main()
