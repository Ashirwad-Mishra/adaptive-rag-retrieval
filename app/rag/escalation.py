"""Interchangeable retrieval escalation policies. Budget enforcement is separate."""

from dataclasses import dataclass
from typing import Protocol, Sequence

from app.adaptive.query_routing import Strategy
from app.rag.query_routed import RetrievalPlan, RetrievalPlanner, cutoff
from app.rag.sufficiency import Assessment, AssessmentState


@dataclass(frozen=True)
class EscalationChoice:
    plan: RetrievalPlan
    reason: str


class EscalationPolicy(Protocol):
    def next_action(
        self, planner: RetrievalPlanner, assessment: Assessment, previous: Sequence[RetrievalPlan],
    ) -> EscalationChoice | None: ...


@dataclass(frozen=True)
class NoEscalation:
    def next_action(
        self, planner: RetrievalPlanner, assessment: Assessment, previous: Sequence[RetrievalPlan],
    ) -> EscalationChoice | None:
        return None


@dataclass(frozen=True)
class FixedHybridFallback:
    fallback_k: int = 10

    def __post_init__(self) -> None:
        cutoff(self.fallback_k)

    def next_action(
        self, planner: RetrievalPlanner, assessment: Assessment, previous: Sequence[RetrievalPlan],
    ) -> EscalationChoice | None:
        if len(previous) != 1:
            return None
        plan = planner.plan(Strategy.HYBRID, k=self.fallback_k)
        return EscalationChoice(plan, "fixed_hybrid_fallback") if plan != previous[0] else None


@dataclass(frozen=True)
class EvidenceGuidedEscalation:
    max_depth: int = 40

    def __post_init__(self) -> None:
        cutoff(self.max_depth)

    def next_action(
        self, planner: RetrievalPlanner, assessment: Assessment, previous: Sequence[RetrievalPlan],
    ) -> EscalationChoice | None:
        current = previous[-1]
        if assessment.state is AssessmentState.ERROR:
            return None
        cause = "contradiction" if assessment.contradictory_ids else assessment.state.value
        # A best-effort complement uses the already executed native cutoff on a single route.
        if current.strategy is not Strategy.HYBRID:
            if current.cutoff > self.max_depth:
                return None
            dense_k = current.dense_k or min(planner.dense_candidate_k, self.max_depth)
            bm25_k = current.bm25_k or min(planner.bm25_candidate_k, self.max_depth)
            target = min(current.cutoff * 2, self.max_depth)
            action = "complementary_backend"
            if assessment.contradictory_ids:
                action = "broader_complement"
                if current.strategy is Strategy.DENSE:
                    bm25_k = min(bm25_k * 2, self.max_depth)
                else:
                    dense_k = min(dense_k * 2, self.max_depth)
            return EscalationChoice(
                planner.plan(Strategy.HYBRID, k=target, hybrid_depths=(dense_k, bm25_k)),
                f"{cause}:{action}",
            )
        active_depth = max(current.cutoff, current.dense_k or 0, current.bm25_k or 0)
        if active_depth >= self.max_depth:
            return None
        target = min(active_depth * 2, self.max_depth)
        return EscalationChoice(
            planner.plan(Strategy.HYBRID, k=target, hybrid_depths=(target, target)),
            cause + ":deeper_hybrid",
        )
