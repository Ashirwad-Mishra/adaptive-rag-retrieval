# Proposed algorithm

## Action contract

The input is the common BM25 five-result probe, a fixed scope, and a common packer. Each action below names a whole terminal plan. Retrieval never uses gold queries, decomposition or judged support.

| ID | Action and deterministic ranking | Total attempts with probe | Extra credits | Max returned rows across calls |
| --- | --- | ---: | ---: | ---: |
| S | Stop. Use the probe ranking. | 1 | 0 | 5 |
| E | Run BM25 at depth 15 and use its ranking, deduplicated by canonical unit. This is a new attempt at a different depth. | 2 | 1 | 20 |
| C | Run dense at depth 10. Append its novel units in dense rank order after the lexical probe. | 2 | 1 | 15 |
| H | Run BM25 at depth 10 and dense at depth 10. Fuse those lists with rank-only RRF using constant 60, deterministic ID tiebreaks and a maximum of 20 ranked units. The earlier probe supplies features and is not fused again. | 3 | 2 | 25 |

Candidate lists shorter than their bounds are valid. Group availability is never used for plan choice. Keep the four arms distinct. E increases lexical depth, C preserves the initial lexical ordering, and H permits replacement and early promotion. Fixed source IDs break ties within each backend. If the probe errors, choose S and return empty evidence. If a follow-up fails, return the probe with a terminal error flag and charge attempts already started. No retries, hidden fallback calls or within-request policy reassignment. Implementers may reorder dense/BM25 invocation only if converted into a new version, since invocation order affects measured cost and failure semantics. Fix H as deeper BM25 then dense.

## Alternatives and decision

| Alternative | Strength | Limitation and role |
| --- | --- | --- |
| Frozen supervised Ridge | Small CPU footprint, stable and reproducible | Cannot update evidence expectations after a workload change. Fit the matched frozen model and separate Paper 1 first-stage control on new training data. |
| Plain LinUCB | Explicit exploration for uncertain actions and a linear solve per arm | Equal weighting can retain stale observations. The ordinary online control uses no forgetting with the same inputs and budget. [LinUCB analysis](https://proceedings.mlr.press/v15/chu11a.html) |
| Linear Thompson sampling | Seeded posterior draws provide stochastic exploration | Gaussian linear draws are an approximation for binary grades. Performance can depend on prior/noise scale and small numbers of arrivals. Retain as a bounded exploratory comparison, not the primary policy. [Linear TS](https://proceedings.mlr.press/v28/agrawal13) |
| Geometric discounting | Constant small matrices, smoothly reduces influence of old records | Hyperparameter under sparse delayed feedback can forget all evidence. Proposed candidate anchors estimates to a frozen prior. Discount by **decision age**, not by time of arrival of the label. [Discounted linear bandits](https://proceedings.neurips.cc/paper/2019/hash/263fc48aae39f219b4c71d9d4bb4aed2-Abstract.html) |
| Sliding window | Clear bounded history and interpretable reaction to shifts | Short windows can discard delayed receipts entirely and estimates can jump at eviction. Compare only on development or a prespecified sensitivity arm. |
| Hard gate plus simple pacing | Feasible actions enforced independently of learned scores. Pacing can avoid spending all credits early. | Hard counts do not bound real latency. Soft pacing is a score penalty and has no enforcement role. Pure cost response should have a strong no-learning control. [Cost-shift precedent](https://arxiv.org/html/2604.00136) |

## Candidate controller

Use one regularized linear model per terminal action. Fixed candidates for \(x\), capped at \(d\le32\), are query length and counts, the Paper 1 lexical cues when available, probe score margin/top-score summary and redundancy, plus public limits and lagged telemetry. Fit scaling and missing-value fills on training only. Missing probe metrics get explicit indicators. Backend scales are not directly comparable. Never use source IDs, gold labels, phase IDs or high-cardinality fields as features.

Fit prior \(\theta^0_a\) on new authorized training outcomes, for this same action catalog. Use training-only controlled outcomes for those fixed priors and for the matched frozen baseline. The sealed test controller sees only receipts for its own executed actions. At decision \(t\), use \(D_a(t)\) for matured unique observed decisions with action \(a\). With \(\lambda>0\) and \(\gamma\in(0,1]\):
$$
V_{a,t}=\lambda I+\sum_{i\in D_a(t)}\gamma^{t-1-i}x_i x_i^\top,\qquad
b_{a,t}=\lambda\theta^0_a+\sum_{i\in D_a(t)}\gamma^{t-1-i} x_i\widetilde Y_i,\qquad
\hat\theta_{a,t}=V_{a,t}^{-1}b_{a,t}.
$$
The ridge prior itself is never decayed. Compute via a linear solve rather than storing a matrix inverse. A new late receipt has its original event-age weight. A cumulative control sets \(\gamma=1\). A sliding-window sensitivity arm retains \(i\ge t-W\) and ignores aged-out receipts. This UCB-shaped bonus is a heuristic, not a calibrated interval or a theorem for delayed rewards.

Within the admitted set, score
$$
\operatorname{clip}_{[0,1]}(x_t^\top\hat\theta_{a,t})
+\alpha\sqrt{x_t^\top V_{a,t}^{-1}x_t}
-\lambda_t^{\rm pace}\overline u_t(a)-\eta\,\widehat c_t(a).
$$
\(\widehat c_t(a)\) is forecast excess CPU service normalized by a dev-fixed reference and estimated from preceding calls for the relevant backend and depth. If that telemetry is missing use dev constants. Declare score clipping before adding the bonus. A soft optional pace can increase the price when realized block spending is ahead of its pro-rata target. One prespecified form is \(\lambda_t^{\rm pace}=\max(0,\lambda_0+\rho(\text{spent}-Q_b n_{\rm elapsed}/n_b)/\max(1,Q_b))\). Identical \( \eta,\lambda_0,\rho \) and hard gates apply in the frozen and cumulative controls. Include telemetry-only and pacing-off ablations where scope permits. Exact values and exploration amplitude are selected on development, never on the test stream.

Break score ties by fewer reserved optional credits, then S, E, C, H. Use seeded exploration only within admitted actions, for example a development-frozen small epsilon that mixes uniform exploration and deterministic best score. Log the resulting probability for the selected action. Consume due receipts before scoring, advance discount exactly once per arrival and isolate policy state by benchmark, stream seed and scenario. Action probabilities, receipts, transitions, attempt ledger and RNG state must be recoverable at a checkpoint.

[Architecture and checks](architecture.md) · [Comparison contracts](baseline-definitions.md)

