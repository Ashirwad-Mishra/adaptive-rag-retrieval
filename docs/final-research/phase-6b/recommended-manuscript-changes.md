# Recommended manuscript changes

Phase 6A is preserved. The following edits are prepared for a later author-approved revision only.

| Location | Proposed revision | Keep or verify |
| --- | --- | --- |
| Introduction, last paragraph | Use the [revised contribution statements](revised-contributions.md). Describe the routing target, architectural composition and matched evaluation separately. | Keep all four original questions and the accepted title and author block. |
| Related Work | Replace existing paragraphs with the [compact draft](revised-related-work.md), or retain it as three short paragraphs with the gap statement at the end. | Cite RetrievalRouter and LTRR together when contrasting per-action outcomes with hard labels. |
| Research gap | Insert the [revised gap paragraph](revised-research-gap.md). | Avoid language that implies absence of prior routing, corrective search or cost evaluation. |
| Framework comparison | Use the four-column form and core rows in [the comparison table](competing-frameworks-comparison.md). Remove redundant prose around it. If the venue page limit precludes a table, keep the same distinctions in the prose. | Keep per-paper numerical findings in the review report. The manuscript should not imply head-to-head gains on this benchmark. |
| Routing Methods | Attribute richer-than-hard-label routing to prior art, then state the exact RR@5 target, three actions, and query-only inference. Keep the fully listed 23 features and grouping/standardization details from Phase 6A. | Other methods' target metrics cannot be substituted for the frozen metrics. |
| Evidence, cost and results | Cite S2G-RAG, CRAG and BCAS alongside the policy description. Preserve the 44-query denominator, raw search boundaries and the actual call difference. | State that both expansion variants expanded all 44 eligible cases and that 50% refers to mean total backend attempts relative to unconditional expansion. Do not call it selective or semantic sufficiency detection. |
| Semantic limitations and threats | Anchor structural versus semantic outcomes with ALCE, Sufficient Context, OpenScholar and JudgeBench. Keep the zero accepted judgments and the independently traced validator issue. | A result on JudgeBench or another group's sufficiency benchmark does not validate our pipeline. |
| Bibliography | Import [the 28-entry bibliography](references-expanded.bib) after author verification. Leave methods and bibliography title/author/year/venue controls in place. | Use the published versions where verified. Keep RAGRouter-Bench marked as an arXiv preprint. |
| Camera-ready | Recompile with the confirmed LNNS kit and count final pages. | The current Phase 6A proof is 11 pages. Conference template verification, editor approval, and author approval requirements remain. |

## Suggested citation placement beyond the compact subsection

Use only citations tied to an explicit sentence. Move existing foundation citations out of the compact literature block when appropriate.

| Manuscript location | Foundational records retained |
| --- | --- |
| Embedding and indexing | `sbert` for sentence embeddings, while the exact MiniLM model remains supported by the frozen index manifest |
| Context packing | `fid` for multi-passage reading and `lost` for context position effects |
| Retrieval necessity and iterations | `retrievalqa` for when to retrieve, `ircot` for reasoning-guided iterations, `flare` for generation-time retrieval |
| Evidence and answer evaluation | `squad` for unanswerable reading comprehension and `ragas` for separated automated RAG dimensions |

No implementation code, frozen tables or Phase 6A manuscript files need to change as part of this literature-only phase.
