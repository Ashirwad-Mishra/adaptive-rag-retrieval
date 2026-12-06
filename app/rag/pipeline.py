import time
from pathlib import Path

from app.retrieval.dense_retriever import create_vector_store
from app.retrieval.bm25_retriever import BM25Retriever
from app.retrieval.hybrid_retriever import HybridRetriever

from app.adaptive.features import extract_features
from app.adaptive.feature_dataset import LEGACY_FEATURE_PATH, load_feature_dataset
from app.adaptive.router import STRATEGIES, DecisionTreeRouter
from app.research_config import RETRIEVAL_K


class RAGPipeline:

    def __init__(
        self,
        documents,
        provider_name="gemini",
        k: int = RETRIEVAL_K,
        *,
        feature_path: Path = LEGACY_FEATURE_PATH,
    ):
        from app.generation.factory import get_llm_provider


        self.documents = documents
        self.k = k
        self.provider_name = provider_name

        # -------------------------
        # Dense retrieval
        # -------------------------

        self.vector_store = create_vector_store(
            documents,
            persist_directory=None,
            collection_name="adaptive_rag_pipeline"
        )

        # -------------------------
        # BM25 retrieval
        # -------------------------

        self.bm25 = BM25Retriever(
            documents
        )

        # -------------------------
        # Hybrid retrieval
        # -------------------------

        self.hybrid = HybridRetriever(
            documents=documents,
            dense_retriever=self.vector_store
        )

        # -------------------------
        # Adaptive router
        # -------------------------

        self.router = self._load_router(Path(feature_path))

        # -------------------------
        # LLM
        # -------------------------

        self.llm = get_llm_provider(
            provider_name
        )

    def _load_router(self, feature_path: Path) -> DecisionTreeRouter:
        router = DecisionTreeRouter()
        if feature_path == LEGACY_FEATURE_PATH and not feature_path.exists():
            print("WARNING: feature dataset not found. Using hybrid fallback.")
            return router

        payload = load_feature_dataset(feature_path)
        return router.fit(
            payload["rows"], schema_version=payload["feature_schema_version"]
        )

    def _dense_results(self, question, k=None):

        return (
            self.vector_store
            .similarity_search_with_score(
                question,
                k=k or self.k
            )
        )

    def _bm25_results(self, question, k=None):

        return self.bm25.retrieve(
            question,
            k=k or self.k
        )

    def _hybrid_results(self, question, k=None):

        return self.hybrid.retrieve(
            question,
            k=k or self.k
        )

    def _retrieve(
        self,
        question,
        strategy,
        k,
        dense_results=None,
        bm25_results=None
    ):
        if strategy == "dense":
            return (
                dense_results
                if dense_results is not None and k == self.k
                else self._dense_results(question, k=k)
            )

        if strategy == "bm25":
            return (
                bm25_results
                if bm25_results is not None and k == self.k
                else self._bm25_results(question, k=k)
            )

        return self._hybrid_results(question, k=k)

    def _get_documents(self, results, strategy):

        if strategy == "dense":

            return [
                document
                for document, score
                in results
            ]

        return [
            result["document"]
            for result in results
        ]

    def _get_scores(self, results, strategy):

        if strategy == "dense":

            return [
                float(score)
                for document, score
                in results
            ]

        return [
            float(result["score"])
            for result in results
        ]

    def _context_from_documents(self, documents):
        return "\n\n".join(
            document.page_content
            for document in documents
        )

    def _normalize_evidence_check(self, text):
        normalized = text.strip().upper()

        if normalized.startswith("SUFFICIENT"):
            return "SUFFICIENT", True

        if normalized.startswith("INSUFFICIENT"):
            return "INSUFFICIENT", False

        return "INSUFFICIENT", False

    def _check_evidence_sufficiency(
        self,
        question,
        context
    ):
        evidence_check_prompt = f"""
You are evaluating retrieved evidence for a
question-answering system.

Question:
{question}

Retrieved Evidence:
{context}

Determine whether the retrieved evidence is
SUFFICIENT to answer the question accurately.

Return exactly one word:

SUFFICIENT

or

INSUFFICIENT

Do not provide an explanation.
"""

        evidence_start = time.perf_counter()

        raw_result = self.llm.generate(
            evidence_check_prompt
        )

        latency = time.perf_counter() - evidence_start

        evidence_check, sufficient = (
            self._normalize_evidence_check(raw_result)
        )

        return {
            "raw": raw_result,
            "check": evidence_check,
            "sufficient": sufficient,
            "latency": latency
        }

    def _escalation_strategy(self, strategy):
        if strategy in ("dense", "bm25"):
            return "hybrid", max(10, self.k * 2)

        return "hybrid", max(10, self.k * 2)

    def _source_payload(
        self,
        documents,
        scores
    ):
        sources = []

        for document, score in zip(
            documents,
            scores
        ):

            sources.append({
                "source": document.metadata.get(
                    "source"
                ),
                "document_name": document.metadata.get(
                    "document_name"
                ),
                "page": document.metadata.get(
                    "page_number",
                    document.metadata.get("page")
                ),
                "chunk_id": document.metadata.get(
                    "chunk_id"
                ),
                "score": score
            })

        return sources

    def query(self, question: str):

        total_start = time.perf_counter()

        # ==================================================
        # STEP 1 - Run Dense + BM25 for routing features
        # ==================================================

        routing_start = time.perf_counter()

        dense_results = self._dense_results(
            question
        )

        bm25_results = self._bm25_results(
            question
        )

        features = extract_features(
            question,
            dense_results,
            bm25_results
        )

        # ==================================================
        # STEP 2 - Adaptive strategy selection
        # ==================================================

        strategy = str(
            self.router.predict_one(
                features
            )
        )

        if strategy not in STRATEGIES:
            strategy = "hybrid"

        routing_latency = (
            time.perf_counter() - routing_start
        )

        # ==================================================
        # STEP 3 - Execute selected retriever
        # ==================================================

        retrieval_start = time.perf_counter()

        results = self._retrieve(
            question,
            strategy,
            self.k,
            dense_results=dense_results,
            bm25_results=bm25_results
        )

        retrieval_latency = (
            time.perf_counter() - retrieval_start
        )

        # ==================================================
        # STEP 4 - Extract evidence
        # ==================================================

        documents = self._get_documents(
            results,
            strategy
        )

        scores = self._get_scores(
            results,
            strategy
        )

        context = self._context_from_documents(
            documents
        )

        # ==================================================
        # STEP 5 - Evidence sufficiency check
        # ==================================================

        evidence_check = self._check_evidence_sufficiency(
            question,
            context
        )

        evidence_latency = evidence_check["latency"]
        initial_evidence_sufficient = evidence_check[
            "sufficient"
        ]
        final_strategy = strategy
        final_k = self.k
        final_results = results
        final_documents = documents
        final_scores = scores
        final_context = context
        final_evidence_check = evidence_check
        adaptation_triggered = False
        retrieval_attempts = 1
        escalation_reason = None

        # ==================================================
        # STEP 6 - Adaptive retrieval escalation
        # ==================================================

        if not initial_evidence_sufficient:
            adaptation_triggered = True
            escalation_reason = (
                "Initial retrieved evidence was insufficient."
            )
            final_strategy, final_k = (
                self._escalation_strategy(strategy)
            )
            retrieval_attempts += 1

            escalation_start = time.perf_counter()

            final_results = self._retrieve(
                question,
                final_strategy,
                final_k
            )

            retrieval_latency += (
                time.perf_counter()
                - escalation_start
            )

            final_documents = self._get_documents(
                final_results,
                final_strategy
            )

            final_scores = self._get_scores(
                final_results,
                final_strategy
            )

            final_context = self._context_from_documents(
                final_documents
            )

            final_evidence_check = (
                self._check_evidence_sufficiency(
                    question,
                    final_context
                )
            )

            evidence_latency += final_evidence_check[
                "latency"
            ]

        # ==================================================
        # STEP 7 - Generate answer
        # ==================================================

        answer_prompt = f"""
You are a helpful question-answering assistant.

Answer the question using ONLY the provided
retrieved evidence.

If the answer cannot be found in the evidence,
say that the information is not available in
the provided documents.

Retrieved Evidence:
{final_context}

Question:
{question}

Answer:
"""

        generation_start = time.perf_counter()

        answer = self.llm.generate(
            answer_prompt
        )

        generation_latency = (
            time.perf_counter()
            - generation_start
        )

        total_latency = (
            time.perf_counter()
            - total_start
        )

        # ==================================================
        # STEP 8 - Sources
        # ==================================================

        sources = self._source_payload(
            final_documents,
            final_scores
        )

        # ==================================================
        # RESULT
        # ==================================================

        return {

            "question": question,

            "answer": answer,

            "model": self.llm.model_name(),

            "provider": self.provider_name,

            "retriever": strategy,

            "final_retriever": final_strategy,

            "routing_latency_ms": round(
                routing_latency * 1000,
                2
            ),

            "retrieval_latency_ms": round(
                retrieval_latency * 1000,
                2
            ),

            "evidence_check_latency_ms": round(
                evidence_latency * 1000,
                2
            ),

            "generation_latency_ms": round(
                generation_latency * 1000,
                2
            ),

            "total_latency_ms": round(
                total_latency * 1000,
                2
            ),

            "k": final_k,

            "evidence_sufficient": (
                final_evidence_check["sufficient"]
            ),

            "evidence_check": final_evidence_check[
                "check"
            ],

            "initial_evidence_sufficient": (
                initial_evidence_sufficient
            ),

            "final_evidence_sufficient": (
                final_evidence_check["sufficient"]
            ),

            "adaptation_triggered": (
                adaptation_triggered
            ),

            "retrieval_attempts": retrieval_attempts,

            "escalation_reason": escalation_reason,

            "features": features,

            "sources": sources
        }
