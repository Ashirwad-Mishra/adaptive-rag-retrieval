"""Train the reproduced retrieval-aware tree and time a matched follow-up."""

import argparse
from collections import Counter
from dataclasses import asdict
from math import isclose
from pathlib import Path
import platform
from random import Random
from shutil import copyfile
from uuid import uuid4

import joblib

from app.adaptive.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION
from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_report import json_lines
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4d import run_git
from app.evaluation.retrieval_aware_comparator import (
    RetrievalAwareComparator, ScoredBackends, feature_pass, first_pass_payload, fit_original,
    historical_label, validate_original_calls,
)
from app.evaluation.router_live import check_backend_counts, controls, load_models
from app.evaluation.router_training_data import PRIMARY, guarded_partition, ingest, population_manifest
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K, RETRIEVAL_K, RRF_CONSTANT

PARENT = "2026-12-06T072703701791+0000-b3971935c9"
ORDER_SEED = 42061
NEW_METHODS = ("query_only_tree", "query_only_rr_ridge", "query_only_cost_aware")
HISTORICAL = "original_retrieval_aware"
FIXED = ("fixed_dense", "fixed_bm25", "fixed_hybrid")


def chosen_models(parent: Path, models: dict) -> dict:
    allowed_tree = sorted(name for name, row in models.items()
                          if row["family"] == "decision_tree" and row["objective"] == "reciprocal_rank")
    return {"query_only_tree": max(allowed_tree, key=lambda name: models[name]["cv_key"]),
            "query_only_rr_ridge": next(name for name, row in models.items() if row["family"] == "ridge_quality"),
            "query_only_cost_aware": read_json(parent / "live-selection.json")["quality_cost_utility_classifier"]}


def make_backends(engine, embedder) -> ScoredBackends:
    def search(query: str, k: int, fields: list):
        vector = embedder.embed_query(query)
        return engine.collection.query(query_embeddings=[vector], n_results=k, include=fields)

    def dense_scores(query: str, *, k: int):
        result = search(query, k, ["distances"])
        return [(engine.documents[key], score) for key, score in
                zip(result["ids"][0], result["distances"][0], strict=True)]

    def dense(query: str, *, k: int):
        return [engine.documents[key] for key in search(query, k, [])["ids"][0]]

    return ScoredBackends(dense_scores, dense, engine.bm25.retrieve, engine.hybrid.fuse)


def saved_rankings(inputs) -> dict:
    return {(obs["job"]["question_id"], obs["job"]["strategy"]): obs["ranked"] for obs in inputs.observations
            if obs["job"]["corpus"] == 50 and obs["job"]["purpose"] == "ranking"
            and obs["job"]["configuration"] == PRIMARY}


def compare_features(qid: str, payload: dict, saved: dict) -> None:
    for method, name in (("dense", "raw_l2_distance"), ("bm25", "raw_bm25_score")):
        ranks = saved[qid, method]
        current = payload[method]
        if [row["chunk_id"] for row in current] != [row["chunk_id"] for row in ranks] or any(
            not isclose(row[name], old["score"], rel_tol=1e-7, abs_tol=1e-8)
            for row, old in zip(current, ranks, strict=True)
        ):
            raise ValueError("Raw first-pass rankings or scores diverged from the matched Phase 4D inputs")


def attach_query(inputs, qid: str, phase: str) -> dict:
    guarded_partition(qid, phase, inputs.phases)
    return {"question_id": qid, "question_version": inputs.entries[qid]["question_version"], "partition": phase}


def execute(project: Path, run: Path) -> None:
    inputs = ingest(project)
    parent = project / "data/experiments/phase4e" / PARENT
    check_seal(parent)
    release = project / "data/benchmarks/academic-multidomain-v1"
    source_models = read_json(parent / "model-descriptors.json")
    selection = chosen_models(parent, source_models)
    source_declaration = read_json(parent / "model-selection-protocol.json")
    training_manifest = population_manifest(inputs, "train")
    query_only = load_models(parent, {name: source_models[name] for name in selection.values()},
                             training_manifest["fingerprint"])
    methods = {**{name: router for name, router in controls().items() if name in FIXED},
               **{alias: query_only[name] for alias, name in selection.items()}}
    declaration = {"schema": "phase4f1-declaration-v1", "matched_ids": source_declaration["live_matched_ids"],
                   "warmup_ids": source_declaration["warmup_ids"], "threads": source_declaration["live_threads"],
                   "repetitions": source_declaration["live_repetitions"], "new_order_seed": ORDER_SEED,
                   "phase4e_parent_seal_sha256": file_sha256(parent / "SHA256SUMS.txt"),
                   "phase4d_parent_seal_sha256": inputs.parent_seal, "phase4e_model_ids": selection,
                   "study_type": "Follow-up motivated by the reciprocal-rank ridge's observed Phase 4E validation.",
                   "heldout_policy": "Exclude all 49 held-out questions.",
                   "oracle": "Saved-ranking reciprocal-rank oracle; no executable live timing or backend calls."}
    atomic_json(run / "follow-up-protocol.json", declaration)
    atomic_json(run / "training-population.json", training_manifest)
    atomic_json(run / "validation-population.json", population_manifest(inputs, "validation"))
    model_dir = run / "models"
    model_dir.mkdir()
    descriptors = {}
    for alias, name in selection.items():
        source = parent / source_models[name]["model_path"]
        path = model_dir / (alias + ".joblib")
        copyfile(source, path)
        digest = file_sha256(path)
        if digest != source_models[name]["sha256"]:
            raise ValueError("Phase 4E model copy differs")
        descriptors[alias] = {"source_id": name, "source_path": source.relative_to(project).as_posix(),
                              "path": path.relative_to(run).as_posix(), "sha256": digest,
                              "descriptor": methods[alias].descriptor()}

    offline_environment()
    import torch
    torch.set_num_threads(declaration["threads"])
    model, config, _, model_init = local_embedder()
    base = release / "indexes/retrieval-minilm-v1"
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    differing = sorted(key for key in archived if archived[key] != config[key])
    if set(differing) - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Cached model does not match the archived index")
    index = base / "corpus-50"
    index_manifest = read_json(index / "index-manifest.json")
    saved = saved_rankings(inputs)
    first_pass, original_validation, measured = [], [], []
    with open_index(index, model, index_manifest) as (engine, index_init):
        wrapped = make_backends(engine, model)
        for row in inputs.records("train"):
            qid = row["question_id"]
            metadata = attach_query(inputs, qid, "train")
            query = inputs.entries[qid]["record"]["question"]
            result = feature_pass(query, wrapped)
            raw = first_pass_payload(result["dense"], result["bm25"])
            compare_features(qid, raw, saved)
            rankings = {key: inputs.metrics[qid, PRIMARY, key] for key in ("dense", "bm25", "hybrid")}
            first_pass.append({**metadata, "features": result["features"], "score_lists": raw,
                               "dense_calls": 1, "bm25_calls": 1, "historical_label": historical_label(rankings),
                               "all_strategy_miss_phase4d": row["all_strategy_miss"]})
        tree = fit_original(inputs, first_pass)
        path = model_dir / (HISTORICAL + ".joblib")
        joblib.dump(tree, path, compress=3)
        restored = joblib.load(path)
        if any(restored.predict_one(row["features"]) != tree.predict_one(row["features"]) for row in first_pass):
            raise ValueError("Serialized original router differs")
        descriptors[HISTORICAL] = {"path": path.relative_to(run).as_posix(), "sha256": file_sha256(path),
                                   "feature_schema_version": FEATURE_SCHEMA_VERSION, "feature_names": FEATURE_NAMES,
                                   "model": "DecisionTreeClassifier", "max_depth": tree.max_depth,
                                   "random_state": tree.random_state, "training_population": len(first_pass),
                                   "label_counts": dict(Counter(row["historical_label"] for row in first_pass)),
                                   "training_population_fingerprint": training_manifest["fingerprint"]}
        initial = RetrievalAwareComparator(wrapped, restored)
        for row in inputs.records("validation"):
            qid = row["question_id"]
            result = initial.run(inputs.entries[qid]["record"]["question"])
            validate_original_calls(result["strategy"], result["operations"])
            compare_features(qid, result["score_lists"], saved)
            check_rank(qid, result, saved)
            original_validation.append({**attach_query(inputs, qid, "validation"), **result})
        runtime = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        runners = {name: QueryRoutedRetrieval(router, runtime) for name, router in methods.items()}
        measured = time_population(inputs, declaration, runners, initial, saved)
    json_lines(run / "original-training-features.jsonl", first_pass)
    json_lines(run / "original-validation-executions.jsonl", original_validation)
    json_lines(run / "live-observations.jsonl", measured)
    atomic_json(run / "model-descriptors.json", descriptors)
    atomic_json(run / "environment.json", {"python": platform.python_version(), "os": platform.platform(),
                "hardware": {**hardware_info(), "cuda_available": torch.cuda.is_available()},
                "dependencies": installed_versions(), "git": run_git(project),
                "model_configuration": config, "differences_from_index_configuration": differing,
                "model_initialization_seconds": model_init, "index_initialization_ns": index_init,
                "index_manifest_sha256": file_sha256(index / "index-manifest.json"),
                "corpus_fingerprint": index_manifest["corpus_fingerprint"],
                "retrieval_depths": [RETRIEVAL_K, HYBRID_DENSE_K, HYBRID_BM25_K],
                "rrf_constant": RRF_CONSTANT, "script_sha256": {
                    name: file_sha256(Path(__file__).with_name(name)) for name in
                    ("phase4f1.py", "retrieval_aware_comparator.py")}})
    print(f"Trained on {len(first_pass)} rows, verified {len(original_validation)} validation executions, "
          f"recorded {sum(row['repetition'] >= 0 for row in measured)} matched timings", flush=True)


def check_rank(qid: str, result: dict, saved: dict) -> None:
    reference = [hit["chunk_id"] for hit in saved[qid, result["strategy"]]]
    if result["ranked_chunk_ids"] != reference or len(reference) != RETRIEVAL_K:
        raise ValueError("Live ranking differs from the independent saved ranking used for comparison")


def time_population(inputs, declaration: dict, runners: dict, original, saved: dict) -> list:
    rng = Random(ORDER_SEED)
    measured = []
    for repetition in range(-1, declaration["repetitions"]):
        identifiers = list(declaration["warmup_ids"] if repetition == -1 else declaration["matched_ids"])
        rng.shuffle(identifiers)
        for qid in identifiers:
            phase = inputs.phases.get(qid)
            metadata = attach_query(inputs, qid, phase)
            if repetition == -1 and phase != "train":
                raise ValueError("Warmup must use training")
            query = inputs.entries[qid]["record"]["question"]
            order = sorted((*runners, HISTORICAL))
            rng.shuffle(order)
            for name in order:
                if name == HISTORICAL:
                    execution = original.run(query)
                    validate_original_calls(execution["strategy"], execution["operations"])
                else:
                    result = runners[name].run(query, k=RETRIEVAL_K)
                    accounting = result.initial_accounting
                    action = result.evidence.strategy.value
                    check_backend_counts(action, accounting.dense_calls, accounting.bm25_calls)
                    execution = {"strategy": action, "dense_calls": accounting.dense_calls,
                                 "bm25_calls": accounting.bm25_calls, "timings_ns": asdict(result.timings),
                                 "ranked_chunk_ids": [hit.document.metadata["chunk_id"] for hit in result.evidence.items],
                                 "operations": [asdict(op) for op in accounting.operations]}
                check_rank(qid, execution, saved)
                measured.append({**metadata, "model": name, "repetition": repetition, **execution})
    return measured


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("execute", "publish"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    project = Path.cwd()
    root = project / "data/experiments/phase4f1"
    if args.command == "execute" and args.run is None:
        label = utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10]
        run = root / label
        run.mkdir(parents=True)
    elif args.command == "publish" and args.run is not None:
        run = args.run.resolve()
        if run.parent != root.resolve() or not run.is_dir():
            parser.error("Select an existing Phase 4F.1 run")
    else:
        parser.error("execute creates a run; publish requires --run")
    print(f"Run: {run}", flush=True)
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        raise ValueError("Run is already sealed")
    if args.command == "execute":
        execute(project, run)
    else:
        from app.evaluation.phase4f1_report import publish
        publish(project, run)


if __name__ == "__main__":
    main()
