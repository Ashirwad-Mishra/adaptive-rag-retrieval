# Revised reviewer-response matrix

The source is the [ICICC 2027 acceptance notice, pp. 3–4](<C:/Users/ashir/Downloads/acceptance_letter.pdf>). Status is the authors' working disposition, pending their approval and the venue's decision. **Fully addressed** refers to an editorial request fulfilled in this draft. **Partially addressed** indicates documented progress with a remaining component. **Unresolved** indicates that the requested evidence is still unavailable.

| Comment | Status | Draft response and remaining work |
| --- | --- | --- |
| R1.1. Distinguish from RAGRouter-Bench and adaptive/iterative retrieval | Partially addressed | Related Work and the [comparison structure](related-work-comparison.md) distinguish action spaces, signals and evaluation scope. A focused recent literature check remains. |
| R1.2. Labels, ties, score scales, maximum tree depth, overfitting and alternatives | Partially addressed | The methods now define vector supervision, tie handling, train-only scaling, grouped tuning and original score orientation. Archived alternative routers and the matched ridge comparison are reported. The original depth rationale and generalization beyond the grouped fixed corpus are unresolved. |
| R1.3. Corpus and benchmark scale, independent questions and historical hybrid gap | Partially addressed | Scaling and matched held-out comparison are documented, with the quality/call/coverage trade-off. Independent benchmark preparation was unavailable, and the historical 110/45 claim remains unreconciled. [Evidence notes](evidence-notes.md) |
| R1.4. Independently annotated sufficiency and effects on answer quality | Unresolved | Annotated evidence coverage and call savings partially inform the mechanism. Both measured expansion policies expanded all 44 questions. No accepted judge or independent labels support classifier precision, recall, F1, false-escalation, or answer quality. |
| R1.5. Exact setup, end-to-end overhead and robustness | Partially addressed | Settings, archived hardware limits, matched local times and the small provider diagnostic are reported. No representative end-to-end sample, cross-collection robustness result, or exact historical CPU SKU was recovered. |
| R2.1. Present the paper's contributions | Fully addressed | The introduction lists the three study contributions and the methods explain the per-action target. |
| R2.2. Replace low-resolution figures | Fully addressed | Vector PDF and SVG figures are included. The architecture labels express actual branch conditions. Check legibility again in the venue layout. |
| R2.3. Compare with existing models | Partially addressed | Matched fixed backends, reproduced adaptive route, query-only alternatives and oracle appear in the results. Published systems have conceptual comparisons only. |
| R2.4. References and formatting | Partially addressed | Bibliography entries retain verified metadata. Author reference review, any recent additions and final LNNS style confirmation remain. |
| R2.5. Tabulate evaluation parameters and avoid code and result screenshots | Fully addressed | The configuration table, numbered equations, and vector figures address the presentation request. |

The separate Phase 6A change log records the independent draft corrections without attributing the new wording to the original conference reviewers.
