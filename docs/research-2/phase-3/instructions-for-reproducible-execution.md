# Reproduce Phase 3 locally

Run from the repository root in the existing Windows virtual environment. No additional dependencies or models are required. The smoke requires at least 2 GiB available RAM, the pinned MiniLM snapshot and the Phase 2 archives. Outputs must use fresh paths to avoid overwriting existing artifacts.

```powershell
.\docs\research-2\phase-2\Acquire-Benchmarks.ps1 -VerifyOnly
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_benchmarks.integrity
.\.venv\Scripts\python.exe -X utf8 -B -m unittest app.research2_controller.test_controller app.research2_benchmarks.test_integration -v
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_controller.musique_audit data/research-2/phase-3/musique-overlap-recheck.json
$env:OMP_NUM_THREADS='2'
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_controller.smoke data/research-2/phase-3/qasper-smoke-recheck
```

The smoke runner checks available memory before loading the local snapshot. It opens only QASPER train, builds temporary per-paper Chroma scopes, fits four paper-disjoint training initializer examples per action and streams another twelve distinct training papers through each policy. It reopens the proposed policy journal after six completed decisions. Inspect `summary.json`, `training-initialization.json`, per-policy trace JSONs and SQLite journals. The smoke regression compares deterministic synthetic resumed and uninterrupted execution while excluding measured elapsed time.

For future training-only calls, supply a single method setting, authorized training rows, an identical frozen order and provenance, decision budget, cost scenario and a checkpoint path to [run()](../../../app/research2_controller/run.py). Repeat with the exact config to resume between committed queries. A journal with an in-flight marker deliberately stops with a specific error. Keep it and never clear the marker to force a retry. Held-out or development execution requires separate authorization and a separately reviewed runner.
