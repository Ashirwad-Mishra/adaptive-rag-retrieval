# Evidence recovery diagnosis

The outcome-blind training selection cohort contains 96 questions from 96 distinct papers, separate from 48 initializer papers. Sixty-nine have a fully mapped textual support group and form the evidence denominator. Of the other 27, 10 were unanswerable and 17 had an answerable annotation without a complete mapped group. Undefined grades are excluded from evidence metrics and remain in resource denominators. Mapping and scope losses are not backend errors.

## Original Phase 1 envelope

| Diagnostic at 512 packed tokens and at most 25 cumulative returned rows | Questions |
|---|---:|
| Complete evidence already packed by the probe | 17/69 |
| No complete group ranked by the initial probe | 47/69 |
| Complete group ranked by the probe but not packed | 5/69 |
| At least one matched action ranks a complete group | 49/69 |
| Missing a complete group even in the union of all permitted returned rankings | 20/69 |
| At least one matched action packs a complete group | 25/69 |
| A ranked complete group exists but no matched action packs one | 24/69 |
| Of that gap, even the smallest ranked sufficient group cannot itself fit | 2/24 |
| Of that gap, a sufficient group would fit in isolation | 22/24 |
| Of that gap, switching only the context ceiling to 640 recovers coverage | 5/24 |

This identifies two distinct bottlenecks. Some gold evidence never enters the permitted ranked lists, while most observed rank-to-pack misses leave a group that could fit if high-ranked distractors did not consume the cap. Increasing the cap alone recovers only part of the latter. These are evidence-budget diagnostics, not proof that a different packer could reliably identify the correct group without gold.

The four-arm offline block oracle spent from the same optional quota of 50 starts per 100 arrivals, prorated to each 48-query selection stream. Under the original envelope its mean coverage was **36.11%**, compared with **24.66%** for the probe/Fixed BM25, **30.28%** for Fixed Dense and **28.68%** for scheduled Fixed Hybrid. The matched frozen controller at this cap achieved **26.01%**. Thus the attainable original-envelope gain was 11.44 points over the probe and about 10.10 over the matched frozen controller. The oracle has hindsight and the matched action family cannot choose direct Dense or direct Hybrid, so it is a ceiling for the matched arms only.

Action-specific opportunities were sparse. Expanding BM25 at depth 15 rescued two mapped questions, Complement rescued three, and bounded Hybrid rescued seven while damaging two otherwise covered inputs, each relative to the probe at 512 tokens. Opportunities overlap across arms and cannot be added. No forced selection quota was used. The final-envelope strategy distribution and the conditional gap to an available action or the budgeted oracle are separate in the strategy-regret table.

The matched live validation performed six independent repetitions per original action on six training papers. All **42/42** agreed with the replay ranking, packed IDs and token counts, backend starts and returned rows. This verifies action reconstruction on the sample. It does not identify live latency in the replay. Measured backend and small matched-live durations are included in the diagnostic receipt; policy-level costs in the main result are counts and tokens. [Evidence diagnostic data](../../../data/research-2/phase-4/evidence-diagnostics.json) · [Strategy-specific regret](../../../data/research-2/phase-4/strategy-regret.csv)
