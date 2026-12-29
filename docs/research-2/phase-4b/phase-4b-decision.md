# Phase 4B decision

**Retain the Phase 4 configuration for the planned held-out comparison.** Use rank-order whole-passage packing and cumulative LinUCB with the original reservation gate, alongside fixed BM25 and query-only Ridge. Keep exact request-local sparse reuse as a separately labelled mechanism ablation. Do not promote gain-per-resource allocation or either alternative packer on these results.

The training choice was rank packing plus reservation with sparse reuse. It had 29.55% training coverage versus 27.50% for reservation alone. On the bounded development check it had 42.22% versus 42.42% and reduced starts from 1.500 to 1.475 per query. It met neither practical benefit criterion used for training promotion, interpreted on dev at the aggregate level (10% fewer starts while within a one-point coverage loss, or at least 1.5 points of added coverage without extra starts). We apply that as the development evidence guard. The phase does not reselect a competing arm using development outcomes.

## Matched development results

The 48 development papers include 33 with an eligible mapped group. Each method appears in 15 paired streams (five scenarios by three seeds). Coverage is over eligible papers and resources over all 48. The action-cost block is unchanged.

| Method | Complete packed coverage | Partial packed coverage | Complete group ranked | Starts/query | Materialized rows/query | Packed tokens/query |
|---|---:|---:|---:|---:|---:|---:|
| Cumulative LinUCB, original reservation | 42.42% | 43.64% | 61.82% | 1.500 | 10.56 | 581.2 |
| LinUCB, fixed eight-arrival quotas | 42.42% | 43.58% | 63.84% | 1.494 | 10.53 | 581.1 |
| LinUCB, reservation plus sparse reuse | 42.22% | 43.80% | 72.53% | 1.475 | 16.46 | 597.0 |
| Gain per resource | 42.22% | 43.33% | 62.83% | 1.500 | 10.81 | 581.9 |
| Gain per resource plus sparse reuse | 42.63% | 43.95% | 72.32% | 1.374 | 16.17 | 597.4 |
| Fixed BM25 | 42.42% | 43.03% | 54.55% | 1.000 | 5.00 | 562.3 |
| Query-only Ridge | 45.45% | 49.60% | 57.58% | 1.271 | 9.06 | 568.7 |

Reservation plus reuse changed complete coverage by −0.20 percentage points (paired 95% interval −3.03 to +1.62) and physical starts by −0.025 per query (−0.094 to +0.043). Gain with reuse used 8.4% fewer starts and had +0.20 points coverage (interval −2.22 to +2.22). It was not selected on training and the dev result does not replace that freeze. Gain without reuse and the fixed-window policy offered no clear benefit. Intervals resample original papers and condition on the realized policy trajectories, with no adjustment for multiple comparisons.

The reuse arms reached more complete groups in their ranked lists while materializing roughly 16 rows per arrival. For reservation with reuse, 150 of 495 eligible replay arrivals had a complete group ranked but not packed, compared with 96 of 495 for the original reservation. These repeated-arrival counts are not independent samples. Reuse frees actual sparse scoring work, and the controller uses part of that capacity on deeper ranked views. The resulting ranked coverage gain does not survive packing at the same rate. Report physical starts, materialized rows and exact tokens together to distinguish work avoidance from added candidate work.

The recommendation preserves **640 packed tokens, three starts, 25 materialized candidates, 50 optional starts per 100 arrivals, BM25 expansion depth 15**, the Phase 4 training-fitted initialization and delayed-feedback protocol. Final test execution is outside Phase 4B. [Training freeze](../../../data/research-2/phase-4b/selection-freeze.json) · [Allocation results](../../../data/research-2/phase-4b/allocation-results.csv) · [Paired differences](../../../data/research-2/phase-4b/allocation-paired.csv)
