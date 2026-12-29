"""Bounded QASPER training-only smoke, with no held-out evaluation."""

import argparse
from collections import Counter
from contextlib import ExitStack, closing
from dataclasses import asdict
import json
import os
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from app.adaptive.query_features import preprocess_query
from app.benchmark_data.embeddings_local import local_embedder
from app.benchmark_data.retrieval_indexes import persistent_chroma
from app.research2_benchmarks.datasets import records
from app.research2_benchmarks.integrity import digest as file_digest
from app.research2_benchmarks.retrieval import Engine, training_request
from app.research2_benchmarks.smoke import ScopedChroma
from app.research2_benchmarks.windows_memory import physical_memory, process_memory

from .budget import DIRECT, FOLLOWUPS, BlockBudget, Execution
from .policy import FEATURES, QUERY_FEATURES, Example, Settings, initialize, query_features, raw_features
from .run import digest, run
from .simulation import FeedbackConfig, Reward, evaluate, key, workload

METHODS = ("fixed-dense", "fixed-bm25", "fixed-hybrid", "query-ridge", "frozen",
           "linucb", "discounted-linucb", "proposed")
SEED = 31


def sample():
    length = lambda row: len(preprocess_query(row.query).tokens)
    train = []
    papers = set()
    with closing(records("qasper", "train")) as source:
        for row in source:
            if row.answerability == "answerable" and row.evidence_groups and row.source_document_id not in papers:
                train.append(row)
                papers.add(row.source_document_id)
            if len(train) >= 100:
                break
    train.sort(key=lambda r: (length(r), key(SEED, "length-tie", r.id)))
    low, high = train[:50], train[50:]
    low.sort(key=lambda r: key(SEED, "pool", r.id))
    high.sort(key=lambda r: key(SEED, "pool", r.id))
    fit = low[:2] + high[:2]
    selected = {row.id: row for row in low[2:8] + high[2:8]}
    order = workload([(row.id, flag) for flag, group in ((False, low[2:8]), (True, high[2:8]))
                      for row in group], "combined", SEED)
    return fit, selected, order


def initializers(fit, make_engine, count_tokens, reward):
    shared, direct, receipts = [], [], []
    for row in fit:
        request = training_request(row, "qasper-document")
        engine, _ = make_engine(request)
        for action in (*FOLLOWUPS, *DIRECT):
            probe_mode = action in FOLLOWUPS
            block = BlockBudget.begin(1, 1, 2)
            exe = Execution(request, engine, block, count_tokens, direct=not probe_mode)
            if probe_mode:
                exe.start_probe()
                features = raw_features(row.query, exe.probe, exe.probe_scores, block,
                                        {"bm25": 0.3, "dense": 1.0})
            else:
                features = query_features(row.query)
            receipt = exe.finish(action)
            if receipt.errors or receipt.violations:
                raise RuntimeError(f"Initialization retrieval failed for {row.id}/{action}")
            probe = tuple(doc.metadata["chunk_id"] for doc in exe.probe or ())
            score = evaluate(row.evidence_groups, receipt.ranked_ids, receipt.packed_ids,
                             probe, len(receipt.calls)-1, reward)
            target = score["reward"] if probe_mode else score["rr5"]
            batch = shared if probe_mode else direct
            batch.append(Example("train", action, features, target))
            receipts.append(dict(item=row.id, action=action, target=target, receipt=receipt.trace()))
    return (initialize(shared, tuple(FOLLOWUPS), len(FEATURES)),
            initialize(direct, tuple(DIRECT), len(QUERY_FEATURES), ridge=10, prior=0.0, free_intercept=True),
            receipts)


def summarize(traces):
    metrics = [t["metrics"] for t in traces]
    receipts = [t["retrieval"] for t in traces]
    calls = [c for r in receipts for c in r["calls"]]
    n = len(traces)
    increments = [m["incremental_complete_offline"] for m in metrics
                  if m["incremental_complete_offline"] is not None]
    return dict(queries=n, actions=dict(Counter(t["action"] for t in traces)),
                complete=sum(m["complete"] for m in metrics),
                mean_partial=sum(m["partial"] for m in metrics)/n,
                mean_rr5=sum(m["rr5"] for m in metrics)/n,
                recovered=sum(v > 0 for v in increments), damaged=sum(v < 0 for v in increments),
                starts=len(calls), successes=sum(c["ok"] for c in calls),
                returned_rows=sum(c["rows"] for c in calls),
                packed_tokens=sum(r["packed_tokens"] for r in receipts),
                max_packed_tokens=max(r["packed_tokens"] for r in receipts),
                median_initial_ms=median(r["elapsed_ns"] for r in receipts)/1e6,
                scope_index_reuse=sum(t["scope_index_reused"] for t in traces),
                probe_reuses=sum(r["probe_reuses"] for r in receipts),
                feedback_updates=sum(d["applied"] for t in traces for d in t["delivered"]),
                feedback=dict(Counter(t["feedback_status"] for t in traces)),
                right_censored=sum(t["feedback_due"] is not None and t["feedback_due"] > n for t in traces),
                failed_calls=sum(not c["ok"] for c in calls),
                violations=sum(len(r["violations"]) for r in receipts))


def smoke(output):
    start = perf_counter()
    memory = physical_memory()
    if memory.available < 2*1024**3:
        raise RuntimeError("Smoke requires 2 GiB free RAM")
    output.mkdir(exist_ok=False)
    embedder, configuration, _, load_time = local_embedder()
    tokenizer = embedder._client.tokenizer
    fit, rows, ordered = sample()
    feedback = FeedbackConfig(0, 3, 0.75, 0.10)
    reward = Reward()

    def count(text):
        return len(tokenizer.encode(text, add_special_tokens=True, truncation=False, verbose=False))

    engines = {}
    with TemporaryDirectory(prefix="index-", dir=output) as scratch, ExitStack() as stack:
        def engine_for(request):
            return engines[(request.scope, request.scope_id)], True

        build_start = perf_counter()
        for row in [*fit, *rows.values()]:
            request = training_request(row, "qasper-document")
            folder = Path(scratch) / str(len(engines))
            folder.mkdir()
            client = stack.enter_context(persistent_chroma(folder / "chroma", folder))
            engine = Engine(request, lambda documents: ScopedChroma(client, documents, embedder))
            engine.dense = ScopedChroma(client, engine.documents, embedder)
            engines[engine.scope_key] = engine
        setup_s = perf_counter() - build_start
        shared, direct, prior_rows = initializers(fit, engine_for, count, reward)
        provenance = dict(corpus_release=file_digest(Path("docs/research-2/phase-2/benchmark-release-v1.json")),
                          model=configuration, initial_examples=digest(prior_rows),
                          code={p.name: file_digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))})
        (output / "training-initialization.json").write_text(
            json.dumps(dict(shared=asdict(shared), direct=asdict(direct), receipts=prior_rows), indent=2),
            encoding="utf-8")
        result = {}
        for name in METHODS:
            settings = Settings(name, gamma=0.90, alpha=0.18, epsilon=0.08)
            config = dict(rows=rows, ordered=ordered, settings=settings,
                          initial=direct if settings.direct else shared, feedback=feedback, reward=reward,
                          seed=SEED, scenario="combined", block_size=12, optional=6,
                          make_engine=engine_for, count_tokens=count, checkpoint=output/f"{name}.sqlite3",
                          provenance=provenance)
            if name == "proposed":
                assert len(run(**config, stop_after=6)) == 6
            started = perf_counter()
            traces = run(**config)
            if len(traces) != len(ordered):
                raise RuntimeError("Incomplete smoke journal")
            result[name] = summarize(traces)
            result[name]["final_invocation_seconds"] = perf_counter() - started
            (output/f"{name}-trace.json").write_text(json.dumps(traces, indent=2), encoding="utf-8")
    if any(row["violations"] or row["failed_calls"] for row in result.values()):
        raise RuntimeError("Smoke produced backend failures or budget violations")
    if not result["proposed"]["feedback_updates"] or result["frozen"]["feedback_updates"]:
        raise RuntimeError("Proposed/frozen feedback isolation check failed")
    manifest = dict(seed=SEED, scenario="combined", provenance=provenance, fit_papers=len(fit),
                    stream_papers=len(rows), order=ordered, feedback=asdict(feedback),
                    reward=asdict(reward), methods=result, elapsed_s=perf_counter()-start,
                    index_setup_s=setup_s, model_load_s=load_time, physical_ram_bytes=memory.total,
                    available_start_bytes=memory.available, peak_working_set_bytes=process_memory().peak,
                    omp_threads=os.environ.get("OMP_NUM_THREADS"), resumed_after_round=6)
    (output/"summary.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Completed {len(METHODS)*len(ordered)} training-only arrivals in {manifest['elapsed_s']:.1f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    smoke(parser.parse_args().output)
