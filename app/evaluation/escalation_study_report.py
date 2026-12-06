"""Analyze the measured local policies and prepare a non-destructive review handoff."""

from collections import Counter, defaultdict
from dataclasses import asdict
import os
from pathlib import Path
from statistics import mean
from urllib.parse import quote

from app.adaptive.query_routing import Strategy
from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.retrieval_indexes import BM25_FILE, load_bm25
from app.benchmark_data.schema import read_json
from app.evaluation.escalation_study_metrics import (
    ORACLE, offline_oracle, policy_results, repeated_opportunities, score_request, span_cover, gold_groups,
)
from app.evaluation.exploratory_metrics import describe, paired_difference
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.local_retrieval import STRATEGIES
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f1 import saved_rankings
from app.evaluation.phase4f1b import parents
from app.evaluation.phase4f2 import POLICIES, PREVIOUS
from app.evaluation.phase4f2_review import (
    BINDING, CONTEXT_SCHEMA, assess_workload, human_metrics, load_workload, review_root,
)
from app.evaluation.router_training_data import guarded_partition, ingest, lines, population_manifest
from app.evaluation.run_manifest import utc_timestamp
from app.rag.evidence_context import ContextLimits, build_context
from app.rag.query_routed import Evidence, Hit
from app.rag.sufficiency import AlwaysInsufficient, AlwaysSufficient, LexicalHeuristic


def read_traces(run: Path, inputs, config: dict) -> list[dict]:
    data = lines(run / "local-policy-traces.jsonl")
    keys = set()
    baseline = saved_rankings(inputs)
    for row in data:
        qid = row["question_id"]
        guarded_partition(qid, row["partition"], inputs.phases)
        entry = inputs.entries[qid]
        key = (qid, row["policy"], row["warmup"])
        if (row["question_version"] != entry["question_version"] or key in keys or row["policy"] not in POLICIES
                or (row["warmup"] and qid not in config["warmup_ids"])):
            raise ValueError("Policy trace binding or uniqueness failed")
        keys.add(key)
        trace = row["trace"]
        if trace["generation_calls"] or trace["generation_provider_calls"] or trace["assessment_provider_calls"]:
            raise ValueError("A retrieval-only trace contains generation or provider work")
        if row["rounds"]:
            initial = row["rounds"][0]
            if (initial["plan"]["cutoff"] != 5 or [item["chunk_id"] for item in initial["ranked"]] != [
                item["chunk_id"] for item in baseline[qid, initial["plan"]["strategy"]]
            ]):
                raise ValueError("Live initial ranking differs from its independent saved top-5 outcome")
        if [stage["plan"]["cutoff"] for stage in row["rounds"]] != [5, 10, 20][:len(row["rounds"])]:
            raise ValueError("Unexpected independently executed depth schedule")
        if not trace["errors"] and sum(stage["new_backend_calls"] for stage in row["rounds"]) != sum(
            trace["retrieval"][name] for name in ("dense_calls", "bm25_calls")
        ):
            raise ValueError("Round-level accounting differs from all attempted backend calls")
    expected = {(qid, mode, warm) for warm, ids in ((False, inputs.phases), (True, config["warmup_ids"]))
                for qid in ids for mode in POLICIES}
    if keys != expected:
        raise ValueError("Local policy matrix is incomplete")
    return data


def paired(scored: list[dict], groups: dict) -> list[dict]:
    output = []
    partitions = ("train", "validation", "combined")
    comparisons = [(policy, "ridge_no_escalation") for policy in
                   ("ridge_lexical_assessment_only", "ridge_unconditional", "ridge_lexical_guided", ORACLE)]
    comparisons += [("ridge_unconditional", "ridge_lexical_guided"),
                    ("ridge_unconditional", "fixed_bm25_k5"), ("ridge_lexical_guided", "fixed_bm25_k5")]
    for partition in partitions:
        by_policy = defaultdict(dict)
        for row in scored:
            if row["coverage_eligible"] and partition in ("combined", row["partition"]):
                by_policy[row["policy"]][row["question_id"]] = row["rounds"][-1]
        for a, b in comparisons:
            if set(by_policy[a]) != set(by_policy[b]):
                continue
            for metric in ("complete", "fraction", "any_span"):
                left, right = [{qid: last["supplied_coverage"][metric] for qid, last in by_policy[policy].items()}
                               for policy in (a, b)]
                output.append({"population": partition, "policy": a, "control": b, "metric": metric,
                               **paired_difference(left, right, groups)})
    return output


def timing_details(scores: list[dict]) -> list[dict]:
    grouped = defaultdict(list)
    for row in scores:
        if row["coverage_eligible"] and row["timings_ns"] is not None:
            for population in ("combined", row["partition"]):
                grouped[population, row["policy"]].append(row)
    result = []
    for (population, policy), rows in sorted(grouped.items()):
        for field in (*rows[0]["timings_ns"], "escalation_attempt_wall_ns"):
            durations = [(row[field] if field == "escalation_attempt_wall_ns" else row["timings_ns"][field]) / 1e6
                         for row in rows]
            result.append({"population": population, "policy": policy, "component": field, "unit": "ms",
                           **describe(durations)})
    return result


def workload_handoff(run: Path, inputs, contexts: dict, documents: dict, release: Path, dense: list) -> dict:
    target_ids = {row["question_id"] for row in dense}
    workload_ids = {unit.packet["question_id"] for unit in contexts.values()}
    packets = []
    repeated_match = []
    base = os.path.relpath(release, run).replace(os.sep, "/")
    archived = saved_rankings(inputs)
    for qid in sorted(target_ids):
        entry = inputs.entries[qid]
        key = entry["details"]["intake_key"]
        ranking = archived[qid, "dense"]
        output = build_context((Evidence(Strategy.DENSE, tuple(
            Hit(documents[item["chunk_id"]], item["score"]) for item in ranking)),), ContextLimits())
        context_id = fingerprint([CONTEXT_SCHEMA, qid, entry["question_version"], output.supplied_ids])
        shared = [unit.packet["context_id"] for unit in contexts.values() if unit.packet["question_id"] == qid]
        existing = context_id in contexts
        if existing:
            repeated_match.append(context_id)
        groups = gold_groups(entry)
        canonical_pdfs = [{"evidence_id": item["evidence_id"], "quote": item["quote"],
                           "page": item["page_number"],
                           "pdf": base + "/source/pdfs/" + quote(documents[item["chunk_id"]].metadata["source"])
                           + f"#page={item['page_number']}"}
                          for group in groups for item in group]
        packets.append({"question_id": qid, "question_version": entry["question_version"], "intake_key": key,
                        "query": entry["record"]["question"],
                        "candidate_review": base + "/annotation/single-review-v1/review.html#q" + key,
                        "dense_context_id": context_id, "reuse_existing_semantic_context": existing,
                        "workload_contexts_same_question": shared, "candidate_evidence_to_verify": canonical_pdfs,
                        "dense_passages": [{"evidence_id": item.evidence_id, "source": asdict(item.source),
                                            "text": item.text,
                                            "pdf": base + "/source/pdfs/" + quote(item.source.filename)
                                            + f"#page={item.source.page}"}
                                           for item in output.items] if not existing else []})
    json_lines(run / "dense-verification-packets.jsonl", packets)
    write_table(run / "dense-evidence-blank.csv", [
        {key: packet[key] for key in ("question_id", "question_version", "intake_key", "dense_context_id")}
        for packet in packets],
        ["question_id", "question_version", "intake_key", "dense_context_id", "reviewer_id", "reviewed_at",
         "verified_span_or_issue", "notes"])
    information = {"benchmark_candidate_questions": 250, "semantic_context_units": len(contexts),
                   "semantic_distinct_question_versions": len(workload_ids), "dense_candidate_targets": len(target_ids),
                   "shared_question_versions": len(workload_ids & target_ids),
                   "shared_context_ids_exact_ordered_evidence": len(repeated_match),
                   "exact_shared_context_ids": repeated_match,
                   "dense_targets_without_workload_question": len(target_ids - workload_ids),
                   "semantic_contexts_linked_to_dense_targets": sum(
                       unit.packet["question_id"] in target_ids for unit in contexts.values()),
                   "human_semantic_labels_imported": 0, "dense_verifications_imported": 0}
    atomic_json(run / "human-workload-overlap.json", information)
    relative_review = os.path.relpath(review_root(inputs), run).replace(os.sep, "/")
    atomic_bytes(run / "human-review-handoff.md", handoff_text(information, relative_review, run).encode())
    return information


def handoff_text(workload: dict, relative_review: str, run: Path) -> str:
    return fr"""# Human-review handoff

The outstanding semantic workload is **39 contexts across {workload['semantic_distinct_question_versions']} question versions**.
The Dense evidence packet covers **21** existing candidate questions, of which **{workload['shared_question_versions']}**
occur in the semantic workload. **{workload['shared_context_ids_exact_ordered_evidence']}** Dense contexts share the exact
ordered evidence IDs and question version with an existing semantic unit. Use the already-issued unit for those contexts.
Reuse question-level reading and evidence checks for other overlapping questions, but review a different supplied
passage set as a separate semantic context. Candidate review remains a separate task across the 250-question draft benchmark.

1. Use the [sealed reviewer packets]({relative_review}/review-packets.jsonl) and make a writable copy of
   [the blank sufficiency CSV]({relative_review}/human-review-blank.csv). Keep its headers and exact identifier/version columns.
2. Enter your own reviewer pseudonym, timezone-aware review timestamp, active minutes, state, and rationale.
   Use supplied evidence IDs separated by semicolons. Mark unsatisfied requirements explicitly for partial decisions.
   The four human states are sufficient, partially_sufficient, insufficient, and uncertain. Assessment error is a machine state.
3. Use [the Dense evidence packet](dense-verification-packets.jsonl) to verify candidate evidence against the linked
   PDF pages and existing candidate review. Record Dense evidence checks on a writable copy of its form.
   A Dense check or candidate correction does not itself label semantic sufficiency for a context.
4. With genuine judgments, run the following from rag-service. It validates binding and writes a new sealed sidecar
   with descriptive per-reviewer metrics. It does not edit this study or either annotation ledger.

```powershell
.venv\Scripts\python.exe -B -m app.evaluation.phase4f2_review --run '{run.relative_to(run.parents[3]).as_posix() if run.is_absolute() else run.as_posix()}' --human-csv '<completed CSV>'
```

The sample combines probability-based and targeted draws. The importer reports unweighted, per-reviewer descriptive metrics,
not a representative test estimate or synthetic consensus. No judgments were populated during Phase 4F.2.
"""


def analyze(project: Path, run: Path) -> None:
    if (run / "analysis-complete.json").exists():
        raise ValueError("Run has already been analyzed")
    inputs = ingest(project)
    config = read_json(run / "protocol.json")
    if (config["parent_d_seal"], config["review_seal"]) != (inputs.parent_seal, inputs.workload_seal):
        raise ValueError("Protected run or review workload binding changed")
    for partition in ("train", "validation"):
        if population_manifest(inputs, partition)["fingerprint"] != read_json(
            run / f"{partition}-population.json"
        )["fingerprint"]:
            raise ValueError("Study population changed")
    local = read_traces(run, inputs, config)
    measured = [score_request(row, inputs.entries[row["question_id"]]) for row in local if not row["warmup"]]
    oracle = [offline_oracle(row) for row in measured if row["policy"] == "ridge_unconditional"]
    scored = measured + [row for row in oracle if row is not None]
    summary, contribution, depths = policy_results(scored)
    repeats, repeat_paired, dense_counts = repeated_opportunities(
        inputs, lines(run / "dense-repeated-observations.jsonl"), set(config["target_qids"]), config["dense_repetitions"])
    release = project / "data/benchmarks/academic-multidomain-v1"
    lexical = load_bm25(release / "indexes/retrieval-minilm-v1/corpus-50" / BM25_FILE)
    documents = {document.metadata["chunk_id"]: document for document in lexical.documents}
    workload = load_workload(inputs, release, documents)
    assessment = assess_workload(workload, {"always_sufficient": AlwaysSufficient(),
                                            "always_insufficient": AlwaysInsufficient(),
                                            "lexical_default": LexicalHeuristic()})
    # Annotation coverage is a separate side of the evaluation; never a human label.
    coverage = [{"context_id": cid, "question_id": unit.packet["question_id"],
                 "question_version": unit.packet["question_version"],
                 "payload_sha256": unit.packet["representative_payload_sha256"],
                 "coverage": span_cover(gold_groups(inputs.entries[unit.packet["question_id"]]),
                                        [asdict(item.source) | {"page_number": item.source.page}
                                         for item in unit.context.items])}
                for cid, unit in workload.items()]
    for name, table in (("quality-cost.csv", summary), ("strategy-contributions.csv", contribution),
                        ("independent-depth-metrics.csv", depths), ("policy-timing-summary.csv", timing_details(scored))):
        write_table(run / name, table)
    json_lines(run / "scored-requests.jsonl", scored)
    json_lines(run / "dense-opportunity-costs.jsonl", repeats)
    json_lines(run / "sufficiency-machine-assessments.jsonl", assessment)
    json_lines(run / "sufficiency-annotated-coverage.jsonl", coverage)
    atomic_json(run / "dense-opportunity-analysis.json", {**dense_counts, "paired": repeat_paired})
    atomic_json(run / "paired-policy-analysis.json", paired(scored, inputs.groups))
    atomic_json(run / "sufficiency-evaluation-status.json", {
        "contexts_verified": len(workload), "machine_assessment_counts": {
            name: dict(Counter(row["assessment"]["state"] for row in assessment if row["method_alias"] == name))
            for name in ("always_sufficient", "always_insufficient", "lexical_default")},
        "human_semantic_evaluation": human_metrics(assessment, []),
        "structured_llm": "Adapter compatible; local tests only, no external provider was called",
        "future_classifier": "Adapter compatible; no fitting or predictions on real contexts"})
    handoff = workload_handoff(run, inputs, workload, documents, release, repeats)
    atomic_bytes(run / "summary.md", render_summary(summary, dense_counts, handoff, len(measured)).encode())
    atomic_json(run / "analysis-complete.json", {"status": "complete", "local_requests": len(measured),
                "heldout_queries_executed_or_scored": 0, "human_semantic_labels": 0,
                "dense_opportunity_queries": len(repeats), "workload_contexts": len(workload)})
    print(f"Analyzed {len(measured)} local policy requests; verified {len(workload)} sealed contexts", flush=True)


def render_summary(summary: list, dense: dict, handoff: dict, n: int) -> str:
    report = ["# Phase 4F.2 evidence sufficiency and escalation", "",
              f"The study measured {n} local retrieval-only requests on authorized training and validation. "
              "Automatic evidence coverage uses provisional annotations. It does not establish human semantic sufficiency.",
              "", "## Matched validation quality and request cost", "",
              "| Policy | Scored | Escalated | Complete group | Incomplete→complete | Mean calls | Median retrieval ms |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in summary:
        if row["population"] != "validation":
            continue
        latency = row["median_retrieval_ms"]
        timing = "—" if latency is None else f"{latency:.2f}"
        report.append(f"| {row['policy']} | {row['scored']} | {row['escalated_scored']} | {row['final_complete']:.4f} | "
                      f"{row['complete_recoveries']} | {row['mean_backend_calls']:.3f} | {timing} |")
    report.extend(("", "Oracle calls describe a budget-matched replayed prefix; no oracle runtime or latency was measured.",
                   "Final raw Hit@5 in the quality table is a prefix of the independently executed terminal search. "
                   "Native MRR and recall are stratified by exact output depth and candidate configuration.", "",
                   "## Dense cost sensitivity and human review", "",
                   f"Dense remained the unique nominal-utility winner for {dense['dense_still_unique']} of {dense['queries']} "
                   "retrospectively selected training opportunities after using five repeat medians per method.",
                   f"The sealed semantic workload contains {handoff['semantic_context_units']} contexts and shares "
                   f"{handoff['shared_question_versions']} question versions with Dense targets. "
                   f"Exact ordered-evidence reuse was available for {handoff['shared_context_ids_exact_ordered_evidence']} contexts.",
                   "No human judgments were generated or imported. No held-out query or external provider was used."))
    return "\n".join(report) + "\n"


def finish(project: Path, run: Path) -> None:
    inputs = ingest(project)
    f1, e = parents(project)
    if not (run / "protected-verification.json").is_file():
        raise ValueError("Final protected inventory verification is required")
    state = read_json(run / "analysis-complete.json")
    if state["status"] != "complete" or state["heldout_queries_executed_or_scored"]:
        raise ValueError("Missing or invalid study completion")
    execution = read_json(run / "execution-environment.json")
    for filename, digest in execution["execution_code_sha256"].items():
        if file_sha256(Path(__file__).with_name(filename)) != digest:
            raise ValueError("Measurement source changed after execution")
    prior = project / "data/experiments/phase4f1b" / PREVIOUS
    check_seal(prior)
    atomic_json(run / "run-manifest.json", {"schema": "phase4f2-exploratory-run-v1", "run_id": run.name,
                "finished_utc": utc_timestamp(), "git": run_git(project), "completion": state,
                "parent_seals_sha256": {"4d": inputs.parent_seal, "4d_review": inputs.workload_seal,
                                        "4e": file_sha256(e / "SHA256SUMS.txt"), "4f1": file_sha256(f1 / "SHA256SUMS.txt"),
                                        "4f1b": file_sha256(prior / "SHA256SUMS.txt")},
                "analysis_code_sha256": {filename: file_sha256(Path(__file__).with_name(filename)) for filename in (
                    "escalation_study_report.py", "escalation_study_metrics.py", "phase4f2_review.py")}})
    seal(run)
    print(f"Sealed {len(check_seal(run))} Phase 4F.2 artifacts", flush=True)
