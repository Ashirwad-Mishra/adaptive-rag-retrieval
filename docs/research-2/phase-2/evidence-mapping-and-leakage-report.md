# Evidence mapping and leakage

## Mapping

QASPER resolves unique exact paragraph or abstract text first, then unique NFC and whitespace-normalized text within the same paper. Figure/table markers are outside the textual retrieval scope. Repeated matching text is ambiguous and is not assigned to an arbitrary unit. The [per-reference exception ledger](../../../data/research-2/phase-2/qasper-mapping-exceptions-v1.jsonl) records annotation IDs, masks, reason codes and partially mapped IDs without repeating the raw evidence text.

| QASPER issue or outcome | Train | Dev | Test |
|---|---:|---:|---:|
| Float evidence occurrences | 386 | 253 | 459 |
| Unmapped text occurrences | 147 | 129 | 222 |
| Ambiguous text occurrences | 6 | 12 | 11 |
| Non-unanswerable references with no evidence | 86 | 49 | 78 |
| References with one or more exceptions | 491 | 318 | 582 |
| Answerable or mixed questions without a complete mapped group | 467 | 147 | 147 |

Issues can share a reference. Affected questions can still have a different complete reference group. Future evaluation must predeclare the text-eligible denominator and report its exclusions. MuSiQue-Ans train and dev had zero mapping discrepancies between marked supporting paragraphs and decomposition indices. Public test omits both sources of labels.

## Leakage

There were zero duplicated question IDs within or between splits. Normalized-question duplicate excess within train/dev/test was 158 / 67 / 108 for QASPER and 45 / 7 / 16 for MuSiQue-Ans. The audit lowercases and compares Unicode word-token sequences. A repeated generic question across papers is a flag requiring context, and exact text overlap alone does not prove leakage.

| Benchmark and partitions | Shared normalized question keys | Shared paper IDs or source-title proxies | Shared normalized paragraph texts |
|---|---:|---:|---:|
| QASPER train/dev | 67 | 0 | 36 |
| QASPER train/test | 72 | 0 | 45 |
| QASPER dev/test | 52 | 0 | 17 |
| MuSiQue-Ans train/dev | 0 | 4,262 | 3,696 |
| MuSiQue-Ans train/test | 0 | 4,896 | 4,441 |
| MuSiQue-Ans dev/test | 2 | 6,054 | 6,924 |

With the conservative all-candidate title-or-paragraph rule, 18,904 of 19,938 MuSiQue train rows overlap official dev candidates. The same rule flags 18,876 train rows and 2,414 dev rows against test candidates, before any separate lineage check. These are directional overlap diagnostics, not approved training or evaluation cohorts. Official MuSiQue test has no decomposition. The author-supplied dev/test seed list is retained for separate screening, and exact comparison across different ID namespaces cannot establish lineage isolation. A normalized hop-question text screen against 6,371 author seed IDs flagged 1,312 dev rows and zero train rows. This screen is sensitive to rewording and cannot identify which seed belongs to official test. Title proxies can conflate articles or miss aliases, so absence of a flag is not proof of independence.

QASPER is ready for document-conditioned development. Strict MuSiQue confirmatory replication remains gated on a predeclared labelled reserve and source-document and lineage separation. Use official dev labels for a named reserve only after verifying the separation, or report a labelled diagnostic with its independence limitations. No split was reassigned, filtered into a final cohort or used for model selection. [Full audit counts](../../../data/research-2/phase-2/statistics-v1.json) · [Seed-list diagnostic](../../../data/research-2/phase-2/archive-and-lineage-verification-v1.json)
