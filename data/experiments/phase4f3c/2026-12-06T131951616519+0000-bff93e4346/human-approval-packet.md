# Consolidated content and human-review packet

Phase 4F.3C has a two-question shortfall. The eight screened versions below are a local provisional set.

## Content clearance

Confirm that the exact draft questions and all attributed excerpts may be provided to Groq. Review highlighted references, examples and publisher exclusions against the source PDFs. Keep any unresolved item blocked.

| Stratum | Partition | Question ID suffix |
| --- | --- | --- |
| cross_document | train | 183a377135aa |
| cross_document | validation | b13918e1e72e |
| within_document_multi_passage | train | 0d1fb2aca067 |
| within_document_multi_passage | train | 2db8ed39ffad |
| initial_coverage_failure | validation | be4ce8d31395 |
| initial_coverage_failure | validation | 7ab30e0d3b84 |
| straightforward_answerable | validation | 21b5f62a8236 |
| straightforward_answerable | train | 9d59b23cf796 |

[Exact questions, 101 bound passages, sources, flags and blocked candidates](local-clearance-and-attribution.json)

All 17 remaining provisional unanswerable candidates were checked to their first blocker. The packet records the exact source, page, offsets and hash of each first blocker. Any newly documented permission must be followed by screening the rest of that candidate's contexts.

## Semantic review

The pilot contributes [actual system outputs and cited evidence](../../phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/human-review-packet.md) and [deduplicated assessment and answer units with job mappings](semantic-review-units.json). Keep answer and assessment judgments separate and leave decision fields blank until a human reviews them.

- Answer judgments cover correctness, claim-level citation entailment, completeness and appropriate abstention.
- Assessment judgments cover contextual sufficiency, rationale support and false sufficient or false insufficient decisions.
- Escalation review compares exact pre/post context sufficiency. Report additional retrieval, assessment, tokens, active latency and quota wait separately.

Deduplicate future units only by exact question version, exact response including status, ordered cited IDs and exact relevant supplied context. Keep all original system-job mappings.

## Execution authorization

After exact rights and question-sharing confirmation, a no-dispatch token admission check, and filling and sealing both missing question slots, the full ten-question experiment requires one execution authorization. This draft does not activate any job.
