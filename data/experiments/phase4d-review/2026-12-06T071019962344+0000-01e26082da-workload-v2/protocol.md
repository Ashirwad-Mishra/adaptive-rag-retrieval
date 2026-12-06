# Future human evidence-sufficiency review

Use review-packets.jsonl and the blank CSV. Record the same question version and context ID.
Review just the question and passages supplied. Identify every essential requirement. Record
sufficient, insufficient, partially_sufficient or uncertain. Cite only supplied evidence IDs.
Explain what is missing, unresolved or contradictory. Record reviewer pseudonym, UTC timestamp
and active minutes. Do not answer from external sources. Keep annotation errors separate from
uncertainty. Obtain independent judgments and adjudicate disagreements when resources permit.

The reviewer packets omit strategy, automatic scores of annotation coverage, and sampling stratum.
The ordered passages define a semantic review unit. Identical ordered question-version/ID
sequences are reviewed once, with variant payload checksums retained in the separate audit pool.
The sampling file records a representative uniform draw and independent stratified supplemental
draws favoring disagreements, unresolved evidence and joint evidence. Overlap is deduplicated.
The union inclusion probability is recorded for each selected item. Leave machine coverage,
absence of annotated support, and eventual human semantic labels as separate variables.
No human judgments are populated. Copy the blank form to a separate workspace before completing it.

This packet supersedes the initial workload for annotation use. It preserves the sealed parent retrieval run and adds an independent uniform joint-evidence draw. The probability combines the initial uniform draw, the initial applicable stratum draw, and the joint evidence draw when eligible. Review a shared context ID only once across packets.
