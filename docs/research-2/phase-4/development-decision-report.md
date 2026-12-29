# Phase 4 development decision

Carry forward **cumulative LinUCB** as the selected matched controller, with the proposed discounted controller retained as a comparator. The train-only promotion rule found no gain for discounting over cumulative LinUCB. The bounded official development comparison did not change the freeze. Keep Fixed BM25, Fixed Dense, scheduled Fixed Hybrid and query-only Ridge as substantive controls. The evidence does not justify a claim that adaptive retrieval generally beats fixed retrieval.

The selected resource setting is **640 packed evidence tokens, three backend starts, 25 returned rows, 50 optional starts per 100 arrivals, and BM25 expansion depth 15**. That ceiling supersedes the provisional 512-token cap for the proposed held-out plan and applies equally to all methods. In the frozen budget screen, 640 versus 512 at the same quota moved complete coverage from 26.01% to 27.16%, with starts fixed at 1.50 and average packed tokens rising from 452 to 576. Raising the 640-token quota from 50 to 75 increased mean starts to 1.75 for only another 0.32 percentage points in the same screen. The 512-token, 75-credit point was dominated. [Frontier data](../../../data/research-2/phase-4/quality-cost-frontier.csv) · [Starts plot](quality-cost-starts.svg) · [Context plot](quality-cost-tokens.svg)

## Bounded official development comparison

There were 48 different papers, 33 with an eligible mapped group. Complete coverage and rank metrics use the 33 eligible documents per stream. Resource columns use all 48. Values are means over the same five workload orders and three seeds for each method. All are offline replay of previously observed actions.

| Method | Complete | Partial | Recall@5 | MRR@5 | nDCG@5 | Starts per query | Packed tokens per query |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fixed Dense | 33.33% | 38.08% | .4414 | .3061 | .3203 | 1.000 | 546.3 |
| Fixed BM25 | 42.42% | 43.03% | .5515 | .2646 | .3354 | 1.000 | 562.3 |
| Scheduled Fixed Hybrid | 44.65% | 46.28% | .5881 | .3379 | .3914 | 1.500 | 585.4 |
| Query-only Ridge | 45.45% | 49.60% | .5869 | .3848 | .4248 | 1.271 | 568.7 |
| Frozen contextual | 41.62% | 42.93% | .5505 | .2897 | .3505 | 1.500 | 577.2 |
| Cumulative LinUCB | 42.42% | 43.64% | .5535 | .2819 | .3464 | 1.500 | 581.2 |
| Discounted LinUCB | 42.22% | 43.41% | .5560 | .2839 | .3480 | 1.500 | 579.5 |
| Proposed discounted and priced | 42.22% | 43.43% | .5515 | .2802 | .3447 | 1.500 | 581.0 |

The deployment-relevant comparison is unfavorable to added retrieval here. Cumulative LinUCB matched Fixed BM25's observed complete coverage while using 50% more backend starts, and the query-only Ridge attained more observed coverage with fewer starts than the matched controllers. Fixed Dense led the training selection coverage table but fell below Fixed BM25 on this bounded dev cohort. Those changes across populations are a reason to keep the fixed baselines, not to replace the training freeze with a favorable dev row.

The budgeted matched-action oracle attained 48.48% mean complete coverage. Mean regret was 2.00 complete groups per 48-query stream for cumulative LinUCB and 2.07 for the proposed method. Across 720 proposed arrivals, actions were S 453, E 84, C 90 and H 93. After selection, 340 simulator events updated the proposed policy, 55 scheduled events were right-censored and 100 eligible events were missing. No forced action quota was used. No virtual trace violated resource limits.

The paired 95% document-bootstrap interval for proposed minus frozen complete coverage was **+0.61 pp [0.00, +1.82]**, versus cumulative LinUCB **−0.20 pp [−0.61, 0.00]**, and versus query-only Ridge **−3.23 pp [−15.15, +5.66]**. The intervals cluster repeated observations by original paper and condition on the already realized policy trajectories. They do not re-run learning and the budget ledger within bootstrap samples or adjust for multiple comparisons. They are descriptive.

Around documented abrupt or cost transitions, a rolling six-arrival window was compared with the preceding eight-arrival mean minus two points. A return required two consecutive qualifying windows. Among nine proposed development cases with a discrete change point, seven returned within the observed horizon (median seven arrivals among those seven), and two were censored. This describes observed rolling recovery and is not a causal adaptation speed estimate. Gradual shifts are shown in the trace and rolling table without assigning a breakpoint lag.

[Comparison and coverage CSV](../../../data/research-2/phase-4/policy-comparisons.csv) · [Paired intervals](../../../data/research-2/phase-4/paired-intervals.csv) · [Strategy regret](../../../data/research-2/phase-4/strategy-regret.csv) · [Adaptation lag](../../../data/research-2/phase-4/adaptation-lag.csv) · [Rolling coverage](combined-window_coverage.svg) · [Cumulative reward](combined-cumulative_reward.svg)

## Remaining work

Retain the common matched action space and simpler cumulative comparator through held-out verification. The largest directly observed diagnostic opportunity is improving which complete groups survive ranking and packing, rather than tuning a finer forgetting rate on these small streams. A new packer would be a separately preregistered development change and was not attempted here. Freeze selection and statistical conventions before any authorized QASPER test access. The MuSiQue secondary protocol is feasible only as named fixed-candidate evidence recovery under the separate contamination screen. No official test question was parsed or scored in Phase 4.
