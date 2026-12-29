# QASPER training-only integration results

The final v3 smoke is a wiring check on 12 official training query/paper pairs repeated across eight policies. Four different official training papers supplied the initialization pool. There was one combined shift, one seed (31), one 12-arrival block per policy and six permitted optional calls per block. The shared grades used complete evidence-group coverage and a 0–3 arrival delay, 75% audit probability and 10% noise probability. [Run summary](../../../data/research-2/phase-3/qasper-training-smoke-v3/summary.json) · [Initialization trace](../../../data/research-2/phase-3/qasper-training-smoke-v3/training-initialization.json)

| Method | Selected actions | Complete packed coverage | Recovery/damage vs executed probe | Updates | Successful/attempted calls | Returned rows | Packed tokens total | Median initial retrieval (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| fixed-dense | D 12 | 3/12 | — | 0 | 12/12 | 60 | 5369 | 12.88 |
| fixed-bm25 | B 12 | 1/12 | — | 0 | 12/12 | 60 | 5050 | 4.31 |
| fixed-hybrid | B 6, F 6 | 2/12 | — | 0 | 18/18 | 150 | 5453 | 12.59 |
| query-ridge | B 5, D 2, F 5 | 3/12 | — | 0 | 17/17 | 135 | 5382 | 11.89 |
| frozen | H 3, S 9 | 1/12 | 0/0 | 0 | 18/18 | 120 | 5088 | 4.32 |
| linucb | C 1, E 3, H 1, S 7 | 1/12 | 0/0 | 7 | 18/18 | 133 | 5362 | 5.04 |
| discounted-linucb | E 2, H 2, S 8 | 2/12 | 1/0 | 7 | 18/18 | 130 | 5427 | 5.00 |
| proposed | C 1, E 3, H 1, S 7 | 1/12 | 0/0 | 7 | 18/18 | 133 | 5362 | 4.98 |

The 96 replayed training arrivals made 131 backend starts, all successful. Initializer collection made another 48 starts in 28 offline training decisions. Replay had zero budget violations. The highest packed evidence count in a replayed arrival was 510/512. These are separate replay and setup counts. End-to-end smoke time was 41.17 s, including 27.32 s for disposable index preparation and 2.77 s to load the local model. Peak process working set was 0.82 GiB, with 3.40 GiB initially available.

The proposed checkpoint paused after six completed decisions and resumed with the same budget, estimate and pending receipts. Of 12 potential receipts, 2 were missing, 2 were marked noisy, 3 were due after termination and 7 matured and applied. The frozen and direct controls had zero model updates. Scope-index reuse was 12 per method because the indexes were prebuilt. The proposed method reused the probe ranking 8 times. [Proposed per-query trace](../../../data/research-2/phase-3/qasper-training-smoke-v3/proposed-trace.json)

Coverage and recovery count only the presence of benchmark-supported evidence groups in the packed payload. For direct methods, a common probe is absent so signed recovery/damage is undefined. Timings are warm, locally measured wall times through packing, excluding index setup and downstream scoring or SQLite commit. Simulated dense repricing changes only the scenario trace and next decision's causal cost estimate.

These numbers establish that the replay, resource gate and update path execute. The small convenience sample, shared training partition, synthetic feedback and single seed do not support performance, adaptation, significance, semantic, or efficiency claims about the proposed policy. No held-out retrieval or scoring occurred.
