# Phase 4F.3A end-to-end preparation

This phase replays saved local retrieval traces and tests the provider boundary with synthetic fixtures. It does not train a router, activate a provider or score held-out questions.

## Packing and request-scoped retrieval

The study uses the completed unconditional paths from Phase 4F.2, with 138 eligible training and 45 eligible validation cases. It compares the original interleaving against full prior-context preservation, rank with bounded source diversity, and the same rank/diversity rule retaining the first four previously supplied items. The new diversity profiles remove a fully enclosed passage only when the retained chunk is from the same document and page, covers its full span, and contains its text. Distinct overlapping text remains eligible. Query annotations and answers are absent from the packer interface.

All replayed profiles receive the same scores-null representation because deeper Phase 4F.2 rankings did not archive scores. The original supplied ID order is checked against the archived execution. Context size and packing CPU times describe this replay. Selection is locked after training and before validation, by complete annotated group coverage, mean span fraction, then smaller serialized context. A separate audit tests which archived losses disappear when either cap or both caps are relaxed.

Backend reuse retains the existing request-scoped keys of backend and exact candidate depth. A duplicate retrieval plan is stopped before backend execution. An identical provider-facing payload after a newly executed plan stops further escalation without a redundant assessment. A different deeper plan may still help, so seeing a repeat does not justify claiming all deeper requests would be equivalent. Full preserve-context packing may skip a later plan before calling a backend only when its unchanged earlier items already fill the item limit. The offline savings audit requires equal later contexts on the recorded path. This is a different packing policy from original interleaving, with its own quality trade-off. The selected sticky profile has no equivalent pre-call guarantee.

## Future batch boundary

`app.evaluation.future_e2e_batch.execute_authorized_batch` accepts a sealed preparation, one named size, a separate output directory under `data/experiments/future-e2e`, `RunConfig`, and an explicitly supplied transport. There is no external provider CLI or default activating an API. The function verifies model/index fingerprints, reconstructs the approved split-bound question registry, and opens only a verified disposable index copy. It compares the fixed three routes, original retrieval-aware tree, archived query-only ridge, assessment-only, escalation, and escalation with strict abstention. A prepared batch uses the locked packer and one generation settings object across comparators. Equal query/context pairs receive the same generation instruction. A strict gate may prevent generation independently of the prompt. Context is packed before assessment and supplied by exact payload hash.

The transport must declare an adapter identity, disable hidden SDK retries, honor the pinned model settings and output cap, and return a `Reply` with reported usage if the provider exposes it. Transport-specific receipts and estimate fields are separate. Assessment has four model states and a fifth explicit runner error state. Confidence is uncalibrated. Strict parsing validates evidence IDs and contradictory or unresolved fields. The context workload adapter can send the exact 39 verified context payloads only when explicitly called with an injected transport and budget.

SQLite reserves a provider attempt atomically before dispatch. Completed receipts and completed jobs are reused. A logical slot binds its original prompt, version and model settings. A changed fingerprint blocks reuse and submission. Pending or uncertain dispatch blocks automatic retry. Only an adapter-certified pre-dispatch failure can get a manually authorized retry with a written reason. Every reserved attempt spends budget, including known pre-dispatch failures and ambiguous attempts. Identical prompts intentionally assigned to different comparison systems remain distinct planned jobs. Resumed output reports cache reuse so resumed wall time cannot be mistaken for a full fresh run. For ambiguous provider attempts, use an operator reconciliation process with the provider receipt before any new study is authorized.

Timing records feature extraction and routing, initial retrieval, packing, assessment, escalation retrieval, generation and total wall time. Dense embedding is included in retrieval. Backend calls, exact-depth reuse, provider attempts, confirmed dispatches, unknown dispatch, actual token receipts, estimates, and abstention or error statuses are recorded. Transport failures are retained in the durable attempt journal. Warm caches and checkpoint replays must be identified in any timing report.

## Applying the proposed budgets

All plan sizes use the same eight comparators. The small and medium IDs are nested subsets of the full training and validation scope. The output caps and planning estimates are conditional on the future adapter enforcing the specified settings. The estimates describe sequential execution and exclude human time. Request budgets are hard local limits on attempts. The budget manifest contains no provider pricing or measured usage.

Run the isolated suite, then prepare or seal a Phase 4F.3A report from rag-service:

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4f3a prepare
.venv\Scripts\python.exe -B -m app.evaluation.phase4f3a seal --run '<new preparation directory>'
```

Actual generation additionally requires authorization for the provider, an operational adapter with verified budget and receipt behavior, a registered experiment size, and a human or separately identified model-assisted judgment plan. Semantic labels for the 39 contexts remain outstanding. Synthetic fixtures provide no research performance estimate.
