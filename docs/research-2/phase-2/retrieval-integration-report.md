# Retrieval integration

The [Phase 2 integration](../../../app/research2_benchmarks/retrieval.py) reuses the project's BM25Okapi backend, dense scored search interface and RRF fusion. Native scoring uses BM25 descending and dense squared L2 ascending. BM25 ties follow sorted unit IDs. Dense ties among the returned results and fusion ties use unit ID. At a dense index search cutoff, approximate HNSW membership and ordering can depend on the index build. The [training smoke runner](../../../app/research2_benchmarks/smoke.py) uses the archived local MiniLM revision and the existing Chroma factory inside an automatically removed, version-isolated directory. Static scoring and RRF can be called through the same engine without selecting a learned policy.

| Scope | Candidate set | Checked in Phase 2 |
|---|---|---|
| QASPER document-conditioned | Abstract and text paragraphs from the given source paper | One training paper, 57 units |
| QASPER corpus-wide | Explicit same-partition set of papers with the query paper included and no per-query source restriction at search time | Two training papers, 135 units, used only as a wiring check |
| MuSiQue supplied paragraphs | Only the official per-question candidate collection | One training question, 20 units |

Corpus-wide QASPER scope is relative to the declared indexed collection. MuSiQue supplied-candidate scope is a closed candidate task and is not open-corpus search. A full corpus-wide index build, cutoff reproducibility and memory measurement remain future work.

`QueryExecution.start()` exposes the common BM25 probe. `feasible()` lists allowed actions under remaining quota. `finish()` consumes exactly one feasible terminal action and returns a budget and packing receipt. The `retrieve()` helper exercises a fixed action in tests. An unsuccessful optional call consumes its credit, returns the probe result and records the failure stage. A failed probe admits only stop. Dense indexing and model initialization are setup costs and require separate accounting in future timing work. Smoke elapsed time includes setup and should not be compared to Paper 1 query latency.

Passage relevance and coverage can be graded from receipts using evaluator-only annotations. The smoke only checks that interfaces connect, budgets hold and rankings stay within scope. It supplies no performance comparison or controller training data.
