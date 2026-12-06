"""Experimental reproduction of the original retrieval-aware initial router."""

from dataclasses import dataclass
from time import perf_counter_ns
from typing import Callable, Sequence

from langchain_core.documents import Document

from app.adaptive.features import FEATURE_SCHEMA_VERSION, extract_features
from app.adaptive.router import DecisionTreeRouter
from app.evaluation.evaluate_retrievers import training_label
from app.evaluation.router_training_data import PRIMARY, guarded_partition
from app.rag.query_routed import DenseSearch, Fusion, LexicalSearch
from app.research_config import HYBRID_BM25_K, HYBRID_DENSE_K, RETRIEVAL_K


@dataclass(frozen=True)
class ScoredBackends:
    dense_scores: Callable[..., Sequence[tuple[Document, float]]]
    dense: DenseSearch
    bm25: LexicalSearch
    fuse: Fusion


def historical_label(metrics: dict) -> str:
    """Retain the evaluator's RR, recall@5, hit@1, then original strategy-order tie rule."""
    return training_label({strategy: {
        "mrr": row["metrics"]["5"]["chunk"]["mrr"],
        "recall@5": row["metrics"]["5"]["chunk"]["recall"],
        "recall@1": row["metrics"]["1"]["chunk"]["recall"],
    } for strategy, row in metrics.items()})


def fit_original(inputs, first_pass: list[dict]) -> DecisionTreeRouter:
    if {row["question_id"] for row in first_pass} != {
        row["question_id"] for row in inputs.records("train")
    } or len(first_pass) != len(inputs.records("train")):
        raise ValueError("Training score features do not exactly cover the original-router training population")
    training = []
    for row in first_pass:
        qid = row["question_id"]
        if row["partition"] != "train":
            raise ValueError("The retrieval-aware tree may fit on training records only")
        guarded_partition(qid, row["partition"], inputs.phases)
        if row["question_version"] != inputs.examples[qid]["question_version"]:
            raise ValueError("Training feature version mismatch")
        rankings = {strategy: inputs.metrics[qid, PRIMARY, strategy]
                    for strategy in ("dense", "bm25", "hybrid")}
        training.append({"split": "train", "best_retriever": historical_label(rankings), "features": row["features"]})
    router = DecisionTreeRouter().fit(training, schema_version=FEATURE_SCHEMA_VERSION)
    if router.model is None or (router.max_depth, router.random_state) != (3, 13):
        raise ValueError("Original comparator must fit a depth-3 decision tree with random state 13")
    return router


def feature_pass(query: str, backends: ScoredBackends) -> dict:
    dense = backends.dense_scores(query, k=RETRIEVAL_K)
    bm25 = backends.bm25(query, k=RETRIEVAL_K)
    return {"dense": dense, "bm25": bm25, "features": extract_features(query, dense, bm25)}


def first_pass_payload(dense, bm25) -> dict:
    return {"dense": [{"chunk_id": doc.metadata["chunk_id"], "raw_l2_distance": float(distance)}
                      for doc, distance in dense],
            "bm25": [{"chunk_id": hit["document"].metadata["chunk_id"], "raw_bm25_score": float(hit["score"])}
                     for hit in bm25]}


class RetrievalAwareComparator:
    def __init__(self, backends: ScoredBackends, tree: DecisionTreeRouter):
        self.backends = backends
        self.tree = tree

    def run(self, query: str) -> dict:
        start = perf_counter_ns()
        operations = []

        def retrieve(component, depth, stage, method, *arguments):
            began = perf_counter_ns()
            results = method(*arguments, k=depth)
            operations.append({"component": component, "depth": depth, "stage": stage,
                               "elapsed_ns": perf_counter_ns() - began})
            return results

        dense = retrieve("dense", RETRIEVAL_K, "routing", self.backends.dense_scores, query)
        bm25 = retrieve("bm25", RETRIEVAL_K, "routing", self.backends.bm25, query)
        begin_features = perf_counter_ns()
        features = extract_features(query, dense, bm25)
        begin_router = perf_counter_ns()
        strategy = self.tree.predict_one(features)
        end_router = perf_counter_ns()
        if strategy == "dense":
            documents = [doc for doc, _ in dense]
        elif strategy == "bm25":
            documents = [hit["document"] for hit in bm25]
        elif strategy == "hybrid":
            dense_pool = retrieve("dense", HYBRID_DENSE_K, "selected_hybrid", self.backends.dense, query)
            bm25_pool = retrieve("bm25", HYBRID_BM25_K, "selected_hybrid", self.backends.bm25, query)
            fused = retrieve("fusion", RETRIEVAL_K, "selected_hybrid", self.backends.fuse, dense_pool, bm25_pool)
            documents = [hit["document"] for hit in fused]
        else:
            raise ValueError("Original tree selected an unknown strategy")
        ids = [doc.metadata["chunk_id"] for doc in documents]
        end = perf_counter_ns()
        return {"strategy": strategy, "ranked_chunk_ids": ids, "features": features,
                "score_lists": first_pass_payload(dense, bm25), "operations": operations,
                "dense_calls": sum(op["component"] == "dense" for op in operations),
                "bm25_calls": sum(op["component"] == "bm25" for op in operations),
                "timings_ns": {"preprocessing_ns": 0, "feature_extraction_ns": begin_router - begin_features,
                               "router_inference_ns": end_router - begin_router,
                               "retrieval_ns": sum(op["elapsed_ns"] for op in operations), "total_ns": end - start}}


def validate_original_calls(strategy: str, operations: list[dict]) -> None:
    expected = [("dense", RETRIEVAL_K, "routing"), ("bm25", RETRIEVAL_K, "routing")]
    if strategy == "hybrid":
        expected.extend((("dense", HYBRID_DENSE_K, "selected_hybrid"),
                         ("bm25", HYBRID_BM25_K, "selected_hybrid"),
                         ("fusion", RETRIEVAL_K, "selected_hybrid")))
    if (strategy not in {"dense", "bm25", "hybrid"}
            or [(op["component"], op["depth"], op["stage"]) for op in operations] != expected):
        raise ValueError("Original adaptive call order, stage, or depth did not match the historical architecture")
