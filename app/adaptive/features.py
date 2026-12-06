"""Canonical query and first-pass retrieval features for the router."""

import re
from collections.abc import Mapping, Sequence
from math import isfinite
from numbers import Real
from typing import TYPE_CHECKING, TypedDict

from app.retrieval.dense_retriever import document_id

if TYPE_CHECKING:
    from langchain_core.documents import Document


FEATURE_SCHEMA_VERSION = 1
QUERY_FEATURE_NAMES = (
    "query_length",
    "unique_terms",
    "unique_ratio",
    "question_mark",
    "contains_what",
    "contains_why",
    "contains_how",
    "contains_compare",
    "contains_advantage",
    "contains_definition",
)
SCORE_FEATURE_NAMES = (
    "top_score",
    "second_score",
    "score_gap",
    "score_mean",
    "score_std",
)
FEATURE_NAMES = (
    *QUERY_FEATURE_NAMES,
    *(f"dense_{name}" for name in SCORE_FEATURE_NAMES),
    *(f"bm25_{name}" for name in SCORE_FEATURE_NAMES),
    "overlap_count",
    "overlap_ratio",
)


class BM25Result(TypedDict):
    document: "Document"
    score: float


def finite_number(value: object, name: str) -> float:
    """Return a finite real number, rejecting booleans and numeric strings."""
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be numeric")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be finite") from error
    if not isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def feature_vector(features: object) -> list[float]:
    """Validate an exact feature schema and return values in canonical order."""
    if not isinstance(features, Mapping):
        raise ValueError("Features must be a mapping")
    missing = [name for name in FEATURE_NAMES if name not in features]
    unexpected = [repr(name) for name in features if name not in FEATURE_NAMES]
    if missing or unexpected:
        raise ValueError(
            f"Invalid feature keys: missing={missing}, unexpected={unexpected}"
        )
    return [finite_number(features[name], name) for name in FEATURE_NAMES]


def tokenize(text: str) -> list[str]:
    return re.findall(r"\b[a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*\b", text.lower())


def query_features(query: str) -> dict[str, int | float]:
    tokens = tokenize(query)
    terms = set(tokens)
    return {
        "query_length": len(tokens),
        "unique_terms": len(terms),
        "unique_ratio": len(terms) / len(tokens) if tokens else 0.0,
        "question_mark": int("?" in query),
        "contains_what": int("what" in terms),
        "contains_why": int("why" in terms),
        "contains_how": int("how" in terms),
        "contains_compare": int(
            bool(terms & {"compare", "difference", "versus", "vs"})
        ),
        "contains_advantage": int(
            bool(terms & {"advantage", "advantages", "benefit", "benefits"})
        ),
        "contains_definition": int(
            bool(terms & {"what", "define", "definition"})
        ),
    }


def score_features(scores: Sequence[float]) -> dict[str, float]:
    """Summarize a ranked, higher-is-better score list in retrieval order."""
    if not scores:
        return dict.fromkeys(SCORE_FEATURE_NAMES, 0.0)

    first = scores[0]
    second = scores[1] if len(scores) > 1 else first
    mean = sum(scores) / len(scores)
    variance = sum((score - mean) ** 2 for score in scores) / len(scores)
    return {
        "top_score": first,
        "second_score": second,
        "score_gap": first - second,
        "score_mean": mean,
        "score_std": variance ** 0.5,
    }


def retrieval_overlap(
    dense_documents: Sequence["Document"], bm25_documents: Sequence["Document"]
) -> dict[str, int | float]:
    """Count shared chunk IDs and compute Jaccard similarity."""
    dense_ids = {document_id(document) for document in dense_documents}
    bm25_ids = {document_id(document) for document in bm25_documents}
    shared = len(dense_ids & bm25_ids)
    union = len(dense_ids | bm25_ids)
    return {
        "overlap_count": shared,
        "overlap_ratio": shared / union if union else 0.0,
    }


def extract_features(
    query: str,
    dense_results: Sequence[tuple["Document", float]],
    bm25_results: Sequence[BM25Result | tuple["Document", float]],
) -> dict[str, float]:
    """Extract the versioned features from ranked results and raw scores."""
    dense_documents = []
    dense_scores = []
    for document, distance in dense_results:
        dense_documents.append(document)
        dense_scores.append(-finite_number(distance, "Chroma distance"))

    bm25_documents = []
    bm25_scores = []
    for result in bm25_results:
        if isinstance(result, dict):
            document, score = result["document"], result["score"]
        else:
            document, score = result
        bm25_documents.append(document)
        bm25_scores.append(finite_number(score, "BM25 score"))

    features = query_features(query)
    for prefix, scores in (("dense", dense_scores), ("bm25", bm25_scores)):
        try:
            statistics = score_features(scores)
        except OverflowError as error:
            raise ValueError(f"{prefix} score statistics must be finite") from error
        features.update(
            {f"{prefix}_{name}": value for name, value in statistics.items()}
        )
    features.update(retrieval_overlap(dense_documents, bm25_documents))
    return dict(zip(FEATURE_NAMES, feature_vector(features), strict=True))
