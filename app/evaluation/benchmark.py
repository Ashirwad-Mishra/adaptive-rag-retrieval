"""Controlled retrieval-only benchmark on the preserved 100-question split."""

import argparse
import csv
import json
import os
from collections import Counter
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from app.adaptive.feature_dataset import feature_dataset, load_feature_dataset
from app.adaptive.features import FEATURE_SCHEMA_VERSION, extract_features
from app.adaptive.router import STRATEGIES, DecisionTreeRouter, split_rows
from app.evaluation.analysis import (
    BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED, METHODS, RANDOM_SEEDS, aggregate,
    bootstrap_statistics, majority_strategy, random_expected, random_trials,
    routing_summary,
)
from app.evaluation.evaluate_retrievers import evaluate_rankings
from app.evaluation.metrics import relevance_status, score_ranking
from app.evaluation.reporting import write_report
from app.evaluation.run_manifest import (
    DEFAULT_RUNS_DIR, PROJECT_ROOT, experiment_run, file_hash, write_json,
)
from app.evaluation.timing import (
    ORDER_SEED, RANDOM_TIMING_SEED, REPETITIONS, benchmark_timings,
    summarize_timings, timed_query,
)
from app.retrieval.corpus import EXPERIMENT_COLLECTION_NAME, build_corpus
from app.retrieval.existing_index import collection_metadata, index_files

PROTECTED_DATA = {
    "data/evaluation/adaptive_questions.json",
    "data/evaluation/adaptive_results.json",
    "data/evaluation/candidate_questions.json",
    "data/evaluation/categorized_questions.json",
    "data/evaluation/feature_dataset.json",
    "data/evaluation/questions.json",
    "data/evaluation/results.json",
    "data/evaluation_runs.jsonl",
}
QUESTION_FILE = Path("data/evaluation/adaptive_questions.json")
FEATURE_FILE = Path("data/evaluation/feature_dataset.json")
INDEX_DIR = Path("data/chroma")
DOCUMENT_DIR = Path("data/documents")
FULL_OUTPUTS = {
    "manifest": "manifest.json", "preflight": "preflight.json",
    "results": "adaptive_results.json", "features": "feature_dataset.json",
    "timing": "timing_observations.json", "summary": "summary.md",
    "accuracy_checkpoint": "accuracy_partial.json",
    "timing_checkpoint": "timing_checkpoint.jsonl",
    "query_metrics": "query_metrics.csv", "latency_totals": "timing_observations.csv",
}


def read_json(path: Path) -> dict:
    return json.loads(path.read_bytes())


def verify_artifacts(repository: Path, phase0: Path) -> dict[str, dict[str, str]]:
    source_hashes = read_json(phase0 / "reproducibility-manifest.json")["source_hashes"]
    groups = {"datasets_results_logs": {}, "pdfs": {}, "chroma": {}}
    for filename, record in source_hashes.items():
        if filename in PROTECTED_DATA:
            group = "datasets_results_logs"
        elif filename.startswith("data/documents/"):
            group = "pdfs"
        elif filename.startswith("data/chroma/"):
            group = "chroma"
        else:
            continue
        expected = record["sha256"]
        if (file_hash(repository / filename) != expected
                or file_hash(phase0 / "research" / filename) != expected):
            raise ValueError(f"Protected artifact differs from Phase 0: {filename}")
        groups[group][filename] = expected
    if set(groups["datasets_results_logs"]) != PROTECTED_DATA:
        raise ValueError("Phase 0 manifest is missing protected evaluation files")
    for folder, group, expected_count in (
        (DOCUMENT_DIR, "pdfs", 10), (INDEX_DIR, "chroma", 26),
    ):
        source = repository / folder
        actual = {p.relative_to(repository).as_posix() for p in source.rglob("*")
                  if p.is_file()}
        if actual != set(groups[group]) or len(actual) != expected_count:
            raise ValueError(f"Unexpected file inventory in {folder}")
    return groups


def cached_revision() -> str:
    """Resolve the locally cached model revision without a network request."""
    from huggingface_hub.constants import HF_HUB_CACHE

    cache = Path(HF_HUB_CACHE) / "models--sentence-transformers--all-MiniLM-L6-v2"
    revision = (cache / "refs" / "main").read_text(encoding="utf-8").strip()
    if len(revision) != 40 or any(character not in "0123456789abcdef"
                                  for character in revision):
        raise ValueError("Unexpected local embedding revision")
    snapshot = cache / "snapshots" / revision
    needed = ("model.safetensors", "config.json", "modules.json", "tokenizer.json")
    if any(not (snapshot / name).is_file() for name in needed):
        raise FileNotFoundError("The cached embedding snapshot is incomplete")
    return revision


def verify_dataset(questions: list[dict], rows: list[dict]) -> tuple[list, list]:
    training, testing = split_rows(questions)
    if (len(training), len(testing)) != (65, 35):
        raise ValueError("Expected the preserved 65/35 query split")
    identities = {item["id"]: (item["split"], item["question"]) for item in questions}
    saved = {item["id"]: (item["split"], item["question"]) for item in rows}
    if len(identities) != 100 or len(rows) != 100 or saved != identities:
        raise ValueError("Saved training labels do not align with the original dataset")
    if any(len(question["relevant_chunks"]) != 1 for question in questions):
        raise ValueError("Expected exactly one original gold chunk per query")
    return training, testing


def check_smoke(corpus: dict, training: list[dict], saved_rows: list[dict]) -> dict:
    router = DecisionTreeRouter()
    training_start = perf_counter_ns()
    router.fit(saved_rows, schema_version=FEATURE_SCHEMA_VERSION)
    training_ms = (perf_counter_ns() - training_start) / 1e6
    records = []
    for query in training[:3]:
        rankings = {}
        for method in (*STRATEGIES, "adaptive"):
            ranking = timed_query(corpus, query["question"], method, router,
                                  "dense", "dense")
            hits = ranking["results"]
            if len(hits) != 5 or any(not hit["chunk_id"] for hit in hits):
                raise ValueError(f"Missing ranked chunks from {method}")
            scores = [hit["score"] for hit in hits]
            if method == "dense" and scores != sorted(scores):
                raise ValueError("Dense distances are out of rank order")
            if method in ("bm25", "hybrid") and scores != sorted(scores, reverse=True):
                raise ValueError(f"{method} scores are out of rank order")
            if method == "hybrid" and (len({hit["chunk_id"] for hit in hits}) != 5
                                       or any(score <= 0 for score in scores)):
                raise ValueError("Invalid RRF output")
            rankings[method] = ranking
        dense = corpus["vector_store"].similarity_search_with_score(query["question"], k=5)
        bm25 = corpus["bm25"].retrieve(query["question"], k=5)
        features = extract_features(query["question"], dense, bm25)
        if rankings["adaptive"]["selected"] not in STRATEGIES or len(features) != 22:
            raise ValueError("Router produced invalid smoke output")
        records.append({"query_id": query["id"], "rankings": rankings, "features": features})
    return {"status": "passed", "router_training_ms": training_ms, "queries": records}


def corrected_rows(testing: list[dict], historical_shape: list[dict],
                   majority: str) -> list[dict]:
    current = {row["id"]: row for row in historical_shape}
    evaluated = []
    for question in testing:
        result = current[question["id"]]
        selected = result["adaptive"]["selected_retriever"]
        preferred = result["oracle_label"]
        outcome = {
            "id": question["id"], "category": question["category"],
            "relevance_status": relevance_status(question),
            "gold_chunk_ids": question.get("relevant_chunks"),
            "preferred": preferred, "acceptable": result["acceptable_labels"],
            "selected": selected, "oracle_best_rr": None, "regret": None,
            "rankings": {name: result[name]["sources"] for name in STRATEGIES},
            "metrics": None,
        }
        if outcome["relevance_status"] == "eligible":
            metrics = {
                name: score_ranking(result[name]["sources"], question)
                for name in STRATEGIES
            }
            metrics.update(
                adaptive=metrics[selected], majority=metrics[majority],
                oracle=metrics[preferred], random=random_expected(metrics),
            )
            oracle_rr = max(metrics[name]["rr@5"] for name in STRATEGIES)
            outcome.update(metrics=metrics, oracle_best_rr=oracle_rr,
                           regret=oracle_rr - metrics[selected]["rr@5"])
        evaluated.append(outcome)
    return evaluated


def ranking_comparison(rows: list[dict], history: dict) -> dict:
    previous = {row["id"]: row for row in history["test_results"]}
    differences = []
    counts = {method: 0 for method in (*STRATEGIES, "adaptive")}
    for row in rows:
        old = previous[row["id"]]
        for method in counts:
            current_method = row["selected"] if method == "adaptive" else method
            before = [hit["chunk_id"] for hit in old[method]["sources"]]
            after = [hit["chunk_id"] for hit in row["rankings"][current_method]]
            if before != after:
                counts[method] += 1
                differences.append({
                    "query_id": row["id"], "method": method, "before": before, "after": after,
                    "old_choice": old["adaptive"]["selected_retriever"] if method == "adaptive" else method,
                    "current_choice": current_method,
                    "old_rr": old[method]["mrr"],
                    "current_rr": row["metrics"][method]["rr@5"]
                    if row["metrics"] else None,
                })
    return {
        "rankings_differing": counts,
        "queries_compared": len(rows),
        "adaptive_choices_changed": sum(
            row["selected"] != previous[row["id"]]["adaptive"]["selected_retriever"]
            for row in rows
        ),
        "differences": differences,
        "historical_saved_summary": history["summary"],
    }


def run_analysis(corpus: dict, questions: list[dict], training: list[dict],
                 testing: list[dict], saved_rows: list[dict], history: dict,
                 run_dir: Path) -> dict:
    labels = {row["id"]: row["best_retriever"] for row in saved_rows
              if row["split"] == "train"}
    majority = majority_strategy(list(labels.values()))
    router = DecisionTreeRouter()
    start = perf_counter_ns()
    legacy, features = evaluate_rankings(
        corpus, questions, router=router, training_labels=labels
    )
    accuracy_pass_ms = (perf_counter_ns() - start) / 1e6
    rows = corrected_rows(testing, legacy["test_results"], majority)
    observed_train_changes = [
        {"id": item["id"], "preserved_label": labels[item["id"]],
         "current_preferred": item["oracle_label"]}
        for item in legacy["rows"]
        if item["split"] == "train" and labels[item["id"]] != item["oracle_label"]
    ]
    for row in rows:
        if len(row["gold_chunk_ids"]) == 1:
            for metrics in row["metrics"].values():
                if any(metrics[f"hit@{k}"] != metrics[f"recall@{k}"] for k in (1, 5)):
                    raise AssertionError("Hit and recall differ for a single gold chunk")
    comparison = ranking_comparison(rows, history)
    categories = sorted({row["category"] for row in rows})
    report = {
        "corpus": legacy["corpus"], "router": legacy["router"],
        "run_id": run_dir.name, "train_count": len(training), "test_count": len(testing),
        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "original_training_labels_preserved": len(labels),
        "training_preference_disagreements": observed_train_changes,
        "training_label_distribution": dict(Counter(labels.values())),
        "majority_strategy": majority,
        "legacy_metrics_from_accuracy_pass": legacy["summary"],
        "overall": aggregate(rows),
        "by_category": {
            category: aggregate([row for row in rows if row["category"] == category])
            for category in categories
        },
        "routing": routing_summary(rows), "random_trials": random_trials(rows),
        "statistics": bootstrap_statistics(rows), "historical_comparison": comparison,
        "accuracy_pass_ms_including_router_fit": accuracy_pass_ms,
        "per_query": rows,
        "errors": [row["id"] for row in rows if row["regret"] and row["regret"] > 0],
        "all_strategy_miss_queries": [
            row["id"] for row in rows if row["oracle_best_rr"] == 0
        ],
    }
    write_json(run_dir / "feature_dataset.json", feature_dataset(features))
    write_json(run_dir / "accuracy_partial.json", report)
    with (run_dir / "timing_checkpoint.jsonl").open(
        "x", encoding="utf-8", buffering=1
    ) as checkpoint:
        def record_observation(item: dict) -> None:
            checkpoint.write(json.dumps(item, ensure_ascii=True) + "\n")

        observations, protocol = benchmark_timings(
            corpus, training, testing, router, majority, record_observation
        )
    write_json(run_dir / "timing_observations.json", {"observations": observations})
    report["timing_protocol"] = protocol
    report["latency"] = summarize_timings(observations)
    write_csv(run_dir, rows, observations)
    return report


def write_csv(run_dir: Path, rows: list[dict], timings: list[dict]) -> None:
    with (run_dir / "query_metrics.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        names = list(next(row["metrics"]["dense"] for row in rows if row["metrics"]))
        writer.writerow(["query_id", "category", "method", *names])
        for row in rows:
            if row["metrics"]:
                for method in METHODS:
                    writer.writerow([row["id"], row["category"], method,
                                     *(row["metrics"][method][name] for name in names)])
    with (run_dir / "timing_observations.csv").open("x", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["query_id", "method", "repetition", "order_in_query", "selected",
                         "total_ms", "dense_calls", "bm25_calls", "reused"])
        for row in timings:
            writer.writerow([row["query_id"], row["method"], row["repetition"],
                             row["order_in_query"], row["selected"], row["total_ms"],
                             row["retrieval_calls"]["dense"], row["retrieval_calls"]["bm25"],
                             row["reused_initial_results"]])


def benchmark(phase0: Path, smoke_only: bool, smoke_record: Path | None) -> Path:
    if Path.cwd().resolve() != PROJECT_ROOT:
        raise ValueError("Run from the rag-service repository root")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", ANONYMIZED_TELEMETRY="False")

    protected = verify_artifacts(PROJECT_ROOT, phase0)
    dataset_bytes = QUESTION_FILE.read_bytes()
    questions = json.loads(dataset_bytes)
    saved_rows = load_feature_dataset(FEATURE_FILE)["rows"]
    training, testing = verify_dataset(questions, saved_rows)
    revision = cached_revision()
    if not smoke_only:
        if smoke_record is None:
            raise ValueError("Full benchmark requires a completed --smoke-record")
        smoke = read_json(smoke_record)
        smoke_manifest = read_json(smoke_record.with_name("manifest.json"))
        if (smoke["status"] != "passed" or smoke_manifest["status"] != "completed"
                or smoke["embedding_revision"] != revision
                or smoke["protected_sha256"] != protected):
            raise ValueError("Smoke result does not match these inputs")

    import torch

    outputs = {"manifest": "manifest.json", "preflight": "preflight.json",
               "smoke": "smoke.json"} if smoke_only else FULL_OUTPUTS
    configuration = {
        "mode": "training-query smoke" if smoke_only else "corrected retrieval only",
        "embedding_revision_override": revision, "historical_index_embedding_revision": None,
        "timed_repetitions": REPETITIONS, "timing_order_seed": ORDER_SEED,
        "random_timing_seed": RANDOM_TIMING_SEED, "random_trial_seeds": list(RANDOM_SEEDS),
        "bootstrap_seed": BOOTSTRAP_SEED, "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "torch_threads": torch.get_num_threads(),
        "torch_interop_threads": torch.get_num_interop_threads(),
        "torch_cuda_available": torch.cuda.is_available(),
    }
    provenance = {"protected_sha256": protected}
    with experiment_run(
        dataset=QUESTION_FILE, dataset_bytes=dataset_bytes, corpus=provenance,
        runs_dir=DEFAULT_RUNS_DIR, configuration_overrides=configuration,
        output_names=outputs,
    ) as run_dir:
        print(f"Run directory: {run_dir}", flush=True)
        write_json(run_dir / "preflight.json", configuration)
        start = perf_counter_ns()
        with TemporaryDirectory(prefix="adaptive-rag-index-") as scratch:
            index_copy = Path(scratch)
            for source in index_files(INDEX_DIR):
                target = index_copy / source.relative_to(INDEX_DIR)
                target.parent.mkdir(parents=True, exist_ok=True)
                copy2(source, target)
                if file_hash(target) != protected["chroma"][source.as_posix()]:
                    raise ValueError(f"Disposable index copy changed: {source}")
            copy_ms = (perf_counter_ns() - start) / 1e6
            provenance["chroma"] = collection_metadata(index_copy, EXPERIMENT_COLLECTION_NAME)
            start = perf_counter_ns()
            corpus = build_corpus(persist_directory=str(index_copy), use_existing_index=True,
                                  local_revision=revision)
            initialization_ms = (perf_counter_ns() - start) / 1e6
            try:
                if smoke_only:
                    report = check_smoke(corpus, training, saved_rows)
                else:
                    history = read_json(phase0 / "research/data/evaluation/adaptive_results.json")
                    report = run_analysis(
                        corpus, questions, training, testing, saved_rows, history, run_dir
                    )
            finally:
                corpus["vector_store"]._client.close()
        if verify_artifacts(PROJECT_ROOT, phase0) != protected:
            raise ValueError("Protected inputs changed during the run")
        report.update(embedding_revision=revision, protected_sha256=protected,
                      index_copy_ms=copy_ms, corpus_initialization_ms=initialization_ms)
        if smoke_only:
            write_json(run_dir / "smoke.json", report)
        else:
            report["smoke_record"] = str(smoke_record.resolve())
            write_json(run_dir / "adaptive_results.json", report)
            write_report(run_dir, report)
    return run_dir


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase0", type=Path, required=True)
    parser.add_argument("--smoke-only", action="store_true")
    parser.add_argument("--smoke-record", type=Path)
    args = parser.parse_args()
    benchmark(args.phase0, args.smoke_only, args.smoke_record)


if __name__ == "__main__":
    main()
