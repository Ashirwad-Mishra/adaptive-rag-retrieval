"""Fit and use the same routing model in evaluation and in the pipeline."""

from collections import Counter
from collections.abc import Iterable, Mapping

from app.adaptive.feature_dataset import require_schema_version
from app.adaptive.features import FEATURE_NAMES, feature_vector
from app.research_config import ROUTER_MAX_DEPTH, ROUTER_RANDOM_STATE

try:
    from sklearn.tree import DecisionTreeClassifier, export_text
except ImportError:  # The existing majority fallback supports missing sklearn.
    DecisionTreeClassifier = None
    export_text = None


STRATEGIES = ("dense", "bm25", "hybrid")


def split_rows(rows: Iterable[dict]) -> tuple[list[dict], list[dict]]:
    """Partition rows with explicit split markers and reject ambiguous rows."""
    training = []
    testing = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"Expected an object for row {index}")
        split = row.get("split")
        if split == "train":
            training.append(row)
        elif split == "test":
            testing.append(row)
        else:
            raise ValueError(f"Row {index} has missing or unknown split: {split!r}")
    return training, testing


class MajorityRouter:
    def __init__(self):
        self.strategy = "hybrid"

    def fit(self, labels: list[str]) -> None:
        self.strategy = Counter(labels).most_common(1)[0][0]

    def describe(self) -> str:
        return f"MajorityRouter(strategy={self.strategy})"


class DecisionTreeRouter:
    def __init__(self):
        self.max_depth = ROUTER_MAX_DEPTH
        self.random_state = ROUTER_RANDOM_STATE
        self.model = None
        self.fallback = MajorityRouter()

    def fit(self, rows: Iterable[dict], *, schema_version: int) -> "DecisionTreeRouter":
        """Fit on marked train rows using only canonical, validated features."""
        require_schema_version(schema_version)
        training, _ = split_rows(rows)
        if not training:
            raise ValueError("No explicitly marked training rows found")

        labels = []
        vectors = []
        for row in training:
            label = row.get("best_retriever")
            if label not in STRATEGIES:
                raise ValueError(f"Invalid training strategy: {label!r}")
            labels.append(label)
            vectors.append(feature_vector(row.get("features")))

        model = None
        if DecisionTreeClassifier is not None and len(set(labels)) >= 2:
            model = DecisionTreeClassifier(
                max_depth=self.max_depth, random_state=self.random_state
            )
            model.fit(vectors, labels)
        self.fallback.fit(labels)
        self.model = model
        return self

    def predict_one(self, features: Mapping[str, object]) -> str:
        values = feature_vector(features)
        if self.model is None:
            return self.fallback.strategy
        return str(self.model.predict([values])[0])

    def describe(self) -> str:
        if self.model is None or export_text is None:
            return self.fallback.describe()
        return export_text(self.model, feature_names=list(FEATURE_NAMES))
