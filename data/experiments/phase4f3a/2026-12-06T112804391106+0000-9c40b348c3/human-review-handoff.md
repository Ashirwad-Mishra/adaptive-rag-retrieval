# Consolidated human review

Use the [benchmark candidate review](../../../benchmarks/academic-multidomain-v1/annotation/single-review-v1/review.html) for question wording and source evidence.
Use the [sealed 39-context workload](../../phase4d-review/2026-12-06T071019962344+0000-01e26082da-workload-v2/review-packets.jsonl) and
[Phase 4F.2 import instructions](../../phase4f2/2026-12-06T081442811111+0000-c03d528b43/human-review-handoff.md) for semantic sufficiency.
Use the [21 Dense cases](../../phase4f2/2026-12-06T081442811111+0000-c03d528b43/dense-verification-packets.jsonl) for targeted source checks.

The join manifest maps 250 exact question versions and source fragments. Exact source checks can be carried forward when
document, page, offsets and text match. Verifying a source fragment does not settle a different context or a future answer.
Semantic sufficiency is keyed by exact supplied context. Future generated-answer judgment binds question version,
supplied payload hash, answer key, judge identity and provenance. Keep original candidate review, semantic context review,
and generated-answer correctness in their separate records. Label model-assisted judgments separately from genuine human judgments.
No answer or human judgment has been fabricated or imported.
