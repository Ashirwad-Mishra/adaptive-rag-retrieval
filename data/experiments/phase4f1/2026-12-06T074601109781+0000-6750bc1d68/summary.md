# Phase 4F.1 original versus improved adaptive retrieval

Exploratory comparison using AI-assisted annotations. This is a follow-up motivated by the reciprocal-rank ridge's previously observed validation result. It was outside the Phase 4E live shortlist.

All 45 authorized eligible validation queries are in the quality denominator, including 13 all-strategy misses. Preferred-set accuracy and regret exclude those 13 misses. No held-out queries were executed or scored.

## Full validation saved-ranking quality

| Model | Hit@5 | Recall@5 | MRR@5 | nDCG@5 | Complete group | Mean calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_dense | 0.3333 | 0.3000 | 0.1689 | 0.1952 | 0.2667 | 1.000 |
| fixed_bm25 | 0.5556 | 0.5222 | 0.3689 | 0.3886 | 0.4889 | 1.000 |
| fixed_hybrid | 0.5111 | 0.4667 | 0.3144 | 0.3450 | 0.4222 | 2.000 |
| original_retrieval_aware | 0.5333 | 0.4889 | 0.3219 | 0.3455 | 0.4444 | 2.044 |
| query_only_tree | 0.4889 | 0.4556 | 0.3226 | 0.3368 | 0.4222 | 1.111 |
| query_only_rr_ridge | 0.5778 | 0.5444 | 0.3867 | 0.4091 | 0.5111 | 1.222 |
| query_only_cost_aware | 0.5556 | 0.5222 | 0.3689 | 0.3886 | 0.4889 | 1.000 |
| oracle_rr | 0.6000 | 0.5667 | 0.4685 | 0.4748 | 0.5333 | — |

## Matched validation quality and initial wall time

The same ten validation IDs provide quality and latency. Executable models have 30 timed runs each. The other ten matched training IDs appear in the separate pooled table.

| Model | Hit@5 | Recall@5 | MRR@5 | nDCG@5 | Complete | Calls | Median ms | p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_dense | 0.200 | 0.200 | 0.133 | 0.150 | 0.200 | 1.000 | 11.607 | 13.746 |
| fixed_bm25 | 0.500 | 0.500 | 0.253 | 0.315 | 0.500 | 1.000 | 16.363 | 25.897 |
| fixed_hybrid | 0.300 | 0.300 | 0.300 | 0.300 | 0.300 | 2.000 | 30.670 | 45.589 |
| original_retrieval_aware | 0.400 | 0.400 | 0.233 | 0.276 | 0.400 | 2.000 | 30.562 | 45.344 |
| query_only_tree | 0.500 | 0.500 | 0.303 | 0.352 | 0.500 | 1.200 | 18.653 | 30.419 |
| query_only_rr_ridge | 0.500 | 0.500 | 0.333 | 0.376 | 0.500 | 1.200 | 18.194 | 30.780 |
| query_only_cost_aware | 0.500 | 0.500 | 0.253 | 0.315 | 0.500 | 1.000 | 17.579 | 29.602 |
| oracle_rr | 0.500 | 0.500 | 0.383 | 0.413 | 0.500 | — | — | — |

## Reciprocal-rank ridge versus the controls

- original_retrieval_aware — full validation ridge-minus-control MRR +0.0648, paired exploratory 95% interval [+0.0110, +0.1289]. Matched median latency difference -12.368 ms and matched MRR difference +0.1000.
- fixed_bm25 — full validation ridge-minus-control MRR +0.0178, paired exploratory 95% interval [-0.0114, +0.0589]. Matched median latency difference +1.831 ms and matched MRR difference +0.0800.
- fixed_hybrid — full validation ridge-minus-control MRR +0.0722, paired exploratory 95% interval [-0.0222, +0.1622]. Matched median latency difference -12.476 ms and matched MRR difference +0.0333.

The original comparator always executes dense and BM25 at depth 5 before inference. A hybrid decision executes both backends again at depth 10 and fuses the results. The costs of these actual calls are counted; matched utility uses the measured initial wall time and actual backend attempts.

Choice-only utility regret uses archived strategy utility and excludes router overhead. It is separate from the matched wall/call-adjusted utility. The oracle is a non-executable quality ceiling.
The grouping-aware intervals and matched follow-up are exploratory. No generation or escalation was run.
