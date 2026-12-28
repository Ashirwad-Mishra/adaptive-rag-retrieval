# Revised research gap

## Proposed manuscript text

Prior research establishes query-dependent retrieval routing, outcome-based supervision and bounded corrective search. For an academic text corpus, the open empirical question is how a lightweight initial policy that predicts the first relevant rank of dense, BM25 and fixed reciprocal-rank fusion trades retrieval quality for actual backend work, and how much additional annotated evidence a separately controlled expansion policy supplies. We address this question with a frozen, matched comparison. We evaluate initial ranking and wall time, then replay no expansion, bounded lexical-guided expansion and unconditional expansion while tracking exact-span group coverage and dense/BM25 attempts. This formulation isolates a supported study scope without implying semantic sufficiency, independently validated answers, or superiority over published systems.

## What the search rules out

- The scarcity of query-aware routing is not a defensible premise. RetrievalRouter, LTRR and earlier sparse/dense strategy classifiers already answer portions of that problem. [RetrievalRouter](https://aclanthology.org/2026.emnlp-main.1580/) · [LTRR](https://arxiv.org/html/2506.13743v2) · [Arabzadeh et al.](https://arxiv.org/pdf/2109.10739)
- The absence of evidence-guided corrective retrieval is not a defensible premise. S2G-RAG and CRAG already implement this idea with different controllers. [S2G-RAG](https://aclanthology.org/2026.acl-long.1185/) · [CRAG](https://aclanthology.org/2026.findings-aacl.151/)
- The absence of studies that account for search cost is not a defensible premise. BCAS and MoR quantify different units of retrieval work. Describe the boundary of our measurements rather than claiming novelty for cost accounting. [BCAS](https://aclanthology.org/2026.lrec-1.808/) · [MoR](https://aclanthology.org/2025.emnlp-main.601/)
