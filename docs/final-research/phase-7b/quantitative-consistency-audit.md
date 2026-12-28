# Quantitative consistency audit

Phase 7B carries forward the published working values from Phase 7 without recalculating or rerunning any experiment. All eight LaTeX table blocks and eight equation blocks are verbatim matches. The four research questions, title, author and affiliation blocks, bibliography file and generated BBL also match. All 28 reference keys are cited. Checks included 29 retained prose numerical values.

| Evidence retained | Refined proof | Origin |
| --- | --- | --- |
| Configuration, training-only preprocessing, 95 fit rows and alpha selection | §3.1, §5 and Table 1, p. 6 | [Group folds](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/cross-validation-folds.json) · [Model descriptors](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/model-descriptors.json) · [Frozen collection](../../../data/experiments/final-research/phase2-20261227/consolidated-results.json) |
| 100 historical questions with 35 test, historical ranking and search-only latency | §5, §6.1 and Table 2, p. 7 | [Legacy archive](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md) · [Historical discrepancy evidence](../phase-6a/evidence-notes.md) |
| Frozen MRR and timing, complete coverage, category results, CIs and adjusted tests | §§6.2–6.3 and Tables 3–5, p. 8 | [Baseline comparison](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv) · [Paired statistics](../../../data/experiments/final-research/phase2-20261227/paired-statistics.csv) · [Evidence map](../phase-6c/quantitative-claim-audit.md) |
| Coverage from 0.5909 to 0.7045, 2.0000 vs 4.0000 mean backend calls, and nested scaling | §§7–8 and Tables 6–7, p. 9 | [Frozen escalation results](../../../data/experiments/final-research/phase2-20261227/escalation.csv) · [Scaling archive](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/) |
| Provider pilot, 16 jobs and 25 attempts, with token and wall-time scope | §9 and Table 8, p. 10 | [Pilot comparison](../../../data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/eight-system-comparison.csv) · [Pilot summary](../../../data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/summary.md) |
| Zero accepted Qwen3 judgments, split first errors, masked applicability and separate validator issue | §10, p. 10 | [Frozen judge summary](../../../data/experiments/final-research/phase3-pilot-qwen3-4b/publication-summary.json) · [Failure evidence](../phase-6a/evidence-notes.md) |

The retained paired tests do not establish superiority or equivalence. The expansion result describes annotated coverage and executed work. No new semantic scores or independent judgments are reported.

All 31 Phase 7 seal entries and all 625 entries in the 48 benchmark, protocol and experiment inventories used in Phase 7 matched. [Machine-readable check](quantitative-consistency-audit.json) · [Phase 7 inventory](../phase-7/SHA256SUMS.txt) · [Originating value audit](../phase-6c/quantitative-claim-audit.md)

