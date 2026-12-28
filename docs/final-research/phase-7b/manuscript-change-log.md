# Phase 7B changes and omissions

The recovery inspection found no Phase 7B directory or intermediate build to reuse. The last completed work was inspection of the supplied template and supporting documents. This edit resumed from the sealed Phase 7 source. Phase 7 remains the full 17-page version.

| Area | Refinement |
| --- | --- |
| Introduction and related work | Shortened the motivation and comparison prose. Kept contribution bullets, all four questions verbatim, the closest competing systems and their evidentiary distinction. |
| Architecture | Kept the diagram and all eight editable equations verbatim. Condensed pipeline descriptions and rendered the unchanged query feature set in prose. Preserved fit-only scaling, training design and tie rules, evidence coverage, the bounded ladder and generation checks. |
| Methodology | Shortened the validated implementation history, freeze explanation and timing/analysis descriptions. Kept the core configurations, train/validation/test counts, alpha selection, archived hardware caveats and the unresolved 110/45 versus 100/35 discrepancy. |
| Results | Retained all eight tables verbatim, including the configuration table and seven numeric result tables. Removed prose restatements of numerical cells and a few exploratory observations listed below. The holdout, paired intervals and p-values, ablation and pilot scopes are unchanged. |
| Discussion | Merged the former conclusion into the RQ discussion and threats section. Kept the score-versus-cost trade-off, corpus and annotation limitations, semantic limits and future validation requirements. |
| Layout | Retained unmodified Springer class and style files, and aligned the page origin with the venue Word sample. Page count was already 14 before translation. No size or spacing reduction was applied. |

## Details moved out of the shorter proof

- Historical corrected replay’s three ancillary routing-accuracy figures (all, any-hit, unique-best), the 183-query independent development ranking figures, and the retrieval-aware versus query-only developmental Ridge figures and calls. The historical baseline table, development validation MRR and frozen same-family ablation remain.
- Some illustrative explanations already covered by tables, including exact scaling latency endpoints in prose, the p95-versus-median explanation, and the detailed distinction between nominal bootstrap intervals and the sign-flip null. The table entries, methods and conclusions are preserved.
- The expanded narrative for corpus share permissions, per-source provenance, archived manifests and later-work motivation. The retained text still identifies licensed redistribution, the local archive, the lack of independent validation and the limits of pilot sharing.
- The repeated statement that the offline packer replay supplies no answer-quality evidence, and the duplicate strict-policy example in Ablation Studies. The controlled packing comparison and operational strict-policy case remain in their respective sections.

The fuller prose and quantitative details stay in the [17-page Phase 7 proof](../phase-7/manuscript.pdf) and its [source](../phase-7/manuscript.tex). The original model, experiment and benchmark artifacts were preserved.

