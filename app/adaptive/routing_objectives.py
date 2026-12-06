"""Offline objective primitives. This module is never used by query-time routers."""

from dataclasses import dataclass
from math import isfinite
from typing import Mapping, Sequence

from app.adaptive.query_routing import Strategy

# Each required evidence item is represented by its acceptable chunk IDs.
# Each group is jointly sufficient; different groups are alternatives.
EvidenceGroups = Sequence[Sequence[frozenset[str]]]


@dataclass(frozen=True)
class Coverage:
    hit_at_k: bool
    mrr_at_k: float
    best_group_fraction: float
    complete_group: bool


def evidence_coverage(ranking: Sequence[str], groups: EvidenceGroups, k: int) -> Coverage:
    if type(k) is not int or k < 1 or not groups or any(
        not group or any(not item for item in group) for group in groups
    ):
        raise ValueError("Positive cutoff and nonempty sufficient gold groups are required")
    first = set()
    ranked = []
    for chunk_id in ranking:
        if not isinstance(chunk_id, str) or not chunk_id:
            raise ValueError("Ranked chunk IDs must be nonempty strings")
        if chunk_id not in first:
            ranked.append(chunk_id)
            first.add(chunk_id)
        if len(ranked) == k:
            break
    acceptable = set().union(*(item for group in groups for item in group))
    rr = next((1 / rank for rank, item in enumerate(ranked, 1) if item in acceptable), 0.0)
    coverage = max(sum(bool(first & item) for item in group) / len(group) for group in groups)
    return Coverage(rr > 0, rr, coverage, coverage == 1)


@dataclass(frozen=True)
class Outcome:
    quality: Coverage
    retrieval_ms: float
    retrieval_calls: int
    escalation_probability: float


@dataclass(frozen=True)
class ObjectiveWeights:
    mrr: float = 0.0
    group_fraction: float = 0.0
    complete_group: float = 0.0
    latency_per_ms: float = 0.0
    call: float = 0.0
    escalation: float = 0.0

    def __post_init__(self) -> None:
        if any(not isfinite(value) or value < 0 for value in (
            self.mrr, self.group_fraction, self.complete_group, self.latency_per_ms,
            self.call, self.escalation,
        )):
            raise ValueError("Objective weights must be finite and nonnegative")


def utility(outcome: Outcome, weights: ObjectiveWeights) -> float:
    quality = outcome.quality
    if (not 0 <= quality.mrr_at_k <= 1 or not 0 <= quality.best_group_fraction <= 1
            or quality.hit_at_k != (quality.mrr_at_k > 0)
            or quality.hit_at_k != (quality.best_group_fraction > 0)
            or quality.complete_group != (quality.best_group_fraction == 1)):
        raise ValueError("Invalid or inconsistent coverage metrics")
    if (not isfinite(outcome.retrieval_ms) or outcome.retrieval_ms < 0
            or type(outcome.retrieval_calls) is not int or outcome.retrieval_calls < 0
            or not 0 <= outcome.escalation_probability <= 1):
        raise ValueError("Invalid routing costs")
    return (weights.mrr * quality.mrr_at_k + weights.group_fraction * quality.best_group_fraction
            + weights.complete_group * quality.complete_group
            - weights.latency_per_ms * outcome.retrieval_ms - weights.call * outcome.retrieval_calls
            - weights.escalation * outcome.escalation_probability)


@dataclass(frozen=True)
class RoutingEvaluation:
    all_miss: bool
    preferred: tuple[Strategy, ...]
    within_tolerance: bool | None
    utility_regret: float | None


def evaluate_route(
    outcomes: Mapping[Strategy, Outcome], chosen: Strategy, weights: ObjectiveWeights,
    *, tie_tolerance: float = 0.0,
) -> RoutingEvaluation:
    if (set(outcomes) != set(Strategy) or not isinstance(chosen, Strategy)
            or not isfinite(tie_tolerance) or tie_tolerance < 0):
        raise ValueError("A complete strategy comparison and nonnegative tie tolerance are required")
    scores = {strategy: utility(outcomes[strategy], weights) for strategy in Strategy}
    if not any(outcome.quality.hit_at_k for outcome in outcomes.values()):
        return RoutingEvaluation(True, (), None, None)
    best = max(scores.values())
    preferred = tuple(strategy for strategy, value in scores.items()
                      if best - value <= tie_tolerance)
    return RoutingEvaluation(False, preferred, chosen in preferred, best - scores[chosen])
