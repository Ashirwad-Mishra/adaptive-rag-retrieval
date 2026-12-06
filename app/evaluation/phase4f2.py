"""Execute the authorized Phase 4F.2 retrieval-only study and publish a sealed run."""

import argparse
from dataclasses import asdict
from pathlib import Path
import platform
from random import Random
from uuid import uuid4

from app.benchmark_data.acquisition import atomic_json
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.escalation_study_runtime import BackendRecorder, BlockedGenerator, RetrievalOnlyPipeline, StudyLadder
from app.evaluation.exploratory_report import json_lines
from app.evaluation.local_retrieval import STRATEGIES, Job, open_index
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f1 import make_backends, saved_rankings
from app.evaluation.phase4f1b import parents
from app.evaluation.router_live import controls, load_models
from app.evaluation.router_training_data import PRIMARY, guarded_partition, ingest, population_manifest
from app.evaluation.run_manifest import hardware_info, installed_versions, utc_timestamp
from app.rag.adaptive_pipeline import PipelineConfig
from app.rag.escalation import NoEscalation
from app.rag.query_routed import QueryRoutedRetrieval, RetrievalBackends
from app.rag.sufficiency import AlwaysInsufficient, AlwaysSufficient, LexicalHeuristic
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K

PREVIOUS = "2026-12-06T075938443230+0000-8b3787ff94"
POLICY_SEED = 42091
DENSE_TIMING_SEED = 42092
DENSE_REPETITIONS = 5
THREADS = 2
POLICIES = ("fixed_dense_k5", "fixed_bm25_k5", "fixed_hybrid_k5", "ridge_no_escalation",
            "ridge_lexical_assessment_only", "ridge_unconditional", "ridge_lexical_guided")


def dense_targets(inputs) -> list[str]:
    selected = [row["question_id"] for row in inputs.records("train", informative_only=True)
                if row["objectives"]["quality_cost_utility"]["preferred_strategies"] == ["dense"]]
    if len(selected) != 21:
        raise ValueError("Dense opportunity cohort differs from the prior sealed population")
    return selected


def read_plan(project, inputs, f1, e):
    parent = project / "data/experiments/phase4f1b" / PREVIOUS
    check_seal(parent)
    verified = read_json(parent / "run-manifest.json")
    if verified["phase4f1_seal_sha256"] != file_sha256(f1 / "SHA256SUMS.txt"):
        raise ValueError("Phase 4F.1B lineage mismatch")
    target_ids = dense_targets(inputs)
    previous_scope = read_json(e / "model-selection-protocol.json")
    warm = previous_scope["warmup_ids"]
    for qid in target_ids + warm:
        guarded_partition(qid, "train", inputs.phases)
    ridge_id = read_json(f1 / "model-descriptors.json")["query_only_rr_ridge"]["source_id"]
    return {"schema": "phase4f2-local-evaluation-v1", "policies": POLICIES,
            "ridge_model_id": ridge_id, "parent_f1b_seal": file_sha256(parent / "SHA256SUMS.txt"),
            "parent_f1_seal": file_sha256(f1 / "SHA256SUMS.txt"), "parent_e_seal": file_sha256(e / "SHA256SUMS.txt"),
            "parent_d_seal": inputs.parent_seal, "review_seal": inputs.workload_seal,
            "phases": {"train": 151, "validation": 50, "heldout": 0},
            "pipeline_config": asdict(PipelineConfig()), "timing_policy_seed": POLICY_SEED,
            "lexical_policy": "Default 0.20 overlap heuristic. Uncertain may make one independent depth-10 search. "
                              "Depth-20 expansion requires insufficient after reassessment.",
            "ladder": "Initial 5, complementary backend at depth 10 (hybrid 10/10 for hybrid-first), "
                      "then independently configured hybrid 20/20 at output depth 20. "
                      "Exact-depth request-cache reuse only; no ranking prefix is substituted for a search.",
            "oracle": "Offline maximum complete group then annotated span fraction, then cheapest earliest "
                      "reachable prefix of the measured unconditional path. No measured oracle latency.",
            "target_qids": target_ids, "warmup_ids": warm, "dense_repetitions": DENSE_REPETITIONS,
            "dense_timing_seed": DENSE_TIMING_SEED, "local_threads": THREADS,
            "ablations": {"fixed": list(POLICIES[:3]), "routing_only": POLICIES[3],
                          "assessment_only": POLICIES[4], "unconditional_escalation": POLICIES[5],
                          "lexical_escalation": POLICIES[6],
                          "bounded_escalation_and_abstention": "Preserved AdaptivePipeline response boundary "
                          "with the same local policy; this study suppresses generation, so no answer or abstention "
                          "quality estimates are computed."}}


def dense_timing(inputs, engine, plan: dict, saved: dict) -> list:
    rng = Random(DENSE_TIMING_SEED)
    output = []
    for repetition in range(-1, plan["dense_repetitions"]):
        qids = list(plan["warmup_ids"] if repetition == -1 else plan["target_qids"])
        rng.shuffle(qids)
        for qid in qids:
            guarded_partition(qid, "train", inputs.phases)
            source = inputs.entries[qid]
            strategies = list(STRATEGIES)
            rng.shuffle(strategies)
            for strategy in strategies:
                job = Job("phase4f2_dense_opportunity", 50, qid, source["question_version"],
                          "train", strategy, PRIMARY, repetition)
                result = engine.execute(job, source["record"]["question"])
                if result["error"] or [row["chunk_id"] for row in result["ranked"]] != [
                    hit["chunk_id"] for hit in saved[qid, strategy]
                ]:
                    raise ValueError("Dense opportunity run changed the ranking or failed")
                output.append({"job": asdict(job), **result})
    return output


def local_rows(inputs, config: dict, backends, ridge) -> list:
    fixed = controls()
    plans = {}
    for i, method in enumerate(STRATEGIES):
        plans[POLICIES[i]] = fixed["fixed_" + method], AlwaysSufficient(), NoEscalation()
    plans[POLICIES[3]] = ridge, AlwaysSufficient(), NoEscalation()
    plans[POLICIES[4]] = ridge, LexicalHeuristic(), NoEscalation()
    plans[POLICIES[5]] = ridge, AlwaysInsufficient(), StudyLadder()
    plans[POLICIES[6]] = ridge, LexicalHeuristic(), StudyLadder(lexical_gate=True)
    rng = Random(POLICY_SEED)
    output = []
    for warmup, identifiers in ((True, list(config["warmup_ids"])), (False, sorted(inputs.phases))):
        rng.shuffle(identifiers)
        for qid in identifiers:
            phase = inputs.phases[qid]
            guarded_partition(qid, phase, inputs.phases)
            entry = inputs.entries[qid]
            keys = list(plans)
            rng.shuffle(keys)
            for key in keys:
                router, assessor, policy = plans[key]
                observer = BackendRecorder(backends)
                runner = RetrievalOnlyPipeline(QueryRoutedRetrieval(router, observer.backends()), assessor,
                                               policy, BlockedGenerator())
                result = runner.run_observed(entry["record"]["question"], observer)
                output.append({"question_id": qid, "question_version": entry["question_version"],
                               "partition": phase, "policy": key, "warmup": warmup, **result})
    return output


def execute(project: Path, run: Path) -> None:
    f1, e = parents(project)
    inputs = ingest(project)
    plan = read_plan(project, inputs, f1, e)
    atomic_json(run / "protocol.json", plan)
    for phase in ("train", "validation"):
        atomic_json(run / f"{phase}-population.json", population_manifest(inputs, phase))
    release = project / "data/benchmarks/academic-multidomain-v1"
    index_base = release / "indexes/retrieval-minilm-v1"
    index = index_base / "corpus-50"
    metadata = read_json(index / "index-manifest.json")
    models = read_json(e / "model-descriptors.json")
    model_id = plan["ridge_model_id"]
    ridge = load_models(e, {model_id: models[model_id]}, population_manifest(inputs, "train")["fingerprint"])[model_id]
    offline_environment()
    import torch
    torch.set_num_threads(THREADS)
    embedder, embed_config, _, init_model = local_embedder()
    archived = read_json(index_base / "embedding-manifest.json")["configuration"]
    differences = sorted(key for key in archived if archived[key] != embed_config[key])
    if set(differences) - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Cached model configuration differs from the archived index")
    wrapped = None
    with open_index(index, embedder, metadata) as (engine, init_index):
        dense_repeats = dense_timing(inputs, engine, plan, saved_rankings(inputs))
        json_lines(run / "dense-repeated-observations.jsonl", dense_repeats)
        print(f"Completed {len(dense_repeats)} Dense opportunity jobs including warmup", flush=True)
        wrapped = make_backends(engine, embedder)
        backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
        local = local_rows(inputs, plan, backends, ridge)
    json_lines(run / "local-policy-traces.jsonl", local)
    atomic_json(run / "execution-environment.json", {
        "hardware": {**hardware_info(), "cuda_available": torch.cuda.is_available()}, "os": platform.platform(),
        "python": platform.python_version(), "dependencies": installed_versions(), "embedding_configuration": embed_config,
        "differences_from_index_configuration": differences, "model_init_seconds": init_model, "index_init_ns": init_index,
        "index_manifest_sha256": file_sha256(index / "index-manifest.json"), "ridge_artifact_sha256": models[model_id]["sha256"],
        "git": run_git(project), "time_scope": "Cold initialization is separate from observed retrieval and policy timings",
        "execution_code_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in (
            "phase4f2.py", "escalation_study_runtime.py")},
    })
    print(f"Recorded {len(local)} local policy runs including warmup", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("execute", "analyze", "seal"))
    parser.add_argument("--run", type=Path)
    args = parser.parse_args()
    root = Path.cwd() / "data/experiments/phase4f2"
    if args.command == "execute" and args.run is None:
        label = utc_timestamp().replace(":", "").replace(".", "") + "-" + uuid4().hex[:10]
        run = root / label
        run.mkdir(parents=True)
    elif args.command != "execute" and args.run is not None:
        run = args.run.resolve()
        if run.parent != root.resolve() or not run.is_dir():
            parser.error("Select a Phase 4F.2 run")
    else:
        parser.error("execute creates a new run; analyze and seal require --run")
    print(f"Run: {run}", flush=True)
    if (run / "SHA256SUMS.txt").exists():
        check_seal(run)
        raise ValueError("Run is already sealed")
    if args.command == "execute":
        execute(Path.cwd(), run)
    else:
        from app.evaluation.escalation_study_report import analyze, finish
        if args.command == "analyze":
            analyze(Path.cwd(), run)
        else:
            finish(Path.cwd(), run)


if __name__ == "__main__":
    main()
