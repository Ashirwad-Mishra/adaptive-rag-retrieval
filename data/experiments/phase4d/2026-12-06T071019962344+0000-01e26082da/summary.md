# Phase 4D exploratory retrieval results

AI-assisted, unreviewed candidate evidence. These are exploratory local retrieval results.

Split proposal has 151 train, 50 validation, 49 test. Held-out queries were not executed. 
Smoke covered 10 training questions. The common subset has 87 matched queries across each of the three indexes.

Recorded 4716 jobs including 2250 ranking observations and 0 errors.

## Independent top-5 results on the 50-paper index

| Strategy | Scored n | Hit@5 | RR@5 | Complete-span group@5 |
| --- | ---: | ---: | ---: | ---: |
| bm25 | 183 | 0.574 | 0.381 | 0.514 |
| dense | 183 | 0.328 | 0.188 | 0.273 |
| hybrid | 183 | 0.525 | 0.331 | 0.448 |

## Common fully answerable population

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

## Live retrieval timing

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

## Routing and future review

Prepared 183 exploratory routing records with 56 all-strategy misses and no label on those misses.
The review sample contains 29 deduplicated contexts with blank judgments.

Conventional precision and nDCG treat unjudged results as nonrelevant for calculation only. Partial and provisionally unanswerable drafts appear in a separate descriptive table. Common-query performance applies only to the subset whose annotated evidence is in all three corpora. Timing measures live retrieval, including query embedding where used, and omits generation. No classifier was trained and no held-out outcome informed the run.
