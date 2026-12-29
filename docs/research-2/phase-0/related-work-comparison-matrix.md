# Related-work comparison matrix

See the [verified inventory](verified-literature-inventory.md) for version, full text, bibliographic metadata and cautions. “No” below means the stated decision or evaluation is outside the inspected method, not proof that no related experiment exists.

| System | Unit of decision | Feedback and time adaptation | Cost boundary | Evidence and distinction |
| --- | --- | --- | --- | --- |
| Paper 1, fixed query-aware adaptive RAG | Dense, BM25 or RRF plus bounded within-query follow-up | Frozen query-only Ridge and lexical follow-up rule | Executed backend attempts and initial/local wall time | Annotated spans on one academic corpus, no streaming adaptation |
| MBA-RAG (COLING 2025) | No, one or multiple retrieval/generation steps | Bandit learns answer-derived chosen-arm rewards | Retrieval steps in reward | End answers, not packed annotated evidence or delayed drift stress test |
| RAGRouter-Bench (2026 preprint) | Whole RAG paradigm by query/corpus | Benchmark/router uses prepared outcomes | Generation tokens and resources | Tests task/corpus trade-offs, not sequential updates with native group completion |
| PatchRAG (Findings ACL 2026) | Select and apply corrective exemplars | Inference-time memory and correction lag | Measures pipeline overhead, no binding search-attempt quota | Corrects answer behavior using content-bearing feedback |
| PACE (2026 preprint) | Rank candidates and allocate reranker budget | Changes with pressure, training-free | Reranking depth and p95 under load | Complete supporting recall is shared; retrieval action learning is different |
| ORDER (2026 preprint) | Per-cluster configuration and collection quota | Offline learned routing reused at inference | Retrieval slots across sources, offline index cost | Historical corpus evidence and generated QA, not online feedback |
| ParetoBandit (2026 preprint) | Select one LLM | Forgetting, online update and pacer logic evaluated in offline fixed-matrix shifts | Mean dollar cost | Judge-rated outputs, not retrieved passage evidence; closest algorithmic overlap |
| SAGE (CoDIT 2026) | Dynamic passage cutoff | Offline oracle imitation with calibration | Latency SLO and normalized retrieval cost | Quality/latency scope established; no delayed evidence audit loop |
| METIS (SOSP 2025) | Chunks, synthesis and GPU scheduling | Runtime resource-based configuration | End-to-end delay, throughput and GPU state | Strong deployment precedent, different CPU evidence endpoint |
| Adaptive-k (EMNLP 2025) | Prefix size from similarity gaps | Stateless rule | Supplied document count and tokens | Context sizing control; precomputed candidate pool cost must be charged |
| S2G-RAG (ACL 2026) | Stop or gap-directed retrieval | Trained within-request evidence judge | Iterations and measured time | Evidence-gap controller; distinct from learning across requests |
| RetrievalRouter (EMNLP 2026) | Search pipeline/modality | Offline soft quality/latency rewards | Ranking vs. latencies | Strong static alternative family |
| **Proposed project** | Stop, deepen BM25 or add dense after a common probe | Delayed selected-action evidence audit with experiment-defined feedback visibility; test under independent workload/cost shifts | Hard optional-attempt quota and packing cap, CPU wall time measured separately | QASPER native support groups, MuSiQue closed candidate support, public audit protocol; no new outcome claimed |

The strongest controls for the proposal are a static context-aware rule at the same cap, a telemetry-only repricer and an otherwise matched online learner without forgetting. A published system appears in this matrix for scope comparison. It should be named as an experimental baseline only if reproduced in a comparable setting.

