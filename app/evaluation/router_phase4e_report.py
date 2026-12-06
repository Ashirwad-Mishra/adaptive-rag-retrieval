"""Report saved-ranking validation and seal the exploratory comparison."""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from app.adaptive.query_features import QueryFeatures
from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_metrics import describe
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.local_retrieval import STRATEGIES, canonical
from app.evaluation.phase4d import run_git
from app.evaluation.router_diagnostics import dense_fusion, pareto
from app.evaluation.router_live import check_backend_counts, controls, load_models
from app.evaluation.router_models import RegressionChooser, pick_live
from app.evaluation.router_training_data import OBJECTIVES, guarded_partition, ingest, lines, population_manifest, targets
from app.evaluation.router_validation import (
    classification, distribution, oracle, paired_controls, recovery, replay, summarize, timing_sensitivity,
    weight_sensitivity,
)
from app.evaluation.run_manifest import utc_timestamp


def policies(inputs, models: dict, routers: dict) -> dict:
    populations = {"train": inputs.records("train"), "validation": inputs.records("validation")}
    training = inputs.records("train", informative_only=True)
    all_rows = {}
    for population, rows in populations.items():
        all_rows[population] = {
            name: [replay(inputs, row, distribution(router.select(QueryFeatures(tuple(row["features"]))).value))
                   for row in rows] for name, router in {**controls(), **routers}.items()}
        all_rows[population]["uniform_random"] = [
            replay(inputs, row, dict.fromkeys(STRATEGIES, 1 / len(STRATEGIES))) for row in rows]
        for objective in OBJECTIVES:
            counts = Counter(targets(row, objective, "phase4d_order") for row in training)
            majority = max(STRATEGIES, key=counts.get)
            all_rows[population]["majority_" + objective] = [replay(inputs, row, distribution(majority)) for row in rows]
            all_rows[population]["oracle_" + objective] = [
                replay(inputs, row, distribution(oracle(row, objective))) for row in rows]
        for name, router in routers.items():
            if isinstance(router.classifier, RegressionChooser):
                predicted = router.classifier.predict_values([row["features"] for row in rows])
                for row, values in zip(all_rows[population][name], predicted, strict=True):
                    row["predicted_per_strategy"] = dict(zip(STRATEGIES, map(float, values), strict=True))
                    row["prediction_target"] = ("utility" if models[name]["family"] == "ridge_utility"
                                                else "reciprocal_rank")
    return all_rows


def objective_for(name: str, details: dict) -> tuple[str, str]:
    if name in details:
        return details[name]["objective"], details[name]["target_policy"]
    if name.startswith(("majority_", "oracle_")):
        return name.split("_", 1)[1], "phase4d_order"
    return "reciprocal_rank", "phase4d_order"


def comparison(inputs, populations: dict, details: dict) -> tuple[list, list, list]:
    report, accuracy, distributions = [], [], []
    for partition, results in populations.items():
        for name, rows in sorted(results.items()):
            objective, policy = objective_for(name, details)
            annotations = classification(inputs, rows, objective, policy)
            annotations.pop("confusion")
            report.append({"partition": partition, "model": name,
                           "family": details.get(name, {}).get("family", "baseline"), "objective": objective,
                           "target_policy": policy, **summarize(rows), **annotations})
            for reference in OBJECTIVES:
                for policy in ("phase4d_order", "cost_secondary"):
                    accuracy.append({"partition": partition, "model": name, "objective": reference,
                                     "target_policy": policy, **classification(inputs, rows, reference, policy)})
            if partition == "validation":
                distributions.append({"model": name, **describe([row["utility_regret"] for row in rows
                                                                  if row["utility_regret"] is not None])})
    return report, accuracy, distributions


def verify_live(inputs, run: Path, declaration: dict, expected_models: set) -> list:
    observations = lines(run / "live-timing-observations.jsonl")
    seen = set()
    for row in observations:
        qid, partition, repeat = row["question_id"], row["partition"], row["repetition"]
        guarded_partition(qid, partition, inputs.phases)
        permitted = declaration["warmup_ids"] if repeat == -1 else declaration["live_matched_ids"]
        key = (qid, repeat, row["model"])
        if (qid not in permitted or key in seen or row["model"] not in expected_models
                or row["question_version"] != inputs.entries[qid]["question_version"]
                or repeat not in range(-1, declaration["live_repetitions"])):
            raise ValueError("Unexpected live execution record")
        check_backend_counts(row["strategy"], row["dense_calls"], row["bm25_calls"])
        timings = row["timings_ns"]
        if timings["total_ns"] < sum(value for key, value in timings.items() if key != "total_ns"):
            raise ValueError("Live stages do not fit within wall time")
        seen.add(key)
    expected = len(expected_models) * (len(declaration["warmup_ids"])
                                      + declaration["live_repetitions"] * len(declaration["live_matched_ids"]))
    if len(seen) != expected:
        raise ValueError("Live timing matrix is incomplete")
    return observations


def breakdowns(population: dict) -> list:
    result = []
    for model, rows in population.items():
        for axis in ("domain", "category", "difficulty", "evidence_composition"):
            groups = defaultdict(list)
            for row in rows:
                groups[row[axis]].append(row)
            for level, selected in sorted(groups.items()):
                result.append({"model": model, "axis": axis, "level": level, **summarize(selected)})
    return result


def table_sources(run: Path, selected: dict, results: list, frontier: list) -> None:
    slash = chr(92)
    separator = " " + slash * 2
    lines_tex = [slash + "begin{tabular}{lrrrrr}", slash + "toprule",
                 "Router & Hit@5 & MRR@5 & Complete & Preferred & Calls" + separator, slash + "midrule"]
    rows = {row["model"]: row for row in results if row["partition"] == "validation"}
    names = ["fixed_dense", "fixed_bm25", "fixed_hybrid", "lexical_rule", *sorted(set(selected.values()))]
    short = {name: name for name in names[:4]}
    short.update({name: role for role, name in selected.items()})
    for name in names:
        row = rows[name]
        metrics = ("hit5", "mrr5", "complete_group5", "preferred_set_accuracy", "saved_backend_calls")
        label = short[name].replace("_", slash + "_")
        values = " & ".join(f"{row[key]:.3f}" for key in metrics)
        lines_tex.append(f"{label} & {values}" + separator)
    lines_tex += [slash + "bottomrule", slash + "end{tabular}"]
    atomic_bytes(run / "publication-validation-table.tex", ("\n".join(lines_tex) + "\n").encode())
    plot = [slash + "begin{tikzpicture}", slash + "begin{axis}[width=" + slash + "linewidth,height=6.5cm,grid=major,",
            "xlabel={Median initial retrieval latency (ms)},ylabel={Saved MRR@5},",
            "legend style={font=" + slash + "small,at={(1.01,1)},anchor=north west}]"]
    for row in frontier:
        if row["population"] != "validation":
            continue
        marker = "*" if row["pareto"] else "o"
        plot.append(slash + "addplot+[only marks,mark=" + marker + "] coordinates {"
                    f"({row['median_initial_ms']:.4f},{row['mrr5']:.5f})" + "};")
        plot.append(slash + "addlegendentry{" + short[row["model"]].replace("_", slash + "_") + "}")
    plot.extend((slash + "end{axis}", slash + "end{tikzpicture}"))
    atomic_bytes(run / "publication-pareto-figure.tex", ("\n".join(plot) + "\n").encode())


def evaluate(project: Path, run: Path) -> None:
    if (run / "evaluation-complete.json").exists():
        raise ValueError("Validation was already evaluated for this model run")
    inputs = ingest(project)
    declaration = read_json(run / "model-selection-protocol.json")
    descriptor = read_json(run / "model-descriptors.json")
    selected = read_json(run / "live-selection.json")
    if selected != pick_live(descriptor):
        raise ValueError("Live selection differs from training-only ranking")
    for part in ("train", "validation"):
        saved = read_json(run / (("training" if part == "train" else "validation") + "-population.json"))
        if canonical(saved) != canonical(population_manifest(inputs, part)):
            raise ValueError("Version-bound population was changed")
    saved_training = read_json(run / "training-population.json")
    routers = load_models(run, descriptor, saved_training["fingerprint"])
    live = verify_live(inputs, run, declaration, set(controls()) | set(selected.values()))
    metadata = read_json(run / "live-environment.json")
    populations = policies(inputs, descriptor, routers)
    results, accuracy, regret = comparison(inputs, populations, descriptor)
    validation = populations["validation"]
    merged = {name: populations["train"][name] + validation[name] for name in validation}
    timing_detail, timing_summary = timing_sensitivity(inputs)
    recovered, recovery_summary = recovery(inputs)
    diagnostics, diagnostic_summary = dense_fusion(inputs, metadata)
    frontier = pareto(live, merged)
    oof_rows = []
    for name, info in descriptor.items():
        rows = [replay(inputs, row, distribution(action)) for row, action in zip(
            inputs.records("train", informative_only=True), info["training_oof"], strict=True)]
        metrics = classification(inputs, rows, info["objective"], info["target_policy"])
        metrics.pop("confusion")
        oof_rows.append({"model": name, **summarize(rows), **metrics})
    tables = {"classifier-comparison.csv": results, "training-out-of-fold.csv": oof_rows,
              "validation-breakdowns.csv": breakdowns(validation), "regret-distributions.csv": regret,
              "quality-cost-pareto.csv": frontier, "timing-sensitivity-summary.csv": timing_summary,
              "utility-weight-sensitivity.csv": weight_sensitivity(inputs, validation, declaration["cost_weight_multipliers"]),
              "deeper-recovery-summary.csv": recovery_summary, "dense-fusion-diagnostics.csv": diagnostic_summary}
    for name, rows in tables.items():
        write_table(run / name, rows)
    per_query = [{"model": name, **row} for part in populations.values() for name, rows in part.items() for row in rows]
    json_lines(run / "per-query-routing.jsonl", per_query)
    json_lines(run / "timing-sensitivity.jsonl", timing_detail)
    json_lines(run / "deeper-recovery.jsonl", recovered)
    json_lines(run / "dense-fusion-per-query.jsonl", diagnostics)
    atomic_json(run / "confusion-matrices.json", accuracy)
    atomic_json(run / "paired-validation-analysis.json", paired_controls(validation, inputs.groups))
    table_sources(run, selected, results, frontier)
    report_text(run, results, selected, recovery_summary, timing_summary, frontier, live)
    atomic_json(run / "evaluation-complete.json", {
        "status": "complete", "saved_ranking_validation_queries": 45, "informative_validation": 32,
        "validation_cycles": 1, "tuning_on_validation": False, "heldout_queries_executed": 0,
        "live_matched_measurements": sum(row["repetition"] >= 0 for row in live),
        "live_ranking_mismatches": sum(not row["matches_phase4d"] for row in live),
        "live_method_count": len(set(controls()) | set(selected.values())),
    })
    print(f"Evaluated {len(descriptor)} fitted routers on 45 authorized validation records", flush=True)


def report_text(run, rows, selected, recovery_summary, timing_summary, frontier, live) -> None:
    result = {row["model"]: row for row in rows if row["partition"] == "validation"}
    learned = sorted((row for row in result.values() if row["family"] != "baseline"),
                     key=lambda row: (-row["mrr5"], row["model"]))
    lead = learned[0]
    leading_names = [name for name in sorted(set(selected.values())) if name != lead["model"]]
    lines = ["# Phase 4E exploratory router comparison", "",
             "AI-assisted annotations. Validation replays the sealed, independent top-5 rankings.",
             "It includes all 45 eligible validation cases for retrieval quality and 32 informative cases for routing accuracy.",
             "Training and hyperparameter selection used only the 95 informative training rows and leakage-grouped folds.",
             "No Phase 4D held-out query was executed or scored.", "",
             "## Validation retrieval outcomes", "",
             "| Model | Hit@5 | MRR@5 | Complete group@5 | Mean calls | Preferred-set accuracy |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name in ("fixed_dense", "fixed_bm25", "fixed_hybrid", "lexical_rule", lead["model"], *leading_names):
        row = result[name]
        lines.append(f"| {name} | {row['hit5']:.4f} | {row['mrr5']:.4f} | {row['complete_group5']:.4f} | "
                     f"{row['saved_backend_calls']:.3f} | {row['preferred_set_accuracy']:.4f} |")
    lines += ["", "## Live quality-cost comparison", "",
              "Live latency uses the predeclared matched sample. The quality column is replayed for those same IDs.",
              "This is initial retrieval time, including query-only features and inference.", "",
              "| Model | Validation sample n | MRR@5 | Median initial ms | Frontier |",
              "| --- | ---: | ---: | ---: | --- |"]
    for row in frontier:
        if row["population"] == "validation":
            lines.append(f"| {row['model']} | {row['n_queries']} | {row['mrr5']:.4f} | "
                         f"{row['median_initial_ms']:.3f} | {row['pareto']} |")
    lines += ["", "## Miss recovery and timing sensitivity", ""]
    for row in recovery_summary:
        if row["axis"] == "combined" and row["method"] == "any_strategy":
            lines.append(f"Expanded top-{row['cutoff']} prefixes recovered {row['recovered_any']} of {row['n']} "
                         f"primary misses, including {row['complete_group']} complete groups.")
    for row in timing_summary:
        if (row["population"], row["target_policy"], row["objective"]) == (
            "combined", "phase4d_order", "quality_cost_utility"
        ):
            lines.append(f"Replacing one-off timing with medians changed {row['label_changes']} labels "
                         f"among {row['repeated_informative_n']} informative cases with repeats.")
    lines += ["", f"Live rankings different from their sealed counterpart: {sum(not row['matches_phase4d'] for row in live)}.",
              "The figures and intervals are exploratory. Small subgroup estimates and diagnostic proxies are descriptive."]
    atomic_bytes(run / "summary.md", ("\n".join(lines) + "\n").encode())


def finish(project: Path, run: Path) -> None:
    inputs = ingest(project)
    if not (run / "protected-verification.json").exists():
        raise ValueError("Final test and protected-inventory verification is required")
    completed = read_json(run / "evaluation-complete.json")
    if completed["status"] != "complete":
        raise ValueError("Evaluation is incomplete")
    training = read_json(run / "training-environment.json")
    for name, digest in training["selection_code_sha256"].items():
        if file_sha256(Path(__file__).with_name(name)) != digest:
            raise ValueError("Training source changed after selection")
    atomic_json(run / "run-manifest.json", {
        "schema": "phase4e-exploratory-run-v1", "mode": "exploratory", "run_id": run.name,
        "finished_utc": utc_timestamp(), "parent_run": inputs.parent.name,
        "parent_run_seal_sha256": inputs.parent_seal, "parent_review_seal_sha256": inputs.workload_seal,
        "evaluation": completed, "git": run_git(project),
        "analysis_code_sha256": {name: file_sha256(Path(__file__).with_name(name)) for name in (
            "router_phase4e_report.py", "router_live.py", "router_validation.py", "router_diagnostics.py")},
    })
    seal(run)
    print(f"Sealed {len(check_seal(run))} Phase 4E run files", flush=True)
