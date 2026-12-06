# Phase 4F.3B resumed synthetic verification

One new Groq grounded-generation request passed the structured fixture and cited the one supplied synthetic evidence identifier. Reopening the checkpoint replayed its receipt with zero provider calls. No earlier request was repeated.

Cumulative provider usage is 3 attempts, 1,061 input tokens, 292 completion tokens and 1,353 total tokens. The 84 reasoning tokens are included in the completion count. The last response reported 999 daily requests and 7,105 minute tokens remaining. Daily token headroom was unavailable.

The prior assessment response body is absent from both the checkpoint and provider receipt, so no local schema validation could be performed. The model identifier remained unchanged across three distinct backend fingerprints. The v2 guard records those changes as reproducibility warnings and rejects model identifier drift.

Local-only screening bound 25 spans in 24 context occurrences across both training questions and all eight systems. Twenty-two spans have CC BY document records and still need third-party content review and compliant attribution. Three spans lack verified redistribution rights. Exact draft question sharing remains uncleared. The matched research micro-pilot was not dispatched.

All 185 isolated tests passed, including four new guard regressions. Historical inventories were verified and the three prior Phase 4F.3B seals were preserved.
