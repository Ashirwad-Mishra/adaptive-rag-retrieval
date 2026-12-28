# Comparative framework table

The columns distinguish initial decision from downstream evidence control. “No” or “not evaluated” describes the reviewed version and its reported study, not impossibility. Findings across papers use different corpora, relevance units and cost boundaries. This is a component comparison, with no shared leaderboard.

| System | Decision and feature timing | Training/control target | Follow-up | Reported utility and cost boundary |
| --- | --- | --- | --- | --- |
| [Arabzadeh et al.](https://arxiv.org/pdf/2109.10739) | Query-only sparse vs dense classifier. Separate hybrid decision uses first sparse output. | Binary class from sparse first-relevant rank | Dense can supplement sparse results | Recall at depth and fraction using dense or hybrid |
| [RetrievalRouter](https://aclanthology.org/2026.emnlp-main.1580/) | Query-only choice among BM25 and text/multimodal neural pipelines | Full nDCG/latency reward vector converted to soft labels | Selected retrieval pipeline only | nDCG, MRR, recall and end-to-end retrieval time, including router |
| [LTRR](https://arxiv.org/html/2506.13743v2) | Retriever ranking with query features and features from issuing searches to candidate retrievers | Regression/ranking of downstream answer utility | One retrieved result set or no retrieval for generation | BEM and Answer Correctness, not our query-only backend-cost boundary |
| [LiteGator](https://www.atlantis-press.com/article/126020510.pdf) | Shallow query features plus a BM25 probe | Binary SVM for expected dense benefit | Optionally run dense and augment BM25 | Recall and retrieval latency in its QA pipeline |
| [MoR](https://aclanthology.org/2025.emnlp-main.601/) | Pre-/post-retrieval signals assign per-retriever mixture weights | Unsupervised trust signals and fusion, with pre-search pruning evaluated | Aggregate surviving providers' results | nDCG, selected downstream EM and equivalent retriever use |
| [RAGRouter-Bench](https://arxiv.org/html/2602.00296v2) | Query–corpus paradigm routing | Utility-derived paradigm class, including cannot answer | Determined by the chosen paradigm | Answer and judge metrics, amortized construction and inference tokens |
| [S2G-RAG](https://aclanthology.org/2026.acl-long.1185/) | Separate evidence sufficiency/gap judge after retrieval | Learned structured missing-evidence decision | Reformulate query and extract evidence under a turn cap | Answer EM/F1, title coverage proxy, local latency |
| [CRAG](https://aclanthology.org/2026.findings-aacl.151/) | Corrective agent evaluates retrieved content | Quality tools and agent decisions | Internal retrieval or web search, with a turn cap | QA, tool counts and corrective ablations |
| [BCAS](https://aclanthology.org/2026.lrec-1.808/) | Agent planning/reflection and configurable backends | Tool-use budget controller | Iterative searches bounded by explicit calls and tokens | Answer correctness, tool searches and token cost |
| [Present study](../phase-6a/manuscript.md) | Query-only Dense/BM25/fixed RRF route | Three RR@5 values fitted by multi-output Ridge | Separate evidence assessment and bounded complementary/deeper calls | Initial MRR and backend attempts, packed complete-span coverage and local policy cost |

### Compact manuscript layout

Keep four columns: **Framework**, **Decision and signal**, **Evidence follow-up**, **Measured outcome**. Include Arabzadeh, RetrievalRouter, LTRR, LiteGator, S2G-RAG, BCAS and the present study as core rows. If space is limited, group MoR with the retrieval references, CRAG with the corrective references, and RAGRouter-Bench with the benchmark references in the text. Cite each retained row by the key in [the expanded bibliography](references-expanded.bib). Avoid putting cross-paper numerical values in that table.
