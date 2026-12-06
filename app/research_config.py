"""Parameters shared by the benchmark and the interactive pipeline."""

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
RETRIEVAL_K = 5
HYBRID_DENSE_K = 10
HYBRID_BM25_K = 10
RRF_CONSTANT = 60
BM25_K1 = 1.5
BM25_B = 0.75
BM25_EPSILON = 0.25
ROUTER_MAX_DEPTH = 3
ROUTER_RANDOM_STATE = 13


def experiment_parameters() -> dict:
    """Return the effective retrieval and routing parameters for a run."""
    return {
        "chunking": {"size_characters": CHUNK_SIZE, "overlap": CHUNK_OVERLAP},
        "embedding_model": EMBEDDING_MODEL,
        "embedding_revision_override": None,
        "retrieval_k": RETRIEVAL_K,
        "hybrid": {
            "dense_k": HYBRID_DENSE_K,
            "bm25_k": HYBRID_BM25_K,
            "rrf_constant": RRF_CONSTANT,
            "rank_base": 1,
        },
        "bm25": {"k1": BM25_K1, "b": BM25_B, "epsilon": BM25_EPSILON},
        "router": {
            "type": "DecisionTreeClassifier",
            "max_depth": ROUTER_MAX_DEPTH,
            "random_state": ROUTER_RANDOM_STATE,
        },
    }
