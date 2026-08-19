import re

from rank_bm25 import BM25Okapi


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
            tokenized_documents
        )

    def retrieve(self, query: str, k=5):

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