from app.adaptive.router import DecisionTreeRouter
from app.adaptive.features import FEATURE_NAMES, FEATURE_SCHEMA_VERSION


rows = [
    {
        "split": "train",
        "features": {name: 0.0 for name in FEATURE_NAMES},
        "best_retriever": "dense",
    },
    {
        "split": "train",
        "features": {
            **{name: 0.0 for name in FEATURE_NAMES},
            "bm25_top_score": 8.0,
            "bm25_score_gap": 3.0,
        },
        "best_retriever": "bm25",
    },
    {
        "split": "train",
        "features": {
            **{name: 0.0 for name in FEATURE_NAMES},
            "overlap_ratio": 0.5,
        },
        "best_retriever": "hybrid",
    },
]

router = DecisionTreeRouter().fit(rows, schema_version=FEATURE_SCHEMA_VERSION)

print(router.describe())
print(
    "Prediction:",
    router.predict_one(rows[1]["features"])
)
