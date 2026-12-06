# Phase 4F.2 evidence sufficiency and escalation

This phase keeps the archived Phase 4E reciprocal-rank ridge fixed. Original adaptive and retrieval-aware ridge results remain in their sealed comparison runs. No new router or sufficiency model was fit. Neither local policy execution nor offline scoring includes any of the 49 held-out queries.

## Dense opportunity verification

The target set is the exact 21 informative training queries with Dense uniquely preferred by the sealed nominal utility objective. The study independently executes Dense, BM25 and Hybrid at top 5 with the archived hybrid candidate configuration, five times per query and method after separate warmup. Method order is seeded and executions are sequential. The score replaces only the earlier retrieval wall time with the method's repeat median. The quality and call terms remain bound to the independently verified ranking. Because the cohort was selected on earlier outcomes, the result supports persistence within this targeted set. It does not estimate the incidence of Dense wins on new queries.

## Local escalation policies

The study observes the existing adaptive state machine and replaces only its response boundary with a generation-disabled end state. It records a snapshot of each genuine retrieval plan, its actual source candidates and calls, and the final packed evidence. Fixed Dense, BM25 and Hybrid use always-sufficient as a local stop control. The ridge no-escalation baseline uses the same control. A lexical assessment-only ablation executes the assessor and stops before escalation.

Unconditional escalation uses the always-insufficient control and a two-step ladder. The lexical-guided variant uses the existing lexical heuristic at its fixed 0.20 overlap threshold. Low overlap or an empty context is insufficient, and greater overlap yields uncertain. Uncertainty permits one independent depth-10 search and then stops. The depth-20 step requires an insufficient reassessment. This explicit policy is an exploratory cost guard. An uncertain label is not evidence of sufficiency.

| Round | Output depth | Execution configuration |
| --- | ---: | --- |
| Initial | 5 | Selected single backend at 5, or hybrid 10 dense plus 10 BM25 |
| First escalation | 10 | Opposite single backend at 10 after a single route, or a new hybrid fusion of 10 plus 10 after hybrid-first |
| Second escalation | 20 | Expanded hybrid with 20 dense plus 20 BM25 candidates |

Hybrid fusion uses the existing one-based RRF with constant 60. When round 1 is hybrid following hybrid, the exact 10-depth backend inputs are cached and independently fused for an output depth of 10. No deeper backend output is fabricated from a shallower ranking. The terminal ranking's top-five prefix is labeled as a prefix. Native-depth recall and MRR retain their execution depth and candidate configuration.

Default pipeline limits remain two escalation rounds, six backend attempts, three assessments, and context packing of up to 12 items and 16,000 serialized characters. No live provider calls occur. Retrieval latency includes dense embedding where used. Assessor wall time, packing, and the escalation policy-plus-search wall time are distinct. Escalation wall includes nested backend time and must not be added to total retrieval wall. The reported wall times are local retrieval and assessment timings without generation.

## Evidence analysis and attribution

Coverage measures known annotated spans and joint completion under at least one sufficient alternative group. Provisional absence and partial cases receive descriptive execution records without the full-answer coverage denominator. The matched primary quality-cost denominator is the same 45 eligible validation IDs in each live policy. The pooled results distinguish training and validation origins.

Attribution follows candidate membership and the actual source round of a newly packed passage. Dense-only searches and Dense inside Hybrid are counted separately. A packed passage can credit both backend candidate lists if both contain it. Dense-exclusive recovery means its origin candidates contained Dense and did not contain BM25. Initially missed BM25 cases have no annotated overlap and no canonical hit in the initial supplied evidence. These are observed contributions to annotated coverage. The analysis cannot determine whether unannotated passages are semantically useful or whether another search could have recovered the same passage.

The packing-loss check compares the cumulative union of retrieved chunks with the actual supplied context. Calls without newly supplied chunks are reported separately from calls without annotated coverage gain. A lack of annotated coverage gain alone does not establish that a call had no semantic value.

The theoretical oracle is strictly offline. It selects the best reachable measured prefix of the unconditional path, maximizing complete group coverage then span coverage, then minimizing recorded calls and selecting the earlier prefix. Its calls describe that hypothetical prefix. It has no live wall time and is an upper bound only for the assessed annotated packing and executed path. Gold evidence is never available to the runtime selector, assessor or ladder.

## Sufficiency and handoff

The runner reconstructs all 39 sealed review contexts from archived candidate rankings and BM25 documents. It checks exact question versions, evidence IDs, text, source provenance, order, and the representative payload SHA-256. Forced sufficient, forced insufficient and the lexical comparator run locally. The same runner accepts the existing structured LLM assessor and future classifier contract. Compatibility tests use a mock provider and synthetic classifier. Neither method was run on research contexts.

The blind semantic workload and Dense evidence verification packet are linked by exact candidate version and ordered evidence IDs. Candidate correction, automated annotated coverage and human semantic judgments remain separate. The future CLI validates a writable copy of the sealed CSV and records reviewer identity, timestamp, positive duration, scope, evidence references, context payload hash and explicit semantic state. It writes a new sidecar report without changing sealed studies or annotation ledgers. Metrics are descriptive and stratified by reviewer; there is no automatic consensus. The original packet's sampling probabilities remain available for a later sampling-aware analysis.

## Reproduction

Run from rag-service with the pinned existing model cache.

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4f2 execute
.venv\Scripts\python.exe -B -m app.evaluation.phase4f2 analyze --run '<new run>'
.venv\Scripts\python.exe -B -m app.evaluation.phase4f2 seal --run '<new run>'
```

Sealing requires the protected-inventory and test verification record. The measurements use only checksum-verified disposable Chroma copies. All model and annotation originals remain unchanged.
