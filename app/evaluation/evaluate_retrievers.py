"""Evaluate retrieval and routing with the original held-out methodology."""

import argparse
import json
import time
from collections import Counter, defaultdict
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from app.adaptive.feature_dataset import feature_dataset
from app.adaptive.features import (
    FEATURE_NAMES,
    FEATURE_SCHEMA_VERSION,
    extract_features,
)
from app.adaptive.router import STRATEGIES, DecisionTreeRouter, split_rows
from app.evaluation.run_manifest import (
    DEFAULT_RUNS_DIR,
    OUTPUT_NAMES,
    experiment_run,
    file_inventory,
    write_json,
)
from app.research_config import RETRIEVAL_K
from app.retrieval.corpus import (
    EXPERIMENT_COLLECTION_NAME,
    EXPERIMENT_PERSIST_DIRECTORY,
    build_corpus,
    corpus_counts,
)
from app.retrieval.existing_index import collection_metadata, index_files

QUESTIONS_FILE = Path("data/evaluation/adaptive_questions.json")
DOCUMENTS_DIR = Path("data/documents")
K = RETRIEVAL_K
extract_experiment_features = extract_features


def load_questions(path=QUESTIONS_FILE):

    with Path(path).open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def relevant_pages(question):

    return {
        (
            item["document"],
            int(item["page"])
        )
        for item in question.get(
            "relevant_pages",
            []
        )
    }


def relevant_chunks(question):

    return set(
        question.get(
            "relevant_chunks",
            []
        )
    )


def retrieved_key(document):

    return (
        document.metadata.get(
            "document_name"
        ),
        int(
            document.metadata.get(
                "page_number",
                -1
            )
        ),
    )


def is_relevant(
    document,
    question
):

    chunk_labels = relevant_chunks(
        question
    )

    if chunk_labels:

        return (
            document.metadata.get(
                "chunk_id"
            )
            in chunk_labels
        )

    page_labels = relevant_pages(
        question
    )

    if page_labels:

        return (
            retrieved_key(document)
            in page_labels
        )

    return (
        document.metadata.get(
            "document_name"
        )
        in set(
            question.get(
                "relevant_documents",
                []
            )
        )
    )


def recall_at_k(
    documents,
    question,
    k
):

    return int(
        any(
            is_relevant(
                document,
                question
            )
            for document in documents[:k]
        )
    )


def reciprocal_rank(
    documents,
    question
):

    for rank, document in enumerate(
        documents,
        start=1
    ):

        if is_relevant(
            document,
            question
        ):

            return 1 / rank

    return 0.0


def source_payload(
    document,
    score
):

    return {
        "document": document.metadata.get(
            "document_name"
        ),
        "source": document.metadata.get(
            "source"
        ),
        "page": document.metadata.get(
            "page_number"
        ),
        "chunk_id": document.metadata.get(
            "chunk_id"
        ),
        "score": float(score),
    }


def evaluate_documents(
    documents,
    question
):

    return {
        "recall@1": recall_at_k(
            documents,
            question,
            1
        ),
        "recall@5": recall_at_k(
            documents,
            question,
            5
        ),
        "mrr": reciprocal_rank(
            documents,
            question
        ),
    }


def dense_search(
    vector_store,
    query
):

    started = time.perf_counter()

    results = (
        vector_store
        .similarity_search_with_score(
            query,
            k=K
        )
    )

    latency_ms = round(
        (
            time.perf_counter()
            - started
        ) * 1000,
        2
    )

    return results, latency_ms


def bm25_search(
    bm25,
    query
):

    started = time.perf_counter()

    results = bm25.retrieve(
        query,
        k=K
    )

    latency_ms = round(
        (
            time.perf_counter()
            - started
        ) * 1000,
        2
    )

    return results, latency_ms


def hybrid_search(
    hybrid,
    query
):

    started = time.perf_counter()

    results = hybrid.retrieve(
        query,
        k=K
    )

    latency_ms = round(
        (
            time.perf_counter()
            - started
        ) * 1000,
        2
    )

    return results, latency_ms


def best_strategies(
    strategy_metrics
):

    best_mrr = max(
        strategy_metrics[name]["mrr"]
        for name in STRATEGIES
    )

    return [
        name
        for name in STRATEGIES
        if strategy_metrics[name]["mrr"]
        == best_mrr
    ]


def training_label(
    strategy_metrics
):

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


def summarize(
    rows,
    strategy_name
):

    if not rows:

        return {
            "recall@1": 0.0,
            "recall@5": 0.0,
            "mrr": 0.0,
            "latency_ms": 0.0,
        }

    return {
        "recall@1": round(
            sum(
                row[strategy_name][
                    "recall@1"
                ]
                for row in rows
            )
            / len(rows),
            4
        ),

        "recall@5": round(
            sum(
                row[strategy_name][
                    "recall@5"
                ]
                for row in rows
            )
            / len(rows),
            4
        ),

        "mrr": round(
            sum(
                row[strategy_name][
                    "mrr"
                ]
                for row in rows
            )
            / len(rows),
            4
        ),

        "latency_ms": round(
            sum(
                row[strategy_name][
                    "latency_ms"
                ]
                for row in rows
            )
            / len(rows),
            2
        ),
    }


def category_distribution(
    rows,
    field
):

    result = defaultdict(Counter)

    for row in rows:

        category = (
            row.get("category")
            or "unknown"
        )

        value = row.get(
            field
        )

        if value is not None:

            result[category][
                value
            ] += 1

    return {
        category: dict(counts)
        for category, counts
        in result.items()
    }


def evaluate_rankings(
    corpus: dict, questions: list[dict], *,
    router: DecisionTreeRouter | None = None,
    training_labels: dict[str, str] | None = None,
) -> tuple[dict, list[dict]]:
    """Evaluate a prepared corpus without changing labels or metric definitions."""
    training_questions, testing_questions = split_rows(questions)
    if not training_questions or not testing_questions:
        raise ValueError("Evaluation requires explicitly marked train and test rows")

    print(
        f"Documents: "
        f"{len(corpus['pages'])} pages"
    )

    print(
        f"Chunks: "
        f"{len(corpus['chunks'])}"
    )

    print(
        f"Questions: "
        f"{len(questions)}"
    )

    rows = []
    feature_rows = []

    # --------------------------------------------------
    # Retrieval evaluation
    # --------------------------------------------------

    for index, question in enumerate(questions, start=1):

        query = question[
            "question"
        ]

        dense_results, dense_latency = (
            dense_search(
                corpus["vector_store"],
                query
            )
        )

        bm25_results, bm25_latency = (
            bm25_search(
                corpus["bm25"],
                query
            )
        )

        hybrid_results, hybrid_latency = (
            hybrid_search(
                corpus["hybrid"],
                query
            )
        )

        dense_documents = [
            document
            for document, _
            in dense_results
        ]

        bm25_documents = [
            result["document"]
            for result
            in bm25_results
        ]

        hybrid_documents = [
            result["document"]
            for result
            in hybrid_results
        ]

        strategy_metrics = {

            "dense": {
                **evaluate_documents(
                    dense_documents,
                    question
                ),
                "latency_ms":
                    dense_latency,
                "sources": [
                    source_payload(
                        document,
                        score
                    )
                    for document, score
                    in dense_results
                ],
            },

            "bm25": {
                **evaluate_documents(
                    bm25_documents,
                    question
                ),
                "latency_ms":
                    bm25_latency,
                "sources": [
                    source_payload(
                        result["document"],
                        result["score"]
                    )
                    for result
                    in bm25_results
                ],
            },

            "hybrid": {
                **evaluate_documents(
                    hybrid_documents,
                    question
                ),
                "latency_ms":
                    hybrid_latency,
                "sources": [
                    source_payload(
                        result["document"],
                        result["score"]
                    )
                    for result
                    in hybrid_results
                ],
            },
        }

        features = (
            extract_experiment_features(
                query,
                dense_results,
                bm25_results
            )
        )

        label = training_label(
            strategy_metrics
        )

        if training_labels is not None and question["split"] == "train":
            training_label_value = training_labels[question["id"]]
        else:
            training_label_value = label

        acceptable = best_strategies(
            strategy_metrics
        )

        rows.append(
            {
                "id":
                    question["id"],

                "split":
                    question["split"],

                "question":
                    query,

                "category":
                    question.get(
                        "category"
                    ),

                "relevance": {
                    "documents":
                        question.get(
                            "relevant_documents",
                            []
                        ),

                    "pages":
                        question.get(
                            "relevant_pages",
                            []
                        ),

                    "chunks":
                        question.get(
                            "relevant_chunks",
                            []
                        ),
                },

                "features":
                    features,

                "oracle_label":
                    label,

                "acceptable_labels":
                    acceptable,

                **strategy_metrics,
            }
        )

        feature_rows.append(
            {
                "id":
                    question["id"],

                "split":
                    question["split"],

                "question":
                    query,

                "category":
                    question.get(
                        "category"
                    ),

                "features":
                    features,

                "performance": {
                    f"{name}_mrr":
                        strategy_metrics[
                            name
                        ]["mrr"]
                    for name in STRATEGIES
                },

                "best_retriever":
                    training_label_value,

                "acceptable_retrievers":
                    acceptable,
            }
        )

        if index % 10 == 0:
            print(f"Evaluated {index}/{len(questions)}")

    train_rows, test_rows = split_rows(rows)

    # --------------------------------------------------
    # Oracle diagnostics
    # --------------------------------------------------

    training_oracle_distribution = Counter(
        row["oracle_label"]
        for row in train_rows
    )

    test_oracle_distribution = Counter(
        row["oracle_label"]
        for row in test_rows
    )

    training_category_distribution = Counter(
        row.get("category", "unknown")
        for row in train_rows
    )

    test_category_distribution = Counter(
        row.get("category", "unknown")
        for row in test_rows
    )

    training_oracle_by_category = (
        category_distribution(
            train_rows,
            "oracle_label"
        )
    )

    test_oracle_by_category = (
        category_distribution(
            test_rows,
            "oracle_label"
        )
    )

    # --------------------------------------------------
    # Train router
    # --------------------------------------------------

    router = router if router is not None else DecisionTreeRouter()
    train_start = time.perf_counter()
    router.fit(
        feature_rows, schema_version=FEATURE_SCHEMA_VERSION
    )
    router_training_ms = (time.perf_counter() - train_start) * 1e3

    # --------------------------------------------------
    # Router diagnostics
    # --------------------------------------------------

    print()

    print(
        "Training oracle distribution:"
    )

    print(
        dict(
            training_oracle_distribution
        )
    )

    print()

    print(
        "Test oracle distribution:"
    )

    print(
        dict(
            test_oracle_distribution
        )
    )

    print()

    print(
        "Learned router:"
    )

    print(
        router.describe()
    )

    # --------------------------------------------------
    # Test adaptive router
    # --------------------------------------------------

    distribution = Counter()

    failures = []

    for row in test_rows:

        selected = str(
            router.predict_one(
                row["features"]
            )
        )

        if selected not in STRATEGIES:

            raise ValueError(
                "Router predicted invalid "
                f"strategy: {selected}"
            )

        distribution[
            selected
        ] += 1

        selected_metrics = row[
            selected
        ]

        row["adaptive"] = {

            "selected_retriever":
                selected,

            "routing_correct":
                int(
                    selected
                    in row[
                        "acceptable_labels"
                    ]
                ),

            "recall@1":
                selected_metrics[
                    "recall@1"
                ],

            "recall@5":
                selected_metrics[
                    "recall@5"
                ],

            "mrr":
                selected_metrics[
                    "mrr"
                ],

            "sources":
                selected_metrics[
                    "sources"
                ],

            "latency_ms":
                selected_metrics[
                    "latency_ms"
                ],
        }

        # Current adaptive design computes Dense and BM25
        # retrieval signals before routing.
        row["adaptive"]["routing_overhead_ms"] = round(
            row["dense"]["latency_ms"]
            + row["bm25"]["latency_ms"],
            2
        )

        if not row[
            "adaptive"
        ]["routing_correct"]:

            failures.append(
                {
                    "id":
                        row["id"],

                    "question":
                        row["question"],

                    "category":
                        row["category"],

                    "selected":
                        selected,

                    "acceptable":
                        row[
                            "acceptable_labels"
                        ],

                    "selected_mrr":
                        row[selected][
                            "mrr"
                        ],

                    "best_mrr":
                        max(
                            row[name]["mrr"]
                            for name
                            in STRATEGIES
                        ),
                }
            )

    # --------------------------------------------------
    # Adaptive summary
    # --------------------------------------------------

    adaptive_summary = summarize(
        test_rows,
        "adaptive"
    )

    adaptive_summary[
        "routing_accuracy"
    ] = round(
        sum(
            row["adaptive"][
                "routing_correct"
            ]
            for row in test_rows
        )
        / len(test_rows),
        4
    ) if test_rows else 0.0

    adaptive_summary[
        "routing_overhead_ms"
    ] = round(
        sum(
            row["adaptive"][
                "routing_overhead_ms"
            ]
            for row in test_rows
        )
        / len(test_rows),
        2
    ) if test_rows else 0.0

    # --------------------------------------------------
    # Routing distribution by category
    # --------------------------------------------------

    routing_distribution_by_category = {}

    for row in test_rows:
        category = row.get("category", "unknown")
        selected = row["adaptive"]["selected_retriever"]

        if category not in routing_distribution_by_category:
            routing_distribution_by_category[category] = Counter()

        routing_distribution_by_category[category][selected] += 1

    routing_distribution_by_category = {
        category: dict(counts)
        for category, counts in routing_distribution_by_category.items()
    }
    # --------------------------------------------------
    # Final summaries
    # --------------------------------------------------

    summaries = {

        "baselines": {
            name:
                summarize(
                    test_rows,
                    name
                )
            for name
            in STRATEGIES
        },

        "adaptive":
            adaptive_summary,
    }

    # --------------------------------------------------
    # Report
    # --------------------------------------------------

    report = {

        "corpus": {
            "collection_name":
                corpus[
                    "collection_name"
                ],

            "persist_directory":
                corpus[
                    "persist_directory"
                ],

            **corpus_counts(
                corpus
            ),
        },

        "train_question_count":
            len(train_rows),

        "test_question_count":
            len(test_rows),

        "feature_schema_version": FEATURE_SCHEMA_VERSION,
        "feature_names": list(FEATURE_NAMES),

        "router": {

            "type":
                router.__class__.__name__,

            "max_depth":
                router.max_depth,

            "random_state":
                router.random_state,

            "description":
                router.describe(),

            "training_sample_count": len(train_rows),
            "training_ms": router_training_ms,
        },

        "dataset_distribution": {

            "training_categories":
                dict(
                    training_category_distribution
                ),

            "test_categories":
                dict(
                    test_category_distribution
                ),

            "training_oracle":
                dict(
                    training_oracle_distribution
                ),

            "test_oracle":
                dict(
                    test_oracle_distribution
                ),

            "training_oracle_by_category":
                training_oracle_by_category,

            "test_oracle_by_category":
                test_oracle_by_category,
        },

        "summary":
            summaries,

        "routing_distribution":
            dict(distribution),

        "routing_distribution_by_category":
            routing_distribution_by_category,

        "failure_cases":
            failures,

        "test_results": test_rows,
        "rows": rows,
    }

    # --------------------------------------------------
    # Console output
    # --------------------------------------------------

    print()

    print(
        "Training oracle distribution:",
        dict(
            training_oracle_distribution
        )
    )

    print(
        "Test oracle distribution:",
        dict(
            test_oracle_distribution
        )
    )

    print()

    print(
        "Held-out summary"
    )

    print(
        json.dumps(
            summaries,
            indent=4
        )
    )

    print()

    print(
        "Routing distribution:",
        dict(distribution)
    )

    print()

    print(
        "Routing distribution by category:"
    )

    for category, counts in (
        routing_distribution_by_category.items()
    ):

        print(
            f"  {category:<15}",
            counts
        )

    print()

    print(
        f"Routing failures: "
        f"{len(failures)}"
    )

    for failure in failures[:10]:
        print(json.dumps(failure, ensure_ascii=True))
    return report, feature_rows


def evaluate(
    question_path: Path = QUESTIONS_FILE,
    *,
    documents_dir: Path = DOCUMENTS_DIR,
    index_dir: Path = Path(EXPERIMENT_PERSIST_DIRECTORY),
    runs_dir: Path = DEFAULT_RUNS_DIR,
) -> dict:
    """Use a disposable copy of the saved index and write fresh run outputs."""
    question_path = Path(question_path)
    dataset_bytes = question_path.read_bytes()
    questions = json.loads(dataset_bytes)
    if not isinstance(questions, list):
        raise ValueError("Evaluation questions must be a JSON list")

    documents_dir = Path(documents_dir)
    index_dir = Path(index_dir)

    def pdf_fingerprints() -> dict[str, str]:
        paths = [
            path for path in documents_dir.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf"
        ]
        return file_inventory(documents_dir, paths)

    pdfs = pdf_fingerprints()
    original_index_files = index_files(index_dir)
    fingerprints = file_inventory(index_dir, original_index_files)
    corpus_provenance = {
        "pdf_directory": str(documents_dir.resolve()),
        "pdf_sha256": pdfs,
        "index_directory": str(index_dir.resolve()),
        "index_sha256": fingerprints,
    }

    with experiment_run(
        dataset=question_path,
        dataset_bytes=dataset_bytes,
        corpus=corpus_provenance,
        runs_dir=Path(runs_dir),
    ) as run_dir:
        with TemporaryDirectory(prefix="adaptive-rag-index-") as scratch:
            index_copy = Path(scratch)
            for source in original_index_files:
                target = index_copy / source.relative_to(index_dir)
                target.parent.mkdir(parents=True, exist_ok=True)
                copy2(source, target)
            copied_hashes = file_inventory(index_copy, index_files(index_copy))
            if copied_hashes != fingerprints:
                raise RuntimeError("The copied Chroma index failed SHA-256 verification")
            corpus_provenance["chroma"] = collection_metadata(
                index_copy, EXPERIMENT_COLLECTION_NAME
            )

            corpus = build_corpus(
                documents_dir=str(documents_dir),
                persist_directory=str(index_copy),
                use_existing_index=True,
            )
            try:
                corpus["persist_directory"] = str(index_dir)
                report, feature_rows = evaluate_rankings(corpus, questions)
            finally:
                corpus["vector_store"]._client.close()

        final_index = file_inventory(index_dir, index_files(index_dir))
        if pdf_fingerprints() != pdfs or final_index != fingerprints:
            raise RuntimeError(
                "The source corpus or Chroma index changed during the run"
            )
        report["question_file"] = str(question_path)
        report["run_id"] = run_dir.name
        write_json(run_dir / OUTPUT_NAMES["results"], report)
        write_json(run_dir / OUTPUT_NAMES["features"], feature_dataset(feature_rows))

    print(f"Run artifacts saved to {run_dir}")
    return report


def main() -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--questions", type=Path, default=QUESTIONS_FILE)
    parser.add_argument("--documents-dir", type=Path, default=DOCUMENTS_DIR)
    parser.add_argument(
        "--index-dir", type=Path, default=Path(EXPERIMENT_PERSIST_DIRECTORY)
    )
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    args = parser.parse_args()
    return evaluate(
        args.questions,
        documents_dir=args.documents_dir,
        index_dir=args.index_dir,
        runs_dir=args.runs_dir,
    )


if __name__ == "__main__":
    main()
