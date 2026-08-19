import json
from pathlib import Path

from app.ingestion.pdf_loader import load_pdf
from app.chunking.text_splitter import split_documents

from app.retrieval.dense_retriever import (
    create_vector_store
)

from app.retrieval.bm25_retriever import (
    BM25Retriever
)

from app.retrieval.hybrid_retriever import (
    HybridRetriever
)


QUESTIONS_FILE = Path(
    "data/evaluation/questions.json"
)


def load_questions():

    with QUESTIONS_FILE.open(
        "r",
        encoding="utf-8"
    ) as file:

        return json.load(file)


def calculate_recall_at_k(
    retrieved_pages,
    relevant_pages,
    k
):

    retrieved = set(
        retrieved_pages[:k]
    )

    relevant = set(
        relevant_pages
    )

    return int(
        len(retrieved & relevant) > 0
    )


def calculate_reciprocal_rank(
    retrieved_pages,
    relevant_pages
):

    relevant = set(
        relevant_pages
    )

    for rank, page in enumerate(
        retrieved_pages,
        start=1
    ):

        if page in relevant:

            return 1 / rank

    return 0.0


def evaluate():

    documents = load_pdf(
        "data/documents/3777378.pdf"
    )

    chunks = split_documents(
        documents
    )

    print(
        f"Pages: {len(documents)}"
    )

    print(
        f"Chunks: {len(chunks)}"
    )

    vector_store = create_vector_store(
        chunks
    )

    bm25 = BM25Retriever(
        chunks
    )

    hybrid = HybridRetriever(
        documents=chunks,
        dense_retriever=vector_store,
        dense_k=10,
        bm25_k=10,
        rrf_k=60
    )

    questions = load_questions()

    results = []

    for question in questions:

        query = question["question"]
        relevant_pages = question[
            "relevant_pages"
        ]

        # -------------------------
        # Dense
        # -------------------------

        dense_results = (
            vector_store.similarity_search(
                query,
                k=5
            )
        )

        dense_pages = [
            document.metadata.get("page")
            for document in dense_results
        ]

        # -------------------------
        # BM25
        # -------------------------

        bm25_results = bm25.retrieve(
            query,
            k=5
        )

        bm25_pages = [
            result["document"].metadata.get(
                "page"
            )
            for result in bm25_results
        ]

        # -------------------------
        # Hybrid
        # -------------------------

        hybrid_results = hybrid.retrieve(
            query,
            k=5
        )

        hybrid_pages = [
            result["document"].metadata.get(
                "page"
            )
            for result in hybrid_results
        ]

        results.append({
            "id": question["id"],
            "question": query,
            "relevant_pages": relevant_pages,

            "dense": {
                "pages": dense_pages,
                "recall@1": calculate_recall_at_k(
                    dense_pages,
                    relevant_pages,
                    1
                ),
                "recall@5": calculate_recall_at_k(
                    dense_pages,
                    relevant_pages,
                    5
                ),
                "mrr": calculate_reciprocal_rank(
                    dense_pages,
                    relevant_pages
                )
            },

            "bm25": {
                "pages": bm25_pages,
                "recall@1": calculate_recall_at_k(
                    bm25_pages,
                    relevant_pages,
                    1
                ),
                "recall@5": calculate_recall_at_k(
                    bm25_pages,
                    relevant_pages,
                    5
                ),
                "mrr": calculate_reciprocal_rank(
                    bm25_pages,
                    relevant_pages
                )
            },

            "hybrid": {
                "pages": hybrid_pages,
                "recall@1": calculate_recall_at_k(
                    hybrid_pages,
                    relevant_pages,
                    1
                ),
                "recall@5": calculate_recall_at_k(
                    hybrid_pages,
                    relevant_pages,
                    5
                ),
                "mrr": calculate_reciprocal_rank(
                    hybrid_pages,
                    relevant_pages
                )
            }
        })

    output_file = Path(
        "data/evaluation/results.json"
    )

    with output_file.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            results,
            file,
            indent=4
        )

    print(
        f"\nSaved results to: {output_file}"
    )


if __name__ == "__main__":
    evaluate()