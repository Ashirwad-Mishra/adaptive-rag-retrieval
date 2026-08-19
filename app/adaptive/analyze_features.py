import json
from pathlib import Path

import numpy as np


DATASET_FILE = Path("data/evaluation/feature_dataset.json")


def load_dataset():
    with DATASET_FILE.open("r", encoding="utf-8") as f:
        return json.load(f)


def pearson_correlation(x, y):
    if len(set(x)) <= 1 or len(set(y)) <= 1:
        return 0.0

    return float(np.corrcoef(x, y)[0, 1])


def analyze():

    data = load_dataset()

    feature_names = [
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

        "dense_top_score",
        "dense_second_score",
        "dense_score_gap",
        "dense_score_mean",
        "dense_score_std",

        "bm25_top_score",
        "bm25_second_score",
        "bm25_score_gap",
        "bm25_score_mean",
        "bm25_score_std",

        "overlap_count",
        "overlap_ratio",
    ]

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

        for feature in feature_names:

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
