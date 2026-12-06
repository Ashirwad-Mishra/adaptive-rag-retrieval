"""Human judgment summaries and prospective grouped-size feasibility."""

from collections import Counter
from random import Random
from statistics import mean, median

from app.benchmark_data.annotation import (
    ANSWERABILITY, ASSESS_FIELDS, AXES, RECOMMENDATIONS, SLOTS, has_review_support,
)
from app.benchmark_data.schema import Category, QuestionRecord, decode
from app.benchmark_data.splitting import DEFAULT_RATIOS, SPLITS, connected_questions

METRIC_FIELDS = (*ASSESS_FIELDS, "observed_category", "answerability", *AXES, "recommendation")
PROTOCOLS = ("fixed_corpus", "unseen_document")


def rate(count: int, denominator: int) -> float | None:
    return count / denominator if denominator else None


def paired_agreement(pairs: list[tuple[str, str]], labels: tuple[str, ...],
                     *, ordinal: bool = False) -> dict:
    """Cohen's kappa on pairwise complete in-scope labels."""
    position = {label: slot for slot, label in enumerate(labels)}
    valid = [(a, b) for a, b in pairs if a in position and b in position]
    n = len(valid)
    if not n:
        return {"paired_count": 0, "excluded_pairs": len(pairs), "raw_agreement": None,
                "weighted_agreement": None, "kappa": None, "undefined_reason": "no eligible pairs"}

    def weight(a: str, b: str) -> float:
        if ordinal:
            return 1 - ((position[a] - position[b]) / (len(labels) - 1)) ** 2
        return float(a == b)

    left, right = Counter(a for a, _ in valid), Counter(b for _, b in valid)
    observed = sum(weight(a, b) for a, b in valid) / n
    expected = sum(
        weight(a, b) * left[a] * right[b] for a in labels for b in labels
    ) / n**2
    return {
        "paired_count": n, "excluded_pairs": len(pairs) - n,
        "raw_agreement": sum(a == b for a, b in valid) / n,
        "weighted_agreement": observed if ordinal else None,
        "kappa": (observed - expected) / (1 - expected) if expected != 1 else None,
        "undefined_reason": "expected agreement is one" if expected == 1 else None,
    }


def state_of(entry: dict, pair: dict, decision: dict) -> str:
    disposition = decision.get("decision")
    if disposition == "approve" and set(pair) == set(SLOTS) and all(
        has_review_support(review, entry) for review in pair.values()
    ):
        return "approved"
    if disposition == "reject":
        return "rejected"
    if disposition == "revision_required":
        return "revision_required"
    if disposition == "unresolved":
        return "unresolved"
    if not pair:
        return "revision_required" if entry.get("revision_authorization") else "unreviewed"
    if set(pair) != set(SLOTS):
        return "pending_second_review"
    left, right = (pair[slot] for slot in SLOTS)
    if any(left[field] != right[field] for field in METRIC_FIELDS):
        return "disagreement"
    if has_review_support(left, entry) and has_review_support(right, entry):
        return "unanimous_approval"
    if left["recommendation"] == "revise":
        return "revision_required"
    return "unresolved"


def review_reports(entries: dict, reviews: dict, decisions: dict, corrections: dict) -> dict:
    from typing import get_args

    profiles = {}
    durations = []
    recommendations = Counter()
    slot_counts = Counter()
    grouped = {"domain": {}, "category": {}}
    disagreements = []
    queue = []
    pairs = []
    for qid, entry in entries.items():
        version = entry["question_version"]
        pair = reviews.get((qid, version), {})
        decision = decisions.get((qid, version), {})
        profiles[qid] = state_of(entry, pair, decision)
        for slot, record in pair.items():
            durations.append(record["duration_minutes"])
            recommendations[record["recommendation"]] += 1
            slot_counts[slot] += 1
        differences = []
        if set(pair) == set(SLOTS):
            left, right = pair["A"], pair["B"]
            pairs.append((left, right))
            differences = [field for field in METRIC_FIELDS if left[field] != right[field]]
            if differences:
                disagreements.append({
                    "question_id": qid, "question_version": version,
                    "intake_key": entry["details"]["intake_key"],
                    "fields": {field: {"A": left[field], "B": right[field]}
                               for field in differences},
                    "status": profiles[qid],
                })
        for axis in grouped:
            key = entry["facets"][axis]
            summary = grouped[axis].setdefault(key, {"paired_count": 0, "disagreements": 0})
            summary["paired_count"] += int(set(pair) == set(SLOTS))
            summary["disagreements"] += bool(differences)
        correction = corrections.get(qid)
        previously_adopted = correction and (
            entry["record"]["reference_answer"] == correction["proposed_wording"]
            and entry.get("revision_authorization", {}).get("correction_action") == "adopt"
        )
        declined = (decision.get("correction_action") == "decline"
                    or entry.get("revision_authorization", {}).get("correction_action") == "decline")
        pending_correction = correction and not previously_adopted and not declined
        if profiles[qid] not in {"unreviewed", "approved", "rejected"} or pending_correction:
            queue.append({
                "question_id": qid, "question_version": version,
                "intake_key": entry["details"]["intake_key"],
                "state": profiles[qid], "review_count": len(pair),
                "adjudication_id_to_supersede": decision.get("adjudication_id", ""),
                "pending_correction": correction if pending_correction else None,
                "disagreement_fields": differences,
            })
    for axis in grouped:
        for values in grouped[axis].values():
            values["disagreement_rate"] = rate(values["disagreements"], values["paired_count"])
    fields = {}
    label_map = {
        "recommendation": RECOMMENDATIONS,
        "answerability": tuple(label for label in ANSWERABILITY if label != "uncertain"),
        "observed_category": get_args(Category),
    }
    for field in (*label_map, *AXES):
        labels = label_map.get(field, ("1", "2", "3"))
        fields[field] = paired_agreement([(a[field], b[field]) for a, b in pairs],
                                         labels, ordinal=field in AXES)
    total = len(entries)
    remaining = total * 2 - len(durations)
    first_review_count = sum(
        bool(reviews.get((qid, entry["question_version"]), {})) for qid, entry in entries.items()
    )
    status_counts = {name: 0 for name in (
        "unreviewed", "pending_second_review", "unanimous_approval", "disagreement",
        "revision_required", "rejected", "unresolved", "approved",
    )}
    status_counts.update(Counter(profiles.values()))
    return {
        "candidate_status": profiles, "adjudication_queue": queue,
        "disagreement_report": {"source": "actual imported paired reviews for each current version",
                                "paired_count": len(pairs), "disagreements": disagreements},
        "agreement": {
            "paired_count": len(pairs), "fields": fields, "per_domain": grouped["domain"],
            "per_category": grouped["category"],
            "rule": "Disagreement if any recorded assessment differs; kappa is pairwise complete.",
        },
        "progress": {
            "total_candidates": total, "reviewed_candidates": first_review_count,
            "unreviewed_candidates": total - first_review_count,
            "first_review_completed": first_review_count,
            "second_review_completed": len(pairs),
            "slot_completion": {slot: slot_counts[slot] for slot in SLOTS},
            "recorded_judgments_current_versions": len(durations),
            "review_completion_rate": rate(len(durations), 2 * total),
            "disagreement_count": len(disagreements),
            "pending_revisions": status_counts["revision_required"],
            "adjudicated_candidates": len({qid for qid, _ in decisions}),
            "approved_candidates": status_counts["approved"],
            "rejected_candidates": status_counts["rejected"],
            "states": status_counts,
            "recommendation_rates": {
                name: {"count": recommendations[name], "rate": rate(recommendations[name], len(durations))}
                for name in RECOMMENDATIONS
            },
            "mean_review_minutes": mean(durations) if durations else None,
            "median_review_minutes": median(durations) if durations else None,
            "remaining_initial_judgments": remaining,
            "remaining_first_pass_person_hours_at_8_to_15_minutes": [
                round(remaining * 8 / 60, 2), round(remaining * 15 / 60, 2)
            ],
        },
    }


def balanced_targets(number: int) -> dict[str, int]:
    counts = {name: int(number * DEFAULT_RATIOS[name]) for name in SPLITS}
    order = sorted(SPLITS, key=lambda name: -(number * DEFAULT_RATIOS[name] - counts[name]))
    for name in order[:number - sum(counts.values())]:
        counts[name] += 1
    return counts


def attainable_totals(sizes: list[tuple[int, bool]], target: dict) -> dict:
    """Exact reachability for group sizes only, with optional test exclusions."""
    states = {(0, 0)}
    for size, can_test in sizes:
        current = states
        states = current | {(validation + size, test) for validation, test in current}
        if can_test:
            states |= {(validation, test + size) for validation, test in current}
    total = sum(size for size, _ in sizes)

    def cost(state: tuple[int, int]) -> tuple:
        counts = (total - sum(state), *state)
        deviations = [abs(count - target[name]) for name, count in zip(SPLITS, counts, strict=True)]
        return sum(deviations), max(deviations), counts

    distance, _, actual = min(map(cost, states))
    return {"exact_count_ratio_possible": distance == 0, "minimum_total_count_deviation": distance,
            "nearest_count_only_totals": dict(zip(SPLITS, actual, strict=True))}


def profile_group(ids: list[str], entries: dict, eligibility: dict) -> Counter:
    result = Counter({("total", ""): len(ids)})
    for qid in ids:
        entry = entries[qid]
        for axis in ("domain", "category", "difficulty"):
            result[axis, entry["facets"][axis]] += 1
        for size, eligible in eligibility[qid].items():
            if eligible:
                result["eligible", size] += 1
    return result


def balance_probe(
    groups: list[list[str]], entries: dict, eligibility: dict, excluded: set[str],
    target: dict,
) -> dict:
    """Return only aggregate diagnostics from deterministic whole-component probes."""
    profiles = [(profile_group(group, entries, eligibility), not bool(excluded.intersection(group)))
                for group in groups]
    totals = sum((profile for profile, _ in profiles), Counter())
    rng = Random(260306)
    best = None
    best_score = float("inf")
    for _ in range(32):
        allocations = {name: Counter() for name in SPLITS}
        ordered = list(profiles)
        rng.shuffle(ordered)
        ordered.sort(key=lambda item: -item[0]["total", ""])
        preferences = list(SPLITS)
        rng.shuffle(preferences)
        for profile, can_test in ordered:
            def cost(name: str) -> float:
                total_cost = 0.0
                for key, added in profile.items():
                    actual = allocations[name][key]
                    desired = target[name] if key[0] == "total" else totals[key] * DEFAULT_RATIOS[name]
                    weight = 4 if key[0] == "total" else 1
                    total_cost += weight * ((actual + added - desired) ** 2
                                            - (actual - desired) ** 2) / totals[key]
                return total_cost

            possibilities = [name for name in preferences if can_test or name != "test"]
            selected = min(possibilities, key=cost)
            allocations[selected].update(profile)
        score = sum(
            (4 if key[0] == "total" else 1)
            * (allocations[name][key] - (target[name] if key[0] == "total" else
                                          total * DEFAULT_RATIOS[name])) ** 2 / total
            for name in SPLITS for key, total in totals.items()
        )
        if score < best_score:
            best_score, best = score, allocations
    reports = {}
    for name, counts in best.items():
        reports[name] = {
            "count": counts["total", ""], "target_count": target[name],
            "count_delta": counts["total", ""] - target[name],
        }
        for axis in ("domain", "category", "difficulty", "eligible"):
            reports[name][axis] = {
                value: {
                    "count": counts[axis, value],
                    "ideal_count": round(total * DEFAULT_RATIOS[name], 2),
                    "delta": round(counts[axis, value] - total * DEFAULT_RATIOS[name], 2),
                } for (key, value), total in sorted(totals.items()) if key == axis
            }
    return {"objective": round(best_score, 4), "aggregate_bins": reports, "probes": 32}


def split_feasibility(entries: dict, rows: list[QuestionRecord], chunks: list, eligibility: dict,
                      calibration: set[str], scope: set[str] | None = None) -> dict:
    included = set(entries) if scope is None else scope
    if not included:
        return {"status": "no eligible candidates", "assignments_emitted": False, "candidate_count": 0}
    target = balanced_targets(len(included))
    report = {}
    for protocol in PROTOCOLS:
        groups, links = connected_questions(rows, chunks, protocol)
        blocked = {qid for group in groups if calibration.intersection(group) for qid in group}
        groups = [sorted(included.intersection(group)) for group in groups if included.intersection(group)]
        sizes = sorted(map(len, groups), reverse=True)
        result = {
            "component_count": len(groups), "component_size_histogram": dict(Counter(sizes)),
            "largest_component": sizes[0], "existing_leakage_link_counts": links,
            "calibration_components_held_out_from_untouched_test": len(blocked & included),
            "largest_component_domain_profiles": [
                dict(Counter(entries[qid]["facets"]["domain"] for qid in group))
                for group in groups if len(group) == sizes[0]
            ],
            "scenarios": {},
        }
        for label, excluded in (("count_and_balance_probe", set()),
                                ("calibration_components_excluded_from_test", blocked)):
            size_flags = [(len(group), not bool(excluded.intersection(group))) for group in groups]
            result["scenarios"][label] = {
                "count_feasibility": attainable_totals(size_flags, target),
                "balanced_probe": balance_probe(groups, entries, eligibility, excluded, target),
                "maximum_test_candidates_before_other_constraints": len(included - excluded),
                "maximum_smallest_subset_test_candidates_before_other_constraints": sum(
                    eligibility[qid]["10"] for qid in included - excluded
                ),
            }
        report[protocol] = result
    return {
        "status": "prospective", "candidate_count": len(included), "target_counts": target,
        "assignments_emitted": False,
        "method": "Exact reachability for counts; multi-start greedy aggregate balance probes.",
        "scalability_rule": "A common-question comparison requires a complete group in the smallest subset.",
        "protocols": report,
    }
