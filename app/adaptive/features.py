import re
from collections import Counter

from app.retrieval.dense_retriever import document_id

def tokenize(text: str):
    """
    Basic tokenizer used for query-level analysis.
    """

    return re.findall(
        r"\b[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*\b",
        text.lower()
    )


def query_features(query: str):
    """
    Extract features from the query itself.
    """

    tokens = tokenize(query)

    unique_tokens = set(tokens)

    return {
        "query_length": len(tokens),

        "unique_terms": len(unique_tokens),

        "unique_ratio": (
            len(unique_tokens) / len(tokens)
            if tokens
            else 0.0
        ),

        "question_mark": int(
            "?" in query
        ),

        "contains_what": int(
            "what" in unique_tokens
        ),

        "contains_why": int(
            "why" in unique_tokens
        ),

        "contains_how": int(
            "how" in unique_tokens
        ),

        "contains_compare": int(
            any(
                word in unique_tokens
                for word in [
                    "compare",
                    "difference",
                    "versus",
                    "vs"
                ]
            )
        ),

        "contains_advantage": int(
            any(
                word in unique_tokens
                for word in [
                    "advantage",
                    "advantages",
                    "benefit",
                    "benefits"
                ]
            )
        ),

        "contains_definition": int(
            any(
                word in unique_tokens
                for word in [
                    "what",
                    "define",
                    "definition"
                ]
            )
        )
    }


def score_features(scores):
    """
    Extract statistical features from a ranked
    list of retrieval scores.

    Higher score is assumed to mean better
    relevance. Dense distances should be converted
    before calling this helper.
    """

    if not scores:

        return {
            "top_score": 0.0,
            "second_score": 0.0,
            "score_gap": 0.0,
            "score_mean": 0.0,
            "score_std": 0.0
        }

    top_score = scores[0]

    second_score = (
        scores[1]
        if len(scores) > 1
        else scores[0]
    )

    mean = sum(scores) / len(scores)

    variance = sum(
        (score - mean) ** 2
        for score in scores
    ) / len(scores)

    return {
        "top_score": float(top_score),

        "second_score": float(second_score),

        "score_gap": float(
            top_score - second_score
        ),

        "score_mean": float(mean),

        "score_std": float(
            variance ** 0.5
        )
    }


def retrieval_overlap(
    dense_documents,
    bm25_documents
):
    """
    Calculate overlap between Dense and BM25
    retrieved documents.

    Documents are identified using their
    deterministic document IDs.
    """

    dense_ids = {
        document_id(document)
        for document in dense_documents
    }

    bm25_ids = {
        document_id(document)
        for document in bm25_documents
    }

    if not dense_ids and not bm25_ids:

        return {
            "overlap_count": 0,
            "overlap_ratio": 0.0
        }

    overlap = dense_ids & bm25_ids

    union = dense_ids | bm25_ids

    return {
        "overlap_count": len(overlap),

        "overlap_ratio": (
            len(overlap) / len(union)
            if union
            else 0.0
        )
    }


def extract_features(
    query,
    dense_results,
    bm25_results
):
    """
    Extract all features required by the
    adaptive retrieval experiment.
    """

    features = {}

    # -------------------------
    # Query features
    # -------------------------

    features.update(
        query_features(query)
    )

    # -------------------------
    # Dense scores
    # -------------------------

    dense_scores = [
        float(score)
        for _, score in dense_results
    ]

    dense_features = score_features(
        dense_scores
    )

    features.update({
        f"dense_{key}": value
        for key, value
        in dense_features.items()
    })

    # -------------------------
    # BM25 scores
    # -------------------------

    bm25_scores = [
        float(score)
        for _, score in bm25_results
    ]

    bm25_features = score_features(
        bm25_scores
    )

    features.update({
        f"bm25_{key}": value
        for key, value
        in bm25_features.items()
    })

    # -------------------------
    # Retrieval overlap
    # -------------------------

    dense_documents = [
        document
        for document, _ in dense_results
    ]

    bm25_documents = [
        document
        for document, _ in bm25_results
    ]

    overlap_features = retrieval_overlap(
        dense_documents,
        bm25_documents
    )

    features.update(
        overlap_features
    )

    return features
