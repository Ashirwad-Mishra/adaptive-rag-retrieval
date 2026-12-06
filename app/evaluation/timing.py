"""Sequential retrieval-only timing using independent strategy executions."""

from collections import Counter
from collections.abc import Callable
from random import Random
from statistics import mean, median, stdev
from time import perf_counter_ns

import numpy as np

from app.adaptive.features import extract_features
from app.adaptive.router import STRATEGIES, DecisionTreeRouter
from app.evaluation.evaluate_retrievers import source_payload
from app.research_config import RETRIEVAL_K

REPETITIONS = 5
ORDER_SEED = 9473
RANDOM_TIMING_SEED = 9474
WARMUP_QUERY_COUNT = 3
DEPLOYABLE = (*STRATEGIES, "majority", "random", "adaptive")


def timed_query(
    corpus: dict, query: str, method: str, router: DecisionTreeRouter,
    majority: str, random_strategy: str,
) -> dict:
    """Time one fresh strategy invocation, with only existing adaptive reuse."""
    components = {}
    calls = Counter(dense=0, bm25=0)
    start = perf_counter_ns()

    def measure(name, operation, *args, **kwargs):
        component_start = perf_counter_ns()
        result = operation(*args, **kwargs)
        components[name] = (perf_counter_ns() - component_start) / 1e6
        return result

    def dense_scores(name):
        calls["dense"] += 1
        return measure(name, corpus["vector_store"].similarity_search_with_score,
                       query, k=RETRIEVAL_K)

    def bm25_scores(name):
        calls["bm25"] += 1
        return measure(name, corpus["bm25"].retrieve, query, k=RETRIEVAL_K)

    def hybrid_scores():
        hybrid = corpus["hybrid"]
        calls["dense"] += 1
        dense = measure("hybrid_dense", hybrid.dense_retriever.similarity_search,
                        query, k=hybrid.dense_k)
        calls["bm25"] += 1
        lexical = measure("hybrid_bm25", hybrid.bm25_retriever.retrieve,
                          query, k=hybrid.bm25_k)
        return measure("rrf", hybrid.fuse, dense, lexical, RETRIEVAL_K)

    selected = method
    reused = False
    if method == "adaptive":
        dense_results = dense_scores("initial_dense")
        bm25_results = bm25_scores("initial_bm25")
        features = measure("features", extract_features, query, dense_results, bm25_results)
        selected = measure("prediction", router.predict_one, features)
        if selected in ("dense", "bm25"):
            reuse_start = perf_counter_ns()
            results = dense_results if selected == "dense" else bm25_results
            reused = True
            components["result_reuse"] = (perf_counter_ns() - reuse_start) / 1e6
    elif method in ("majority", "random"):
        selected = measure("prediction", lambda: majority if method == "majority"
                           else random_strategy)

    if not reused:
        if selected == "dense":
            results = dense_scores("dense")
        elif selected == "bm25":
            results = bm25_scores("bm25")
        else:
            results = hybrid_scores()

    def prepare():
        if selected == "dense":
            return [source_payload(doc, score) for doc, score in results]
        return [source_payload(item["document"], item["score"]) for item in results]

    ranking = measure("result_preparation", prepare)
    elapsed = (perf_counter_ns() - start) / 1e6
    return {
        "method": method, "selected": selected, "total_ms": elapsed,
        "components_ms": components, "retrieval_calls": dict(calls),
        "reused_initial_results": reused, "results": ranking,
    }


def benchmark_timings(
    corpus: dict, training: list[dict], testing: list[dict],
    router: DecisionTreeRouter, majority: str,
    record_observation: Callable[[dict], None] | None = None,
) -> tuple[list[dict], dict]:
    order_rng = Random(ORDER_SEED)
    selection_rng = Random(RANDOM_TIMING_SEED)
    warmup_start = perf_counter_ns()
    warmup = training[:WARMUP_QUERY_COUNT]
    for item in warmup:
        for method in DEPLOYABLE:
            timed_query(corpus, item["question"], method, router, majority,
                        selection_rng.choice(STRATEGIES))
    warmup_ms = (perf_counter_ns() - warmup_start) / 1e6

    observations = []
    for repetition in range(1, REPETITIONS + 1):
        indices = list(range(len(testing)))
        order_rng.shuffle(indices)
        for index in indices:
            query = testing[index]
            methods = list(DEPLOYABLE)
            order_rng.shuffle(methods)
            for position, method in enumerate(methods, start=1):
                strategy = selection_rng.choice(STRATEGIES)
                item = timed_query(corpus, query["question"], method, router, majority,
                                   strategy)
                del item["results"]
                item.update(query_id=query["id"], repetition=repetition,
                            order_in_query=position)
                observations.append(item)
                if record_observation is not None:
                    record_observation(item)
        print(f"Timing repetition {repetition}/{REPETITIONS} complete", flush=True)
    return observations, {
        "warmup_ms": warmup_ms, "warmup_query_ids": [row["id"] for row in warmup],
        "warmup_invocations": len(warmup) * len(DEPLOYABLE),
        "repetitions": REPETITIONS, "order_seed": ORDER_SEED,
        "random_timing_seed": RANDOM_TIMING_SEED,
        "cache": (
            "No shared computed rankings between strategies or query executions. "
            "The same warmed model, Chroma/HNSW, and OS caches are used throughout."
        ),
    }


def summarize_timings(observations: list[dict]) -> dict:
    summary = {}
    for method in DEPLOYABLE:
        rows = [row for row in observations if row["method"] == method]
        times = [row["total_ms"] for row in rows]
        if not times:
            continue
        timings = {}
        retrieval_calls = Counter(dense=0, bm25=0)
        for row in rows:
            retrieval_calls.update(row["retrieval_calls"])
            for name, duration in row["components_ms"].items():
                timings.setdefault(name, []).append(duration)
        summary[method] = {
            "n": len(times), "mean_ms": mean(times), "median_ms": median(times),
            "sample_sd_ms": stdev(times) if len(times) > 1 else 0.0,
            "p95_ms": float(np.quantile(times, 0.95)),
            "min_ms": min(times), "max_ms": max(times),
            "retrieval_calls": dict(retrieval_calls),
            "components": {
                name: {"n": len(values), "mean_when_present_ms": mean(values),
                       "mean_per_observation_ms": sum(values) / len(times)}
                for name, values in timings.items()
            },
            "reuse_count": sum(row["reused_initial_results"] for row in rows),
        }
    return summary
