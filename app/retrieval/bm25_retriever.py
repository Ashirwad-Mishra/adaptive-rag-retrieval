import re

from rank_bm25 import BM25Okapi

from app.research_config import BM25_B, BM25_EPSILON, BM25_K1, RETRIEVAL_K


def tokenize(text: str):

    text = text.lower()

    return re.findall(
        r"\b[a-z0-9]+(?:-[a-z0-9]+)*\b",
        text
    )


class BM25Retriever:

    def __init__(self, documents):

        self.documents = documents

        tokenized_documents = [
            tokenize(document.page_content)
            for document in documents
        ]

        self.bm25 = BM25Okapi(
            tokenized_documents, k1=BM25_K1, b=BM25_B, epsilon=BM25_EPSILON
        )

    def retrieve(self, query: str, k: int = RETRIEVAL_K):

        tokenized_query = tokenize(query)

        scores = self.bm25.get_scores(
            tokenized_query
        )

        ranked_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True
        )[:k]

        results = []

        for index in ranked_indices:

            results.append({
                "document": self.documents[index],
                "score": float(scores[index])
            })

        return results