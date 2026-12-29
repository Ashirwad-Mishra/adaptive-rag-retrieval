# Features and actions

Paper 1's 23 numeric lexical features are reused through [query_features_v2.py](../../../app/adaptive/query_features_v2.py). The query-only Ridge baseline uses those features and an intercept. Its three direct-action RR@5 targets are fit with alpha 10 and an unpenalized intercept, using training-only scaling and a Dense/BM25/Hybrid tie order within 1e-9. Its initializer uses new training outcomes, with no Paper 1 model binary loaded.

Shared-probe policies use the same 23 query features, an intercept and eight extra values. These are returned probe count, explicit missing-probe indicator, signed log1p of the top score, top-two margin and mean score, distinct probe-text fraction, block optional-credit fraction, and most recent available dense service estimate. Missing score statistics are zero-filled, with the missing indicator retained. Scaling uses training means and population standard deviations, with constant dimensions floored to a scale of one. The intercept is fixed at one. Packet IDs, source IDs, strata and gold provenance are never features.

| Plan | Backend calls | Ranked output |
|---|---|---|
| S | BM25 5 | Reuse probe |
| E | BM25 5 then BM25 15 | Deeper ranking replaces probe |
| C | BM25 5 then Dense 10 | Probe then novel dense IDs |
| H | BM25 5 then BM25 10 then Dense 10 | New lists only, RRF constant 60, maximum 20 units |
| D | Dense 5 | Dense ranking |
| B | BM25 5 | Lexical ranking |
| F | BM25 10 then Dense 10 | RRF constant 60, maximum 20 units |

Direct Fixed Hybrid schedules up to the available extra slots pro rata over the block and uses B on other arrivals. Paper 1–style Ridge gates the direct arm menu first. A failed shared probe leaves stop with empty evidence, and a failed shared follow-up falls back to the actual probe without retrying. A failed direct plan returns empty evidence, preserving charges and the selected plan in its receipt. These exceptions are included in diagnostic accounting.
