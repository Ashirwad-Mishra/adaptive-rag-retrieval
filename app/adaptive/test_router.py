from app.adaptive.router import DecisionTreeRouter
from app.evaluation.evaluate_retrievers import FEATURE_NAMES


rows = [
    {
        "features": {name: 0.0 for name in FEATURE_NAMES},
        "label": "dense",
    },
    {
        "features": {
            **{name: 0.0 for name in FEATURE_NAMES},
            "bm25_top_score": 8.0,
            "bm25_score_gap": 3.0,
        },
        "label": "bm25",
    },
    {
        "features": {
            **{name: 0.0 for name in FEATURE_NAMES},
            "overlap_ratio": 0.5,
        },
        "label": "hybrid",
    },
]

router = DecisionTreeRouter(
    max_depth=2,
    random_state=13
).fit(rows, FEATURE_NAMES)

print(router.describe())
print(
    "Prediction:",
    router.predict_one(rows[1]["features"])
)
