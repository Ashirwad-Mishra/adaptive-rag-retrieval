"""Score the final local observations and publish the locked comparisons."""

from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from random import Random
from statistics import mean, median, stdev
from xml.sax.saxutils import escape

import numpy as np

from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.escalation_study_metrics import offline_oracle, policy_results, score_request, span_cover
from app.evaluation.escalation_study_runtime import span
from app.evaluation.exploratory_metrics import conventional, describe, paired_difference, usable_groups
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.final_research import ARMS, FIXED, POLICIES, PRIMARY

ORACLE = "oracle_rr"
QUALITY = ("hit1", "hit5", "precision5", "recall5", "mrr5", "ndcg5", "complete_group", "span_fraction")


def average(values):
    values = list(values)
    return mean(values) if values else None


def observations(rows, audit, documents, entries):
    quality = {}
    elig = {r["question_id"]: r["eligible"] for r in audit["rows"]}
    for row in rows:
        if row["stage"] != "initial" or row["repetition"] != 0:
            continue
        qid = row["question_id"]
        groups = usable_groups(entries[qid], documents.keys())
        known = {item["chunk_id"] for group in groups for item in group}
        ids = row["ranked_chunk_ids"]
        if len(ids) != len(set(ids)) or len(ids) > 5 or not set(ids) <= documents.keys():
            raise ValueError("Invalid held-out ranking membership")
        metrics = dict.fromkeys(QUALITY)
        if elig[qid]:
            at5 = conventional(ids, known, 5)
            coverage = span_cover(groups, [span(documents[i]) for i in ids])
            metrics = {"hit1": conventional(ids, known, 1)["hit"], "hit5": at5["hit"],
                       "precision5": at5["precision"], "recall5": at5["recall"], "mrr5": at5["mrr"],
                       "ndcg5": at5["ndcg"], "complete_group": coverage["complete"],
                       "span_fraction": coverage["fraction"]}
        quality[qid, row["arm"]] = {"question_id": qid, "method": row["arm"], "strategy": row["strategy"],
                                     "eligible": elig[qid], **metrics}
    for qid in elig:
        fixed = [quality[qid, arm] for arm in FIXED]
        winner = max(fixed, key=lambda row: row["mrr5"] if row["mrr5"] is not None else -1)
        quality[qid, ORACLE] = {**winner, "method": ORACLE, "strategy": winner["strategy"] if elig[qid] else None}
    return quality


def routing_labels(quality, cohort):
    labels = {}
    for qid in cohort:
        fixed = [quality[qid, name] for name in FIXED]
        if not fixed[0]["eligible"]:
            continue
        best = max(row["mrr5"] for row in fixed)
        miss = not any(row["mrr5"] > 0 or row["span_fraction"] > 0 for row in fixed)
        preferred = [row["strategy"] for row in fixed if abs(row["mrr5"] - best) <= 1e-9 and not miss]
        labels[qid] = {"question_id": qid, "preferred": preferred, "all_strategy_miss": miss, "best_rr": best,
                       "rr_by_strategy": {row["strategy"]: row["mrr5"] for row in fixed}}
    return labels


def summarize(quality, rows, selections, cohort, label):
    result = []
    live = defaultdict(list)
    for r in rows:
        if r["stage"] == "initial" and r["repetition"] >= 0 and r["question_id"] in cohort:
            live[r["arm"]].append(r)
    for name in (*ARMS, ORACLE):
        scored = [quality[qid, name] for qid in sorted(cohort) if quality[qid, name]["eligible"]]
        qualified = [r for r in scored if selections[r["question_id"]]["preferred"]]
        unique = [r for r in qualified if len(selections[r["question_id"]]["preferred"]) == 1]
        misses = sum(selections[r["question_id"]]["all_strategy_miss"] for r in scored)
        costs = live[name]
        latency = describe([r["timings_ns"]["total_ns"] / 1e6 for r in costs])
        route_counts = Counter(quality[qid, name]["strategy"] for qid in cohort)
        result.append({
            "population": label, "method": name, "queries": len(cohort), "scored": len(scored),
            **{key: average(row[key] for row in scored) for key in QUALITY},
            "all_strategy_misses": misses, "all_strategy_miss_rate": misses / len(scored) if scored else None,
            "routing_n": len(qualified),
            "routing_accuracy_exact": average(r["strategy"] == selections[r["question_id"]]["preferred"][0]
                                              for r in qualified),
            "routing_accuracy_tie_aware": average(r["strategy"] in selections[r["question_id"]]["preferred"]
                                                  for r in qualified),
            "routing_unique_best_n": len(unique),
            "routing_accuracy_unique_best": average(r["strategy"] in selections[r["question_id"]]["preferred"]
                                                     for r in unique),
            "rr_regret": average(selections[r["question_id"]]["best_rr"] -
                                 selections[r["question_id"]]["rr_by_strategy"][r["strategy"]] for r in qualified),
            "dense_selected": route_counts["dense"], "bm25_selected": route_counts["bm25"],
            "hybrid_selected": route_counts["hybrid"], "timed_observations": len(costs),
            "backend_calls": average(r["dense_calls"] + r["bm25_calls"] for r in costs),
            "median_ms": latency["median"], "p95_ms": latency["p95"],
        })
    return result


def sign_flip(left, right, groups):
    values = defaultdict(float)
    for qid in sorted(left):
        values[groups[qid]] += left[qid] - right[qid]
    vector = np.array(list(values.values()))
    if len(vector) < 10:
        return None
    observed = abs(vector.sum())
    if len(vector) <= 16:
        total = 2 ** len(vector)
        extreme = sum(abs(np.dot(sign, vector)) >= observed - 1e-12
                      for sign in product((-1, 1), repeat=len(vector)))
        return extreme / total
    rng = np.random.default_rng(42044)
    extreme = 0
    for _ in range(100):
        signs = 2 * rng.integers(0, 2, size=(1000, len(vector))) - 1
        extreme += int((np.abs(np.sum(signs * vector, axis=1)) >= observed - 1e-12).sum())
    return (extreme + 1) / 100001


def holm(rows):
    selected = sorted((row for row in rows if row["p_value"] is not None), key=lambda row: row["p_value"])
    last = 0.0
    for i, row in enumerate(selected):
        last = max(last, min(1.0, (len(rows) - i) * row["p_value"]))
        row["holm_adjusted_p"] = last


def compare(left, right, groups, label, *, infer=True):
    differences = [left[key] - right[key] for key in left]
    deviation = stdev(differences) if len(differences) > 1 else 0
    return {"contrast": label, **paired_difference(left, right, groups),
            "paired_standardized_difference": mean(differences) / deviation if deviation else None,
            "p_value": sign_flip(left, right, groups) if infer else None, "holm_adjusted_p": None}


def escalation(rows, audit, entries, run):
    flags = {row["question_id"]: row for row in audit["rows"]}
    measured = []
    packed = []
    for row in rows:
        if row["stage"] != "escalation" or row["repetition"] < 0:
            continue
        qid = row["question_id"]
        value = score_request({**row, "partition": "test", "policy": row["arm"], "warmup": False}, entries[qid])
        if not flags[qid]["eligible"]:
            value["coverage_eligible"] = False
        measured.append(value)
        if value["coverage_eligible"] and "packing_replay" in row:
            packed.append({"question_id": qid, **row["packing_replay"]})
    oracles = [offline_oracle(r) for r in measured if r["policy"] == "ridge_unconditional"]
    measured.extend(row for row in oracles if row is not None)
    summaries, contributions, depths = policy_results(measured)
    retained = [r for r in summaries if r["population"] == "test"]
    for summary in retained:
        selected = [r for r in measured if r["policy"] == summary["policy"] and r["coverage_eligible"]]
        summary["mean_added_backend_calls"] = average(r["rounds"][-1]["cumulative_calls"] -
                                                      r["rounds"][0]["cumulative_calls"] for r in selected)
        summary["escalation_frequency_all_requests"] = average(len(r["rounds"]) > 1 for r in measured
                                                               if r["policy"] == summary["policy"])
    write_table(run / "escalation.csv", retained)
    write_table(run / "escalation-backend-contributions.csv", [r for r in contributions if r["population"] == "test"])
    write_table(run / "escalation-depths.csv", [r for r in depths if r["population"] == "test"])
    json_lines(run / "scored-escalation.jsonl", measured)
    json_lines(run / "packing-replay.jsonl", packed)
    by_policy = {
        name: {r["question_id"]: r["rounds"][-1]["supplied_coverage"]["complete"]
               for r in measured if r["policy"] == name and r["coverage_eligible"]}
        for name in (*POLICIES, "offline_coverage_oracle")
    }
    verified = set(by_policy["ridge_no_escalation"]) & set(by_policy["ridge_lexical_guided"])
    stat = compare({i: by_policy["ridge_lexical_guided"][i] for i in verified},
                   {i: by_policy["ridge_no_escalation"][i] for i in verified},
                   {i: flags[i]["component"] for i in verified}, "lexical_guidance_minus_no_escalation")
    packing = []
    for key in (list(packed[0])[1:] if packed else []):
        rounds = [r[key]["rounds"][-1] for r in packed]
        packing.append({"profile": key, "matched_queries": len(rounds),
                        "final_complete_count": sum(r["coverage"]["complete"] for r in rounds),
                        "mean_final_span_fraction": average(r["coverage"]["fraction"] for r in rounds),
                        "median_final_pack_ms": median(r["pack_ns"] for r in rounds) / 1e6,
                        "mean_final_context_items": average(r["items"] for r in rounds),
                        "mean_final_estimated_tokens": average(r["estimated_tokens"] for r in rounds),
                        "final_ids_match_original": sum(r["archived_ids_match"] for r in rounds)})
    return retained, stat, packing


def provider_packet(project, run, entries):
    root = project / "data/experiments/phase4f3c"
    clearance = next(root.glob("*/local-clearance-and-attribution.json"))
    plan_source = clearance.parent / "execution-manifest.json"
    resolution = next(root.glob("resolve-*/token-admission-decisions.json"))
    manifest = read_json(plan_source)
    packet = read_json(clearance)
    if file_sha256(clearance) != manifest["outbound_clearance_artifact_sha256"]:
        raise ValueError("Provisional clearance does not match the sealed diagnostic plan")
    from app.evaluation.final_research_audit import BENCHMARK, text_digest

    pages = {(p["document_id"], p["page_number"]): p for p in
             read_json(project / BENCHMARK / "extracted/pages.json")["records"]}
    for q in packet["questions"]:
        entry = entries[q["question_id"]]
        if (q["question_version"] != entry["question_version"]
                or text_digest(entry["record"]["question"]) != q["query_sha256"]
                or q["question_text_local_only"] != entry["record"]["question"]):
            raise ValueError("Outbound question changed")
    known = set()
    for record in packet["spans"]:
        src = record["source"]
        page = pages[src["document_id"], src["page"]]
        exact = page["text"][src["start"]:src["end"]]
        if (exact != record["exact_span_local_only"] or text_digest(exact) != record["text_sha256"]
                or page["text_sha256"] != record["page_text_sha256"]):
            raise ValueError("Outbound evidence changed")
        known.add(record["evidence_id"])
    lookup = defaultdict(set)
    for context in packet["contexts"]:
        assert set(context["evidence_ids"]) <= known
        lookup[context["question_id"], context["system"]].add(context["payload_sha256"])
    for job in manifest["provisional_ordered_jobs"]:
        if set(job["allowed_context_hashes"]) != lookup[job["question_id"], job["system"]]:
            raise ValueError("Provisional job's context binding changed")
    resources = read_json(clearance.parent / "resource-and-pacing-plan.json")
    revised = read_json(resolution)["results"]
    context_keys = {(item["question_id"], item["system"], item["round"]): item for item in packet["contexts"]}
    for item in revised:
        key = item["question_id"], item["system"], item["round"]
        expected = context_keys[key]
        if (item["exact_prompt_sha256"] != expected["request_reservations"][item["stage"]]["outbound_text_sha256"]
                or item["exact_context_sha256"] != expected["payload_sha256"]):
            raise ValueError("Recounted request was not bound to the sealed outbound content")
    pilot = resources["primary_micro_pilot_measurement"]
    payload = {
        "dispatch_authorized": False, "jobs": len(manifest["provisional_ordered_jobs"]),
        "questions": len(packet["questions"]), "exact_span_records_verified": len(packet["spans"]),
        "contexts_verified": len(packet["contexts"]), "attribution_records": len(packet["source_attributions"]),
        "first_attempt_caps": resources["screened_job_first_attempt_stage_upper_bounds"],
        "older_conservative_token_envelope": resources["screened_job_token_envelope_estimate"],
        "recounted_variants": len(revised), "recounted_token_reservation_range":
            [min(r["total_reservation"] for r in revised), max(r["total_reservation"] for r in revised)],
        "frozen_phase_attempt_caps": manifest["attempt_budgets"], "original_job_order_preserved": True,
        "current_project_limits_and_remaining_daily_quota": None, "zero_cost_run_verified": False,
        "published_plan_row_checked_utc_date": "2026-12-27",
        "public_model_rate_row": {"rpm": 10, "rpd": 100, "tpm": 8000, "tpd": 200000,
                                  "url": "https://console.groq.com/docs/rate-limits"},
        "quota_note": "Public table is generic; the archived account ceilings differ. Verify current project limits and free headroom before dispatch.",
        "blocking_conditions": ["Exact text and scope approval", "Current free account and project limits",
                                "Current admission and daily headroom"],
        "pilot_reference": pilot,
        "source_files": {p.relative_to(project).as_posix(): file_sha256(p) for p in (clearance, plan_source, resolution)},
    }
    atomic_json(run / "expanded-e2e-readiness.json", payload)
    return payload


def charts(run, fixed, guided):
    def axis_chart(name, title, labels, series, unit, maximum):
        width = 920
        height = 94 + 39 * len(labels)
        chart = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                 '<rect width="100%" height="100%" fill="white"/>',
                 f'<text x="24" y="30" font-size="22" font-family="Arial">{escape(title)}</text>',
                 '<g font-family="Arial" font-size="13" fill="#172d40">']
        palette = ("#176d72", "#8064a9")
        for j, label in enumerate(labels):
            y = 62 + j * 39
            chart.append(f'<text x="24" y="{y+12}">{escape(label)}</text>')
            for c, values in enumerate(series):
                value = values[j]
                size = 535 * value / maximum
                chart.append(f'<rect x="255" y="{y+c*15}" width="{size:.3f}" height="11" fill="{palette[c]}"/>')
                chart.append(f'<text x="{264+size:.3f}" y="{y+10+c*15}">{value:.3f}{unit}</text>')
        chart.extend(["</g>", "</svg>"])
        atomic_bytes(run / name, "\n".join(chart).encode())

    live = [r for r in fixed if r["method"] != ORACLE]
    names = [r["method"].replace("_", " ") for r in live]
    axis_chart("retrieval-quality.svg", "Canonical MRR@5 · eligible holdout", names,
               [[r["mrr5"] for r in live]], "", 1)
    axis_chart("retrieval-latency.svg", "Initial latency · median (teal), p95 (purple)", names,
               [[r[key] for r in live] for key in ("median_ms", "p95_ms")], " ms",
               max(r["p95_ms"] for r in live))
    axis_chart("evidence-recovery.svg", "Complete supplied evidence · initial (teal), final (purple)",
               [r["policy"].replace("_", " ") for r in guided],
               [[r[key] for r in guided] for key in ("initial_complete", "final_complete")], "", 1)
    frame = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 450" width="940" height="450">',
             '<rect width="100%" height="100%" fill="#fff"/>',
             '<g font-family="Arial" fill="#172d40">',
             '<text x="30" y="31" font-size="21">Initial retrieval quality and cost · identical eligible IDs</text>',
             '<path d="M68 65 V392 H692" fill="none" stroke="#172d40"/>',
             '<text x="280" y="432">Median initial latency (ms)</text>',
             '<text x="13" y="58" font-size="13">MRR@5</text>']
    top = max(r["median_ms"] for r in live) * 1.18
    for tick in range(6):
        x = 68 + tick * 115
        y = 392 - tick * 62
        frame.append(f'<text x="{x}" y="410" font-size="12">{top*tick/5:.1f}</text>')
        frame.append(f'<text x="28" y="{y}" font-size="12">{tick/5:.1f}</text>')
    colors = ("#176d72", "#4a54a0", "#a54f5a", "#856f2f", "#2279a8", "#7e3ea8", "#317f31", "#cc6523")
    for j, row in enumerate(live):
        x = 68 + 575 * row["median_ms"] / top
        y = 392 - 310 * row["mrr5"]
        color = colors[j]
        frame.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{color}"><title>{escape(names[j])}</title></circle>')
        frame.append(f'<text x="711" y="{78+22*j}" font-size="13" fill="{color}">{escape(names[j])}</text>')
    frame.extend(["</g>", "</svg>"])
    atomic_bytes(run / "quality-cost.svg", "\n".join(frame).encode())


def report(project, run, audit, rows, documents, entries, resources):
    from app.evaluation.final_research_findings import publish_findings, semantic_inventory

    json_lines(run / "execution-log.jsonl", rows)
    write_table(run / "benchmark-quality-audit.csv", audit["rows"])
    quality = observations(rows, audit, documents, entries)
    eligible = {r["question_id"] for r in audit["rows"] if r["eligible"]}
    all_ids = {r["question_id"] for r in audit["rows"]}
    flagged = {r["question_id"] for r in audit["rows"] if r["flags"]}
    selected = routing_labels(quality, all_ids)
    fixed = summarize(quality, rows, selected, eligible, "eligible_holdout")
    tables = fixed + summarize(quality, rows, selected, all_ids, "all_49_cost_and_scope")
    for name, cohort in (("eligible_flagged", eligible & flagged), ("eligible_unflagged", eligible - flagged)):
        tables += summarize(quality, rows, selected, cohort, name)
    for facet in ("domain", "category", "difficulty"):
        for label in sorted({r[facet] for r in audit["rows"]}):
            ids = {r["question_id"] for r in audit["rows"] if r[facet] == label}
            tables += summarize(quality, rows, selected, ids, f"{facet}:{label}")
    write_table(run / "baseline-comparison.csv", tables)
    write_table(run / "per-question-retrieval.csv", list(quality.values()))
    atomic_json(run / "routing-labels.json", selected)
    groups = {r["question_id"]: r["component"] for r in audit["rows"]}
    left = {i: quality[i, PRIMARY]["mrr5"] for i in eligible}
    stats = [compare(left, {i: quality[i, name]["mrr5"] for i in eligible}, groups, f"ridge_minus_{name}")
             for name in ("original_retrieval_aware", "fixed_bm25", "fixed_hybrid")]
    holm(stats)
    extra = [compare(left, {i: quality[i, name]["mrr5"] for i in eligible}, groups, f"ridge_minus_{name}", infer=False)
             for name in ("fixed_dense", "query_only_tree", "query_only_cost_aware", "matched_ridge_retrieval")]
    for label, subset in (("flagged", eligible & flagged), ("unflagged", eligible - flagged)):
        for method in ("original_retrieval_aware", "fixed_bm25", "fixed_hybrid"):
            extra.append(compare({i: left[i] for i in subset}, {i: quality[i, method]["mrr5"] for i in subset},
                                 groups, f"{label}_ridge_minus_{method}", infer=False))
    policies, escalation_stat, packing = escalation(rows, audit, entries, run)
    statistics = stats + extra + [escalation_stat]
    write_table(run / "paired-statistics.csv", statistics)
    repeats = defaultdict(set)
    for row in rows:
        if row["stage"] == "initial" and row["repetition"] >= 0:
            repeats[row["question_id"], row["arm"]].add(tuple(row["ranked_chunk_ids"]))
    discrepancies = [{"question_id": qid, "arm": name, "distinct_rankings": len(ranks)}
                     for (qid, name), ranks in repeats.items() if len(ranks) > 1]
    outcomes = {"baseline_tables": tables, "escalation": policies, "statistics": statistics,
                "packing_ablation": packing, "benchmark_quality_summary": {k: v for k, v in audit.items() if k != "rows"},
                "ranking_repeat_discrepancies": discrepancies, "resources": resources}
    outcome_rows = [{"analysis": "initial_retrieval", **r} for r in tables]
    outcome_rows += [{"analysis": "escalation", **r} for r in policies]
    outcome_rows += [{"analysis": "paired_statistics", **r} for r in statistics]
    outcome_rows += [{"analysis": "packing_ablation", **r} for r in packing]
    write_table(run / "consolidated-results.csv", outcome_rows)
    outcomes["expanded_e2e"] = provider_packet(project, run, entries)
    outcomes["semantics"] = semantic_inventory(project, run)
    atomic_json(run / "consolidated-results.json", outcomes)
    charts(run, fixed, policies)
    publish_findings(project, run, outcomes, fixed, flagged & eligible)
