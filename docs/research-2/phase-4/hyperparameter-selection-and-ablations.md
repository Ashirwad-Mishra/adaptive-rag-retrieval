# Hyperparameter selection and workload ablations

The training fitting set has 48 distinct papers. The two training selection folds have 48 distinct papers each and do not share papers with the fitting set. Strategy outcomes in the fitting set are used only for initial priors. Replay decisions on the selection and development cohorts use the public features and causal receipt API. The official 48-paper development cohort was collected after the training selection record was sealed.

The predeclared one-factor screen evaluated **11 proposed settings** against the selected envelope, **seven resource profiles**, **eight policy variants**, and **12 ablation or feedback rows**, each over two train selection folds, five scenarios and three seeds. This is **1,140 training replay cells**. The 640-token profile with 50 optional starts per 100 arrivals and the original expanded BM25 depth of 15 were selected. That context cap is a change from the Phase 1 provisional 512-token cap. The default 25 returned rows and three starts remain hard limits. The resource screen compared the matched frozen controller to isolate the usable effect of token/quota changes within a fixed family.

The best proposed training setting used raw numeric features, gamma 0.95, alpha 0.15, epsilon 0.05, and the default complete-coverage-only grade. It achieved 27.50% complete evidence coverage on eligible training selection questions, the same mean as cumulative LinUCB. The frozen comparator reached 26.68%, Discounted LinUCB 27.44%, the query-only Ridge 34.33%, and Fixed Dense 36.11%. The mean training gain required to promote the discounted, priced controller over the best simpler matched control was greater than one percentage point, with no workload losing more than two points. It did not meet that gate. The selected matched controller is **cumulative LinUCB using the same hard gate and soft cost envelope**. Fixed Dense remains a critical direct baseline.

| Matched training replay | Complete evidence | Starts/query |
|---|---:|---:|
| Proposed selected settings | 27.50% | 1.500 |
| Online updates off, exploration retained | 26.59% | 1.500 |
| Forgetting off | 27.50% | 1.500 |
| Exploration off | 27.77% | 1.472 |
| Probe-specific feature inputs removed | 27.51% | 1.500 |
| Optional-call reward penalty on | 27.32% | 1.500 |
| Optional-call reward penalty off | 27.50% | 1.500 |
| Comparable immediate feedback | 27.19% | 1.500 |
| Default delayed stress feedback | 27.50% | 1.500 |

The small training difference from disabling updates occurs at matched aggregate backend starts and is descriptive. Disabling forgetting or removing the probe features did not materially worsen coverage in this screen. Disabling exploration modestly raised the mean while reducing calls. Reward weighting did not improve coverage or overall calls here. Delay-only, missing-only, noise-only and clean rows are in the comparison CSV. Those conditions retain an independent selection/feedback trace, and no result implies a universal benefit or harm. In the no-exploration row both the confidence bonus and seeded epsilon branch are disabled. In the no-probe-state row the six probe result features are zeroed; block and lagged resource inputs are retained.

No post-development retuning or selection is allowed. [Training freeze](../../../data/research-2/phase-4/training-freeze.json) · [Full comparison and ablation rows](../../../data/research-2/phase-4/policy-comparisons.csv)
