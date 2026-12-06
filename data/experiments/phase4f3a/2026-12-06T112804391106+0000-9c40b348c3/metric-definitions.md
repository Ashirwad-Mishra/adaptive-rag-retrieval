# Prepared evaluation metrics

## Deterministic artifact checks

Count answer, abstention and generation-error statuses separately. Citation validity is the fraction of returned reference tokens that are supplied evidence IDs. Syntactic citation completeness is the fraction of parseable claims with a nonempty evidence-ID list. Invalid submitted IDs are retained in the deterministic audit even when strict parsing rejects the response. Malformed output and zero citation denominators remain explicit. Neither deterministic check determines whether cited passages support a claim.

## Semantic judgments

Bind judgments to the exact answer judgment key, question version and context payload SHA-256. Store the judge ID and its source type. Model-assisted judgments use a distinctly identified model and prompt revision. Genuine human judgments use the reviewer's stable identity and source review record. The software can process synthetic fixtures for tests only. Aggregate by judge and provenance and keep the denominators visible.

- Answer correctness is the judge's explicit outcome for a supplied substantive answer.
- Reference-answer completeness counts verified supported reference facts over applicable reference facts.
- Citation entailment counts entailed claims over decided claim judgments. Report uncertain claims separately.
- Semantic citation completeness counts claims with sufficient entailing supplied evidence over all substantive claims.
- Unsupported and contradicted claims have separate counts.
- Abstention accuracy requires a separately supplied answerability judgment. Technical generation errors do not count as abstentions.
- Answerable coverage is the proportion of judged answerable cases receiving a substantive response.
- Selective accuracy is correctness among substantive responses with a correctness judgment.

An empty denominator produces null. Collect the same rubric per comparable system. No semantic scores are present in this preparation.
