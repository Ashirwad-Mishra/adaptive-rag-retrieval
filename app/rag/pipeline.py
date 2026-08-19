import time

from app.retrieval.dense_retriever import (
    create_vector_store,
    get_retriever
)

from app.generation.factory import get_llm_provider


class RAGPipeline:

    def __init__(
        self,
        documents,
        provider_name="gemini",
        k=5
    ):

        self.vector_store = create_vector_store(
            documents
        )

        self.retriever = get_retriever(
            self.vector_store,
            k=k
        )

        self.llm = get_llm_provider(
            provider_name
        )

        self.k = k
        self.provider_name = provider_name

    def query(self, question: str):

        retrieval_start = time.perf_counter()

        documents_with_scores = (
            self.vector_store.similarity_search_with_score(
                question,
                k=self.k
            )
        )

        retrieval_latency = (
            time.perf_counter() - retrieval_start
        )

        documents = [
            document
            for document, score
            in documents_with_scores
        ]

        scores = [
            score
            for document, score
            in documents_with_scores
        ]

        context = "\n\n".join(
            document.page_content
            for document in documents
        )

        prompt = f"""
You are a helpful question-answering assistant.

Answer the question using ONLY the provided context.

If the answer cannot be found in the context,
say that the information is not available in
the provided documents.

Context:
{context}

Question:
{question}

Answer:
"""

        generation_start = time.perf_counter()

        answer = self.llm.generate(prompt)

        generation_latency = (
            time.perf_counter() - generation_start
        )

        sources = []

        for document, score in documents_with_scores:

            sources.append({
                "source": document.metadata.get("source"),
                "page": document.metadata.get("page"),
                "score": score
            })

        return {
            "question": question,
            "answer": answer,
            "model": self.llm.model_name(),
            "provider": self.provider_name,
            "retriever": "dense",
            "k": self.k,
            "retrieval_latency_ms": round(
                retrieval_latency * 1000,
                2
            ),
            "generation_latency_ms": round(
                generation_latency * 1000,
                2
            ),
            "total_latency_ms": round(
                (retrieval_latency + generation_latency)
                * 1000,
                2
            ),
            "sources": sources
        }