# Publication summary · offline semantic pilot

The frozen pilot comprised 20 deduplicated units from two training questions and five repeat slots. Results are automated model-assisted evaluation. No human labels, new retrieval, or external inference were used.

| Pass | Unit type | Planned | JSON valid | Schema valid | Valid judgments |
| --- | --- | ---: | ---: | ---: | ---: |
| primary | answer_or_abstention | 13 | 13 | 13 | 0 |
| primary | assessment | 7 | 7 | 7 | 0 |
| repeat | answer_or_abstention | 3 | 3 | 3 | 0 |
| repeat | assessment | 2 | 2 | 2 | 0 |

**0/20** primary and **0/5** repeat outputs met the frozen judgment contract. **0/5** repeat pairs were valid at both passes.

## Semantic estimates

No primary output met the frozen judgment contract. Accuracy, citation entailment, sufficiency and abstention rates are unavailable.

## Consistency

Compare labels only when both judgments in the pair passed. Unavailable comparisons have a zero denominator.

5/5 pairs had the same validation outcome and 0/5 had byte-identical raw responses. These are execution diagnostics, not semantic agreement.

## Validation and resources

First recorded validation errors: {"Judgment scored an inapplicable field": 16, "Claim or fact coverage differs": 9}.

Non-exclusive applicability flags from schema-valid outputs: {"assessment_rationale": 10, "correctness": 20, "completeness": 19}. These flag counts describe judge conformance and are not semantic judgments.

The local run reported 65,123 input and 18,722 output tokens. Summed per-call wall time: 34.98 min. Ollama version 0.40.25. Groq calls: 0. Expenditure: ₹0.

All 26 Phase 2 files matched their existing seal. The final evaluation preserves the raw responses, structured accepted judgments, uncertainty labels, per-pair outcomes and original checkpoint.
