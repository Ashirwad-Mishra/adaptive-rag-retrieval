"""Synthetic records and ranked results for offline tests."""

from types import SimpleNamespace


def document(chunk_id: str):
    return SimpleNamespace(
        page_content=f"Synthetic text for {chunk_id}",
        metadata={
            "source": "synthetic.pdf",
            "document_name": "synthetic.pdf",
            "page_number": 1,
            "chunk_id": chunk_id,
        },
    )


class DenseSearch:
    def __init__(self, rankings):
        self.rankings = rankings

    def similarity_search_with_score(self, query, k):
        return self.rankings[query][:k]

    def similarity_search(self, query, k):
        return [doc for doc, _ in self.rankings[query][:k]]


class LexicalSearch:
    def __init__(self, rankings):
        self.rankings = rankings

    def retrieve(self, query, k):
        return self.rankings[query][:k]


def result(doc, score):
    return {"document": doc, "score": score}
