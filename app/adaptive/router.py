from collections import Counter

try:
    from sklearn.tree import DecisionTreeClassifier, export_text
except ImportError:  # pragma: no cover - exercised only without sklearn
    DecisionTreeClassifier = None
    export_text = None


STRATEGIES = ("dense", "bm25", "hybrid")


class MajorityRouter:
    def __init__(self):
        self.strategy = "hybrid"
        self.feature_names = []

    def fit(self, rows, feature_names):
        self.feature_names = feature_names
        labels = [row["label"] for row in rows]
        if labels:
            self.strategy = Counter(labels).most_common(1)[0][0]
        return self

    def predict_one(self, features):
        return self.strategy

    def describe(self):
        return f"MajorityRouter(strategy={self.strategy})"


class DecisionTreeRouter:
    def __init__(self, max_depth=3, random_state=13):
        self.max_depth = max_depth
        self.random_state = random_state
        self.model = None
        self.feature_names = []
        self.fallback = MajorityRouter()

    def fit(self, rows, feature_names):
        self.feature_names = feature_names
        self.fallback.fit(rows, feature_names)

        labels = [row["label"] for row in rows]

        if (
            DecisionTreeClassifier is None
            or len(set(labels)) < 2
        ):
            return self

        x_train = [
            [
                float(row["features"].get(name, 0.0))
                for name in feature_names
            ]
            for row in rows
        ]

        self.model = DecisionTreeClassifier(
            max_depth=self.max_depth,
            random_state=self.random_state
        )
        self.model.fit(x_train, labels)
        return self

    def predict_one(self, features):
        if self.model is None:
            return self.fallback.predict_one(features)

        values = [
            float(features.get(name, 0.0))
            for name in self.feature_names
        ]
        return self.model.predict([values])[0]

    def describe(self):
        if self.model is None or export_text is None:
            return self.fallback.describe()

        return export_text(
            self.model,
            feature_names=self.feature_names
        )
