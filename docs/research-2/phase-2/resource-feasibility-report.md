# Resource feasibility

The [archive verification receipt](../../../data/research-2/phase-2/archive-and-lineage-verification-v1.json) records 286.75 MB compressed on disk. Free storage at the acquisition check was 6.37 GB. The adapters stream JSONL and do not create a second extracted release. QASPER reads one JSON partition at a time, with a largest uncompressed JSON member of approximately 32 MB. The larger MuSiQue-Full files are left inside the original archive.

| Action | Actual starts at maximum | Optional block credits | Maximum backend candidate rows |
|---|---:|---:|---:|
| Stop | 1 | 0 | 5 |
| Expand BM25 to 15 | 2 | 1 | 20 |
| Complement with Dense at 10 | 2 | 1 | 15 |
| Hybrid with BM25 and Dense at 10 each | 3 | 2 | 25 |

One mandatory first probe receives a reservation and a failed call is still a start. Preflight reserves the maximum rows and optional credits for the plan. A complete 100-arrival block allows 50 optional starts. A final smaller block allows half its declared size rounded down. Candidate rows count every backend-returned occurrence before deduplication, even the same ID from multiple calls. Ranking reuse itself consumes no additional backend call. Complement preserves and reuses probe ranking, expansion at a new depth executes again, and hybrid fuses its two new lists only. The workload stream must run sequentially against a shared block ledger.

The packer serializes a JSON list of the selected unit IDs and text. It counts the exact full string with the local MiniLM tokenizer including special tokens and without truncation, then enforces 512 tokens. It skips an oversized whole unit and can fit a later shorter unit. Whitespace, punctuation and JSON escaping are therefore included, and no partial paragraph is credited. The limit describes evidence payload size under the frozen tokenizer, not generator prompt length.

The 16 GB host had approximately 15.71 GiB visible to Windows. The small disposable smoke used about 0.69 GiB peak process working set in the final smoke pass and about 4.08 GiB of free RAM at start. These are current small-scope observations. Raw float32 embedding storage for the QASPER train text scope is about 70 MiB at 384 dimensions, before Chroma, text, BM25 and working-memory overhead. The two-paper check does not establish full-corpus indexing peak memory or index build time. Avoid simultaneous full-index builds on this host. [Smoke measurements](../../../data/research-2/phase-2/smoke-v2.json)
