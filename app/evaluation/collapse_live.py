"""Lexical router feature, inference and backend timing on the matched population."""

from dataclasses import asdict
from random import Random
from time import perf_counter_ns

from app.adaptive.query_features import preprocess_query
from app.adaptive.query_routing import Strategy
from app.benchmark_data.embeddings_local import local_embedder, offline_environment
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.collapse_models import decisions
from app.evaluation.local_retrieval import open_index
from app.evaluation.phase4f1 import check_rank, saved_rankings
from app.evaluation.router_live import check_backend_counts
from app.evaluation.router_training_data import guarded_partition
from app.rag.query_routed import QueryRoutedRetrieval, RequestRetrieval, RetrievalBackends
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K, RETRIEVAL_K


def measure_text_router(router, query: str, backends: RetrievalBackends):
    start = perf_counter_ns()
    normalized = preprocess_query(query)
    after_preprocessing = perf_counter_ns()
    features = router.representation.transform([normalized])
    after_features = perf_counter_ns()
    action = Strategy(decisions(router.score_matrix(features))[0])
    after_route = perf_counter_ns()
    request = RequestRetrieval(normalized.text, backends)
    evidence = request.retrieve(action, k=RETRIEVAL_K, phase="initial")
    after_retrieval = perf_counter_ns()
    accounting = request.accounting()
    return evidence, accounting, {"preprocessing_ns": after_preprocessing - start,
                                  "feature_extraction_ns": after_features - after_preprocessing,
                                  "router_inference_ns": after_route - after_features,
                                  "retrieval_ns": after_retrieval - after_route,
                                  "total_ns": perf_counter_ns() - start}


def measure_matched(inputs, release, locked: dict, fixed: dict, selected: dict) -> tuple[list, dict]:
    offline_environment()
    import torch
    torch.set_num_threads(locked["threads"])
    embedder, configuration, _, load_seconds = local_embedder()
    base = release / "indexes/retrieval-minilm-v1"
    archived = read_json(base / "embedding-manifest.json")["configuration"]
    differences = sorted(key for key in archived if configuration[key] != archived[key])
    if set(differences) - {"torch_threads", "torch_interop_threads"}:
        raise ValueError("Query model differs from the archived index")
    index = base / "corpus-50"
    header = read_json(index / "index-manifest.json")
    saved = saved_rankings(inputs)
    rng = Random(locked["live_order_seed"])
    measurements = []
    with open_index(index, embedder, header) as (engine, index_init):
        embedding_runs = []
        def dense(query: str, *, k: int):
            began = perf_counter_ns()
            vector = embedder.embed_query(query)
            embedding_runs.append(perf_counter_ns() - began)
            result = engine.collection.query(query_embeddings=[vector], n_results=k, include=[])
            return [engine.documents[key] for key in result["ids"][0]]
        backends = RetrievalBackends(dense, engine.bm25.retrieve, engine.hybrid.fuse,
                                     HYBRID_DENSE_K, HYBRID_BM25_K)
        runners = {name: QueryRoutedRetrieval(router, backends) for name, router in fixed.items()}
        for repetition in range(-1, locked["repetitions"]):
            ids = list(locked["warmup_ids"] if repetition == -1 else locked["timing_ids"])
            rng.shuffle(ids)
            for qid in ids:
                partition = inputs.phases.get(qid)
                guarded_partition(qid, partition, inputs.phases)
                if repetition == -1 and partition != "train":
                    raise ValueError("Warmup must use training documents")
                entry = inputs.entries[qid]
                query = entry["record"]["question"]
                names = sorted(set(fixed) | set(selected))
                rng.shuffle(names)
                for name in names:
                    embedding_runs.clear()
                    if name in runners:
                        result = runners[name].run(query)
                        evidence, counts, timings = result.evidence, result.initial_accounting, asdict(result.timings)
                    else:
                        evidence, counts, timings = measure_text_router(selected[name], query, backends)
                    action = evidence.strategy.value
                    check_backend_counts(action, counts.dense_calls, counts.bm25_calls)
                    if len(embedding_runs) != counts.dense_calls or sum(embedding_runs) > timings["retrieval_ns"]:
                        raise ValueError("Embedding accounting differs from the dense backend calls")
                    ranked = [hit.document.metadata["chunk_id"] for hit in evidence.items]
                    check_rank(qid, {"strategy": action, "ranked_chunk_ids": ranked}, saved)
                    measurements.append({"question_id": qid, "question_version": entry["question_version"],
                                         "partition": partition, "model": name, "repetition": repetition,
                                         "strategy": action, "ranked_chunk_ids": ranked, "timings_ns": timings,
                                         "dense_calls": counts.dense_calls, "bm25_calls": counts.bm25_calls,
                                         "embedding_calls": len(embedding_runs), "embedding_ns_nested": sum(embedding_runs),
                                         "router_embedding_calls": 0, "embedding_reuses": 0,
                                         "operations": [asdict(op) for op in counts.operations]})
    return measurements, {"model": configuration, "diff_from_archived": differences, "embedding_init_seconds": load_seconds,
                          "index_init_ns": index_init, "index_manifest_sha256": file_sha256(index / "index-manifest.json"),
                          "embedding_accounting": "Dense embedding time is nested inside retrieval. Routers are lexical."}
