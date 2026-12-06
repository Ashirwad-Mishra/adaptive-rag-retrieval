"""Retrieval-first run for a route selected solely from query text."""

from dataclasses import dataclass
from time import perf_counter_ns
from typing import Callable, Literal, Protocol, Sequence, TypedDict

from langchain_core.documents import Document

from app.adaptive.query_features import (
    QueryFeatures, extract_query_features, preprocess_query,
)
from app.adaptive.query_routing import Router, Strategy
from app.research_config import RETRIEVAL_K
from app.retrieval.hybrid_retriever import HybridRetriever

Phase = Literal["initial", "escalation"]


class ScoredHit(TypedDict):
    document: Document
    score: float


class DenseSearch(Protocol):
    def __call__(self, query: str, *, k: int) -> Sequence[Document]: ...


class LexicalSearch(Protocol):
    def __call__(self, query: str, *, k: int) -> Sequence[ScoredHit]: ...


class Fusion(Protocol):
    def __call__(
        self, dense_results: Sequence[Document], bm25_results: Sequence[ScoredHit], *, k: int,
    ) -> Sequence[ScoredHit]: ...


def cutoff(value: int) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("Retrieval cutoff must be a positive integer")
    return value


@dataclass(frozen=True)
class RetrievalBackends:
    dense: DenseSearch
    bm25: LexicalSearch
    fuse: Fusion
    dense_candidate_k: int
    bm25_candidate_k: int

    def __post_init__(self) -> None:
        cutoff(self.dense_candidate_k)
        cutoff(self.bm25_candidate_k)

    @classmethod
    def from_hybrid(cls, hybrid: HybridRetriever) -> "RetrievalBackends":
        """Share the existing retrievers and RRF implementation."""
        return cls(hybrid.dense_retriever.similarity_search, hybrid.bm25_retriever.retrieve,
                   hybrid.fuse, hybrid.dense_k, hybrid.bm25_k)


@dataclass(frozen=True)
class Hit:
    document: Document
    score: float | None


@dataclass(frozen=True)
class Evidence:
    strategy: Strategy
    items: tuple[Hit, ...]


@dataclass(frozen=True)
class RetrievalPlan:
    strategy: Strategy
    cutoff: int
    dense_k: int | None
    bm25_k: int | None


@dataclass(frozen=True)
class RetrievalPlanner:
    """Plan rankings without access to a retriever or request cache."""

    dense_candidate_k: int
    bm25_candidate_k: int

    def plan(
        self, strategy: Strategy, *, k: int, hybrid_depths: tuple[int, int] | None = None,
    ) -> RetrievalPlan:
        cutoff(k)
        if not isinstance(strategy, Strategy):
            raise ValueError("Unknown retrieval strategy")
        if strategy is Strategy.HYBRID:
            dense_k, bm25_k = self.dense_candidate_k, self.bm25_candidate_k
            if hybrid_depths is not None:
                dense_k, bm25_k = map(cutoff, hybrid_depths)
            return RetrievalPlan(strategy, k, dense_k, bm25_k)
        if hybrid_depths is not None:
            raise ValueError("Hybrid depths require a hybrid strategy")
        return RetrievalPlan(strategy, k, k if strategy is Strategy.DENSE else None,
                             k if strategy is Strategy.BM25 else None)


@dataclass(frozen=True)
class RetrievalOperation:
    phase: Phase
    component: Literal["dense", "bm25", "fusion"]
    cutoff: int
    cache_reused: bool
    elapsed_ns: int
    succeeded: bool


@dataclass(frozen=True)
class RetrievalAccounting:
    dense_calls: int
    bm25_calls: int
    cache_reuses: int
    escalation_dense_calls: int
    escalation_bm25_calls: int
    operations: tuple[RetrievalOperation, ...]


class RequestRetrieval:
    """Cache exact-cutoff backend rankings for a single normalized query."""

    def __init__(self, query: str, backends: RetrievalBackends) -> None:
        self._query = query
        self._backends = backends
        self.planner = RetrievalPlanner(backends.dense_candidate_k, backends.bm25_candidate_k)
        self._dense_cache: dict[int, tuple[Document, ...]] = {}
        self._bm25_cache: dict[int, tuple[ScoredHit, ...]] = {}
        self._operations: list[RetrievalOperation] = []

    def _dense(self, k: int, phase: Phase) -> tuple[Document, ...]:
        reused = k in self._dense_cache
        started = perf_counter_ns()
        succeeded = False
        try:
            if not reused:
                self._dense_cache[k] = tuple(self._backends.dense(self._query, k=k))
            succeeded = True
            return self._dense_cache[k]
        finally:
            self._operations.append(
                RetrievalOperation(phase, "dense", k, reused, perf_counter_ns() - started, succeeded)
            )

    def _bm25(self, k: int, phase: Phase) -> tuple[ScoredHit, ...]:
        reused = k in self._bm25_cache
        started = perf_counter_ns()
        succeeded = False
        try:
            if not reused:
                self._bm25_cache[k] = tuple(self._backends.bm25(self._query, k=k))
            succeeded = True
            return self._bm25_cache[k]
        finally:
            self._operations.append(
                RetrievalOperation(phase, "bm25", k, reused, perf_counter_ns() - started, succeeded)
            )

    def retrieve(self, strategy: Strategy, *, k: int, phase: Phase) -> Evidence:
        return self.execute(self.plan(strategy, k=k), phase=phase)

    def plan(
        self, strategy: Strategy, *, k: int, hybrid_depths: tuple[int, int] | None = None,
    ) -> RetrievalPlan:
        return self.planner.plan(strategy, k=k, hybrid_depths=hybrid_depths)

    def additional_calls(self, plan: RetrievalPlan) -> int:
        return (int(plan.dense_k is not None and plan.dense_k not in self._dense_cache)
                + int(plan.bm25_k is not None and plan.bm25_k not in self._bm25_cache))

    def execute(
        self, plan: RetrievalPlan, *, phase: Phase, check_time: Callable[[], None] | None = None,
    ) -> Evidence:
        if phase not in ("initial", "escalation"):
            raise ValueError("Unknown retrieval phase")
        strategy, k = plan.strategy, plan.cutoff
        if strategy is Strategy.HYBRID and plan.dense_k is not None and plan.bm25_k is not None:
            expected = self.plan(strategy, k=k, hybrid_depths=(plan.dense_k, plan.bm25_k))
        else:
            expected = self.plan(strategy, k=k)
        if plan != expected:
            raise ValueError("Invalid retrieval plan")
        if check_time is not None:
            check_time()
        dense = self._dense(plan.dense_k, phase) if plan.dense_k is not None else ()
        if check_time is not None and plan.bm25_k is not None:
            check_time()
        bm25 = self._bm25(plan.bm25_k, phase) if plan.bm25_k is not None else ()
        if strategy is Strategy.DENSE:
            return Evidence(strategy, tuple(Hit(document, None) for document in dense))
        if strategy is Strategy.BM25:
            return Evidence(strategy, scored(bm25))
        if check_time is not None:
            check_time()
        started = perf_counter_ns()
        succeeded = False
        try:
            items = scored(self._backends.fuse(dense, bm25, k=k))
            succeeded = True
            return Evidence(strategy, items)
        finally:
            self._operations.append(
                RetrievalOperation(phase, "fusion", k, False, perf_counter_ns() - started, succeeded)
            )

    def accounting(self) -> RetrievalAccounting:
        operations = tuple(self._operations)
        dense_calls = [op for op in operations if op.component == "dense" and not op.cache_reused]
        bm25_calls = [op for op in operations if op.component == "bm25" and not op.cache_reused]
        return RetrievalAccounting(
            len(dense_calls), len(bm25_calls), sum(op.cache_reused for op in operations),
            sum(op.phase == "escalation" for op in dense_calls),
            sum(op.phase == "escalation" for op in bm25_calls), operations,
        )


def scored(results: Sequence[ScoredHit]) -> tuple[Hit, ...]:
    return tuple(Hit(hit["document"], hit["score"]) for hit in results)


@dataclass(frozen=True)
class InitialTimings:
    preprocessing_ns: int
    feature_extraction_ns: int
    router_inference_ns: int
    retrieval_ns: int
    total_ns: int


@dataclass(frozen=True)
class InitialRun:
    normalized_query: str
    features: QueryFeatures
    evidence: Evidence
    timings: InitialTimings
    initial_accounting: RetrievalAccounting
    request: RequestRetrieval


@dataclass(frozen=True)
class RoutedRequest:
    normalized_query: str
    features: QueryFeatures
    plan: RetrievalPlan
    request: RequestRetrieval
    timings: InitialTimings


class QueryRoutedRetrieval:
    def __init__(self, router: Router, backends: RetrievalBackends) -> None:
        self._router = router
        self._backends = backends

    def prepare(self, query: str, *, k: int = RETRIEVAL_K) -> RoutedRequest:
        start = perf_counter_ns()
        cutoff(k)
        prepared = preprocess_query(query)
        after_preprocess = perf_counter_ns()
        features = extract_query_features(prepared)
        after_features = perf_counter_ns()
        strategy = self._router.select(features)
        if not isinstance(strategy, Strategy):
            raise ValueError("Router did not return a supported Strategy")
        after_routing = perf_counter_ns()
        request = RequestRetrieval(prepared.text, self._backends)
        plan = request.plan(strategy, k=k)
        return RoutedRequest(
            prepared.text, features, plan, request,
            InitialTimings(after_preprocess - start, after_features - after_preprocess,
                           after_routing - after_features, 0, perf_counter_ns() - start),
        )

    def run(self, query: str, *, k: int = RETRIEVAL_K) -> InitialRun:
        start = perf_counter_ns()
        routed = self.prepare(query, k=k)
        before_retrieval = perf_counter_ns()
        evidence = routed.request.execute(routed.plan, phase="initial")
        after_retrieval = perf_counter_ns()
        accounting = routed.request.accounting()
        timings = routed.timings
        return InitialRun(
            routed.normalized_query, routed.features, evidence,
            InitialTimings(timings.preprocessing_ns, timings.feature_extraction_ns,
                           timings.router_inference_ns, after_retrieval - before_retrieval,
                           perf_counter_ns() - start),
            accounting, routed.request,
        )


@dataclass(frozen=True)
class SufficiencyAssessment:
    status: Literal["sufficient", "insufficient", "uncertain"]
    rationale: str


@dataclass(frozen=True)
class EscalationAction:
    strategy: Strategy
    cutoff: int


@dataclass(frozen=True)
class GroundedAnswer:
    text: str | None
    evidence_ids: tuple[str, ...]
    abstention_reason: str | None = None


class SufficiencyAssessor(Protocol):
    """Stage 5 boundary. No assessment algorithm is supplied."""

    def assess(self, query: str, evidence: Evidence) -> SufficiencyAssessment: ...


class EscalationPolicy(Protocol):
    """Stage 6 boundary. Decisions can reuse a RequestRetrieval instance."""

    def next_action(
        self, run: InitialRun, assessment: SufficiencyAssessment, previous: Sequence[Evidence],
    ) -> EscalationAction | None: ...


class GroundedAnswerer(Protocol):
    """Stage 7 boundary for a grounded answer or explicit abstention."""

    def answer(
        self, query: str, evidence: Sequence[Evidence], assessment: SufficiencyAssessment,
    ) -> GroundedAnswer: ...
