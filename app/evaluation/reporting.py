"""Write the human-readable companion to the corrected JSON benchmark."""

from pathlib import Path

from app.evaluation.analysis import METHODS


def write_report(run_dir: Path, report: dict) -> None:
    overall = report["overall"]
    legacy = report["historical_comparison"]["historical_saved_summary"]
    lines = [
        "# Corrected retrieval-only benchmark", "",
        f"Run ID {run_dir.name}",
        "",
        f"Training set **{report['train_count']}**. Held-out set **{report['test_count']}**.",
        "The preserved training labels were used unchanged. Uniform random quality",
        "in the main table is its exact expectation. The oracle is a theoretical",
        "upper bound over the three evaluated rankings.",
        "",
        "## Overall retrieval quality", "",
        "| Strategy | Hit@1 | Recall@5 | Precision@5 | MRR@5 | nDCG@5 |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for method in METHODS:
        row = overall["methods"][method]
        lines.append(
            f"| {method} | {row['hit@1']:.4f} | {row['recall@5']:.4f} | "
            f"{row['precision@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} |"
        )
    lines.extend(["", "## Routing accuracy", "",
                  "| Definition | Correct | Eligible | Accuracy |",
                  "| --- | ---: | ---: | ---: |"])
    routing = report["routing"]
    for definition in ("legacy_tie_aware", "tie_aware_among_any_hit",
                       "exact_preferred", "unique_best"):
        row = routing[definition]
        accuracy = f"{row['accuracy']:.4f}" if row["accuracy"] is not None else "N/A"
        lines.append(f"| {definition} | {row['correct']} | {row['denominator']} | {accuracy} |")
    misses = routing["all_strategy_misses"]
    lines.extend([
        "",
        f"All-strategy misses {misses['count']}/{misses['denominator']}. "
        f"Mean oracle RR regret {routing['mean_oracle_regret']:.4f}.",
        "",
        "## Wall-clock retrieval latency in milliseconds", "",
        "| Strategy | n | Mean | Median | SD | p95 | Min | Max | Dense calls | BM25 calls |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for method, row in report["latency"].items():
        calls = row["retrieval_calls"]
        lines.append(
            f"| {method} | {row['n']} | {row['mean_ms']:.3f} | {row['median_ms']:.3f} "
            f"| {row['sample_sd_ms']:.3f} | {row['p95_ms']:.3f} | {row['min_ms']:.3f} "
            f"| {row['max_ms']:.3f} | {calls['dense']} | {calls['bm25']} |"
        )
    lines.extend([
        "", "Each deployable strategy ran once per query per repetition for five",
        "repetitions. Timing uses randomized sequential query and strategy order,",
        "with three training queries for warm-up. Total time is measured directly.",
        "Component timings and raw observations are in the JSON and CSV outputs.",
        "The historical selected-search latency has a different measurement scope.",
        "", "## Paired comparisons", "",
        "| Adaptive minus fixed | MRR@5 difference (95% CI) | Recall@5 difference (95% CI) |",
        "| --- | ---: | ---: |",
    ])
    for method, row in report["statistics"]["adaptive_minus_fixed"].items():
        cells = []
        for key in ("mrr@5", "recall@5"):
            item = row[key]
            lo, hi = item["ci95"]
            cells.append(f"{item['estimate']:+.4f} [{lo:+.4f}, {hi:+.4f}]")
        lines.append(f"| {method} | {' | '.join(cells)} |")
    differences = report["historical_comparison"]["rankings_differing"]
    lines.extend([
        "", "## Historical comparison and limitations", "",
        f"Historical adaptive MRR@5 was {legacy['adaptive']['mrr']:.4f}.",
        "The number of historical top-five chunk orders that differ is "
        + ", ".join(f"{method} {count}" for method, count in differences.items()) + ".",
        "Per-query changes, oracle regret, and error and category diagnostics are",
        "in the JSON report. The benchmark has 35 held-out queries, overlapping",
        "source evidence across splits, unequal source-document representation,",
        "and incomplete relevance judgments. Bootstrap intervals resample queries.",
        "They cannot resolve those limitations.",
        "",
    ])
    with (run_dir / "summary.md").open("x", encoding="utf-8") as output:
        output.write("\n".join(lines))
