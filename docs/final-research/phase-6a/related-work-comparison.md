# Related-work comparison structure

This table structures a targeted literature pass. References present here are already verified in [the citation inventory](citation-verification-inventory.md). The method differences are conceptual. No external paper's performance numbers are pooled with the frozen runs.

| Existing reference or study | Decision space | Signal and timing | Evidence or stopping criterion | Suitable comparison |
| --- | --- | --- | --- | --- |
| Adaptive-RAG | Select retrieval workflow or complexity | Query-complexity classifier before answering | Complexity governs workflow | Compare workflow selection with query-only dense/BM25/hybrid action values. |
| RetrievalQA | Whether a question needs external retrieval | Retrieval-necessity diagnostic | Need for external knowledge | Distinguish retrieving at all from choosing a backend. |
| RAGRouter-Bench | Route across RAG systems | Evaluate adaptive routing | System choice assessed under its own benchmark | Compare action granularity and evaluation scope. |
| IRCoT | Interleave search with reasoning steps | Partial reasoning guides a later search | Iterative reasoning and retrieval | Compare state used to expand, with no claims about relative accuracy. |
| FLARE | Retrieve during generation | Generation-time uncertainty signals | Continuation with refreshed context | Contrast timing with the pre-generation evidence gate. |
| Self-RAG | Learn when to retrieve and critique | Learned reflection during generation | Reflection-driven control | Contrast learned semantic signals with this separately measured lexical support proxy. |
| ALCE and RAGAs | Assess answer and evidence properties | Citation-support or automated evaluation | Entailment, attribution and other dimensions | Distinguish structural citation validity from actual entailment and accepted judgments. |
| Present study | Choose among dense, BM25 and fusion, then consider bounded expansion | Three predicted query-only reciprocal ranks, followed by assessment over packed evidence | Plan, budget and progress checks. Strict generation requires sufficient assessment without contradiction. | Report matched archived coverage, ranking and actual calls. Semantic accuracy is unavailable. |

## Gaps requiring a recent, source-verified search

- Check direct methodological overlap with retriever-level routing that predicts per-action utility or rank and is trained with counterfactual backend outcomes. Compare training supervision, action space, targets and cost budget.
- Check recent iterative retrieval systems that separate initial strategy selection from evidence-adequacy stopping. Record when the decision is made, which evidence is observed, and what precision, recall or error measurements support the gate.
- Check recent budgeted retrieval evaluations where both baseline and adaptive systems use the same cohort and cost boundaries. Identify comparable call, tail-latency and coverage reporting.
- Check semantic judge validation and citation assessment with reference-fact and applicability constraints. Record any agreement with independent human assessment and judge failure handling.
- Prioritize work using technical-document or multi-hop evidence groups and document-disjoint evaluation. Verify identifiers, final publication status, versions, and the original claims before inserting a citation. The entries above do not establish research priority.
