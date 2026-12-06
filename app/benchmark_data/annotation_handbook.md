# Human annotation handbook and release policy

This workspace covers the 250 existing research questions. The evidence, reference answers, proposed labels, construction rationale, and A050 proposal originated in draft construction. Human judgments start empty and are recorded only through submitted CSV files.

## Independent review

1. Take Reviewer A or Reviewer B for a question. Use your own stable pseudonym. A person can fill either slot on different questions but must never fill both slots on one version of a question.
2. Start with review-blind.html or calibration-blind.html. Read the question, draft answer, essential facts, and quoted passages. Open the original PDF at the supplied page when a quotation has an extraction warning, a condition is ambiguous, or a table/figure may change the interpretation.
3. Record your own category, difficulty ratings, answerability, and provisional verdict before opening the reference packet. The reference packet shows original AI-assisted labels and construction notes. Compare your independently chosen category with the proposal to complete category_correctness. It does not display another reviewer's judgments.
4. Make a separate copy of the assigned CSV and keep its identifiers unchanged. Fill the human columns only for completed rows. Use the exact labels documented below and save as UTF-8 CSV. Leave any unreviewed row empty apart from prefilled fields. Human records stay local. Do not exchange completed CSVs with your other reviewer during independent work.

## Operational criteria

| Field | Record |
| --- | --- |
| Question validity and clarity | Is there one identifiable information need, with technically meaningful wording and sufficient scope? Treat false assumptions explicitly. |
| Reference-answer correctness | Is every essential fact correct, including quantities, units, baselines, and qualifications? For partial cases, assess the supported answer separately and check that it does not supply the missing part. |
| Evidence relevance | Does each cited item bear on at least one requested fact? A topical passage with no claim support is insufficient. |
| Evidence sufficiency | Can a reader answer from at least one entire group without inventing an intermediate premise or combining fragments from incompatible settings? |
| Evidence necessity | In a joint group, does removing any item leave an essential part unsupported? A one-item group may be necessary within that group even when a different group also suffices. |
| Alternative evidence validity | Does each proposed alternative cover the complete answer independently? Use na where only one group is proposed. |
| Category correctness | Select the best category independently, then record whether the draft category agrees with it. |
| Answerability | Use fully_answerable, partially_answerable, unanswerable, or uncertain. A source-supported correction to a false premise can be fully answerable. Absence searches alone cannot establish definitive corpus-wide absence. |
| Final recommendation | Use approve, revise, reject, or uncertain. Explain every non-approval recommendation. |

Allowed validity and evidence flags are yes, no, uncertain, and na. Use na only where a field does not apply. A genuinely unanswerable candidate has no required reference answer or sufficient gold group. A partially answerable candidate still requires correct, sufficient evidence for the supported portion. Optional evidence_refs takes semicolon-separated exact evidence or group IDs from the packet. For any referenced problem, explain the defect in comments.

Categories use definition for the meaning or boundary of a term; factual for a reported observation; conceptual for what a design represents or contributes; causal for how a condition produces an effect; comparative for a common-attribute contrast; procedural for operations or steps; and multi_hop for combining independently required evidence. Independent aggregation, dependent reasoning, and cross-document synthesis describe the reasoning relation separately from the category. Check whether another passage independently answers a claimed multi-item question.

| Rating | Retrieval difficulty | Reasoning difficulty | Evidence complexity |
| --- | --- | --- | --- |
| 1 | A distinctive cue points to prominent support. | Identify a direct fact, term or result. | One passage suffices in each alternative group. |
| 2 | The wording paraphrases the source, needs precise conditions, or uses a less prominent section. | Explain a mechanism, compare alternatives, or combine a small set of independent facts. | Two or more jointly necessary units within one source. |
| 3 | Weak anchors, multiple sources, or a corpus-wide absence search complicate the task. | Use evidence together to constrain the conclusion or reconcile qualifications. | Jointly necessary support spans multiple papers. |

Use numeric values 1, 2, or 3, or uncertain. Evidence complexity can be na for a candidate with no answerable portion. Assess a partial answer using only its supported portion for evidence complexity. Judge expected difficulty without running retrieval. Record reviewer_role as human_reviewer, reviewed_at as an ISO 8601 timestamp with time-zone offset, and elapsed review duration in positive minutes.

## Calibration

Open the blinded calibration packet and use the calibration CSV for your assigned slot. The 20 questions are existing drafts selected reproducibly across all five domains without retrieval outcomes. Discuss disagreements after both reviewers submit independent judgments. Write rubric changes and examples into the review protocol before broader review. Leave already imported calibration rows untouched in a later all-candidates CSV for the same slot and version. Calibration questions that influence benchmark or model design cannot serve as untouched test examples. The feasibility report also probes excluding their entire connected components from untouched test.

## Adjudication and eligibility

The adjudicator uses a distinct human pseudonym with adjudicator_role human_adjudicator, an offset-aware adjudicated_at timestamp, the decision, authorization set to authorize, and a substantive rationale. Use the current template so any supersedes field points to the latest decision. The allowed decisions are approve, revision_required, authorize_revision, reject, and unresolved. Agreeing advice from two reviewers is tracked separately from final approval. The third person makes the explicit final decision.

A fully answerable or partial candidate can enter an approved export only after two independent human reviewers approve the exact version and affirm the question, reference answer, category, and applicable evidence checks. An unanswerable candidate requires two matching human answerability judgments and explicit adjudication, with an evidence-search rationale recorded in the adjudication record. Optional or inapplicable fields cannot be used to waive a required positive judgment. Rejected and unresolved candidates are excluded. Human approval and evidence validity, irrespective of retrieval performance, govern membership.

An authorized revision remains a draft until two reviewers assess its new version. Use authorize_revision with a .json filename beside the adjudication CSV. Permitted JSON keys are question, reference_answer, gold_evidence_groups, source_document_ids, category, difficulty, answerability, essential_facts, reasoning_type, difficulty_axes, and partial. Unmentioned parts retain their current values, except unsupported context is dropped when a candidate becomes fully answerable. Supply new essential_facts when changing a non-null answer. Gold groups use the existing group_id and items fields, with evidence_id, document_id, page_number, chunk_id, start, end, and exact quote for each item. Use the immutable benchmark's normalized offsets. A partial revision uses the compatibility projection unanswerable, null full answer and no full-answer gold. Its partial object carries supported_portion, missing_portion, supported_facts, and groups of supporting evidence. Empty partial removes that support. The tool verifies changed evidence against the corpus and recomputes offset and tokenizer notes.

A050 has a separate pending correction to explain that hash cost is linear in encoded message length. To adopt it, submit an authorized revision with correction_action adopt, the proposed answer, and essential facts. To keep the current answer, use correction_action decline and document why. The immutable source candidate remains as released. A pending proposal cannot approve or change itself.

Exported approved versions contain only candidates with explicit current-version approval. They retain essential facts and sufficient evidence groups. Partial answers and genuine absence cases stay identified for separate evaluation. No split is assigned. An approved export with no eligible candidates is not created.

## Workload

The current queue starts at 250 unreviewed candidates and 500 independent first-pass judgments. At 8–15 minutes per judgment, budget 67–125 person-hours for first-pass review. If 20–40% of items need 10–20 minutes of adjudication each, allow another 8–33 hours. Revision review can increase the total. The initial counts reflect actual imported judgments; planning ranges are estimates.
