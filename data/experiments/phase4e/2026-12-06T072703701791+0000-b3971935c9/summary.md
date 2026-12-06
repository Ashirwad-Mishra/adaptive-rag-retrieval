# Phase 4E exploratory router comparison

AI-assisted annotations. Validation replays the sealed, independent top-5 rankings.
It includes all 45 eligible validation cases for retrieval quality and 32 informative cases for routing accuracy.
Training and hyperparameter selection used only the 95 informative training rows and leakage-grouped folds.
No Phase 4D held-out query was executed or scored.

## Validation retrieval outcomes

| Model | Hit@5 | MRR@5 | Complete group@5 | Mean calls | Preferred-set accuracy |
| --- | ---: | ---: | ---: | ---: | ---: |
| fixed_dense | 0.3333 | 0.1689 | 0.2667 | 1.000 | 0.2812 |
| fixed_bm25 | 0.5556 | 0.3689 | 0.4889 | 1.000 | 0.7500 |
| fixed_hybrid | 0.5111 | 0.3144 | 0.4222 | 2.000 | 0.5625 |
| lexical_rule | 0.5333 | 0.2770 | 0.4444 | 1.511 | 0.4375 |
| reciprocal_rank__phase4d_order__ridge_quality | 0.5778 | 0.3867 | 0.5111 | 1.222 | 0.7500 |
| quality_cost_utility__cost_secondary__gradient_boosting | 0.5556 | 0.3689 | 0.4889 | 1.000 | 0.6875 |
| quality_cost_utility__phase4d_order__ridge_utility | 0.5556 | 0.3522 | 0.4889 | 1.044 | 0.6250 |
| quality_first__cost_secondary__gradient_boosting | 0.5556 | 0.3689 | 0.4889 | 1.000 | 0.6562 |

## Live quality-cost comparison

Live latency uses the predeclared matched sample. The quality column is replayed for those same IDs.
This is initial retrieval time, including query-only features and inference.

| Model | Validation sample n | MRR@5 | Median initial ms | Frontier |
| --- | ---: | ---: | ---: | --- |
| fixed_bm25 | 10 | 0.2533 | 16.269 | True |
| fixed_dense | 10 | 0.1333 | 11.676 | True |
| fixed_hybrid | 10 | 0.3000 | 29.939 | True |
| lexical_rule | 10 | 0.2333 | 15.597 | True |
| quality_cost_utility__cost_secondary__gradient_boosting | 10 | 0.2533 | 17.142 | False |
| quality_cost_utility__phase4d_order__ridge_utility | 10 | 0.2533 | 17.029 | False |
| quality_first__cost_secondary__gradient_boosting | 10 | 0.2533 | 18.556 | False |

## Miss recovery and timing sensitivity

Expanded top-10 prefixes recovered 26 of 56 primary misses, including 24 complete groups.
Expanded top-20 prefixes recovered 36 of 56 primary misses, including 32 complete groups.
Replacing one-off timing with medians changed 0 labels among 67 informative cases with repeats.

Live rankings different from their sealed counterpart: 0.
The figures and intervals are exploratory. Small subgroup estimates and diagnostic proxies are descriptive.
