# Phase 4F.1 original versus query-only adaptive retrieval

This bounded exploratory comparison uses the protected Phase 4D training and validation observations and the sealed Phase 4E models. No held-out queries, evidence assessment, escalation or generation are executed. The ridge timing is a follow-up motivated by its previously observed validation MRR. It was outside the original Phase 4E shortlist.

## Original architecture reproduction

The original comparator uses the corrected shared feature extractor and all 22 canonical ordered features. It executes dense and BM25 at depth 5 on the original query, passes raw lower-is-better squared L2 distances to the shared extractor for negation, retains higher-is-better raw BM25 scores, and uses the historical ten query and two overlap features. The resulting tree is the existing DecisionTreeRouter with maximum depth 3 and random state 13. It reuses the first-pass ranking for single-route decisions. A hybrid decision makes fresh dense and BM25 calls at depth 10 and uses one-based RRF with constant 60, returning top 5. The first-pass rankings cannot substitute for deeper candidates. Original-model total latency measures from before the first call to after the selected ranking is assembled.

The tree is re-fitted on all 138 authorized fully answerable training queries, including the original training-label behavior on misses. The historical label rule orders canonical RR, recall@5, recall@1, then dense, BM25, hybrid. All-zero canonical metric rows therefore receive dense for historical fitting. All-strategy misses receive no routing accuracy credit or regret during evaluation. The query-only Phase 4E estimators used 95 informative training rows, with different targets and selection procedures. Differences between the fitted routers do not isolate an architecture effect independently of supervision.

The reproduced architecture uses the expanded 50-paper corpus, archived BM25 statistics and the pinned offline query embedding revision. The historical comparator ran on a smaller historical corpus with its own stored training labels. The original trained state and historical evaluations are preserved. The recorded 138 first-pass score rows validate against the same independently executed rankings used for comparison. All 45 original validation decisions use a fresh scored first pass, and their final rankings must match their Phase 4D strategy observations.

## Comparison and timing

The query-only decision tree is the training-CV leader among Phase 4E reciprocal-rank decision trees across the two target policies. The query-only cost-aware comparator is the Phase 4E training-CV nominal-utility direct winner. The third query-only router is the Phase 4E reciprocal-rank ridge. Their artifacts are copied by hash from the sealed parent without refitting. Fixed controls pass through the same query-only runtime used for Phase 4E. The reciprocal-rank oracle selects using stored gold-based outcomes and has no live latency or actual call estimate.

Full validation quality is computed on 45 eligible queries, including 13 all-strategy misses. Preferred-set accuracy uses the same canonical reciprocal-rank objective for every method and 32 informative cases. Utility regret is a choice-only value derived from the archived Phase 4D strategy utilities. It is separate from a matched cost-adjusted utility that uses each executable method's measured median initial wall time and actual backend calls. RR regret is the best available canonical RR minus the realized RR. All-strategy misses are omitted from either regret calculation.

The follow-up uses the exact same 20 matched query IDs and three warmup IDs as Phase 4E, with fresh seeded randomized method and query order and three repetitions. Both live configurations use a disposable checksum-verified copy of the same archived index and load the same pinned model offline. No rankings or query embeddings are cached between invocations. Feature extraction, router inference, retrieval and directly measured total initial time are retained in nanoseconds. The unified table has separate sections for full validation saved-ranking quality, matched validation quality and live timing on ten IDs, and the pooled matched train/validation population of 20 IDs. Compare cost and quality together within a matched section. The pooled section is descriptive and includes training queries.

Paired comparisons against original adaptive, fixed BM25 and fixed hybrid keep leakage components intact in bootstrap resampling. Intervals are omitted below ten observed components. The matched study is small, and previously viewed validation informed the decision to time the ridge. No result is confirmatory.

## Reproduction and artifacts

From rag-service:

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4f1 execute
.venv\Scripts\python.exe -B -m app.evaluation.phase4f1 publish --run '<new Phase 4F.1 run>'
```

Publication requires a final test and protected-inventory verification record. The sealed directory includes the reproduced tree, copied comparison models, original training features, per-query scores, timing operations, comparative tables, paired statistics, software and index provenance, Git status, and a SHA-256 inventory. No runtime default was changed.
