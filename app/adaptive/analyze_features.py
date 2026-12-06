import numpy as np


from app.adaptive.feature_dataset import LEGACY_FEATURE_PATH, load_feature_dataset
from app.adaptive.features import FEATURE_NAMES


def load_dataset():
    return load_feature_dataset(LEGACY_FEATURE_PATH)["rows"]


def pearson_correlation(x, y):
    if len(set(x)) <= 1 or len(set(y)) <= 1:
        return 0.0

    return float(np.corrcoef(x, y)[0, 1])


def analyze():

    data = load_dataset()

    retrievers = [
        "dense",
        "bm25",
        "hybrid",
    ]

    print("\n" + "=" * 70)
    print("FEATURE TO RETRIEVER PERFORMANCE ANALYSIS")
    print("=" * 70)

    for retriever in retrievers:

        print(f"\n\n===== {retriever.upper()} =====")

        y = [
            item["performance"][f"{retriever}_mrr"]
            for item in data
        ]

        correlations = []

        for feature in FEATURE_NAMES:

            x = [
                item["features"].get(feature, 0)
                for item in data
            ]

            correlation = pearson_correlation(x, y)

            correlations.append(
                (feature, correlation)
            )

        correlations.sort(
            key=lambda item: abs(item[1]),
            reverse=True
        )

        print("\nFeature                     Correlation")
        print("-" * 50)

        for feature, correlation in correlations:
            print(
                f"{feature:<28} {correlation:+.3f}"
            )


if __name__ == "__main__":
    analyze()
