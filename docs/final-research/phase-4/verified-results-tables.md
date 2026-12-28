# Verified results tables

Table blocks name their originating artifacts. Values are transcribed or rounded for display, and kept with their original population and measurement boundary. A dash denotes an unavailable or inapplicable result. These are research outcomes on an AI-assisted, human-unverified benchmark unless a block is explicitly a structural or runtime diagnostic.

## Historical benchmark and corrected legacy replay

The saved historical retrieval quality uses the original 100-question benchmark with 65 train and 35 test. The selected-search latency is the legacy measure. The corrected replay reports total initial retrieval latency separately. [Original saved results](../../../data/evaluation/adaptive_results.json) · [Corrected legacy run](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

| Legacy method | Recall@1 | Recall@5 | MRR | Selected-search latency (ms) |
| --- | --- | --- | --- | --- |
| dense | 0.3714 | 0.6286 | 0.4819 | 48.26 |
| bm25 | 0.5143 | 0.7143 | 0.5838 | 35.33 |
| hybrid | 0.5143 | 0.7714 | 0.6262 | 85.44 |
| adaptive | 0.5143 | 0.6857 | 0.5819 | 46.94 |

### Corrected legacy quality

| Strategy | Hit@1 | Recall@5 | Precision@5 | MRR@5 | nDCG@5 |
| --- | ---: | ---: | ---: | ---: | ---: |
| dense | 0.3714 | 0.6286 | 0.1257 | 0.4819 | 0.5192 |
| bm25 | 0.5143 | 0.7143 | 0.1429 | 0.5838 | 0.6158 |
| hybrid | 0.5143 | 0.7714 | 0.1543 | 0.6262 | 0.6633 |
| majority | 0.3714 | 0.6286 | 0.1257 | 0.4819 | 0.5192 |
| random | 0.4667 | 0.7048 | 0.1410 | 0.5640 | 0.5994 |
| adaptive | 0.5143 | 0.6857 | 0.1371 | 0.5819 | 0.6080 |
| oracle | 0.6571 | 0.8000 | 0.1600 | 0.7200 | 0.7403 |

[Exact corrected legacy table and population](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

### Corrected legacy total wall time

| Strategy | n | Mean | Median | SD | p95 | Min | Max | Dense calls | BM25 calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| dense | 175 | 11.589 | 11.466 | 1.073 | 13.521 | 8.687 | 15.768 | 175 | 0 |
| bm25 | 175 | 8.741 | 8.588 | 2.282 | 12.628 | 3.945 | 15.018 | 0 | 175 |
| hybrid | 175 | 21.448 | 21.539 | 2.648 | 25.996 | 15.882 | 29.532 | 175 | 175 |
| majority | 175 | 11.580 | 11.564 | 1.031 | 13.478 | 9.335 | 15.694 | 175 | 0 |
| random | 175 | 14.334 | 12.178 | 6.094 | 23.876 | 3.745 | 28.088 | 121 | 122 |
| adaptive | 175 | 21.128 | 21.151 | 2.587 | 25.853 | 15.010 | 32.237 | 175 | 175 |

[Exact corrected legacy table and population](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

### Corrected legacy route scoring

| Definition | Correct | Eligible | Accuracy |
| --- | ---: | ---: | ---: |
| legacy_tie_aware | 26 | 35 | 0.7429 |
| tie_aware_among_any_hit | 19 | 28 | 0.6786 |
| exact_preferred | 21 | 35 | 0.6000 |
| unique_best | 4 | 12 | 0.3333 |

[Exact corrected legacy table and population](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

### Corrected legacy paired, query-resampled intervals

| Adaptive minus fixed | MRR@5 difference (95% CI) | Recall@5 difference (95% CI) |
| --- | ---: | ---: |
| dense | +0.1000 [+0.0143, +0.2000] | +0.0571 [-0.0571, +0.1714] |
| bm25 | -0.0019 [-0.1162, +0.1162] | -0.0286 [-0.1429, +0.0857] |
| hybrid | -0.0443 [-0.1386, +0.0429] | -0.0857 [-0.2000, +0.0000] |

[Exact corrected legacy table and population](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

## Expanded exploratory experiments

These are development results. Compare matched populations within each experiment. The 50-paper independent ranking block has a different population from the common scaling block; the timing block counts repeated observations. [Phase 4D rankings, scaling and live timing](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/summary.md)

### Independent ranking controls

| Strategy | Scored n | Hit@5 | RR@5 | Complete-span group@5 |
| --- | ---: | ---: | ---: | ---: |
| bm25 | 183 | 0.574 | 0.381 | 0.514 |
| dense | 183 | 0.328 | 0.188 | 0.273 |
| hybrid | 183 | 0.525 | 0.331 | 0.448 |

[Exact origin for this table](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/summary.md)

### Corpus scaling, matched quality

| Papers | Strategy | Scored n | RR@5 | Complete-span group@5 |
| ---: | --- | ---: | ---: | ---: |
| 10 | bm25 | 87 | 0.471 | 0.586 |
| 10 | dense | 87 | 0.238 | 0.322 |
| 10 | hybrid | 87 | 0.403 | 0.540 |
| 25 | bm25 | 87 | 0.459 | 0.598 |
| 25 | dense | 87 | 0.232 | 0.310 |
| 25 | hybrid | 87 | 0.397 | 0.517 |
| 50 | bm25 | 87 | 0.444 | 0.563 |
| 50 | dense | 87 | 0.230 | 0.299 |
| 50 | hybrid | 87 | 0.407 | 0.517 |

[Exact origin for this table](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/summary.md)

### Corpus scaling, matched initial retrieval wall time

| Population | Papers | Strategy | n | Median ms | Mean ms | p95 ms |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| common_timing | 10 | bm25 | 261 | 3.312 | 3.555 | 5.575 |
| common_timing | 10 | dense | 261 | 11.651 | 11.979 | 14.783 |
| common_timing | 10 | hybrid | 261 | 15.078 | 15.662 | 20.143 |
| common_timing | 25 | bm25 | 261 | 8.956 | 9.699 | 15.833 |
| common_timing | 25 | dense | 261 | 12.050 | 12.386 | 15.122 |
| common_timing | 25 | hybrid | 261 | 21.177 | 22.350 | 31.156 |
| common_timing | 50 | bm25 | 261 | 20.239 | 22.341 | 37.214 |
| common_timing | 50 | dense | 261 | 12.050 | 12.326 | 14.800 |
| common_timing | 50 | hybrid | 261 | 32.398 | 34.841 | 53.246 |
| smoke_timing | 50 | bm25 | 30 | 18.556 | 19.895 | 31.325 |
| smoke_timing | 50 | dense | 30 | 11.679 | 11.850 | 13.421 |
| smoke_timing | 50 | hybrid | 30 | 29.612 | 30.769 | 43.708 |

[Exact origin for this table](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/summary.md)

### Phase 4E router selection on validation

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

[Exact originating table and scope](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/summary.md)

### Phase 4F.1 matched original versus improved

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

[Exact originating table and scope](../../../data/experiments/phase4f1/2026-12-06T074601109781+0000-6750bc1d68/summary.md)

### Phase 4F.1B matched-representation and concentration checks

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

[Exact originating table and scope](../../../data/experiments/phase4f1b/2026-12-06T075938443230+0000-8b3787ff94/summary.md)

### Phase 4F.2 local escalation on validation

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

[Exact originating table and scope](../../../data/experiments/phase4f2/2026-12-06T081442811111+0000-c03d528b43/summary.md)

The Phase 4F.1 full validation table and paired exploratory intervals are in [its complete study report](../../../data/experiments/phase4f1/2026-12-06T074601109781+0000-6750bc1d68/summary.md). The initial live shortlist and subsequent ridge timing have distinct selection provenance. [Phase 4E predeclared shortlist](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/summary.md)

## Frozen expanded held-out initial retrieval

Matched quality and timing use 44 eligible queries. The archived all-49 rows separately report full-cohort cost. The oracle reports quality only and chooses among the three fixed rankings. [Exact eligible_holdout and all_49_cost_and_scope rows](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv)

| Method | Hit@1 | Hit@5 | P@5 | Recall@5 | MRR@5 | nDCG@5 | Complete group | Mean calls | Median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fixed_dense | 0.1818 | 0.4318 | 0.0909 | 0.4091 | 0.2875 | 0.3077 | 0.3864 | 1.0000 | 11.6705 | 13.7315 |
| fixed_bm25 | 0.3182 | 0.6136 | 0.1227 | 0.5682 | 0.4303 | 0.4497 | 0.5455 | 1.0000 | 17.9623 | 27.3734 |
| fixed_hybrid | 0.2500 | 0.6591 | 0.1364 | 0.6136 | 0.3886 | 0.4305 | 0.6136 | 2.0000 | 30.4742 | 41.8910 |
| original_retrieval_aware | 0.2727 | 0.5682 | 0.1182 | 0.5341 | 0.3936 | 0.4170 | 0.5227 | 2.0455 | 31.5016 | 47.7695 |
| query_only_tree | 0.3409 | 0.6136 | 0.1227 | 0.5568 | 0.4485 | 0.4548 | 0.5227 | 1.0682 | 18.0605 | 30.3751 |
| query_only_rr_ridge | 0.3409 | 0.6818 | 0.1409 | 0.6250 | 0.4682 | 0.4870 | 0.5909 | 1.3636 | 21.8655 | 43.3817 |
| query_only_cost_aware | 0.3182 | 0.6136 | 0.1273 | 0.5795 | 0.4341 | 0.4585 | 0.5682 | 1.0000 | 18.7735 | 26.5836 |
| matched_ridge_retrieval | 0.3182 | 0.6364 | 0.1318 | 0.6023 | 0.4299 | 0.4563 | 0.6136 | 2.6364 | 33.0122 | 85.0669 |
| oracle_rr | 0.5000 | 0.7500 | 0.1545 | 0.6932 | 0.5981 | 0.5932 | 0.6591 | — | — | — |

### Routing behavior

The informative routing denominator is 35. The unique-best denominator is 21. The selected-action counts include all 44 eligible queries. Nine all-strategy misses stay in retrieval quality and receive no preferred-route label or regret. [Routing columns, exact denominators](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv)

| Method | Dense / BM25 / hybrid | Exact accuracy | Tie-aware accuracy | Unique-best accuracy | Mean RR regret |
| --- | --- | --- | --- | --- | --- |
| fixed_dense | 44 / 0 / 0 | 0.3714 | 0.3714 | 0.1429 | 0.3905 |
| fixed_bm25 | 0 / 44 / 0 | 0.5143 | 0.6571 | 0.6667 | 0.2110 |
| fixed_hybrid | 0 / 0 / 44 | 0.1143 | 0.4857 | 0.1905 | 0.2633 |
| original_retrieval_aware | 15 / 28 / 1 | 0.4000 | 0.5429 | 0.4286 | 0.2571 |
| query_only_tree | 4 / 37 / 3 | 0.5143 | 0.6571 | 0.6190 | 0.1881 |
| query_only_rr_ridge | 0 / 28 / 16 | 0.5143 | 0.7143 | 0.7143 | 0.1633 |
| query_only_cost_aware | 1 / 43 / 0 | 0.5143 | 0.6571 | 0.6667 | 0.2062 |
| matched_ridge_retrieval | 0 / 30 / 14 | 0.4286 | 0.6286 | 0.5714 | 0.2114 |
| oracle_rr | 22 / 18 / 4 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |

### Fixed-method descriptive category comparison

Use these small cells to describe within-corpus differences. Domain, difficulty, flagged/unflagged and unrestricted-cohort rows remain in the source. [Exact category, domain, difficulty and sensitivity rows](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv)

| Category | Eligible | Dense MRR@5 | BM25 MRR@5 | Hybrid MRR@5 |
| --- | --- | --- | --- | --- |
| causal | 5 | 0.2000 | 0.3000 | 0.1833 |
| comparative | 6 | 0.2500 | 0.8333 | 0.4306 |
| conceptual | 9 | 0.4167 | 0.5000 | 0.5593 |
| definition | 6 | 0.2000 | 0.4833 | 0.3528 |
| factual | 6 | 0.2000 | 0.2778 | 0.2917 |
| multi hop | 6 | 0.4167 | 0.2778 | 0.4500 |
| procedural | 6 | 0.2500 | 0.2833 | 0.3333 |

### Prespecified paired comparisons

| Contrast | n / components | Mean Δ | Nominal 95% component CI | Sign-flip p | Holm p |
| --- | --- | --- | --- | --- | --- |
| ridge_minus_original_retrieval_aware | 44 / 33 | 0.0746 | [-0.0180, 0.1797] | 0.1533 | 0.4600 |
| ridge_minus_fixed_bm25 | 44 / 33 | 0.0379 | [-0.0346, 0.1087] | 0.3678 | 0.4769 |
| ridge_minus_fixed_hybrid | 44 / 33 | 0.0795 | [-0.0429, 0.1965] | 0.2385 | 0.4769 |
| lexical_guidance_minus_no_escalation | 44 / 33 | 0.1136 | [0.0256, 0.1962] | 0.0619 | — |

Use Holm decisions for the prespecified MRR family and the separate sign-flip test for the local escalation endpoint. The coverage interval and the sign-flip decision differ, so report both. Other baseline and flagged/unflagged intervals are descriptive. [Exact paired contrasts, intervals, tests and sensitivity](../../../data/experiments/final-research/phase2-20261227/paired-statistics.csv)

### Evidence policies and local resource use

| Policy | Eligible | Initial complete | Final complete | Recovered | Escalated | Mean calls | Added calls | Median total ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| fixed_bm25_k5 | 44 | 0.5455 | 0.5455 | 0 | 0 | 1.0000 | 0.0000 | 18.1115 |
| fixed_dense_k5 | 44 | 0.3864 | 0.3864 | 0 | 0 | 1.0000 | 0.0000 | 11.7431 |
| fixed_hybrid_k5 | 44 | 0.6136 | 0.6136 | 0 | 0 | 2.0000 | 0.0000 | 30.9001 |
| offline_coverage_oracle | 44 | 0.5909 | 0.7045 | 5 | 6 | 1.4773 | 0.1136 | — |
| ridge_lexical_assessment_only | 44 | 0.5909 | 0.5909 | 0 | 0 | 1.3636 | 0.0000 | 23.1944 |
| ridge_lexical_guided | 44 | 0.5909 | 0.7045 | 5 | 44 | 2.0000 | 0.6364 | 32.4528 |
| ridge_no_escalation | 44 | 0.5909 | 0.5909 | 0 | 0 | 1.3636 | 0.0000 | 24.0311 |
| ridge_unconditional | 44 | 0.5909 | 0.7045 | 5 | 44 | 4.0000 | 2.6364 | 62.2836 |

[Exact held-out policy table](../../../data/experiments/final-research/phase2-20261227/escalation.csv) · [Candidate contributions, cache reuse and redundant backend operations](../../../data/experiments/final-research/phase2-20261227/escalation-backend-contributions.csv) · [Per-slot trace](../../../data/experiments/final-research/phase2-20261227/execution-log.jsonl)

### Frozen ablations and packing

| Contrast | n | Metric | Effect | Backend-call Δ | Scope |
| --- | --- | --- | --- | --- | --- |
| Query-only routing vs reproduced original | 44 | MRR@5 | 0.0746 | -0.6818 | eligible held-out |
| Query-only vs matched retrieval-aware ridge | 44 | MRR@5 | 0.0383 | -1.2727 | eligible held-out |
| Query-only routing vs fixed BM25 | 44 | MRR@5 | 0.0379 | 0.3636 | eligible held-out |
| Lexical assessment only | 44 | complete supplied group | 0.0000 | 0.0000 | eligible held-out |
| Lexical-guided expansion | 44 | complete supplied group | 0.1136 | 0.6364 | eligible held-out |
| Unconditional expansion | 44 | complete supplied group | 0.1136 | 2.6364 | eligible held-out |
| Sticky vs original context packing | 44 | complete supplied group | 0.0000 | 0.0000 | matched offline holdout replay |
| Strict versus non-strict abstention | 1 | Generation calls avoided on identical final context | 1.0000 | — | archived matched two-question training pilot; only affected question |
| Semantic assessment and escalation | 0 | Human or model-assisted semantic sufficiency | — | — | blocked: no verified offline generative judge; expanded dispatch unapproved |

The archived strict-versus-nonstrict row is a pilot operating observation on one affected question, not a held-out semantic endpoint. [Exact ablation table](../../../data/experiments/final-research/phase2-20261227/ablations.csv) · [Matched strict-abstention case and token variance](../../../data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346/preparation-report.md)

| Packing profile | Matched queries | Final complete | Mean span fraction | Median final packing ms | Mean estimated tokens |
| --- | --- | --- | --- | --- | --- |
| phase4bc-interleave-v1 | 44 | 31 | 0.7663 | 0.8044 | 3603.5 |
| sticky-diversity-v2 | 44 | 31 | 0.7663 | 1.0642 | 3604.5 |

[Packing ablation aggregate](../../../data/experiments/final-research/phase2-20261227/consolidated-results.json) · [Per-question exact replay](../../../data/experiments/final-research/phase2-20261227/packing-replay.jsonl)

## Completed Groq operational pilot

| System | Finished | Answered | Abstained | Escalated | Backend calls | Provider attempts | Input | Completion | Median E2E (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_dense | 2/2 | 0 | 2 | 0 | 2 | 2 | 5095 | 259 | 1546.16 |
| fixed_bm25 | 2/2 | 1 | 1 | 0 | 2 | 2 | 4826 | 316 | 20674.52 |
| fixed_hybrid | 2/2 | 1 | 1 | 0 | 4 | 2 | 4965 | 259 | 22548.4 |
| original_retrieval_aware | 2/2 | 0 | 2 | 0 | 4 | 2 | 5021 | 273 | 20094.59 |
| query_only | 2/2 | 1 | 1 | 0 | 2 | 2 | 4826 | 306 | 21613.1 |
| query_only_assessed | 2/2 | 1 | 1 | 0 | 2 | 4 | 9750 | 764 | 40040.47 |
| query_only_escalation | 2/2 | 1 | 1 | 1 | 5 | 6 | 22445 | 1234 | 91666.58 |
| query_only_strict_abstention | 2/2 | 1 | 1 | 1 | 5 | 5 | 17471 | 1122 | 74108.2 |

This training-question pilot is descriptive. All 16 jobs completed, six answered and ten abstained. Across 25 pilot requests, receipts report 74,399 input and 4,533 completion tokens, totaling 78,932, with 1,433 reasoning tokens included within completion. Structural citation IDs passed 6/6 on the archived check. On the same final context for the provisional-negative case, strict abstention avoided one generation using 5,075 tokens. The observed net difference was 5,092 tokens, including assessment variance. Timing includes provider quota waits. [Exact operational table](../../../data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/summary.md) · [Pilot receipt totals](../../../data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/budget-ledger.json) · [Citation membership](../../../data/experiments/final-research/phase2-20261227/archived-pilot-structural-checks.csv) · [Matched context and timing separation](../../../data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346/preparation-report.md)

## Completed Qwen3 semantic-evaluation attempt

| Pass | Unit type | Planned | JSON valid | Schema valid | Valid judgments |
| --- | --- | ---: | ---: | ---: | ---: |
| primary | answer_or_abstention | 13 | 13 | 13 | 0 |
| primary | assessment | 7 | 7 | 7 | 0 |
| repeat | answer_or_abstention | 3 | 3 | 3 | 0 |
| repeat | assessment | 2 | 2 | 2 | 0 |

First reported rejections were 16 applicability and nine claim or reference coverage failures. Zero repeat pairs had two accepted judgments. Do not report semantic accuracy or agreement as zero. Those rates have no valid denominator. [Exact compliance diagnostics](../../../data/experiments/final-research/phase3-pilot-qwen3-4b/publication-summary.json) · [Archived raw outputs and statuses](../../../data/experiments/final-research/phase3-pilot-qwen3-4b/semantic-results.json) · [Repeat-pair outcomes](../../../data/experiments/final-research/phase3-pilot-qwen3-4b/consistency-pairs.csv)

## Pending experimental scope

The expanded Groq diagnostic is a prepared eight-question, 64-job plan with no outcome rows. Keep its scope, approvals and quotas outside completed results. [Prepared-only execution manifest](../../../data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346/execution-manifest.json) · [Exact permission and quota gates](../phase-3/approval-report.md)
