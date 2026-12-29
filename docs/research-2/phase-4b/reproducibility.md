# Reproduction and artifact map

Use the existing virtual environment and cached model. No dependency installation, data acquisition or remote inference is part of this phase. Commands run from the repository root. The SQLite observation, allocation and live stores resume using bound inputs and skip committed rows or cells. The CSV report command expects fresh output filenames. Existing releases are read-only.

```powershell
$env:OMP_NUM_THREADS='2'
$env:MKL_NUM_THREADS='2'
$env:OPENBLAS_NUM_THREADS='1'
$env:TOKENIZERS_PARALLELISM='false'
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.repack train
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.allocation train
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.repack dev
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.allocation dev
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.live
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_optimization.report
.\.venv\Scripts\python.exe -X utf8 -B -m unittest app.research2_optimization.test_optimization app.research2_development.test_replay app.research2_controller.test_controller app.research2_benchmarks.test_integration -q
```

Thirty-two isolated tests passed, six new and 26 previous. The report validates SQLite integrity, reconciles 6,480 reference decisions with Phase 4, checks slot reservations and exact evidence budgets in all 15,120 replay decisions, and pairs 576 measured action executions. The training repacking took 47.91 s, dev repacking 15.66 s, the allocation replays 3.78 s and 1.94 s, and the complete live run 55.45 s on this host. These include different stages and are not method-serving lifetimes. The pinned offline model emitted the previously known deprecation warning.

Artifacts include [training packs](../../../data/research-2/phase-4b/train-packing.sqlite3), [dev packs](../../../data/research-2/phase-4b/dev-packing.sqlite3), [training allocation traces](../../../data/research-2/phase-4b/train-allocation.sqlite3), [dev allocation traces](../../../data/research-2/phase-4b/dev-allocation.sqlite3), [live action traces](../../../data/research-2/phase-4b/live-timing.sqlite3), and [the entry inventory receipt](../../../data/research-2/phase-4b/prior-integrity.json). The [amendment](protocol-amendment.md) and [training selection](../../../data/research-2/phase-4b/selection-freeze.json) were recorded before the dev outcomes. The prior experimental folders, manuscript and P0 notes were left intact. No official test records were opened for retrieval or evaluation. Expenditure was ₹0.

[Final verification](verification.json) · [New output inventory](SHA256SUMS-v1.txt)
