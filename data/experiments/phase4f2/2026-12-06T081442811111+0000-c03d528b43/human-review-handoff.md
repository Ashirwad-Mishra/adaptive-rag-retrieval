# Human-review handoff

The outstanding semantic workload is **39 contexts across 36 question versions**.
The Dense evidence packet covers **21** existing candidate questions, of which **3**
occur in the semantic workload. **0** Dense contexts share the exact
ordered evidence IDs and question version with an existing semantic unit. Use the already-issued unit for those contexts.
Reuse question-level reading and evidence checks for other overlapping questions, but review a different supplied
passage set as a separate semantic context. Candidate review remains a separate task across the 250-question draft benchmark.

1. Use the [sealed reviewer packets](../../phase4d-review/2026-12-06T071019962344+0000-01e26082da-workload-v2/review-packets.jsonl) and make a writable copy of
   [the blank sufficiency CSV](../../phase4d-review/2026-12-06T071019962344+0000-01e26082da-workload-v2/human-review-blank.csv). Keep its headers and exact identifier/version columns.
2. Enter your own reviewer pseudonym, timezone-aware review timestamp, active minutes, state, and rationale.
   Use supplied evidence IDs separated by semicolons. Mark unsatisfied requirements explicitly for partial decisions.
   The four human states are sufficient, partially_sufficient, insufficient, and uncertain. Assessment error is a machine state.
3. Use [the Dense evidence packet](dense-verification-packets.jsonl) to verify candidate evidence against the linked
   PDF pages and existing candidate review. Record Dense evidence checks on a writable copy of its form.
   A Dense check or candidate correction does not itself label semantic sufficiency for a context.
4. With genuine judgments, run the following from rag-service. It validates binding and writes a new sealed sidecar
   with descriptive per-reviewer metrics. It does not edit this study or either annotation ledger.

```powershell
.venv\Scripts\python.exe -B -m app.evaluation.phase4f2_review --run 'data/experiments/phase4f2/2026-12-06T081442811111+0000-c03d528b43' --human-csv '<completed CSV>'
```

The sample combines probability-based and targeted draws. The importer reports unweighted, per-reviewer descriptive metrics,
not a representative test estimate or synthetic consensus. No judgments were populated during Phase 4F.2.
