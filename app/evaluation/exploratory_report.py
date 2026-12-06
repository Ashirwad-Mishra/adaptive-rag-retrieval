"""Publish the immutable exploratory artifact set without running retrieval."""

import csv
from collections import Counter, defaultdict
from io import StringIO
import json
from pathlib import Path
from statistics import mean

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.annotation import workspace
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.processing import load_extraction
from app.benchmark_data.retrieval_indexes import BM25_FILE, load_bm25
from app.benchmark_data.schema import read_json
from app.evaluation.context_review import review_contexts, sample_review
from app.evaluation.exploratory_data import permitted_ids, split_proposal
from app.evaluation.exploratory_metrics import UTILITY, describe, metric_row, paired_difference, routing_supervision
from app.evaluation.local_retrieval import STRATEGIES, Job, canonical, connect_checkpoint
from app.evaluation.phase4d import CORPORA, index_inputs, run_git
from app.evaluation.run_manifest import utc_timestamp

PRIMARY = "independent-top5"
CELL = ("corpus", "configuration", "strategy")
AXES = ("domain", "category", "difficulty", "evidence_composition", "answerability", "canonical_scope")
METRIC = ("hit", "recall", "precision", "mrr", "ndcg", "known_relevant_retrieved", "unjudged_retrieved")
GROUP_METRIC = ("canonical_group_fraction", "canonical_complete_group", "span_group_fraction",
                "span_complete_group", "span_any_support")


def json_lines(path: Path, rows: list[dict]) -> None:
    atomic_bytes(path, "".join(canonical(row) + "\n" for row in rows).encode())


def write_table(path: Path, rows: list[dict], header: list[str] | None = None) -> None:
    if header is None:
        header = list(dict.fromkeys(key for row in rows for key in row))
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=header, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    atomic_bytes(path, stream.getvalue().encode("utf-8"))


def cells(rows: list[dict], keys: tuple) -> list[tuple]:
    grouped = defaultdict(list)
    for row in rows:
        grouped[tuple(row.get(key, "not_applicable") for key in keys)].append(row)
    return sorted(grouped.items())


def aggregate(rows: list[dict], keys: tuple = CELL) -> list[dict]:
    result = []
    for labels, items in cells(rows, keys):
        status = Counter(item["evaluation_status"] for item in items)
        for cutoff in sorted({int(k) for item in items for k in item["metrics"]}):
            valid = [item["metrics"][str(cutoff)] for item in items if str(cutoff) in item["metrics"]]
            scores = {f"{unit}_{name}": mean(item[unit][name] for item in valid)
                      for unit in ("chunk", "document") for name in METRIC}
            scores.update({name: mean(item[name] for item in valid) for name in GROUP_METRIC})
            result.append({**dict(zip(keys, labels, strict=True)), "cutoff": cutoff, "n_total": len(items),
                           "n_scored": len(valid), "n_descriptive": status["descriptive_only"],
                           "n_corpus_missing": status["annotated_evidence_missing_from_corpus"],
                           "n_error": status["retrieval_error"], **scores})
    return result


def paired_outputs(rows: list[dict], common_ids: set, split: dict) -> list[dict]:
    source = [item for item in rows if item["configuration"] == PRIMARY and item["evaluation_status"] == "scored"]
    scores = {key: {item["question_id"]: item["metrics"]["5"] for item in records}
              for key, records in cells(source, ("corpus", "strategy"))}
    groups = {qid: idx for idx, members in enumerate(split["components"]) for qid in members}
    outcomes = []

    def compare(axis, left, right, eligible):
        a, b = scores[left], scores[right]
        ids = (a.keys() & b.keys()) & eligible
        for metric in ("mrr", "span_complete_group"):
            def values(data):
                return {qid: data[qid]["chunk"]["mrr"] if metric == "mrr" else data[qid][metric] for qid in ids}
            outcomes.append({"axis": axis, "left": list(left), "right": list(right), "metric": metric,
                             **paired_difference(values(a), values(b), groups)})

    for comparator in ("dense", "bm25"):
        compare("50-paper method", (50, "hybrid"), (50, comparator), groups.keys())
    if common_ids:
        for strategy in STRATEGIES:
            for smaller, larger in ((10, 25), (25, 50), (10, 50)):
                compare("common corpus-size", (larger, strategy), (smaller, strategy), common_ids)
    return outcomes


def timing_outputs(observations: list[dict]) -> list[dict]:
    live = [item for item in observations if item["job"]["purpose"].endswith("_timing")]
    flat = [{**item["job"], **item} for item in live]
    stats = []
    for fields, rows in cells(flat, ("purpose", "corpus", "strategy")):
        successful = [row for row in rows if row["error"] is None]
        for component in ("retrieval_wall_ns", "embedding_ns", "dense_index_ns", "bm25_ns", "fusion_ns"):
            call_key = {"embedding_ns": "embedding", "dense_index_ns": "dense", "bm25_ns": "bm25",
                        "fusion_ns": "fusion"}.get(component)
            relevant = [row for row in successful if call_key is None or row["calls"][call_key]]
            stats.append({**dict(zip(("purpose", "corpus", "strategy"), fields, strict=True)),
                          "component": component.removesuffix("_ns"), "unit": "ms", "n_errors": len(rows)-len(successful),
                          "dense_attempts": sum(row["calls"]["dense"] for row in rows),
                          "bm25_attempts": sum(row["calls"]["bm25"] for row in rows),
                          **describe([row["timings_ns"][component] / 1e6 for row in relevant])})
    return stats


def supervision_rows(rows: list[dict], entries: dict) -> tuple[list, dict]:
    source = [row for row in rows if row["corpus"] == 50 and row["configuration"] == PRIMARY]
    items = []
    for (qid,), records in cells(source, ("question_id",)):
        result = routing_supervision(entries[qid], {row["strategy"]: row for row in records})
        if result is not None:
            items.append(result)
    summary = {}
    for label in ("train", "validation", "combined"):
        selected = [item for item in items if label in (item["partition"], "combined")]
        objectives = {}
        for name in ("reciprocal_rank", "complete_evidence", "quality_first", "quality_cost_utility"):
            values = [item["objectives"][name] for item in selected]
            objectives[name] = {"labels": dict(Counter(row["label"] or "unlabeled_all_miss" for row in values)),
                                "tied_count": sum(row["tied"] for row in values)}
        summary[label] = {"count": len(selected), "all_strategy_miss": sum(row["all_strategy_miss"] for row in selected),
                          "objectives": objectives, "mean_utility_regret": {
                              strategy: describe([row["utility_regret"][strategy] for row in selected
                                                  if not row["all_strategy_miss"]])["mean"] for strategy in STRATEGIES}}
    return items, {"schema": "routing-supervision-exploratory-v1", "weights": UTILITY, "splits": summary}


def verified_observations(run: Path, authorization: dict) -> list[dict]:
    plan = read_json(run / "execution-plan.json")
    jobs = [Job(**row) for row in plan["jobs"]]
    state = read_json(run / "checkpoint-state.json")
    if state["plan_fingerprint"] != fingerprint(plan) or any(
        authorization.get(job.question_id) != job.partition for job in jobs
    ):
        raise ValueError("Execution plan includes a held-out query or has a changed fingerprint")
    published = [json.loads(line) for line in (run / "observations.jsonl").read_text(encoding="utf-8").splitlines()]
    with connect_checkpoint(run / "checkpoint.sqlite3", state["plan_fingerprint"]) as checkpoint:
        checked = [checkpoint.get(job) for job in jobs]
        if checked != published or checkpoint.count() != state["planned"] or any(item is None for item in checked):
            raise ValueError("Observation export diverges from the checkpoint")
    if len(jobs) != len({row["job_id"] for row in published}):
        raise ValueError("Observation IDs are not unique")
    return published


def publish(project: Path, release: Path, run: Path) -> None:
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        raise ValueError("Experiment is already sealed")
    if not (run / "protected-verification.json").exists():
        raise ValueError("Record final protected-inventory verification before publishing")
    dataset = read_json(run / "dataset-population.json")
    split = read_json(run / "exploratory-split.json")
    scope = read_json(run / "query-scope.json")
    allowed = permitted_ids(split, dataset["selected"])
    observations = verified_observations(run, allowed)
    entries = read_json(workspace(release) / "inputs/catalog.json")["entries"]
    base, indexes = index_inputs(release)
    _, _, chunks = load_extraction(release)
    calibration = read_json(workspace(release) / "inputs/calibration.json")
    candidate_calibration_ids = {row["question_id"] for row in calibration["records"]}
    rebuilt_split = split_proposal(entries, chunks, candidate_calibration_ids, dataset["selected"])
    if rebuilt_split != split:
        raise ValueError("Exploratory plan does not reproduce from the protected evidence connections")
    corpus_members = {size: {chunk.chunk_id for chunk in chunks if chunk.document_id in indexes[size]["document_ids"]}
                      for size in CORPORA}
    expected_versions = {row["question_id"]: row["question_version"] for row in dataset["selected"]["members"]}
    index_hashes = {size: file_sha256(base / f"corpus-{size}/index-manifest.json") for size in CORPORA}
    for observation in observations:
        job = observation["job"]
        size, qid = job["corpus"], job["question_id"]
        if (expected_versions[qid] != job["question_version"] or entries[qid]["question_version"] != expected_versions[qid]
                or observation["index_manifest_sha256"] != index_hashes[size]
                or observation["corpus_fingerprint"] != indexes[size]["corpus_fingerprint"]
                or any(hit["chunk_id"] not in corpus_members[size] for hit in observation["ranked"])):
            raise ValueError("Observation versions or corpus membership do not match sealed sources")
    rankings = [item for item in observations if item["job"]["purpose"] == "ranking"]
    rows = [metric_row(item, entries[item["job"]["question_id"]], corpus_members[item["job"]["corpus"]])
            for item in rankings]
    common_ids = set(scope["common"]["question_ids"])
    common = [row for row in rows if row["question_id"] in common_ids]
    timing = timing_outputs(observations)
    aggregate_rows = aggregate(rows) + aggregate(rows, (*CELL, "partition"))
    breakdown = []
    for axis in AXES:
        for row in aggregate(rows, (*CELL, axis)):
            level = row.pop(axis)
            breakdown.append({**row, "axis": axis, "level": level})
    descriptive = []
    for keys, items in cells([row for row in rows if row["evaluation_status"] != "scored"],
                             (*CELL, "answerability", "evaluation_status")):
        descriptive.append({**dict(zip((*CELL, "answerability", "evaluation_status"), keys, strict=True)),
                            "n": len(items), "empty_results": sum(item["empty_result"] for item in items),
                            "mean_retrieved": mean(item["retrieved_count"] for item in items),
                            "known_canonical_hits": sum(item.get("descriptive", {}).get("known_canonical_hits", 0)
                                                        for item in items)})
    supervision, labels = supervision_rows(rows, entries)
    files = load_bm25(base / "corpus-50" / BM25_FILE)
    review_pool = review_contexts(observations, entries, {doc.metadata["chunk_id"]: doc for doc in files.documents},
                                  {(row["question_id"], row["strategy"]): row for row in rows
                                   if row["configuration"] == PRIMARY and row["corpus"] == 50})
    sample, sample_info = sample_review(review_pool)
    json_lines(run / "per-query-metrics.jsonl", rows)
    json_lines(run / "routing-supervision.jsonl", supervision)
    json_lines(run / "timing-observations.jsonl", [item for item in observations if item["job"]["purpose"] != "ranking"])
    json_lines(run / "errors.jsonl", [item for item in observations if item["error"] is not None])
    json_lines(run / "human-context-pool.jsonl", review_pool)
    packets = []
    for row in sample:
        passages = json.loads(row["representative_payload"])
        packets.append({**{k: row[k] for k in (
            "context_id", "context_schema", "question_id", "question_version", "query", "supplied_ids",
            "representative_payload_sha256")},
            "passages": [{key: passage[key] for key in ("evidence_id", "source", "text")} for passage in passages]})
    json_lines(run / "human-review-packets.jsonl", packets)
    atomic_json(run / "human-review-sampling.json", {**sample_info, "selected": [
        {k: row[k] for k in ("context_id", "inclusion_probability", "priority", "representative_draw",
                            "supplemental_draw")} for row in sample]})
    review_columns = ("context_id", "context_schema", "question_id", "question_version")
    write_table(run / "human-review-blank.csv", [{key: row[key] for key in review_columns} for row in sample],
                [*review_columns, "reviewer_id", "reviewed_at", "duration_minutes", "sufficiency",
                 "supporting_ids", "unresolved_requirements", "contradictory_ids", "rationale"])
    atomic_bytes(run / "human-review-protocol.md", REVIEW_PROTOCOL.encode())
    write_table(run / "aggregate-metrics.csv", aggregate_rows)
    write_table(run / "breakdowns.csv", breakdown)
    write_table(run / "answerability-descriptive.csv", descriptive)
    write_table(run / "corpus-scalability.csv", aggregate(common))
    write_table(run / "timing-summary.csv", timing)
    atomic_json(run / "paired-analysis.json", paired_outputs(rows, common_ids, split))
    atomic_json(run / "routing-supervision-summary.json", labels)
    summary = summary_report(split, scope, rows, aggregate_rows, aggregate(common), timing, labels, sample_info,
                             observations)
    atomic_bytes(run / "summary.md", summary.encode())
    sources = ("exploratory_report.py", "exploratory_metrics.py", "context_review.py")
    atomic_json(run / "run-manifest.json", {
        "schema": "phase4d-exploratory-run-v1", "run_id": run.name, "status": "complete", "mode": "exploratory",
        "finished_utc": utc_timestamp(), "human_validated_findings": False, "git": run_git(project),
        "population_fingerprint": dataset["selected"]["fingerprint"], "split_fingerprint": split["fingerprint"],
        "held_out_jobs": 0, "observations": len(observations), "ranking_observations": len(rows),
        "retrieval_failures": sum(bool(row["error"]) for row in observations), "timing_protocol": "collection-configuration.json",
        "analysis_code_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in sources},
    })
    seal(run)
    print(f"Sealed {len(check_seal(run))} files in {run}", flush=True)


REVIEW_PROTOCOL = """# Future human evidence-sufficiency review

Use human-review-packets.jsonl and the blank CSV. Record the same question version and context ID.
Review just the question and passages supplied. Identify every essential requirement. Record
sufficient, insufficient, partially_sufficient or uncertain. Cite only supplied evidence IDs.
Explain what is missing, unresolved or contradictory. Record reviewer pseudonym, UTC timestamp
and active minutes. Do not answer from external sources. Keep annotation errors separate from
uncertainty. Obtain independent judgments and adjudicate disagreements when resources permit.

The reviewer packets omit strategy, automatic scores of annotation coverage, and sampling stratum.
The ordered passages define a semantic review unit. Identical ordered question-version/ID
sequences are reviewed once, with variant payload checksums retained in the separate audit pool.
The sampling file records a representative uniform draw and independent stratified supplemental
draws favoring disagreements, unresolved evidence and joint evidence. Overlap is deduplicated.
The union inclusion probability is recorded for each selected item. Leave machine coverage,
absence of annotated support, and eventual human semantic labels as separate variables.
No human judgments are populated. Copy the blank form to a separate workspace before completing it.
"""


def summary_report(split, scope, rows, overall, common, timing, labels, sampling, observations) -> str:
    partitions = ", ".join(f"{value['actual_count']} {name}" for name, value in split["splits"].items())
    lines = ["# Phase 4D exploratory retrieval results", "",
             "AI-assisted, unreviewed candidate evidence. These are exploratory local retrieval results.", "",
             f"Split proposal has {partitions}. Held-out queries were not executed. ",
             f"Smoke covered {len(scope['smoke_ids'])} training questions. The common subset has "
             f"{len(scope['common']['question_ids'])} matched queries across each of the three indexes.", "",
             f"Recorded {len(observations)} jobs including {len(rows)} ranking observations and "
             f"{sum(bool(item['error']) for item in observations)} errors.", "",
             "## Independent top-5 results on the 50-paper index", "",
             "| Strategy | Scored n | Hit@5 | RR@5 | Complete-span group@5 |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for row in overall:
        if (row["corpus"], row["configuration"], row["cutoff"]) == (50, PRIMARY, 5) and "partition" not in row:
            lines.append(f"| {row['strategy']} | {row['n_scored']} | {row['chunk_hit']:.3f} | "
                         f"{row['chunk_mrr']:.3f} | {row['span_complete_group']:.3f} |")
    lines += ["", "## Common fully answerable population", "",
              "| Papers | Strategy | Scored n | RR@5 | Complete-span group@5 |",
              "| ---: | --- | ---: | ---: | ---: |"]
    for row in common:
        if row["configuration"] == PRIMARY and row["cutoff"] == 5:
            lines.append(f"| {row['corpus']} | {row['strategy']} | {row['n_scored']} | {row['chunk_mrr']:.3f} | "
                         f"{row['span_complete_group']:.3f} |")
    lines += ["", "## Live retrieval timing", "",
              "| Population | Papers | Strategy | n | Median ms | Mean ms | p95 ms |",
              "| --- | ---: | --- | ---: | ---: | ---: | ---: |"]
    for row in timing:
        if row["component"] == "retrieval_wall" and row["n"]:
            lines.append(f"| {row['purpose']} | {row['corpus']} | {row['strategy']} | {row['n']} | "
                         f"{row['median']:.3f} | {row['mean']:.3f} | {row['p95']:.3f} |")
    counts = labels["splits"]["combined"]
    lines += ["", "## Routing and future review", "",
              f"Prepared {counts['count']} exploratory routing records with {counts['all_strategy_miss']} "
              "all-strategy misses and no label on those misses.",
              f"The review sample contains {sampling['unique_sample_size']} deduplicated contexts "
              "with blank judgments.", "",
              "Conventional precision and nDCG treat unjudged results as nonrelevant for calculation only. "
              "Partial and provisionally unanswerable drafts appear in a separate descriptive table. "
              "Common-query performance applies only to the subset whose annotated evidence is in all three corpora. "
              "Timing measures live retrieval, including query embedding where used, and omits generation. "
              "No classifier was trained and no held-out outcome informed the run."]
    return "\n".join(lines) + "\n"
