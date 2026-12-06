# Phase 2 retrieval methodology

## Relevance and metrics

Let G be the distinct annotated relevant chunk IDs and r_i be 1 if the result
at position i belongs to G and the same chunk has not appeared at an earlier
rank, and 0 otherwise. The original positions are retained. Duplicate results
consume positions and cannot earn additional credit. A list shorter than k
has zero relevance at its unfilled ranks.

- Hit@k is 1 if any r_i through rank k is 1.
- Recall@k is the sum of r_i through k divided by |G|.
- Precision@k is the sum of r_i through k divided by k.
- RR@k is the reciprocal of the first relevant rank within k, or zero on a miss.
- MRR@k is the arithmetic mean of RR@k.
- DCG@k is the sum of r_i / log2(i + 1) through k.
- nDCG@k divides this DCG by the DCG of min(k, |G|) relevant chunks at the top.

Each metric uses binary relevance at k=1 and k=5. Query metrics are macro
averaged over eligible queries. Missing chunk annotations and explicitly empty
gold sets are excluded with separate counts. A labeled query with an empty
ranking is a genuine miss and contributes zero. Unjudged results receive
zero metric credit under the available judgments. They can still be relevant.
With one gold chunk, Hit@k equals Recall@k. The legacy evaluator's hit-based
Recall@k and first-hit reciprocal rank remain available for comparison.

## Routing and baselines

The original train/test split, all 65 training labels, and the Phase 1 feature
schema and tree parameters are fixed. The deterministic preferred strategy is
chosen by descending RR, legacy Recall@5, legacy Recall@1, and original stable
strategy order. Every strategy at the maximum RR is acceptable. Routing
reports all-query legacy tie-aware accuracy, tie-aware accuracy among queries
where at least one strategy hits, exact agreement with preferred labels, and
accuracy on unique-best queries. Confusion rows are preferred labels and
columns are predictions.

Per-query oracle regret is maximum available RR@5 minus selected RR@5. The
oracle can select only from the three ranked lists and is an upper bound for
the RR-based selection objective. All-miss queries stay in the retrieval
averages. The majority baseline uses only training labels. Uniform random
uses seeds 5200 through 5299 in 100 trials and reports sample standard
deviations alongside the exact expected per-query score across the three lists.

## Timing and statistics

The retrieval-only timing uses perf_counter_ns. Initialization, fitting, the
accuracy pass, and warm-up are measured separately. Each of six deployable
strategies is timed five times on each held-out query. Query and strategy
orders are shuffled using seed 9473. The timed random strategy uses a separate
selection stream seeded at 9474. The first three training queries warm all
six methods. No rankings from another method or repetition are reused.
Adaptive reuses its own first-pass dense or BM25 results and reruns both
candidate searches if it selects hybrid, as in the original execution path.
Timing includes final result preparation. It excludes LLMs and answer
generation. Model/runtime, Chroma, and OS caches remain warm across methods.

A query-level percentile bootstrap uses 10,000 resamples with seed 2027.
All strategies in a paired comparison use the same sampled query indices.
The report includes 95% intervals for MRR@5 and Recall@5, adaptive-minus-fixed
paired intervals, and wins, ties, and losses against hybrid. Repetitions of
timing measurements are never treated as extra test questions.

There are 35 held-out questions, only one annotated chunk per query, shared
evidence between splits, and imbalanced document coverage. Intervals quantify
resampling variability on this benchmark. They do not correct those limitations
or demonstrate a benefit from evidence-guided escalation.

## Execution

Run from the repository root with the local virtual environment. Execute the
isolated suite before the smoke command and use the successful smoke output
as the gate for the full benchmark.

    .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
    .\.venv\Scripts\python.exe -B -m app.evaluation.benchmark --phase0 <Phase-0-path> --smoke-only
    .\.venv\Scripts\python.exe -B -m app.evaluation.benchmark --phase0 <Phase-0-path> --smoke-record <smoke.json>

The Phase 2 entry point verifies the Phase 0 hashes, uses the locally cached
model revision offline, opens only a disposable index copy, and writes to a
unique run directory. The historical index embedding revision is unknown.
