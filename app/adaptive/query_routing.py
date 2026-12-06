"""Query-only router contracts and lightweight classifier inference adapters."""

from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Mapping, Protocol, Sequence

from app.adaptive.query_features import FEATURE_NAMES, FEATURE_SCHEMA, QueryFeatures

ROUTER_SCHEMA = "query-router-v1"
RULE_SET = "lexical-signals-v1"
CLASSIFIER_FAMILIES = frozenset({"decision_tree", "logistic_regression", "random_forest", "other"})


class Strategy(str, Enum):
    DENSE = "dense"
    BM25 = "bm25"
    HYBRID = "hybrid"


class Router(Protocol):
    def select(self, features: QueryFeatures) -> Strategy: ...

    def descriptor(self) -> dict[str, str]: ...


class Classifier(Protocol):
    def predict(self, matrix: Sequence[Sequence[float]]) -> Sequence[str]: ...


def validated(features: QueryFeatures) -> tuple[float, ...]:
    if (features.schema != FEATURE_SCHEMA or len(features.values) != len(FEATURE_NAMES)
            or not all(isfinite(value) for value in features.values)):
        raise ValueError("Features do not match the query-only schema")
    return features.values


@dataclass(frozen=True)
class FixedRouter:
    strategy: Strategy

    def __post_init__(self) -> None:
        if not isinstance(self.strategy, Strategy):
            raise ValueError("A fixed router needs a supported Strategy")

    def select(self, features: QueryFeatures) -> Strategy:
        validated(features)
        return self.strategy

    def descriptor(self) -> dict[str, str]:
        return {"schema": ROUTER_SCHEMA, "features": FEATURE_SCHEMA,
                "kind": "fixed", "strategy": self.strategy.value}


@dataclass(frozen=True)
class RuleRouter:
    """A deterministic comparator; its heuristics are research hypotheses."""

    def select(self, features: QueryFeatures) -> Strategy:
        validated(features)
        f = features.as_mapping()
        if f["comparison_indicator"] or f["compositional_marker_count"] >= 2:
            return Strategy.HYBRID
        if f["numeric_expression_count"] or f["quoted_span_count"] or f["acronym_count"]:
            return Strategy.BM25
        if f["causal_indicator"] or f["definition_indicator"] or f["procedural_indicator"]:
            return Strategy.DENSE
        return Strategy.HYBRID

    def descriptor(self) -> dict[str, str]:
        return {"schema": ROUTER_SCHEMA, "features": FEATURE_SCHEMA,
                "kind": "rule", "rules": RULE_SET}


@dataclass(frozen=True)
class ClassifierRouter:
    classifier: Classifier
    family: str
    model_id: str

    def __post_init__(self) -> None:
        if (not isinstance(self.family, str) or self.family not in CLASSIFIER_FAMILIES
                or not isinstance(self.model_id, str) or not self.model_id.strip()):
            raise ValueError("A supported classifier family and stable model ID are required")
        if not callable(getattr(self.classifier, "predict", None)):
            raise TypeError("Classifier must provide predict")
        width = getattr(self.classifier, "n_features_in_", len(FEATURE_NAMES))
        names = getattr(self.classifier, "feature_names_in_", FEATURE_NAMES)
        if width != len(FEATURE_NAMES) or tuple(names) != FEATURE_NAMES:
            raise ValueError("Classifier inputs do not match the query-only schema")

    def select(self, features: QueryFeatures) -> Strategy:
        labels = self.classifier.predict([validated(features)])
        if len(labels) != 1:
            raise ValueError("Classifier must return one action per query")
        return Strategy(labels[0])

    def descriptor(self) -> dict[str, str]:
        return {"schema": ROUTER_SCHEMA, "features": FEATURE_SCHEMA, "kind": "classifier",
                "family": self.family, "model_id": self.model_id}


def router_from_descriptor(
    data: Mapping[str, str], estimators: Mapping[str, Classifier] | None = None,
) -> Router:
    """Rebuild a router from data. Model objects must be supplied by a trusted caller."""
    if (not isinstance(data, Mapping) or not all(isinstance(value, str) for value in data.values())
            or data.get("schema") != ROUTER_SCHEMA or data.get("features") != FEATURE_SCHEMA):
        raise ValueError("Unsupported router or feature schema")
    common = {"schema", "features", "kind"}
    kind = data.get("kind")
    if kind == "fixed" and set(data) == common | {"strategy"}:
        return FixedRouter(Strategy(data["strategy"]))
    if kind == "rule" and set(data) == common | {"rules"} and data["rules"] == RULE_SET:
        return RuleRouter()
    if kind == "classifier" and set(data) == common | {"family", "model_id"}:
        model_id = data["model_id"]
        if estimators is None or model_id not in estimators:
            raise ValueError("The classifier artifact must be supplied by a trusted registry")
        return ClassifierRouter(estimators[model_id], data["family"], model_id)
    raise ValueError("Invalid router descriptor")
