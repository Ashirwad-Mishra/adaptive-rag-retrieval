from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.dense_retriever import document_id


class HybridRetriever:

    def __init__(
        self,
        documents,
        dense_retriever,
        dense_k=10,
        bm25_k=10,
        rrf_k=60
    ):

        self.documents = documents

        self.dense_retriever = dense_retriever

        self.bm25_retriever = BM25Retriever(
            documents
        )

        self.dense_k = dense_k
        self.bm25_k = bm25_k
        self.rrf_k = rrf_k

    def retrieve(self, query: str, k=5):

        dense_results = (
            self.dense_retriever.similarity_search(
                query,
                k=self.dense_k
            )
        )

        bm25_results = (
            self.bm25_retriever.retrieve(
                query,
                k=self.bm25_k
            )
        )

        scores = {}
        documents_by_id = {}

        # Dense ranking

        for rank, document in enumerate(
            dense_results,
            start=1
        ):

            doc_id = document_id(document)

            documents_by_id[doc_id] = document

            scores[doc_id] = (
                scores.get(doc_id, 0)
                + 1 / (self.rrf_k + rank)
            )

        # BM25 ranking

        for rank, result in enumerate(
            bm25_results,
            start=1
        ):

            document = result["document"]

            doc_id = document_id(document)

            documents_by_id[doc_id] = document

            scores[doc_id] = (
                scores.get(doc_id, 0)
                + 1 / (self.rrf_k + rank)
            )

        ranked_documents = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        results = []

        for doc_id, score in ranked_documents[:k]:

            results.append({
                "document": documents_by_id[doc_id],
                "score": score
            })

        return results