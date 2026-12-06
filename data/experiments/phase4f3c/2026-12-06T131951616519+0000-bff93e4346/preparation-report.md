# Phase 4F.3C diagnostic preparation

**Eight questions and 64 matched jobs are provisionally frozen. The full ten-question run is blocked. No provider requests were made.**

| Stratum | Target | Provisionally screened |
| --- | ---: | ---: |
| Straightforward answerable | 2 | 2 |
| Answerable with initial retrieval coverage failure | 2 | 2 |
| Within-document multi-passage | 2 | 2 |
| Cross-document reasoning | 2 | 2 |
| Provisionally unanswerable | 2 | 0 |

The eight versions are split evenly between exploratory training and validation. All 17 remaining provisionally unanswerable candidates had a blocked span under the unchanged retrieval policy. Sixteen first blockers have unverified redistribution rights. One contains an example requiring separate rights clearance. The consolidated packet lists the first blocker per candidate, including source and passage hash. A rights decision on the first blocker would still require screening later contexts for that candidate.

Selection used archived top-five span coverage and predefined draft answerability. The sample deliberately conditions on evidence strata and licensing. It is not a representative benchmark sample and cannot establish general model performance. Neither completed pilot question was reused.

## Completed pilot

The answerable question had six answers and two abstentions. All eight systems abstained on the provisionally unanswerable question. The run used 10 Dense and 16 BM25 backend calls, 25 provider attempts, 74,399 input tokens and 4,533 completion tokens. There were four final-context groups shared across multiple systems. Both escalation variants remained insufficient across all three assessment rounds on the second question and abstained. On the identical final context, strict abstention avoided one generation. That generation used 5,075 tokens, and the observed net difference was 5,092 tokens, including variance between independently sampled assessments. No semantic judgments were supplied.

There were 17 backend fingerprints across 25 provider responses. Median per-job elapsed time was 39.17 s, with 37.78 s median quota wait. Median elapsed time after subtracting per-job pacing was 0.978 s. Median retrieval was 37.91 ms and median provider HTTP time was 898.97 ms. Local preparation, response parsing and checkpoint overhead cannot be separated in the pilot record. The execution manifest specifies separate instrumentation for the diagnostic run.

## Resource and review gates

Scaling the pilot point estimate to 80 jobs gives 125 first attempts and 394,660 tokens. The phase limits are 150 first attempts, 15 explicit safe contingency attempts, 165 attempts combined and ₹0. The draft 64-job schedule has six planning batches. Daily quota headroom remains unknown. Twenty-four possible request variants exceed the conservative 8,000-token minute-window threshold and require an admission check without trimming contexts. Planning estimates are not provider token counts.

The human packet includes 13 deduplicated pilot answer or abstention units and seven assessment units. Human decisions remain blank. The draft execution order freezes 64 matched jobs in balanced seeded waves. The 80-job schedule can be sealed only after both missing questions pass content screening. The draft cannot dispatch.

All 192 isolated tests passed, including seven new regressions for strata, balancing, deduplication and resumability. Previous run seals and protected inventories verified.

[Execution manifest](execution-manifest.json) · [Consolidated human approval packet](human-approval-packet.md)
