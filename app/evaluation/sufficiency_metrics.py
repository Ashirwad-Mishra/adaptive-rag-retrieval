"""Offline sufficiency metrics for separately supplied human labels and gold evidence."""

from collections import Counter
from collections.abc import Sequence

from app.adaptive.routing_objectives import Coverage, EvidenceGroups, evidence_coverage
from app.rag.sufficiency import AssessmentState


def ratio(numerator: float, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def classification_metrics(
    gold: Sequence[AssessmentState], predicted: Sequence[AssessmentState],
) -> dict:
    if len(gold) != len(predicted):
        raise ValueError("Labels must be aligned")
    if any(not isinstance(state, AssessmentState) for state in (*gold, *predicted)):
        raise ValueError("Expected versioned assessment states")
    if AssessmentState.ERROR in gold:
        raise ValueError("Execution error is not a human target label")
    classes = tuple(AssessmentState)
    observations = Counter(zip(gold, predicted, strict=True))
    matrix = {state.value: {other.value: observations[state, other] for other in classes} for state in classes}
    per_class = {}
    full = AssessmentState.SUFFICIENT
    miss = AssessmentState.INSUFFICIENT
    for state in classes:
        tp = observations[state, state]
        support = sum(observations[state, other] for other in classes)
        positives = sum(observations[other, state] for other in classes)
        per_class[state.value] = {
            "support": support,
            "predicted": positives,
            "precision": ratio(tp, positives),
            "recall": ratio(tp, support),
            "f1": ratio(2 * tp, positives + support),
        }
    included = [row for row in per_class.values() if row["support"]]
    macro = {}
    for key in ("precision", "recall", "f1"):
        macro[key] = ratio(sum(row[key] or 0 for row in included), len(included))
    count = len(gold)
    full_support = per_class[full.value]["support"]
    non_full_truth = (AssessmentState.INSUFFICIENT, AssessmentState.PARTIAL)
    return {
        "count": count,
        "accuracy": ratio(sum(observations[state, state] for state in classes), count),
        "macro": macro,
        "per_class": per_class,
        "confusion": matrix,
        "false_sufficient_rate": ratio(sum(observations[state, full] for state in non_full_truth),
                                      sum(per_class[state.value]["support"] for state in non_full_truth)),
        "false_insufficient_rate": ratio(observations[full, miss], full_support),
        "uncertainty_rate": ratio(per_class[AssessmentState.UNCERTAIN.value]["predicted"], count),
        "assessment_error_rate": ratio(per_class[AssessmentState.ERROR.value]["predicted"], count),
    }


def supplied_group_coverage(
    ranked_supplied_chunk_ids: Sequence[str], annotated_groups: EvidenceGroups, k: int,
) -> Coverage:
    """Reuse Phase 4A gold-group coverage. Absence of a known group is not a semantic target."""
    return evidence_coverage(ranked_supplied_chunk_ids, annotated_groups, k)
