# Response to reviewers — ICICC 2027, paper 775

**Author-review draft for the 12-page citation-order proof**

Dear Programme Committee and Reviewers,

Thank you for identifying where the manuscript needed stronger evidence and clearer reporting. We revised the paper to separate the historical experiment, development comparisons, frozen held-out results, and training-only operational pilot. Below we explain what the revised manuscript establishes and which requests remain open. The concerns are paraphrased in the order of the original review notice, pages 3–4. Section and table references below point to the refined proof. [Original review notice](../publication-requirements/acceptance_letter.pdf)

## Reviewer 1

### 1. Distinction from adaptive and iterative retrieval — addressed in the text

**Concern.** Clarify how the proposed pipeline differs from RAGRouter-Bench and other query-aware or iterative retrieval systems, and justify combining routing with a separate evidence-guided stage.

**Response.** Sections 2.2 and 2.3 distinguish workflow routing, utility-based backend choice, and post-retrieval correction and assessment. Section 2.4 introduces evidence construction and evaluation. We frame the contribution as a controlled evaluation of query-only RR@5 prediction across three fixed actions, followed by a separate bounded search policy. The cited literature credits each of RetrievalRouter, LTRR, LiteGator, MoR, S2G-RAG and BCAS for its specific contribution. Sections 4 and 6 show how we measure these two stages separately.

**Evidence and remaining limitation.** Frozen comparisons isolate initial backend choice and compare local follow-up policies. The cited published systems were not implemented as baselines, and the results establish neither priority nor superiority over them. [Frozen retrieval comparison](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv) · [Frozen escalation comparison](../../../data/experiments/final-research/phase2-20261227/escalation.csv) · [Literature comparison](../phase-6c/comparative-framework-table.md)

### 2. Training targets, ties, score orientation, tree depth and overfitting — partially addressed

**Concern.** Explain how an optimal strategy is defined, how ties and retrieval scores are handled, why the original tree has depth three, and whether alternative models and cross-validation mitigate overfitting.

**Response.** Section 4.2 defines the three independent RR@5 targets, numerical tie rule and preferred-action sets. Quality retains all misses while routing accuracy and regret exclude them. The reproduced historical tree uses a shared extraction path with negative dense distance and native BM25 score orientation. Sections 4.2 and 5.3 explain the five grouped development folds, fit-only scaling and selection of Ridge alpha 10. Table 2 includes the reproduced original tree, query-only tree, and query- and retrieval-aware Ridge variants.

**Evidence and remaining limitation.** The archived tree uses depth three and seed 13. We could not verify a historical depth-selection study. Grouped internal validation and a later frozen test address part of the overfitting concern. Source documents can still recur across splits, and external generalization remains unmeasured. [Model descriptors](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/model-descriptors.json) · [Fold assignments](../../../data/experiments/phase4e/2026-12-06T072703701791+0000-b3971935c9/cross-validation-folds.json) · [Frozen protocol](../phase-1/experimental-protocol.md)

### 3. Corpus scale, benchmark provenance and the historical hybrid advantage — partially addressed

**Concern.** Expand the study beyond the reported 10 papers and 2,207 chunks and the reported 110 questions with 45 reserved for testing. Use independently prepared questions and explain why historical hybrid outperformed adaptive retrieval.

**Response.** Section 5.1 reports the expanded 50-paper corpus, 6,999 chunks and 250 AI-assisted draft questions. Section 6.3 and Table 7 report the matched 10/25/50-paper conditions. Section 6.1 and Table 5 retain historical hybrid Recall@5 and MRR@5 of 0.7714 and 0.6262, compared with adaptive 0.6857 and 0.5819. The frozen retrieval comparison distinguishes observed ranking gains from costs and complete evidence coverage. It neither excludes the historical hybrid advantage nor treats the new paired contrasts as superiority.

**Benchmark-count discrepancy.** We verified the archived 100-question experiment with 65 training and 35 test questions. The original review and a local Springer manuscript copy describe 110 questions and 45 test questions, while the local copy prints the same retrieval values as the 35-question archive. We could not verify a separate 45-question run or authenticate the exact file uploaded for the original submission. The revised manuscript attributes the historical values to the verified 35-question archive. The reason for the discrepancy remains unresolved.

**Evidence and remaining limitation.** The enlarged corpus broadens coverage within one academic collection. Independent question and evidence preparation and external-corpus validation were unavailable. [Historical artifact inspection](../phase-6a/evidence-notes.md) · [Verified archive](../../../data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md) · [Frozen sample audit](../../../data/experiments/final-research/phase2-20261227/benchmark-quality-audit.json) · [Scaling archive](../../../data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/)

### 4. Quantitative evidence-sufficiency and escalation evaluation — partially addressed

**Concern.** Report independently labelled sufficiency precision, recall, F1 and false escalation, and test whether expansion improves evidence and answers.

**Response.** Section 6.2 and Table 6 report complete annotated coverage rising from 0.5909 to 0.7045 for both lexical-guided and unconditional expansion on 44 eligible held-out queries. Both expanded all 44 cases. Mean total backend calls were 2.0000 and 4.0000, respectively. The lexical versus no-escalation coverage test reports a nominal 95% component-bootstrap interval of [0.0256, 0.1962] and the prespecified two-sided sign-flip \(p=0.0619\). Sections 6.2 and 7 distinguish the cost of bounded expansion from semantic sufficiency detection.

**Evidence and remaining limitation.** Complete span coverage can increase without a better answer. The Groq pilot is operational and the frozen Qwen3 judge accepted no judgments. Precision, recall, F1, false-escalation rate, answer quality and abstention accuracy remain unmeasured. [Frozen policy rows](../../../data/experiments/final-research/phase2-20261227/escalation.csv) · [Paired statistics](../../../data/experiments/final-research/phase2-20261227/paired-statistics.csv) · [Qwen3 publication summary](../../../data/experiments/final-research/phase3-pilot-qwen3-4b/publication-summary.json)

### 5. Reproducibility and end-to-end efficiency — partially addressed

**Concern.** Specify retrieval and generator settings, explain the scope of the 46.94 ms claim, compare costs against static hybrid and test robustness.

**Response.** Section 5 and Table 1 report the historical timing scope, chunk settings, MiniLM model, search depths, fusion, platform, provider model, prompts and caps. The 46.94 ms figure is historical selected-search latency and excludes assessment and generation. The frozen study separately reports matched initial retrieval wall time and actual backend attempts. Section 6.4 and Table 8 compare eight systems including fixed hybrid on two training questions, with tokens, calls and pacing-inclusive times.

**Evidence and remaining limitation.** The nested scaling comparison reuses subsamples of one collection. The small live pilot, provisional negative label, provider pacing and varying fingerprints limit end-to-end generalization. Exact historical wall time and a cross-corpus robustness claim remain unsupported. [Frozen configuration and results](../../../data/experiments/final-research/phase2-20261227/consolidated-results.json) · [Pilot summary](../../../data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/summary.md)

## Reviewer 2

### 1. Enumerate the main contributions — addressed in the text

**Concern.** Summarize the main contributions as bullets in the Introduction.

**Response.** Section 1 opens with three bullets on the query-only router, the evidence-guided pipeline and the matched evaluation. **Evidence and limitation.** The frozen tables and pilot substantiate the stated scope. The bullets make no priority, superiority or semantic-accuracy claim. [Phase 6C claim audit](../phase-6c/quantitative-claim-audit.md)

### 2. Replace low-resolution figures — addressed in the working proof

**Concern.** Use clear, high-resolution figures.

**Response.** Figure 1 in Section 4 uses a redrawn vector diagram with editable source. The package retains the vector charts for held-out retrieval, escalation and scaling. Results already conveyed by tables are not repeated as plots in the working proof. **Evidence and limitation.** The compiled proof was checked at normal scale. Production accessibility and alt-text approval remain with the authors and volume editor. [Figure sources](figures/) · [Figure descriptions](figure-alt-text.md)

### 3. Evaluate against existing models — partially addressed

**Concern.** Compare against existing models to validate the proposal.

**Response.** Section 6.1 and Table 2 compare dense, BM25, hybrid, the reproduced retrieval-aware tree, query-only tree, query-only Ridge, cost-aware routing and retrieval-aware Ridge. The RR oracle is diagnostic. Related Work compares the closest publications by design. **Evidence and limitation.** We did not rerun published external frameworks or treat their results as comparable on a different workload. [Frozen baseline comparison](../../../data/experiments/final-research/phase2-20261227/baseline-comparison.csv) · [Phase 6B novelty analysis](../phase-6b/research-novelty-analysis.md)

### 4. Reference accuracy and consistent style — addressed in sourcing and typesetting, approval pending

**Concern.** Use a consistent citation style, include available bibliographic metadata and avoid unnecessary self-citations.

**Response.** We used the Springer numeric proceedings format with a documented citation-order variant and checked all 25 cited records against the rendered list. Each publication is cited beside its contribution in Sections 1–2. References follow first citation appearance, with consecutive bracketed citation numbers. Preprints remain explicitly identified. **Evidence and limitation.** DOI, venue, volume and location are retained where verified and applicable. The provided Springer guide §4.5 permits a sequential numeric list. All rendered entry text matches the earlier Springer-style entries. The volume editor should confirm the controlling style if a paper-specific instruction requires another one. [Citation inventory](../phase-6c/citation-consistency-audit.md) · [Bibliography](references.bib)

### 5. Tabulate evaluation parameters and omit screenshots and code — addressed in the working proof

**Concern.** Present evaluation settings in a table and avoid code or screenshot substitutes.

**Response.** Table 1 in Section 5 consolidates retrieval, router, evidence, provider and statistical settings. Results tables and equations are editable LaTeX with automatic numbering. **Evidence and limitation.** Archived manifests support the stated settings. The originating run does not identify the exact CPU SKU or retrieval-time RAM, and the separate hardware inventory remains documented in the extended package. [Frozen collection manifest](../../../data/experiments/final-research/phase2-20261227/consolidated-results.json) · [Manuscript proof](manuscript.pdf)

Respectfully submitted for author review.

