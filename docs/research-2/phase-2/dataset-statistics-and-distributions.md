# Dataset statistics and distributions

All counts come from the [Phase 2 aggregate dataset audit](../../../data/research-2/phase-2/statistics-v1.json). Official partitions were preserved. A MuSiQue document ID is a normalized source-title proxy, and paragraph rows count occurrences across supplied collections.

| Dataset | Partition | Questions | Paper IDs or title proxies | Units or candidate rows | Answer reference records | Gold evidence occurrences | Mapped occurrences | Questions with a complete group |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| QASPER | Train | 2,593 | 888 | 47,770 | 2,675 | 4,209 | 3,670 | 1,855 |
| QASPER | Dev | 1,005 | 281 | 13,547 | 1,764 | 2,808 | 2,414 | 798 |
| QASPER | Test | 1,451 | 416 | 20,233 | 3,554 | 5,744 | 5,052 | 1,225 |
| MuSiQue-Ans | Train | 19,938 | 71,086 | 398,724 | 19,938 | 46,613 | 46,613 | 19,938 |
| MuSiQue-Ans | Dev | 2,417 | 17,629 | 48,315 | 2,417 | 6,404 | 6,404 | 2,417 |
| MuSiQue-Ans | Test | 2,459 | 21,230 | 49,155 | Unreleased | Unreleased | Undefined | Undefined |

QASPER totals 5,049 questions across 1,585 disjoint paper IDs. It has 2,322 / 945 / 1,372 questions with an answerable annotation in train/dev/test, respectively, of which 7 / 75 / 164 have conflicting answerability. The all-unanswerable counts are 271 / 60 / 79. Annotator disagreement is retained explicitly.

| QASPER reference type | Train | Dev | Test |
|---|---:|---:|---:|
| Extractive | 1,363 | 962 | 1,817 |
| Abstractive | 622 | 431 | 878 |
| Boolean | 409 | 208 | 493 |
| Unanswerable | 281 | 163 | 366 |

MuSiQue-Ans totals 24,814 questions. All 22,355 publicly labelled questions are answerable and have a complete mapped support group. Two-, three- and four-hop distributions are 14,376 / 4,387 / 1,175 for train and 1,252 / 760 / 405 for dev. Canonical answers and aliases are retained. Test answerability remains unknown at the record level because no per-item labels are distributed. No performance metric was calculated on test.
