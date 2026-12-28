# Final automated research results

## RQ1 · Does query-aware routing improve retrieval and cost?

All 49 archived IDs ran through all executable arms. The comparison below uses the same 44 eligible IDs for quality and timing. The full 49-ID cost rows are in the CSV.

| Method | Hit@1 | Hit@5 | P@5 | R@5 | MRR@5 | nDCG@5 | Complete group | Calls | Median ms | p95 ms |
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

Highest executable MRR@5: **query_only_rr_ridge**. All-strategy misses: **9/44**. Misses remain in retrieval metrics and are excluded from route-accuracy and regret denominators.

| Prespecified comparison | Δ MRR@5 | 95% paired CI | Component sign-flip p | Holm p | Components |
| --- | --- | --- | --- | --- | --- |
| ridge_minus_original_retrieval_aware | 0.0746 | [-0.0180, 0.1797] | 0.1533 | 0.4600 | 33 |
| ridge_minus_fixed_bm25 | 0.0379 | [-0.0346, 0.1087] | 0.3678 | 0.4769 | 33 |
| ridge_minus_fixed_hybrid | 0.0795 | [-0.0429, 0.1965] | 0.2385 | 0.4769 | 33 |

Ridge initial wall time was **21.8655 ms** median versus **31.5016 ms** for the original. Ridge used **1.3636** versus **2.0455** calls. Ridge selected Dense/BM25/hybrid 0/28/16.

The predeclared quality conclusions follow the Holm-adjusted test. Cost observations apply to the matched local CPU runs. Training supervision differs between the original and primary router.

## RQ2 · Does the evidence policy improve coverage?

| Policy | Eligible | Initial complete | Final complete | Recovered | Escalated | Added calls | Median total ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| fixed_bm25_k5 | 44 | 0.5455 | 0.5455 | 0 | 0 | 0.0000 | 18.1115 |
| fixed_dense_k5 | 44 | 0.3864 | 0.3864 | 0 | 0 | 0.0000 | 11.7431 |
| fixed_hybrid_k5 | 44 | 0.6136 | 0.6136 | 0 | 0 | 0.0000 | 30.9001 |
| offline_coverage_oracle | 44 | 0.5909 | 0.7045 | 5 | 6 | 0.1136 | — |
| ridge_lexical_assessment_only | 44 | 0.5909 | 0.5909 | 0 | 0 | 0.0000 | 23.1944 |
| ridge_lexical_guided | 44 | 0.5909 | 0.7045 | 5 | 44 | 0.6364 | 32.4528 |
| ridge_no_escalation | 44 | 0.5909 | 0.5909 | 0 | 0 | 0.0000 | 24.0311 |
| ridge_unconditional | 44 | 0.5909 | 0.7045 | 5 | 44 | 2.6364 | 62.2836 |

Lexical guidance recovered **5/18** initially incomplete contexts. The paired coverage change was **0.1136** (component sign-flip p=0.0619). The oracle is a prefix diagnostic over observed unconditional retrieval. Packing results compare identical rankings; they measure coverage, not answer quality.

## RQ3 · Are generated answers and assessor decisions semantically sound?

The archived two-question training pilot has 16 outputs, 10 assessments and structural citation-ID validity 6/6. No offline generative judge was verified. Semantic accuracy, citation entailment, sufficiency calibration and reliability of abstention remain unsupported. The expanded 64-job plan has no new dispatch.

The matched pilot strict-abstention comparison avoided one generation on a shared final context. See the original **2026-12-06T131951616519+0000-bff93e4346** diagnostic preparation report for the measured token difference and scope.

## Threats to validity

Draft benchmark relevance is incomplete and human-unverified. 14 eligible questions received literal audit flags; flagged and unflagged results are separate sensitivity rows. Fixed-corpus isolation does not establish unseen-document or domain generalization. The primary router was selected on previously observed validation data. The semantic pilot is a purposive training sample.

## Reproduction and resource use

Run from rag-service using the existing environment.

```powershell
.\.venv\Scripts\python.exe -B -m app.evaluation.final_research data/experiments/final-research/<new-run>
```

Local collection used 2 Torch threads, 66.97 s wall and 109.64 s process CPU through collection. No provider attempts, API tokens, charges or new training. Energy was not measured.
