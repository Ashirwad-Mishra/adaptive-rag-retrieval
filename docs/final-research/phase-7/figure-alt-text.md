# Figure descriptions

## Architecture figure in the manuscript

A query enters the query-only router, which chooses dense, BM25 or hybrid retrieval. Retrieved evidence is packed and assessed. Insufficient or uncertain evidence can trigger another search when the plan, budget and progress checks permit it. The final policy can generate a grounded, cited answer or abstain. Errors follow a separate path.

## Supplementary vector figures retained in the package

- **Held-out quality and latency.** Method-by-method comparison of MRR@5 and median initial retrieval milliseconds on the matched frozen cohort. The observed-rank oracle has no measured latency.
- **Held-out escalation.** Final complete-group coverage and actual mean backend attempts for the frozen local policies. Lexical-guided and unconditional expansion reach the same recorded coverage with different backend costs.
- **Corpus scaling.** Median initial retrieval time for dense, BM25 and hybrid across nested 10-, 25- and 50-paper collections on the matched subset.

The vector charts come from archived evaluations. This package proposes the descriptions for production accessibility review.

