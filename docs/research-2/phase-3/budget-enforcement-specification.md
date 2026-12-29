# Budget enforcement specification

Every policy uses the same serial block ledger. A block of n arrivals reserves n mandatory starts and adds a configurable optional quota, prorated by the planned block length for a short final block. Phase 1 defaults to 50 optional starts per 100 arrivals. The smoke uses proportionate 6 per 12. Before optional dispatch, the gate checks that the remaining block balance can still fund all mandatory starts for future arrivals. Quotas neither borrow nor carry over between blocks.

- Maximum three backend starts and 25 cumulative returned candidate occurrences per arrival. Admission accounts for prospective depth, prior receipts and the remaining block budget.
- One debit occurs immediately before a backend start. Failure consumes the attempt. Calls not started after a failed stage consume no credit.
- Deduplication and probe reuse do not erase returned-row charges. Probe reuse is logged separately. An injected over-return is a protocol violation with observed rows retained in the trace. A denied plan does not call a backend.
- Use the Phase 2 packer with the cached MiniLM tokenizer and full serialized JSON. Whole units count toward the 512-token ceiling, with text, IDs, delimiters and special tokens included.
- Count actual calls, successes, observed rows, packed tokens, reused rankings and cached scope indexes separately. Record backend and full-path wall time in nanoseconds. Index and embedding setup are recorded separately from initial retrieval.

The gate has no learned state, controls direct and probe modes and accepts only a fixed action catalogue. It is authoritative for the serial experiment runner. There is no claimed latency SLA or distributed-concurrency support. A fail-closed checkpoint marker prevents automatic re-execution of a potentially dispatched arrival after interruption.
