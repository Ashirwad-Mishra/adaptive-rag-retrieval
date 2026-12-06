"""Explicit local bootstrap for a future authorized batch. No transport is activated here."""

from dataclasses import asdict, replace
from pathlib import Path
from time import perf_counter_ns

import joblib

from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.expansion import check_seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.e2e_prepared import (
    ASSESS_PROMPT, ASSESS_TEXT, SYSTEMS, OriginalExecutionFailure, PreparedRunner, Question, RunConfig, prompt_catalog,
)
from app.evaluation.exploratory_report import json_lines
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4f1 import make_backends
from app.evaluation.phase4f1b import parents
from app.evaluation.phase4f2_review import BINDING
from app.evaluation.provider_checkpoint import Budget, Transport, open_checkpoint
from app.evaluation.retrieval_aware_comparator import RetrievalAwareComparator, ScoredBackends
from app.evaluation.router_live import load_models
from app.evaluation.router_training_data import guarded_partition, ingest, population_manifest
from app.rag.evidence_context import json_data
from app.rag.query_routed import RetrievalBackends
from app.rag.sufficiency import assessment_error, parse_assessment
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K


class ObservableOriginal:
    def __init__(self, backends, estimator):
        self.raw = backends
        self.estimator = estimator

    def run(self, query: str):
        operations = []

        def wrap(component, operation):
            def timed(*arguments, k):
                start = perf_counter_ns()
                success = False
                try:
                    result = operation(*arguments, k=k)
                    success = True
                    return result
                finally:
                    operations.append({"component": component, "depth": k, "success": success,
                                       "elapsed_ns": perf_counter_ns() - start})
            return timed

        instrumented = ScoredBackends(wrap("dense", self.raw.dense_scores), wrap("dense", self.raw.dense),
                                      wrap("bm25", self.raw.bm25), wrap("fusion", self.raw.fuse))
        try:
            return RetrievalAwareComparator(instrumented, self.estimator).run(query)
        except Exception as error:
            raise OriginalExecutionFailure(operations) from error


def prepare_registry(inputs, case: dict) -> dict[str, Question]:
    authorized = {}
    for phase, ids in case["question_ids"].items():
        for qid in ids:
            guarded_partition(qid, phase, inputs.phases)
            entry = inputs.entries[qid]
            if qid in authorized or not entry["question_version"]:
                raise ValueError("Duplicated or unbound question")
            authorized[qid] = Question(qid, entry["question_version"], phase, entry["record"]["question"])
    return authorized


def execute_authorized_batch(project: Path, preparation: Path, output: Path, size: str, config: RunConfig,
                             transport: Transport) -> dict:
    """Future opt-in entry point. The caller owns transport configuration and approval."""
    check_seal(preparation)
    root = (project / "data/experiments/future-e2e").resolve()
    location = output.resolve()
    if location.parent != root or location == preparation.resolve():
        raise ValueError("Use a separate direct child of data/experiments/future-e2e")
    inputs = ingest(project)
    case = read_json(preparation / "proposed-experiment-budgets.json")["cases"][size]
    registry = prepare_registry(inputs, case)
    if config.packer != read_json(preparation / "packing-selection-lock.json")["selected_profile"]:
        raise ValueError("Batch packer differs from the preparation lock")
    f1, e = parents(project)
    original_meta = read_json(f1 / "model-descriptors.json")
    e_models = read_json(e / "model-descriptors.json")
    ridge_name = original_meta["query_only_rr_ridge"]["source_id"]
    ridge_sha = e_models[ridge_name]["sha256"]
    ridge = load_models(e, {ridge_name: e_models[ridge_name]},
                        population_manifest(inputs, "train")["fingerprint"])[ridge_name]
    info = original_meta["original_retrieval_aware"]
    model_file = f1 / info["path"]
    if file_sha256(model_file) != info["sha256"]:
        raise ValueError("Original comparator model differs")
    original = joblib.load(model_file)
    release = project / "data/benchmarks/academic-multidomain-v1"
    base = release / "indexes/retrieval-minilm-v1"
    index = base / "corpus-50"
    manifest = read_json(index / "index-manifest.json")
    hashes = {"corpus": manifest["corpus_fingerprint"], "index": file_sha256(index / "index-manifest.json"),
              "ridge": ridge_sha, "original": info["sha256"]}
    identity = fingerprint([file_sha256(preparation / "SHA256SUMS.txt"), size, asdict(config), hashes,
                            prompt_catalog(), list(SYSTEMS)])
    offline_environment()
    import torch
    torch.set_num_threads(2)
    model, loaded, _, _ = local_embedder()
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    if any(loaded[key] != value for key, value in archived.items()
           if key not in {"torch_threads", "torch_interop_threads"}):
        raise ValueError("Local model differs from the pinned index configuration")
    results = []
    location.mkdir(parents=True, exist_ok=True)
    with open_index(index, model, manifest) as (engine, _):
        with open_checkpoint(location / "checkpoint.sqlite3", identity,
                             Budget(**case["attempt_budget"]), transport.adapter_id) as journal:
            wrapped = make_backends(engine, model)
            backends = RetrievalBackends(wrapped.dense, wrapped.bm25, wrapped.fuse, HYBRID_DENSE_K, HYBRID_BM25_K)
            runner = PreparedRunner(registry, config, journal, transport, ridge, backends,
                                    ObservableOriginal(wrapped, original), engine.documents, hashes)
            for question in registry.values():
                for system in SYSTEMS:
                    results.append(runner.run(question, system))
            counters = journal.accounting()
    json_lines(location / "outcomes.jsonl", results)
    return {"jobs": len(results), "study_fingerprint": identity, "provider_accounting": counters}


def structured_workload(contexts, checkpoint, transport, settings):
    """Future transport-injected structured assessment against exact reviewed payloads."""
    rows = []
    for unit in contexts.values():
        meta = unit.packet
        query = meta["query"]
        key = fingerprint(["sealed-sufficiency-workload", meta["context_id"], meta["question_version"],
                           meta["representative_payload_sha256"]])
        prompt = ASSESS_TEXT + "\nQuery JSON: " + json_data(query) + "\nEvidence JSON array: " + unit.context.payload
        reply, trace = checkpoint.call(key, "assessment", 0, prompt, ASSESS_PROMPT, settings, transport)
        try:
            assessment = replace(parse_assessment(reply.text, unit.context), method_version=ASSESS_PROMPT)
        except (TypeError, ValueError):
            assessment = assessment_error("structured", ASSESS_PROMPT, "invalid_assessment_output")
        rows.append({**{field: meta[field] for field in BINDING}, "method_alias": ASSESS_PROMPT, "trace": trace,
                     "assessed_payload_sha256": meta["representative_payload_sha256"], "assessment": asdict(assessment)})
    return rows
