import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from app.adaptive.features import (
    query_features,
    retrieval_overlap,
    score_features,
)
from app.adaptive.router import DecisionTreeRouter, STRATEGIES
from app.retrieval.corpus import build_corpus, corpus_counts


QUESTIONS_FILE = Path("data/evaluation/adaptive_questions.json")
RESULTS_FILE = Path("data/evaluation/adaptive_results.json")
FEATURE_DATASET_FILE = Path(
    "data/evaluation/feature_dataset.json"
)
K = 5


FEATURE_NAMES = [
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


def load_questions(path=QUESTIONS_FILE):
    with Path(path).open("r", encoding="utf-8") as file:
        return json.load(file)


def relevant_pages(question):
    return {
        (item["document"], int(item["page"]))
        for item in question.get("relevant_pages", [])
    }


def relevant_chunks(question):
    return set(question.get("relevant_chunks", []))


def retrieved_key(document):
    return (
        document.metadata.get("document_name"),
        int(document.metadata.get("page_number", -1)),
    )


def is_relevant(document, question):
    chunk_labels = relevant_chunks(question)
    if chunk_labels:
        return document.metadata.get("chunk_id") in chunk_labels

    page_labels = relevant_pages(question)
    if page_labels:
        return retrieved_key(document) in page_labels

    return (
        document.metadata.get("document_name")
        in set(question.get("relevant_documents", []))
    )


def recall_at_k(documents, question, k):
    return int(
        any(
            is_relevant(document, question)
            for document in documents[:k]
        )
    )


def reciprocal_rank(documents, question):
    for rank, document in enumerate(documents, start=1):
        if is_relevant(document, question):
            return 1 / rank
    return 0.0


def source_payload(document, score):
    return {
        "document": document.metadata.get("document_name"),
        "source": document.metadata.get("source"),
        "page": document.metadata.get("page_number"),
        "chunk_id": document.metadata.get("chunk_id"),
        "score": float(score),
    }


def evaluate_documents(documents, question):
    return {
        "recall@1": recall_at_k(documents, question, 1),
        "recall@5": recall_at_k(documents, question, 5),
        "mrr": reciprocal_rank(documents, question),
    }


def dense_search(vector_store, query):
    started = time.perf_counter()
    results = vector_store.similarity_search_with_score(
        query,
        k=K
    )
    latency_ms = round(
        (time.perf_counter() - started) * 1000,
        2
    )
    return results, latency_ms


def bm25_search(bm25, query):
    started = time.perf_counter()
    results = bm25.retrieve(query, k=K)
    latency_ms = round(
        (time.perf_counter() - started) * 1000,
        2
    )
    return results, latency_ms


def hybrid_search(hybrid, query):
    started = time.perf_counter()
    results = hybrid.retrieve(query, k=K)
    latency_ms = round(
        (time.perf_counter() - started) * 1000,
        2
    )
    return results, latency_ms


def extract_experiment_features(
    query,
    dense_results,
    bm25_results
):
    features = query_features(query)

    # Chroma returns distances for similarity_search_with_score.
    # Negating makes larger values mean more confident retrieval.
    dense_scores = [
        -float(score)
        for _, score in dense_results
    ]
    bm25_scores = [
        float(result["score"])
        for result in bm25_results
    ]

    features.update({
        f"dense_{key}": value
        for key, value
        in score_features(dense_scores).items()
    })
    features.update({
        f"bm25_{key}": value
        for key, value
        in score_features(bm25_scores).items()
    })
    features.update(
        retrieval_overlap(
            [document for document, _ in dense_results],
            [
                result["document"]
                for result in bm25_results
            ]
        )
    )

    return features


def best_strategies(strategy_metrics):
    best_mrr = max(
        strategy_metrics[name]["mrr"]
        for name in STRATEGIES
    )
    return [
        name
        for name in STRATEGIES
        if strategy_metrics[name]["mrr"] == best_mrr
    ]


def training_label(strategy_metrics):
    ranked = sorted(
        STRATEGIES,
        key=lambda name: (
            strategy_metrics[name]["mrr"],
            strategy_metrics[name]["recall@5"],
            strategy_metrics[name]["recall@1"],
        ),
        reverse=True
    )
    return ranked[0]


def summarize(rows, strategy_name):
    if not rows:
        return {
            "recall@1": 0.0,
            "recall@5": 0.0,
            "mrr": 0.0,
            "latency_ms": 0.0,
        }

    return {
        "recall@1": round(
            sum(row[strategy_name]["recall@1"] for row in rows)
            / len(rows),
            4
        ),
        "recall@5": round(
            sum(row[strategy_name]["recall@5"] for row in rows)
            / len(rows),
            4
        ),
        "mrr": round(
            sum(row[strategy_name]["mrr"] for row in rows)
            / len(rows),
            4
        ),
        "latency_ms": round(
            sum(row[strategy_name]["latency_ms"] for row in rows)
            / len(rows),
            2
        ),
    }


def evaluate(question_path=QUESTIONS_FILE):
    corpus = build_corpus()
    questions = load_questions(question_path)

    print(f"Documents: {len(corpus['pages'])} pages")
    print(f"Chunks: {len(corpus['chunks'])}")
    print(f"Questions: {len(questions)}")

    rows = []
    feature_rows = []

    for question in questions:
        query = question["question"]

        dense_results, dense_latency = dense_search(
            corpus["vector_store"],
            query
        )
        bm25_results, bm25_latency = bm25_search(
            corpus["bm25"],
            query
        )
        hybrid_results, hybrid_latency = hybrid_search(
            corpus["hybrid"],
            query
        )

        dense_documents = [
            document
            for document, _ in dense_results
        ]
        bm25_documents = [
            result["document"]
            for result in bm25_results
        ]
        hybrid_documents = [
            result["document"]
            for result in hybrid_results
        ]

        strategy_metrics = {
            "dense": {
                **evaluate_documents(dense_documents, question),
                "latency_ms": dense_latency,
                "sources": [
                    source_payload(document, score)
                    for document, score in dense_results
                ],
            },
            "bm25": {
                **evaluate_documents(bm25_documents, question),
                "latency_ms": bm25_latency,
                "sources": [
                    source_payload(
                        result["document"],
                        result["score"]
                    )
                    for result in bm25_results
                ],
            },
            "hybrid": {
                **evaluate_documents(hybrid_documents, question),
                "latency_ms": hybrid_latency,
                "sources": [
                    source_payload(
                        result["document"],
                        result["score"]
                    )
                    for result in hybrid_results
                ],
            },
        }

        features = extract_experiment_features(
            query,
            dense_results,
            bm25_results
        )
        label = training_label(strategy_metrics)
        acceptable = best_strategies(strategy_metrics)

        rows.append({
            "id": question["id"],
            "split": question["split"],
            "question": query,
            "category": question.get("category"),
            "relevance": {
                "documents": question.get(
                    "relevant_documents",
                    []
                ),
                "pages": question.get(
                    "relevant_pages",
                    []
                ),
                "chunks": question.get(
                    "relevant_chunks",
                    []
                ),
            },
            "features": features,
            "oracle_label": label,
            "acceptable_labels": acceptable,
            **strategy_metrics,
        })

        feature_rows.append({
            "id": question["id"],
            "split": question["split"],
            "question": query,
            "category": question.get("category"),
            "features": features,
            "performance": {
                f"{name}_mrr": strategy_metrics[name]["mrr"]
                for name in STRATEGIES
            },
            "best_retriever": label,
            "acceptable_retrievers": acceptable,
        })

    train_rows = [
        row for row in rows if row["split"] == "train"
    ]
    test_rows = [
        row for row in rows if row["split"] == "test"
    ]

    router = DecisionTreeRouter(
        max_depth=3,
        random_state=13
    ).fit(
        [
            {
                "features": row["features"],
                "label": row["oracle_label"],
            }
            for row in train_rows
        ],
        FEATURE_NAMES
    )

    distribution = Counter()
    failures = []

    for row in test_rows:
        selected = str(router.predict_one(row["features"]))
        distribution[selected] += 1
        selected_metrics = row[selected]

        row["adaptive"] = {
            "selected_retriever": selected,
            "routing_correct": int(
                selected in row["acceptable_labels"]
            ),
            **{
                key: selected_metrics[key]
                for key in [
                    "recall@1",
                    "recall@5",
                    "mrr",
                    "sources",
                ]
            },
        }
        row["adaptive"]["latency_ms"] = round(
            row["dense"]["latency_ms"]
            + row["bm25"]["latency_ms"]
            + (
                row["hybrid"]["latency_ms"]
                if selected == "hybrid"
                else 0.0
            ),
            2
        )

        if not row["adaptive"]["routing_correct"]:
            failures.append({
                "id": row["id"],
                "question": row["question"],
                "category": row["category"],
                "selected": selected,
                "acceptable": row["acceptable_labels"],
                "selected_mrr": row[selected]["mrr"],
                "best_mrr": max(
                    row[name]["mrr"]
                    for name in STRATEGIES
                ),
            })

    summaries = {
        "baselines": {
            name: summarize(test_rows, name)
            for name in STRATEGIES
        },
        "adaptive": summarize(test_rows, "adaptive"),
    }
    summaries["adaptive"]["routing_accuracy"] = round(
        sum(
            row["adaptive"]["routing_correct"]
            for row in test_rows
        ) / len(test_rows),
        4
    ) if test_rows else 0.0

    category_summary = defaultdict(Counter)
    for row in test_rows:
        category = row.get("category") or "unknown"
        category_summary[category][
            row["adaptive"]["selected_retriever"]
        ] += 1

    report = {
        "corpus": {
            "collection_name": corpus["collection_name"],
            "persist_directory": corpus["persist_directory"],
            **corpus_counts(corpus),
        },
        "question_file": str(question_path),
        "train_question_count": len(train_rows),
        "test_question_count": len(test_rows),
        "feature_names": FEATURE_NAMES,
        "router": {
            "type": router.__class__.__name__,
            "description": router.describe(),
        },
        "summary": summaries,
        "routing_distribution": dict(distribution),
        "routing_distribution_by_category": {
            category: dict(counts)
            for category, counts in category_summary.items()
        },
        "failure_cases": failures,
        "test_results": test_rows,
    }

    RESULTS_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )
    with RESULTS_FILE.open("w", encoding="utf-8") as file:
        json.dump(report, file, indent=4)

    with FEATURE_DATASET_FILE.open(
        "w",
        encoding="utf-8"
    ) as file:
        json.dump(feature_rows, file, indent=4)

    print("\nHeld-out summary")
    print(json.dumps(summaries, indent=4))
    print(
        "\nRouting distribution:",
        dict(distribution)
    )
    print(f"\nSaved results to: {RESULTS_FILE}")
    print(
        f"Saved feature dataset to: {FEATURE_DATASET_FILE}"
    )

    return report


if __name__ == "__main__":
    evaluate()
