"""Matched quality/cost reporting and publication for the bounded follow-up."""

from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from app.adaptive.query_features import QueryFeatures
from app.benchmark_data.acquisition import atomic_bytes, atomic_json
from app.benchmark_data.expansion import check_seal, seal
from app.benchmark_data.identifiers import file_sha256, fingerprint
from app.benchmark_data.schema import read_json
from app.evaluation.exploratory_metrics import describe, paired_difference
from app.evaluation.exploratory_report import json_lines, write_table
from app.evaluation.phase4d import run_git
from app.evaluation.phase4f1 import FIXED, HISTORICAL, NEW_METHODS, PARENT
from app.evaluation.retrieval_aware_comparator import validate_original_calls
from app.evaluation.router_live import check_backend_counts, controls, load_models
from app.evaluation.router_training_data import guarded_partition, ingest, lines, population_manifest
from app.evaluation.router_validation import classification, distribution, oracle, replay, summarize, utility_value
from app.evaluation.run_manifest import utc_timestamp

ORACLE = "oracle_rr"
METHODS = (*FIXED, HISTORICAL, *NEW_METHODS, ORACLE)


def quality_replay(inputs, row: dict, model: str, action: str, measured_calls: int | None = None) -> dict:
    result = replay(inputs, row, distribution(action))
    outcomes = row["per_strategy"]
    miss = row["all_strategy_miss"]
    return {"model": model, **result,
            "backend_calls": (None if model == ORACLE else result["quality"]["saved_backend_calls"]
                              if measured_calls is None else measured_calls),
            "rr_regret": (None if miss else max(value["reciprocal_rank"] for value in outcomes.values())
                          - outcomes[action]["reciprocal_rank"])}


def verify_executions(inputs, live: list, original: list, declaration: dict) -> None:
    seen = set()
    for row in live:
        qid, repeat, model = row["question_id"], row["repetition"], row["model"]
        guarded_partition(qid, row["partition"], inputs.phases)
        permitted = declaration["warmup_ids"] if repeat == -1 else declaration["matched_ids"]
        key = (qid, repeat, model)
        if (qid not in permitted or key in seen or model not in METHODS[:-1]
                or row["question_version"] != inputs.entries[qid]["question_version"]
                or repeat not in range(-1, declaration["repetitions"])):
            raise ValueError("Live timing includes an invalid or duplicate query-method job")
        timings = row["timings_ns"]
        if timings["total_ns"] < sum(value for key, value in timings.items() if key != "total_ns"):
            raise ValueError("Stage timing does not fit inside initial wall time")
        if model == HISTORICAL:
            validate_original_calls(row["strategy"], row["operations"])
            if any(row[component + "_calls"] != sum(op["component"] == component for op in row["operations"])
                   for component in ("dense", "bm25")):
                raise ValueError("Original backend total disagrees with operation log")
        else:
            check_backend_counts(row["strategy"], row["dense_calls"], row["bm25_calls"])
        seen.add(key)
    if len(seen) != (len(METHODS) - 1) * (len(declaration["warmup_ids"])
                                             + declaration["repetitions"] * len(declaration["matched_ids"])):
        raise ValueError("Live timing matrix is incomplete")
    expected_validation = {row["question_id"] for row in inputs.records("validation")}
    if {row["question_id"] for row in original} != expected_validation or len(original) != len(expected_validation):
        raise ValueError("Original validation executions have the wrong membership")
    for row in original:
        guarded_partition(row["question_id"], row["partition"], inputs.phases)
        validate_original_calls(row["strategy"], row["operations"])


def replay_validation(inputs, adapters: dict, original: dict) -> dict:
    result = {name: [] for name in METHODS}
    for row in inputs.records("validation"):
        qid = row["question_id"]
        fixed_or_query_only = {
            name: adapter.select(QueryFeatures(tuple(row["features"]))).value for name, adapter in adapters.items()}
        trace = original[qid]
        selected = {**fixed_or_query_only, HISTORICAL: trace["strategy"], ORACLE: oracle(row, "reciprocal_rank")}
        for name, action in selected.items():
            calls = trace["dense_calls"] + trace["bm25_calls"] if name == HISTORICAL else None
            result[name].append(quality_replay(inputs, row, name, action, calls))
    return result


def live_groups(live: list[dict], ids: set) -> dict:
    grouped = defaultdict(list)
    for row in live:
        if row["repetition"] >= 0 and row["question_id"] in ids:
            grouped[row["model"], row["question_id"]].append(row)
    for rows in grouped.values():
        if len({(row["strategy"], row["dense_calls"], row["bm25_calls"]) for row in rows}) != 1:
            raise ValueError("Matched timing changed routing or call accounting across repeats")
    return grouped


def comparison(inputs, validation: dict, live: list, declaration: dict) -> tuple[list, list, list]:
    full = []
    for model in METHODS:
        rows = validation[model]
        scores = summarize(rows)
        accuracy = classification(inputs, rows, "reciprocal_rank", "phase4d_order")
        accuracy.pop("confusion")
        full.append({"population": "full_validation_quality", "model": model, "quality_n": len(rows),
                     **scores, **accuracy, "mean_rr_regret": mean(row["rr_regret"] for row in rows
                                                                  if row["rr_regret"] is not None),
                     "mean_backend_calls": None if model == ORACLE else mean(row["backend_calls"] for row in rows),
                     "backend_call_source": ("not_executable" if model == ORACLE else
                                             "original_validation_execution" if model == HISTORICAL else
                                             "saved_independent_strategy_execution"),
                     "timing_n": 0, "median_initial_ms": None, "p95_initial_ms": None})
    live_tables, per_query = [], []
    for scope in ("matched_validation", "matched_train_validation"):
        ids = {qid for qid in declaration["matched_ids"]
               if scope != "matched_validation" or inputs.phases[qid] == "validation"}
        grouped = live_groups(live, ids)
        for model in METHODS:
            replays, observed_ms, utilities = [], [], []
            for qid in sorted(ids):
                example = inputs.examples[qid]
                if model == ORACLE:
                    row = quality_replay(inputs, example, model, oracle(example, "reciprocal_rank"))
                else:
                    actual = grouped[model, qid]
                    first = actual[0]
                    calls = first["dense_calls"] + first["bm25_calls"]
                    action = first["strategy"]
                    row = quality_replay(inputs, example, model, action, calls)
                    row.update({"median_initial_ms": median(item["timings_ns"]["total_ns"] / 1e6 for item in actual),
                                "live_backend_calls": calls})
                    observed_ms.extend(item["timings_ns"]["total_ns"] / 1e6 for item in actual)
                    estimated_net = utility_value({**example["per_strategy"][action], "backend_calls": calls},
                                                  latency=row["median_initial_ms"])
                    row["matched_initial_utility"] = estimated_net
                    utilities.append(estimated_net)
                    if example["partition"] == "validation":
                        reference = next(item for item in validation[model] if item["question_id"] == qid)
                        if reference["selected"] != action:
                            raise ValueError("Live and validation strategy decisions differ")
                replays.append(row)
            stats = describe(observed_ms)
            scores = summarize(replays)
            live_tables.append({"population": scope, "quality_n": len(replays), "model": model, **scores,
                                "mean_backend_calls": None if model == ORACLE else mean(
                                    row["live_backend_calls"] for row in replays),
                                "backend_call_source": "not_executable" if model == ORACLE else "live_matched_execution",
                                "timing_n": stats["n"], "median_initial_ms": stats["median"],
                                "p95_initial_ms": stats["p95"], "mean_initial_ms": stats["mean"],
                                "sd_initial_ms": stats["sample_sd"], "min_initial_ms": stats["min"],
                                "max_initial_ms": stats["max"], "mean_matched_initial_utility":
                                mean(utilities) if utilities else None,
                                "matched_query_ids_sha256": fingerprint(sorted(ids))})
            per_query += [{"population": scope, **row} for row in replays]
    return full, live_tables, per_query


def paired_rows(validation: dict, per_query: list, groups: dict) -> list:
    subsets = {"full_validation": validation}
    matched = defaultdict(list)
    for row in per_query:
        if row["population"] == "matched_validation":
            matched[row["model"]].append(row)
    subsets["matched_validation"] = matched
    output = []
    for scope, scored in subsets.items():
        n = len(next(iter(scored.values())))
        for name in (*NEW_METHODS, HISTORICAL):
            for control in (HISTORICAL, "fixed_bm25", "fixed_hybrid"):
                if name == control:
                    continue
                for endpoint in ("mrr5", "complete_group5", "backend_calls", "median_initial_ms"):
                    if endpoint == "median_initial_ms" and scope == "full_validation":
                        continue
                    sides = []
                    for method in (name, control):
                        sides.append({row["question_id"]: (
                            row[endpoint] if endpoint in {"backend_calls", "median_initial_ms"}
                            else row["quality"][endpoint]) for row in scored[method]})
                    output.append({"population": scope, "n": n, "model": name, "control": control,
                                   "endpoint": endpoint, **paired_difference(*sides, groups)})
    return output


def format_summary(full: list, live: list, paired: list) -> str:
    headline = {row["model"]: row for row in full}
    matched = {row["model"]: row for row in live if row["population"] == "matched_validation"}
    intro = ["# Phase 4F.1 original versus improved adaptive retrieval", "",
             "Exploratory comparison using AI-assisted annotations. This is a follow-up motivated by the "
             "reciprocal-rank ridge's previously observed validation result. It was outside the Phase 4E live shortlist.", "",
             "All 45 authorized eligible validation queries are in the quality denominator, including 13 all-strategy misses. "
             "Preferred-set accuracy and regret exclude those 13 misses. No held-out queries were executed or scored.",
             "", "## Full validation saved-ranking quality", "",
             "| Model | Hit@5 | Recall@5 | MRR@5 | nDCG@5 | Complete group | Mean calls |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for model in METHODS:
        row = headline[model]
        calls = f"{row['mean_backend_calls']:.3f}" if row["mean_backend_calls"] is not None else "—"
        intro.append(f"| {model} | {row['hit5']:.4f} | {row['recall5']:.4f} | {row['mrr5']:.4f} | "
                     f"{row['ndcg5']:.4f} | {row['complete_group5']:.4f} | {calls} |")
    intro += ["", "## Matched validation quality and initial wall time", "",
              "The same ten validation IDs provide quality and latency. Executable models have 30 timed runs each. "
              "The other ten matched training IDs appear in the separate pooled table.",
              "", "| Model | Hit@5 | Recall@5 | MRR@5 | nDCG@5 | Complete | Calls | Median ms | p95 ms |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for model in METHODS:
        row = matched[model]
        numbers = [f"{row[col]:.3f}" if row[col] is not None else "—" for col in
                   ("hit5", "recall5", "mrr5", "ndcg5", "complete_group5", "mean_backend_calls",
                    "median_initial_ms", "p95_initial_ms")]
        intro.append("| " + model + " | " + " | ".join(numbers) + " |")
    ridge = headline["query_only_rr_ridge"]
    current = matched["query_only_rr_ridge"]
    intro += ["", "## Reciprocal-rank ridge versus the controls", ""]
    for control in (HISTORICAL, "fixed_bm25", "fixed_hybrid"):
        row = headline[control]
        time = matched[control]["median_initial_ms"]
        interval = next(item["bootstrap_95_ci"] for item in paired if (
            item["population"], item["model"], item["control"], item["endpoint"]
        ) == ("full_validation", "query_only_rr_ridge", control, "mrr5"))
        ci = f" [{interval[0]:+.4f}, {interval[1]:+.4f}]" if interval is not None else " unavailable"
        intro.append(f"- {control} — full validation ridge-minus-control MRR {ridge['mrr5'] - row['mrr5']:+.4f}, "
                     f"paired exploratory 95% interval{ci}. Matched median latency difference "
                     f"{current['median_initial_ms'] - time:+.3f} ms and matched MRR difference "
                     f"{current['mrr5'] - matched[control]['mrr5']:+.4f}.")
    intro += ["", "The original comparator always executes dense and BM25 at depth 5 before inference. "
              "A hybrid decision executes both backends again at depth 10 and fuses the results. The costs of these actual "
              "calls are counted; matched utility uses the measured initial wall time and actual backend attempts.",
              "", "Choice-only utility regret uses archived strategy utility and excludes router overhead. "
              "It is separate from the matched wall/call-adjusted utility. The oracle is a non-executable quality ceiling.",
              "The grouping-aware intervals and matched follow-up are exploratory. No generation or escalation was run."]
    return "\n".join(intro) + "\n"


def publish(project: Path, run: Path) -> None:
    inputs = ingest(project)
    if not (run / "protected-verification.json").exists():
        raise ValueError("Final test and protected-inventory verification is required")
    declaration = read_json(run / "follow-up-protocol.json")
    parent = project / "data/experiments/phase4e" / PARENT
    check_seal(parent)
    if declaration["phase4e_parent_seal_sha256"] != file_sha256(parent / "SHA256SUMS.txt"):
        raise ValueError("Parent Phase 4E seal changed")
    protocol = read_json(parent / "model-selection-protocol.json")
    for key, parent_key in (("matched_ids", "live_matched_ids"), ("warmup_ids", "warmup_ids"),
                            ("repetitions", "live_repetitions")):
        if declaration[key] != protocol[parent_key]:
            raise ValueError("The followed timing population or repetition plan changed")
    for partition, name in (("train", "training-population.json"), ("validation", "validation-population.json")):
        current = population_manifest(inputs, partition)
        if read_json(run / name)["fingerprint"] != current["fingerprint"]:
            raise ValueError("Authorized population fingerprint changed")
    models = read_json(parent / "model-descriptors.json")
    selection = declaration["phase4e_model_ids"]
    trained_parent = load_models(parent, {name: models[name] for name in selection.values()},
                                 population_manifest(inputs, "train")["fingerprint"])
    copied = read_json(run / "model-descriptors.json")
    for name, model in copied.items():
        if file_sha256(run / model["path"]) != model["sha256"]:
            raise ValueError("A model artifact changed before publication")
    adapters = {**{name: value for name, value in controls().items() if name in FIXED},
                **{alias: trained_parent[name] for alias, name in selection.items()}}
    live = lines(run / "live-observations.jsonl")
    original = lines(run / "original-validation-executions.jsonl")
    verify_executions(inputs, live, original, declaration)
    validation = replay_validation(inputs, adapters, {row["question_id"]: row for row in original})
    full, matched, per_query = comparison(inputs, validation, live, declaration)
    stats = paired_rows(validation, per_query, inputs.groups)
    json_lines(run / "per-query-comparison.jsonl",
               [{"population": "full_validation", **row} for group in validation.values() for row in group] + per_query)
    write_table(run / "unified-comparison.csv", full + matched)
    write_table(run / "paired-statistics.csv", stats)
    atomic_json(run / "paired-statistics.json", stats)
    atomic_json(run / "routing-confusion.json", {name: classification(inputs, rows, "reciprocal_rank", "phase4d_order")
                                                 for name, rows in validation.items()})
    atomic_bytes(run / "summary.md", format_summary(full, matched, stats).encode())
    environment = read_json(run / "environment.json")
    for fname, digest in environment["script_sha256"].items():
        if file_sha256(Path(__file__).with_name(fname)) != digest:
            raise ValueError("Execution-source fingerprint changed")
    atomic_json(run / "run-manifest.json", {"schema": "phase4f1-exploratory-run-v1", "run_id": run.name,
                "finished_utc": utc_timestamp(), "mode": "exploratory_follow_up", "heldout_queries_executed": 0,
                "live_timed": sum(row["repetition"] >= 0 for row in live),
                "phase4d_parent_seal_sha256": inputs.parent_seal,
                "phase4e_parent_seal_sha256": declaration["phase4e_parent_seal_sha256"],
                "report_code_sha256": file_sha256(Path(__file__)), "git": run_git(project)})
    seal(run)
    print(f"Sealed {len(check_seal(run))} Phase 4F.1 files", flush=True)
