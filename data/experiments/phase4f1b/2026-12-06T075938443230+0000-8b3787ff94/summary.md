# Phase 4F.1B routing collapse investigation

AI-assisted exploratory labels only. Prior phases exposed this validation set.
Training-only grouped CV locked the shortlist before one validation comparison.
All 45 validation rows count for retrieval scores, including 13 all-strategy misses.

## Saved-ranking validation

| Model | MRR@5 | Complete group | Dense / BM25 / Hybrid | Mean backend calls |
| --- | ---: | ---: | --- | ---: |
| fixed_dense | 0.1689 | 0.2667 | 45 / 0 / 0 | 1.000 |
| fixed_bm25 | 0.3689 | 0.4889 | 0 / 45 / 0 | 1.000 |
| fixed_hybrid | 0.3144 | 0.4222 | 0 / 0 / 45 | 2.000 |
| original_retrieval_aware | 0.3219 | 0.4444 | 18 / 26 / 1 | 2.044 |
| phase4e_rr_ridge | 0.3867 | 0.5111 | 0 / 35 / 10 | 1.222 |
| phase4e_cost_aware | 0.3689 | 0.4889 | 0 / 45 / 0 | 1.000 |
| matched_tree_v1 | 0.2563 | 0.3556 | 18 / 26 / 1 | 1.022 |
| matched_tree_retrieval | 0.3541 | 0.4889 | 10 / 35 / 0 | 2.000 |
| matched_ridge_v1 | 0.3867 | 0.5111 | 0 / 35 / 10 | 1.222 |
| matched_ridge_retrieval | 0.3944 | 0.4889 | 2 / 29 / 14 | 2.622 |
| rr_v1 | 0.3811 | 0.4889 | 0 / 36 / 9 | 1.200 |

## Matched validation cost and quality

| Model | MRR@5 | Complete group | Calls | Median ms | p95 ms | Pareto |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| fixed_bm25 | 0.2533 | 0.5000 | 1.000 | 16.185 | 31.112 | True |
| fixed_dense | 0.1333 | 0.2000 | 1.000 | 11.696 | 13.485 | True |
| fixed_hybrid | 0.3000 | 0.3000 | 2.000 | 30.373 | 46.467 | False |
| phase4e_rr_ridge | 0.3333 | 0.5000 | 1.200 | 21.116 | 32.276 | False |
| rr_v1 | 0.3333 | 0.5000 | 1.200 | 20.785 | 34.456 | True |

## Selection safeguards

- phase4e_cost_aware zero selections: dense, hybrid. Dense unique RR opportunities missed: 1 of 1.
- phase4e_rr_ridge zero selections: dense. Dense unique RR opportunities missed: 1 of 1.
- rr_v1 zero selections: dense. Dense unique RR opportunities missed: 1 of 1.

Training opportunity and in-sample parent prediction summaries are descriptive. Candidate representation and supervision comparisons use common grouped out-of-fold training predictions. No strategy quota, held-out query, runtime promotion, or generation call is part of this phase.
