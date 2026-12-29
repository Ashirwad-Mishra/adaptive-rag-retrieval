# Problem formulation

**Research target.** Recover complete annotated evidence under a hard retrieval-attempt budget when query mix or backend service cost changes and feedback is delayed, sparse or imperfect. The outcome is coverage of text that actually fits into the context. Richer retrieval can retrieve more support and still lose a complete group during packing. Answer correctness, entailment and semantic sufficiency are distinct outcomes outside the primary study.

## Unit of decision

A request provides a question, a benchmark-specific candidate scope and resource limits. A shared-probe controller runs one BM25 search at depth five. It then takes exactly one terminal decision: stop, deepen BM25, add dense candidates while prioritizing the probe, or execute a fresh bounded hybrid search. Final ranking and context construction are deterministic given the chosen action's outputs. This is a per-request contextual bandit after an observation available to every matched controller. Changing parameters from one request to the next is the sequential learning problem. A second follow-up decision would change the design and requires separate review.

The proposed primary experiment constrains each query to three actual backend invocations including the probe, 25 returned candidate rows over its executed calls, and 512 serialized evidence tokens. Shared non-overlapping 100-arrival blocks allow 50 optional calls each. These are design defaults to freeze using only train/development data. One base attempt is reserved per arrival. Latency and CPU usage are measured costs. Hard guarantees apply to counted requests, returned candidates from trusted bounded adapters and the packed-token limit.

## Information boundary

| Available to an executable policy | Available only to the benchmark side |
| --- | --- |
| Question text and the provided candidate scope, current budgets, declared backend availability, probe count and score features, completed earlier latency observations, and delayed reward receipts for that policy's executed actions | Answer text, gold passage or span IDs, annotation group structure, label eligibility and answerability resolution, future workload schedule, audit/noise draws, counterfactual contexts and rewards |
| Frozen transformation and priors fit on authorized training data | Offline evidence attribution and feasible clairvoyant oracle |
| Selected action, reserved counts and actual attempts as they occur | Coverage of the preliminary packed context for computing evaluation-only incremental recovery |

An audit at time u returns at most one noisy scalar for the final supplied context of the recorded executed action. If the optional plan failed after any attempt, that row still belongs to the selected plan with its actual fallback context and charges. Missing feedback is absence of an observation and never a negative label. The evaluator still scores true coverage for every eligible query, including failed/incomplete requests and unobserved rewards.

## Claim and counterexample

Paper 1 chose an initial strategy from query features and applied a bounded within-request rule. Its fixed held-out measurements say nothing about learning on an evolving stream. Project 2 tests whether cross-request adaptation adds value over a frozen controller with the **same** probe, features, actions, packer and admission. A telemetry-only scorer can react to changing costs without learning the evidence outcome. This control makes an observed gain attributable to reward adaptation more credible. A scarcity of recoverable queries, poor chosen-action support, no gain over a frozen controller or a sharp stationary quality loss are informative negative outcomes.

Condition changes are constructed without looking at test retrieval outcomes. Plans are evaluated both under explicitly constructed traces and, only after authorization, on controlled CPU runs. A scenario may change which computation is economical without changing which passages are annotated. The study does not assume that public benchmarks represent production arrivals or that deployed users provide these labels.

[Formal definitions](mathematical-framework.md) · [Benchmark protocol](benchmark-protocol.md) · [Phase 0 novelty assessment](../phase-0/research-gap-and-novelty-analysis.md)

