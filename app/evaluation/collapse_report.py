"""Evaluate the locked shortlist and seal the routing-collapse report."""

from collections import defaultdict
from pathlib import Path
from statistics import mean

import joblib
import numpy as np

from app.adaptive.query_features import QueryFeatures
from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.collapse_diagnostics import guard_summary, pairwise_margins, ridge_parameters, training_opportunity
from app.evaluation.collapse_live import measure_matched
from app.evaluation.collapse_models import CANDIDATES, decisions, model_values, shortlist
from app.evaluation.exploratory_metrics import describe, paired_difference
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f1 import FIXED, HISTORICAL
from app.evaluation.phase4f1_report import quality_replay
from app.evaluation.phase4f1b import aware_inputs, parents
from app.evaluation.router_diagnostics import dominates
from app.evaluation.router_live import controls, load_models
from app.evaluation.router_training_data import ingest, lines, population_manifest
from app.evaluation.router_validation import classification, summarize
from app.evaluation.run_manifest import utc_timestamp

REFERENCE = "phase4e_rr_ridge"
COST_REFERENCE = "phase4e_cost_aware"
ARCH_PAIRS = (("matched_tree_v1", "matched_tree_retrieval"), ("matched_ridge_v1", "matched_ridge_retrieval"))


def new_models(run: Path, comparison: dict, names: set, population_hash: str) -> dict:
    models = {}
    for name in sorted(names):
        info = comparison[name]
        path = (run / info["artifact"]).resolve()
        if path.parent != (run / "models").resolve() or file_sha256(path) != info["sha256"]:
            raise ValueError("Candidate file failed integrity verification")
        if info["population_fingerprint"] != population_hash:
            raise ValueError("Candidate training population has changed")
        model = joblib.load(path)
        if model.representation.profile != CANDIDATES[name].profile:
            raise ValueError("Unexpected representation profile")
        models[name] = model
    return models


def protected_routers(inputs, f1: Path, e: Path, population_hash: str) -> dict:
    descriptors = read_json(e / "model-descriptors.json")
    archived = read_json(f1 / "model-descriptors.json")
    sources = {REFERENCE: archived["query_only_rr_ridge"]["source_id"],
               COST_REFERENCE: archived["query_only_cost_aware"]["source_id"]}
    loaded = load_models(e, {name: descriptors[name] for name in sources.values()}, population_hash)
    return {**{name: router for name, router in controls().items() if name in FIXED},
            **{alias: loaded[name] for alias, name in sources.items()}}


def frozen_scores(router, rows, role: str) -> tuple[list, np.ndarray | None, str]:
    x = [tuple(row["features"]) for row in rows]
    actions = [router.select(QueryFeatures(values)).value for values in x]
    if role == REFERENCE:
        return actions, router.classifier.predict_values(x), "reciprocal_rank"
    if role == COST_REFERENCE:
        probability = router.classifier.predict_proba(x)
        matrix = np.zeros((len(rows), 3))
        for i, label in enumerate(router.classifier.classes_):
            matrix[:, ("dense", "bm25", "hybrid").index(label)] = probability[:, i]
        return actions, matrix, "class_probability"
    return actions, None, "fixed_control"


def write_diagnosis(run, rules, training, benchmarks, comparison) -> None:
    thresholds = rules["guards"]
    opportunities = training_opportunity(training)
    atomic_json(run / "training-strategy-opportunities.json", opportunities)
    write_table(run / "training-strategy-opportunities.csv", [
        {key: value for key, value in row.items() if key != "pairwise_comparisons"} for row in opportunities])
    atomic_json(run / "parent-ridge-parameters.json", ridge_parameters(benchmarks[REFERENCE]))
    linked, forecasts, summaries = {}, [], []
    for name in (REFERENCE, COST_REFERENCE):
        actions, scores, domain = frozen_scores(benchmarks[name], training, name)
        linked[name] = {"scope": "full-fit model predictions on authorized training, descriptive", "score_domain": domain,
                        "guards": guard_summary(training, actions, scores, domain, thresholds),
                        "pairwise_margins": pairwise_margins(training, scores, domain)}
        for row, action, predicted in zip(training, actions, scores, strict=True):
            forecasts.append({"model": name, "question_id": row["question_id"],
                              "question_version": row["question_version"], "all_strategy_miss": row["all_strategy_miss"],
                              "selected": action, "score_domain": domain, "scores_dense_bm25_hybrid": predicted.tolist(),
                              "observed": row["per_strategy"]})
    for name, details in comparison.items():
        best = details["grid"][details["selected"]]
        scores = np.asarray(best["scores"])
        linked[name] = {"scope": "group-separated training OOF", "score_domain": best["score_domain"],
                        "guards": guard_summary(training, best["actions"], scores, best["score_domain"], thresholds),
                        "pairwise_margins": pairwise_margins(training, scores, best["score_domain"])}
        for row in details["grid"]:
            replay = {"candidate": name, "profile": CANDIDATES[name].profile, "learning": CANDIDATES[name].learning,
                      "parameter": row["parameter"], "selected": row["index"] == details["selected"], "n_scored": len(training),
                      "oof_mrr5": row["quality_key"][0], "oof_complete": row["quality_key"][1],
                      "oof_nominal_utility": row["quality_key"][2], "oof_calls": -row["quality_key"][3]}
            replay.update({f"selected_{method}": row["actions"].count(method) for method in ("dense", "bm25", "hybrid")})
            summaries.append(replay)
    json_lines(run / "parent-training-predictions.jsonl", forecasts)
    write_table(run / "cross-validation-summary.csv", summaries)
    atomic_json(run / "training-collapse-diagnosis.json", linked)


def validation_replays(inputs, rows, benchmarks, models, aware, original, thresholds) -> tuple:
    output, guards = {}, {}
    text = {qid: inputs.entries[qid]["record"]["question"] for qid in inputs.examples}
    assignments = {name: frozen_scores(router, rows, name) for name, router in benchmarks.items()}
    for name, router in models.items():
        profile = CANDIDATES[name].profile
        scores = router.score(model_values(rows, profile, text, aware))
        assignments[name] = decisions(scores), scores, router.score_domain
    assignments[HISTORICAL] = [original[row["question_id"]]["strategy"] for row in rows], None, "historical"
    for name, (actions, scores, domain) in assignments.items():
        guards[name] = guard_summary(rows, actions, scores, domain, thresholds)
        population = []
        for i, (row, action) in enumerate(zip(rows, actions, strict=True)):
            calls = None
            if name == HISTORICAL:
                record = original[row["question_id"]]
                calls = record["dense_calls"] + record["bm25_calls"]
            if name.endswith("_retrieval"):
                calls = 4 if action == "hybrid" else 2
            replay = quality_replay(inputs, row, name, action, calls)
            replay["prediction_domain"] = domain
            replay["predicted_scores_dense_bm25_hybrid"] = scores[i].tolist() if scores is not None else None
            population.append(replay)
        output[name] = population
    return output, guards


def validation_tables(inputs, predictions) -> tuple[list, dict, list]:
    rows, accuracy, pairs = [], {}, []
    for model, records in predictions.items():
        stats = classification(inputs, records, "reciprocal_rank", "phase4d_order")
        accuracy[model] = stats
        rows.append({"model": model, **summarize(records),
                     **{key: value for key, value in stats.items() if key != "confusion"},
                     "mean_actual_or_architecture_calls": mean(row["backend_calls"] for row in records),
                     "mean_rr_regret": mean(row["rr_regret"] for row in records if row["rr_regret"] is not None)})
        if model not in (*FIXED, REFERENCE):
            for control in ("fixed_bm25", "fixed_hybrid", REFERENCE):
                pairs.append((model, control))
    pairs.extend(ARCH_PAIRS)
    paired = []
    for model, control in pairs:
        a, b = predictions[model], predictions[control]
        for endpoint in ("mrr5", "complete_group5", "backend_calls"):
            def metric(rows):
                return {row["question_id"]: row["backend_calls"] if endpoint == "backend_calls"
                        else row["quality"][endpoint] for row in rows}
            paired.append({"model": model, "control": control, "endpoint": endpoint,
                           **paired_difference(metric(a), metric(b), inputs.groups)})
    return rows, accuracy, paired


def matched_tables(inputs, live: list, validation: dict, locked: dict) -> tuple[list, list]:
    grouped = defaultdict(list)
    for row in live:
        if row["repetition"] >= 0:
            for scope in ("combined", row["partition"]):
                grouped[scope, row["model"]].append(row)
    frontier, timing = [], []
    for (scope, name), rows in sorted(grouped.items()):
        by_id = defaultdict(list)
        for row in rows:
            by_id[row["question_id"]].append(row)
        replays = []
        reference = {row["question_id"]: row["selected"] for row in validation[name]}
        for qid, repeats in by_id.items():
            action = repeats[0]["strategy"]
            if (len(repeats) != locked["repetitions"] or any(row["strategy"] != action for row in repeats)
                    or (qid in reference and reference[qid] != action)):
                raise ValueError("Live routes do not match validated prediction or repeat plan")
            replays.append(quality_replay(inputs, inputs.examples[qid], name, action,
                                          repeats[0]["dense_calls"] + repeats[0]["bm25_calls"]))
        times = describe([row["timings_ns"]["total_ns"] / 1e6 for row in rows])
        quality = summarize(replays)
        calls = mean(row["backend_calls"] for row in replays)
        frontier.append({"population": scope, "model": name, "n_queries": len(by_id),
                         "timed_runs": len(rows), "mrr5": quality["mrr5"], "complete_group5": quality["complete_group5"],
                         "calls": calls, "median_initial_ms": times["median"], "p95_initial_ms": times["p95"],
                         "minus_backend_calls": -calls, "minus_median_initial_ms": -times["median"]})
        for stage in (*rows[0]["timings_ns"], "embedding_ns_nested"):
            series = [((row[stage] if stage == "embedding_ns_nested" else row["timings_ns"][stage]) / 1e6)
                      for row in rows]
            timing.append({"population": scope, "model": name, "stage": stage, "unit": "ms", "queries": len(by_id),
                           "dense_calls": sum(row["dense_calls"] for row in rows),
                           "bm25_calls": sum(row["bm25_calls"] for row in rows),
                           "dense_embedding_calls": sum(row["embedding_calls"] for row in rows),
                           "router_embedding_calls": sum(row["router_embedding_calls"] for row in rows),
                           "embedding_reuse": sum(row["embedding_reuses"] for row in rows), **describe(series)})
    for row in frontier:
        row["dominated_by"] = ";".join(candidate["model"] for candidate in frontier
                                       if candidate["population"] == row["population"] and dominates(candidate, row))
        row["pareto"] = not bool(row["dominated_by"])
    return frontier, timing


def evaluate(project: Path, run: Path) -> None:
    if (run / "evaluation-complete.json").exists():
        raise ValueError("Validation was already scored")
    f1, e = parents(project)
    inputs = ingest(project)
    locked = read_json(run / "model-selection-protocol.json")
    if locked["parent_f1_seal"] != file_sha256(f1 / "SHA256SUMS.txt") or locked["parent_e_seal"] != file_sha256(
        e / "SHA256SUMS.txt"
    ):
        raise ValueError("Sealed provenance mismatch")
    for filename, partition in (("training-population.json", "train"), ("validation-population.json", "validation")):
        if read_json(run / filename)["fingerprint"] != population_manifest(inputs, partition)["fingerprint"]:
            raise ValueError("Experiment population has changed")
    population_hash = read_json(run / "training-population.json")["fingerprint"]
    locked_selection = read_json(run / "shortlist.json")
    comparison = read_json(run / "candidate-cross-validation.json")
    if locked_selection != shortlist(comparison):
        raise ValueError("Shortlist differs from training-only ranking")
    names = set(locked_selection.values())
    fitted = new_models(run, comparison, names | {name for pair in ARCH_PAIRS for name in pair}, population_hash)
    benchmarks = protected_routers(inputs, f1, e, population_hash)
    aware, _, original = aware_inputs(inputs, f1)
    write_diagnosis(run, locked, inputs.records("train"), benchmarks, comparison)
    rows, guards = validation_replays(inputs, inputs.records("validation"), benchmarks, fitted, aware, original,
                                     locked["guards"])
    quality, accuracy, paired = validation_tables(inputs, rows)
    release = project / "data/benchmarks/academic-multidomain-v1"
    measurements, live_details = measure_matched(inputs, release, locked,
                                                  {name: benchmarks[name] for name in (*FIXED, REFERENCE)},
                                                  {name: fitted[name] for name in names})
    frontier, timing = matched_tables(inputs, measurements, rows, locked)
    for filename, table in (("validation-quality.csv", quality), ("live-timing-summary.csv", timing),
                            ("matched-quality-cost.csv", frontier)):
        write_table(run / filename, table)
    json_lines(run / "validation-predictions.jsonl", [row for group in rows.values() for row in group])
    json_lines(run / "live-observations.jsonl", measurements)
    atomic_json(run / "live-environment.json", live_details)
    atomic_json(run / "validation-guardrails.json", guards)
    atomic_json(run / "validation-routing-accuracy.json", accuracy)
    atomic_json(run / "paired-component-analysis.json", paired)
    atomic_bytes(run / "summary.md", summary_report(locked_selection, quality, frontier, guards).encode())
    atomic_json(run / "evaluation-complete.json", {"status": "complete", "validation_queries": 45,
                "informative_validation_queries": 32, "heldout_queries": 0, "validation_cycles": 1,
                "live_timed": sum(row["repetition"] >= 0 for row in measurements)})
    print(f"Completed validation and {sum(row['repetition'] >= 0 for row in measurements)} live time measurements", flush=True)


def summary_report(locked_selection: dict, quality: list, frontier: list, guards: dict) -> str:
    results = {row["model"]: row for row in quality}
    text = ["# Phase 4F.1B routing collapse investigation", "",
            "AI-assisted exploratory labels only. Prior phases exposed this validation set.",
            "Training-only grouped CV locked the shortlist before one validation comparison.",
            "All 45 validation rows count for retrieval scores, including 13 all-strategy misses.", "",
            "## Saved-ranking validation", "",
            "| Model | MRR@5 | Complete group | Dense / BM25 / Hybrid | Mean backend calls |",
            "| --- | ---: | ---: | --- | ---: |"]
    for name in (*FIXED, HISTORICAL, REFERENCE, COST_REFERENCE,
                 *(name for pair in ARCH_PAIRS for name in pair), *sorted(set(locked_selection.values()))):
        row = results[name]
        counts = " / ".join(str(int(row["selected_" + name])) for name in ("dense", "bm25", "hybrid"))
        text.append(f"| {name} | {row['mrr5']:.4f} | {row['complete_group5']:.4f} | {counts} | "
                    f"{row['mean_actual_or_architecture_calls']:.3f} |")
    text += ["", "## Matched validation cost and quality", "",
             "| Model | MRR@5 | Complete group | Calls | Median ms | p95 ms | Pareto |",
             "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for row in frontier:
        if row["population"] == "validation":
            text.append(f"| {row['model']} | {row['mrr5']:.4f} | {row['complete_group5']:.4f} | {row['calls']:.3f} | "
                        f"{row['median_initial_ms']:.3f} | {row['p95_initial_ms']:.3f} | {row['pareto']} |")
    text += ["", "## Selection safeguards", ""]
    for name in sorted(set(locked_selection.values()) | {REFERENCE, COST_REFERENCE}):
        flags = guards[name]
        zero = ", ".join(method for method, row in flags.items() if row["flags"]["zero_selections"]) or "none"
        text.append(f"- {name} zero selections: {zero}. Dense unique RR opportunities missed: "
                    f"{flags['dense']['rr_unique_missed']} of {flags['dense']['rr_unique_n']}.")
    text += ["", "Training opportunity and in-sample parent prediction summaries are descriptive. Candidate "
             "representation and supervision comparisons use common grouped out-of-fold training predictions. "
             "No strategy quota, held-out query, runtime promotion, or generation call is part of this phase."]
    return "\n".join(text) + "\n"


def finish(project: Path, run: Path) -> None:
    f1, e = parents(project)
    inputs = ingest(project)
    if not (run / "protected-verification.json").exists():
        raise ValueError("Final protected artifact verification is required")
    state = read_json(run / "evaluation-complete.json")
    if state["status"] != "complete" or state["heldout_queries"]:
        raise ValueError("Missing or invalid evaluation completion")
    trained = read_json(run / "training-environment.json")
    for name, sha in trained["sources_sha256"].items():
        if file_sha256(Path(__file__).with_name(name)) != sha:
            raise ValueError("Training code changed after fitting")
    if file_sha256(project / "app/adaptive/query_features_v2.py") != trained["representation_sha256"]:
        raise ValueError("Query representation changed after fitting")
    atomic_json(run / "run-manifest.json", {"schema": "phase4f1b-exploratory-v1", "finished_utc": utc_timestamp(),
                "run_id": run.name, "evaluation": state, "git": run_git(project),
                "phase4d_seal_sha256": inputs.parent_seal, "phase4e_seal_sha256": file_sha256(e / "SHA256SUMS.txt"),
                "phase4f1_seal_sha256": file_sha256(f1 / "SHA256SUMS.txt"),
                "analysis_source_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in
                                           ("collapse_report.py", "collapse_diagnostics.py", "collapse_live.py")}})
    seal(run)
    print(f"Sealed {len(check_seal(run))} experimental files", flush=True)
