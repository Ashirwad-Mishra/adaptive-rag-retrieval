# Phase 4F.2 evidence sufficiency and escalation

The study measured 1407 local retrieval-only requests on authorized training and validation. Automatic evidence coverage uses provisional annotations. It does not establish human semantic sufficiency.

## Matched validation quality and request cost

| Policy | Scored | Escalated | Complete group | Incomplete→complete | Mean calls | Median retrieval ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_bm25_k5 | 45 | 0 | 0.4889 | 0 | 1.000 | 16.17 |
| fixed_dense_k5 | 45 | 0 | 0.2667 | 0 | 1.000 | 11.16 |
| fixed_hybrid_k5 | 45 | 0 | 0.4222 | 0 | 2.000 | 28.99 |
| offline_coverage_oracle | 45 | 9 | 0.7111 | 9 | 1.600 | — |
| ridge_lexical_assessment_only | 45 | 0 | 0.5111 | 0 | 1.222 | 16.33 |
| ridge_lexical_guided | 45 | 45 | 0.6000 | 4 | 2.000 | 27.70 |
| ridge_no_escalation | 45 | 0 | 0.5111 | 0 | 1.222 | 17.72 |
| ridge_unconditional | 45 | 45 | 0.7111 | 9 | 4.000 | 56.46 |

Oracle calls describe a budget-matched replayed prefix; no oracle runtime or latency was measured.
Final raw Hit@5 in the quality table is a prefix of the independently executed terminal search. Native MRR and recall are stratified by exact output depth and candidate configuration.

## Dense cost sensitivity and human review

Dense remained the unique nominal-utility winner for 21 of 21 retrospectively selected training opportunities after using five repeat medians per method.
The sealed semantic workload contains 39 contexts and shares 3 question versions with Dense targets. Exact ordered-evidence reuse was available for 0 contexts.
No human judgments were generated or imported. No held-out query or external provider was used.
