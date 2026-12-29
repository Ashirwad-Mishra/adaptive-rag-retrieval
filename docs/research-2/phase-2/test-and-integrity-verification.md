# Test and integrity verification

- Phase 0's Paper 1 baseline covers 625 research entries and 125 manuscript package entries. Phase 2 matched the Phase 0 observed raw SHA-256 values for all 750. The historical classification still includes 6 research and 22 manuscript unexplained mismatches, and 273 research and 20 manuscript raw differences classified as line-ending changes. No repair was performed.
- The 18 Phase 0 and Phase 1 files were inventoried byte-for-byte on entry and rechecked. These phases had no independent earlier seal for their own documents. The Phase 2 entry record documents the baseline used for the comparison. [Prior integrity receipt](prior-integrity-v1.json)
- All three downloaded archives match their pinned byte sizes and SHA-256 digests. Gzip transport verification and ZIP member CRC checks passed. [Acquisition manifest](benchmark-release-v1.json) · [Verification receipt](../../../data/research-2/phase-2/archive-and-lineage-verification-v1.json)
- Ten isolated unit tests pass. They cover group disjunction, missing/ambiguous labels, partition isolation, scope checks, action budgets, failed attempt accounting, duplicate suppression in ranking reuse, single terminal receipts and exact envelope accounting. Twelve live offline training-only scope/action checks passed using the pinned local model and disposable Chroma. No test or dev question reached a retriever. [Test source](../../../app/research2_benchmarks/test_integration.py) · [Smoke observations](../../../data/research-2/phase-2/smoke-v2.json)
- The supported isolated test command is below. A mistaken attempt included two legacy interactive scripts that are not test modules. It was stopped. The historical Chroma timestamps predate this phase, and the post-attempt inventory and read-only inspection found no change to the protected artifacts. The reported tests are from the successful isolated command and training smoke.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m unittest app.research2_benchmarks.test_integration -v
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_benchmarks.integrity
.\docs\research-2\phase-2\Acquire-Benchmarks.ps1 -VerifyOnly
```

To reproduce the aggregate, transport and training checks, choose a fresh path for each output. Transport verification expects the acquired archives under the supplied release directory. The statistics module reads the official releases from the standard acquisition path. The smoke needs roughly 2 GiB of free RAM as an entry gate and the pinned local MiniLM snapshot.

```powershell
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_benchmarks.audit data/research-2/phase-2/statistics-recheck.json
New-Item -ItemType Directory data/research-2/phase-2/verification-recheck
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_benchmarks.verify_release data/research-2/phase-2 --output data/research-2/phase-2/verification-recheck
$env:OMP_NUM_THREADS='2'
.\.venv\Scripts\python.exe -X utf8 -B -m app.research2_benchmarks.smoke data/research-2/phase-2/smoke-recheck.json
```

There were no held-out retrieval runs, tuning, controller training, external inference calls or paid services.
