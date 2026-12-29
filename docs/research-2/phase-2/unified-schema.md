# Unified benchmark schema v1

The [dataset adapter](../../../app/research2_benchmarks/datasets.py) streams official MuSiQue-Ans JSONL rows and reads one QASPER partition JSON member at a time. It leaves the original releases intact and materializes records on demand.

| Field or type | Meaning |
|---|---|
| `Record.id`, `dataset`, `partition`, `query` | Dataset-namespaced source question ID, dataset, original split, exact question |
| `Provenance` | Archive filename, archive member and original question ID. Resolve release and byte provenance via the [manifest](benchmark-release-v1.json) |
| `Unit.id`, `document_id`, `text` | Stable unit ID, stable document ID or title proxy and source text |
| `Record.references` | Reference ID, answer type and source answer values, mapped unit IDs, source evidence count and mapping reasons |
| `Record.answerability` | Answerable, unanswerable, mixed, or unknown |
| `Record.evidence_groups` | Distinct complete, nonempty mapped reference groups under the text scope |
| `Record.hops` | Original decomposition identifier, question, answer and support index where released |

QASPER uses source paper IDs and explicit abstract or section/paragraph positions for units. For extractive QASPER references, multiple answer values are source spans inside a single reference, not alternative reference groups. For MuSiQue, answer values are canonical answer and aliases, paragraph unit IDs use question ID plus source paragraph index, and source-document proxies hash normalized titles. Raw titles, captions, grader metadata and extra provenance remain in the original releases. The unit granularity is a published paragraph or abstract, with no invented labels or additional chunking.

A complete group is a conjunction of its members, and a record is covered if **any** complete group is contained in the supplied unit IDs. Partial mappings remain auditable but do not qualify as sufficient groups. An empty or unavailable set yields undefined coverage. These are benchmark evidence conditions and cannot establish semantic sufficiency or answer quality.

Retrieval receives a separate `Request` containing only query ID, query text, scope and candidate units. Gold answers, evidence flags and decomposition remain evaluator-side. The Phase 2 construction path rejects any non-train record, including member papers supplied for a training corpus.
