"""Matched live timing of the actual Phase 4A initial retrieval path."""

import argparse
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path
from random import Random

import joblib

from app.adaptive.query_routing import FixedRouter, RuleRouter, Strategy, router_from_descriptor
from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_metrics import describe
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.local_retrieval import open_index
from app.evaluation.router_models import pick_live
from app.evaluation.router_training_data import PRIMARY, guarded_partition, ingest, population_manifest
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K


def check_backend_counts(strategy: str, dense: int, bm25: int) -> None:
    expected = {"dense": (1, 0), "bm25": (0, 1), "hybrid": (1, 1)}
    if (dense, bm25) != expected[strategy]:
        raise ValueError("Observed backend calls do not match the selected action")


def live_timing(inputs, release, routers: dict, declaration: dict) -> tuple[list, list, dict]:
    offline_environment()
    import torch
    torch.set_num_threads(declaration["live_threads"])
    embedding, model, lengths, embedding_init = local_embedder()
    base = release / "indexes/retrieval-minilm-v1"
    index = base / "corpus-50"
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    differences = sorted(key for key in archived if model[key] != archived[key])
    if set(differences) - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Live query embedding configuration changed")
    header = read_json(index / "index-manifest.json")
    earlier = {(obs["job"]["question_id"], obs["job"]["strategy"]): [hit["chunk_id"] for hit in obs["ranked"]]
               for obs in inputs.observations if obs["job"]["purpose"] == "ranking"
               and obs["job"]["configuration"] == PRIMARY and obs["job"]["corpus"] == 50}
    rng = Random(declaration["live_order_seed"])
    measurements = []
    with open_index(index, embedding, header) as (engine, init_ns):
        def dense(query: str, *, k: int):
            vector = embedding.embed_query(query)
            result = engine.collection.query(query_embeddings=[vector], n_results=k, include=[])
            return [engine.documents[qid] for qid in result["ids"][0]]

        backends = RetrievalBackends(dense, engine.bm25.retrieve, engine.hybrid.fuse,
                                     HYBRID_DENSE_K, HYBRID_BM25_K)
        runners = {name: QueryRoutedRetrieval(router, backends) for name, router in routers.items()}
        for repetition in range(-1, declaration["live_repetitions"]):
            identifiers = list(declaration["warmup_ids"] if repetition == -1 else declaration["live_matched_ids"])
            rng.shuffle(identifiers)
            for qid in identifiers:
                partition = inputs.phases.get(qid)
                guarded_partition(qid, partition, inputs.phases)
                if repetition == -1 and partition != "train":
                    raise ValueError("Warmup must use authorized training questions")
                entry = inputs.entries[qid]
                methods = sorted(runners)
                rng.shuffle(methods)
                for name in methods:
                    result = runners[name].run(entry["record"]["question"], k=5)
                    strategy = result.evidence.strategy.value
                    counts = result.initial_accounting
                    check_backend_counts(strategy, counts.dense_calls, counts.bm25_calls)
                    ids = [item.document.metadata["chunk_id"] for item in result.evidence.items]
                    if len(ids) != 5 or len(set(ids)) != len(ids) or not set(ids) <= engine.identifiers:
                        raise ValueError("Unexpected live ranking membership")
                    measurements.append({"question_id": qid, "question_version": entry["question_version"],
                                         "partition": partition, "repetition": repetition, "model": name,
                                         "strategy": strategy, "dense_calls": counts.dense_calls,
                                         "bm25_calls": counts.bm25_calls, "ranked_chunk_ids": ids,
                                         "matches_phase4d": ids == earlier[qid, strategy],
                                         "timings_ns": asdict(result.timings)})
    keys = sorted(inputs.examples)
    tokens = lengths([inputs.entries[qid]["record"]["question"] for qid in keys])
    details = {"schema": "phase4e-live-initial-retrieval-v1", "embedding_model": model,
               "embedding_initialization_seconds": embedding_init, "index_initialization_ns": init_ns,
               "permitted_timing_configuration_differences": differences,
               "query_tokens": dict(zip(keys, tokens, strict=True)),
               "cuda_available": torch.cuda.is_available(), "model_device": model["device"],
               "timing_note": "Initial query-only runtime, including features even for fixed routers. No generation/assessment."}
    return measurements, timing_table(measurements), details


def timing_table(measurements: list[dict]) -> list[dict]:
    summaries = []
    grouped = defaultdict(list)
    for row in measurements:
        if row["repetition"] >= 0:
            for partition in ("combined", row["partition"]):
                grouped[row["model"], partition].append(row)
    for (name, partition), rows in sorted(grouped.items()):
        for key in ("preprocessing_ns", "feature_extraction_ns", "router_inference_ns", "retrieval_ns", "total_ns"):
            summaries.append({"model": name, "population": partition, "component": key, "unit": "ms",
                              "queries": len({row["question_id"] for row in rows}),
                              "dense_calls": sum(row["dense_calls"] for row in rows),
                              "bm25_calls": sum(row["bm25_calls"] for row in rows),
                              **describe([row["timings_ns"][key] / 1e6 for row in rows])})
    return summaries


def load_models(run: Path, descriptors: dict, fingerprint: str) -> dict:
    routers = {}
    for name, record in descriptors.items():
        path = (run / record["model_path"]).resolve()
        if path.parent != (run / "models").resolve() or file_sha256(path) != record["sha256"]:
            raise ValueError("Untrusted or changed model artifact")
        if record["training_population_fingerprint"] != fingerprint or record["descriptor"]["model_id"] != name:
            raise ValueError("Estimator does not match this exploratory training population")
        routers[name] = router_from_descriptor(record["descriptor"], {name: joblib.load(path)})
    return routers


def controls() -> dict:
    return {**{"fixed_" + method.value: FixedRouter(method) for method in Strategy}, "lexical_rule": RuleRouter()}


def run_live_stage(project: Path, run: Path) -> None:
    if (run / "SHA256SUMS.txt").exists() or (run / "live-environment.json").exists():
        raise ValueError("Live timing already exists or the run is sealed")
    inputs = ingest(project)
    descriptors = read_json(run / "model-descriptors.json")
    selected = read_json(run / "live-selection.json")
    if selected != pick_live(descriptors):
        raise ValueError("Live shortlist is inconsistent with the training-only protocol")
    manifest = population_manifest(inputs, "train")
    routers = load_models(run, {name: descriptors[name] for name in sorted(set(selected.values()))},
                          manifest["fingerprint"])
    declaration = read_json(run / "model-selection-protocol.json")
    release = project / "data/benchmarks/academic-multidomain-v1"
    rows, timings, details = live_timing(inputs, release, {**controls(), **routers}, declaration)
    json_lines(run / "live-timing-observations.jsonl", rows)
    write_table(run / "live-timing-summary.csv", timings)
    atomic_json(run / "live-environment.json", details)
    print(f"Recorded {sum(row['repetition'] >= 0 for row in rows)} matched live timings", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    args = parser.parse_args()
    project = Path.cwd()
    path = args.run.resolve()
    if path.parent != (project / "data/experiments/phase4e").resolve() or not path.is_dir():
        parser.error("Select a Phase 4E run")
    run_live_stage(project, path)
