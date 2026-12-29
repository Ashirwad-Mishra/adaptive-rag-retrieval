# Observation store and reproducible execution

The collection step creates one SQLite transaction per QASPER paper and checks the phase design, selected population, code and offline embedding configuration when reopening a checkpoint. Each paper stores five explicitly measured backend calls, eight action rows (including depth sensitivity and direct probe-fallback controls), and packing receipts at 384, 512 and 640 evidence tokens. Records include actual ordered IDs, returned-row counts before fusion, serialized token counts, eligible evidence metrics and per-call wall time. No raw passage text or reference-answer string is emitted in the experiment traces. The retrieval index is temporary and scoped to one paper. Live replay validation independently runs all seven original actions on six training papers under the Phase 3 execution path. Context packing and call counts are matched action-by-action.

The collector reopens only a matching checkpoint and skips previously committed paper records. An interrupted paper can be collected afresh in a disposable local index. Partial work on that paper is outside the committed observation dataset. The replay stage has a separate SQLite journal and saves a full reproducible trace per scenario/seed/fold/policy cell. Restarting an interrupted CPU replay skips complete cells. Restart a new Phase 4 root when altering a code or input fingerprint. No prior Phase 2 or 3 artifact is rewritten.

Online replay receives only public query and probe features, current resource headroom, admitted action names and lagged service. Potential outcomes are retained in the offline observation store. Action feasibility is computed from reserved depths rather than alternative observed output lengths. Only the chosen plan reveals a result to the feedback simulator. All unsupported grades remain absent. The offline oracle and regret tables are produced in the evaluator namespace and cannot affect feedback. Per-backend observations are actual timestamps, and the policy's repricing traces are synthetic service units. Receipt sums and replay throughput are not live initial retrieval latency.

From the project root, use the existing virtual environment and the local pinned MiniLM cache. The complete reproduction requires a fresh data directory if you want an independent set of journals. The canonical report command uses the standard Phase 4 output paths and intentionally refuses to overwrite existing CSV reports.

```powershell
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='1'
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_development.collect train
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_development.replay training
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_development.collect dev
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_development.replay development
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_development.report
.\.venv\Scripts\python.exe -X utf8 -B -m unittest app.research2_development.test_replay app.research2_controller.test_controller app.research2_benchmarks.test_integration -q
```

[Training observations](../../../data/research-2/phase-4/train.sqlite3) · [Development observations](../../../data/research-2/phase-4/dev.sqlite3) · [Training freeze](../../../data/research-2/phase-4/training-freeze.json)
