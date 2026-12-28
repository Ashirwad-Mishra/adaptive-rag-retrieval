# Comparative framework table

| Framework | Decision and signal | Evidence follow-up | Measured outcome |
| --- | --- | --- | --- |
| RetrievalRouter ([Kuru et al., 2026](https://aclanthology.org/2026.emnlp-main.1580/)) | Query-only pipeline choice. Soft nDCG/latency rewards. | Runs the chosen pipeline. | Ranking and retrieval latency. |
| LTRR ([Kim and Diaz, 2026](https://doi.org/10.1145/3805712.3809954)) | Candidate-search features. Downstream answer utility. | Supplies the chosen result set or skips retrieval. | Answer utility. |
| LiteGator ([Darmanto and Atimi, 2025](https://www.atlantis-press.com/proceedings/icast-es-25/126020510)) | BM25 probe plus query features. Binary SVM. | Optionally adds dense results. | Recall and latency. |
| MoR ([Kalra et al., 2025](https://aclanthology.org/2025.emnlp-main.601/)) | Query/corpus and result signals. Retriever weights. | Prunes or fuses retriever outputs. | Ranking and equivalent retriever use. |
| S2G-RAG ([Li et al., 2026](https://aclanthology.org/2026.acl-long.1185/)) | Judges supplied evidence and gaps. | Gap queries and sentence extraction under a turn cap. | QA, title coverage and time. |
| BCAS ([McCleary and Ghawaly, 2026](https://aclanthology.org/2026.lrec-1.808/)) | Agent policy with exposed tool and token budgets. | Iterative searches under limits. | Answer accuracy, searches and tokens. |
| Present study | Query-only RR@5 estimate for three fixed actions. | Separate gate, packing and bounded complementary search. | Initial rank, supplied-span coverage and backend attempts. |

Published systems are conceptual comparators. Evidence locators are in the [verified literature inventory](../phase-6b/verified-paper-inventory.csv).
