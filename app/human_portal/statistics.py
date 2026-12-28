"""Agreement and reviewer monitoring for independent portal judgments."""

from collections import Counter, defaultdict
from itertools import combinations
import json
from statistics import mean

from .db import active_round


def agreement(units, target):
    raw_pairs = matches = unanimous = majority = 0
    complete = []
    marginals = Counter()
    disagreement = 0
    count = 0
    observations = 0
    uncertain = 0
    for ratings in units:
        observations += len(ratings)
        uncertain += ratings.count("uncertain")
        if len(ratings) < 2:
            continue
        count += 1
        pairs = list(combinations(ratings, 2))
        raw_pairs += len(pairs)
        matches += sum(a == b for a, b in pairs)
        frequency = Counter(ratings)
        unanimous += len(frequency) == 1
        majority += max(frequency.values()) > len(ratings) / 2
        if len(ratings) == target:
            complete.append(frequency)
        marginals.update(frequency)
        disagreement += sum(v * (len(ratings) - v) for v in frequency.values()) / (len(ratings) - 1)
    fleiss = None
    if len(complete) >= 2 and target >= 2:
        total = sum(complete, Counter())
        n = len(complete) * target
        pe = sum((value / n) ** 2 for value in total.values())
        pa = mean(sum(v * (v - 1) for v in frequency.values()) / (target * (target - 1)) for frequency in complete)
        if pe < 1:
            fleiss = (pa - pe) / (1 - pe)
    alpha = None
    n = sum(marginals.values())
    if count >= 2 and n >= 2:
        expected = sum(v * (n - v) for v in marginals.values()) / (n * (n - 1))
        if expected:
            alpha = 1 - (disagreement / n) / expected
    return {"rated_units": count, "complete_design_units": len(complete), "ratings": observations,
            "uncertainty_rate": uncertain / observations if observations else None,
            "raw_agreement": matches / raw_pairs if raw_pairs else None,
            "unanimous_agreement": unanimous / count if count else None,
            "majority_agreement": majority / count if count else None,
            "fleiss_kappa": fleiss, "krippendorff_nominal_alpha": alpha}


def participation(db):
    study = active_round(db)
    rid = study["id"]
    eligible = {row["id"] for row in db.execute("""SELECT u.id FROM units u JOIN approvals a ON a.unit=u.id
        WHERE u.restricted=0 AND a.purpose='research' AND a.share=1 AND a.eligibility='non_expert'""")}
    rows = db.execute("""SELECT j.*,u.category,u.domain FROM judgments j JOIN units u ON u.id=j.unit
        JOIN reviewers r ON r.id=j.reviewer WHERE j.round=? AND r.state<>'withdrawn'""", (rid,)).fetchall()
    by_unit = defaultdict(list)
    axes = {"category": defaultdict(list), "domain": defaultdict(list), "dimension": defaultdict(list)}
    groups = defaultdict(list)
    for row in rows:
        groups[row["reviewer"]].append(row)
        if row["role"] == "student" and row["purpose"] == "research":
            by_unit[row["unit"]].append(row)
    unanimous, disagreement = [], []
    all_sets = []
    for unit, group in by_unit.items():
        answers = [json.loads(row["answers"]) for row in group]
        axes_sets = [(axis, group[0][axis]) for axis in ("category", "domain")]
        unit_sets = []
        for dimension in sorted(set().union(*(a.keys() for a in answers))):
            ratings = [a[dimension] for a in answers if dimension in a]
            all_sets.append(ratings)
            unit_sets.append(ratings)
            axes["dimension"][dimension].append(ratings)
            for axis, value in axes_sets:
                axes[axis][value].append(ratings)
        if len(group) >= 2 and any(len(set(scores)) > 1 for scores in unit_sets):
            disagreement.append(unit)
        elif len(group) == study["replicas"] and len(group) >= 2 and all(len(set(scores)) == 1 for scores in unit_sets):
            unanimous.append(unit)
    counts = Counter((r["subject"], r["kind"]) for r in db.execute(
        "SELECT subject,kind FROM events WHERE kind IN ('duplicate_submission','missing_responses')"))
    people = []
    for reviewer in db.execute("""SELECT r.id,r.role,r.state,a.name,
        EXISTS(SELECT 1 FROM sessions s WHERE s.reviewer=r.id AND s.expires>strftime('%s','now')) signed_in
        FROM reviewers r LEFT JOIN reviewer_logins a ON a.reviewer=r.id ORDER BY r.created,r.id"""):
        group = groups[reviewer["id"]]
        actual = [row for row in group if row["purpose"] == "research"]
        cal = [row["score"] for row in group if row["purpose"] == "calibration" and row["score"] is not None]
        qc = [row["score"] for row in group if row["purpose"] == "qc" and row["score"] is not None]
        labels = [v for row in actual for v in json.loads(row["answers"]).values()]
        flags = []
        if labels and labels.count("uncertain") / len(labels) > 0.5:
            flags.append("Frequent uncertainty")
        if any(row["duration"] < 5 for row in actual):
            flags.append("Fast review for inspection")
        if qc and mean(qc) < study["threshold"]:
            flags.append("QC for inspection")
        if counts[reviewer["id"], "duplicate_submission"]:
            flags.append("Duplicate submission attempted")
        if counts[reviewer["id"], "missing_responses"]:
            flags.append("Missing response attempted")
        people.append({**dict(reviewer), "research": len(actual), "calibration_completed": len(cal),
                       "calibration_mean": mean(cal) if cal else None, "qc_completed": len(qc),
                       "qc_mean": mean(qc) if qc else None, "durations_seconds": [row["duration"] for row in group],
                       "uncertainty_rate": labels.count("uncertain") / len(labels) if labels else None,
                       "duplicate_attempts": counts[reviewer["id"], "duplicate_submission"],
                       "missing_attempts": counts[reviewer["id"], "missing_responses"], "flags": flags})
    complete = sum(len(by_unit[u]) >= study["replicas"] for u in eligible)
    distribution = Counter(min(3, len(by_unit[unit])) for unit in eligible)
    expert_units = {row[0] for row in db.execute("SELECT unit FROM approvals WHERE eligibility='expert'")}
    expert_units.update(row[0] for row in db.execute("SELECT unit FROM audit_queue WHERE round=?", (rid,)))
    recent = sorted((row for row in rows if row["purpose"] in {"research", "expert"}),
                    key=lambda row: (row["submitted"], row["id"]), reverse=True)[:20]
    return {"registered_reviewers": len(people),
            "active_reviewers": sum(p["state"]=="active" and p["signed_in"] for p in people),
            "total_judgments": len(rows), "review_distribution": {str(k):distribution[k] for k in range(4)},
            "review_coverage": complete/len(eligible) if eligible else None,
            "target_reviewers_per_unit": study["replicas"], "expert_review_queue": sorted(expert_units),
            "eligible_units": len(eligible), "completed_units": complete,
            "remaining_units": len(eligible) - complete,
            "independent_student_judgments": sum(len(group) for group in by_unit.values()),
            "expert_judgments": sum(row["role"] == "expert" for row in rows),
            "recent_responses": [{"unit": row["unit"], "role": row["role"], "reviewer": row["reviewer"],
                                  "submitted": row["submitted"], "answers": json.loads(row["answers"]),
                                  "rationale": row["rationale"]} for row in recent],
            "active_assignments": db.execute("SELECT COUNT(*) FROM assignments WHERE round=? AND state='active' AND expires>strftime('%s','now')",
                                             (rid,)).fetchone()[0],
            "agreement": agreement(all_sets, study["replicas"]),
            "per_category": {k: agreement(v, study["replicas"]) for k, v in sorted(axes["category"].items())},
            "per_domain": {k: agreement(v, study["replicas"]) for k, v in sorted(axes["domain"].items())},
            "per_dimension": {k: agreement(v, study["replicas"]) for k, v in sorted(axes["dimension"].items())},
            "reviewers": people, "disagreement_queue": sorted(disagreement), "unanimous_pool": sorted(unanimous),
            "sampling": "Balanced non-random assignments. Nominal statistics use unit-dimension groups. Uncertainty is a response category. Missing and withdrawn evaluations are excluded. Fleiss uses complete equal-size groups; alpha permits incomplete groups with at least two ratings. Null is undefined. Pooled dimensions have distinct vocabularies; use per-dimension estimates for interpretation.",
            "automatic_exclusions": ["Withdrawn reviewer records are excluded from summary statistics. No duration-based exclusion."]}
