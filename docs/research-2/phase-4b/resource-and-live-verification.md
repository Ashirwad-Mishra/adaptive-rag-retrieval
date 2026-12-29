# Resource allocation and live mechanism results

The protected workload ledger reserves one mandatory start for every remaining query and debits physical starts at dispatch. The fixed-window control uses at most four optional starts per eight arrivals and cannot carry capacity to the next slice. It has the same overall ceiling as the reservation control. The gain variant compares each admitted action's predicted evidence gain over stop with expected physical work and a small charge for a locally materialized view. The timely causal feedback envelope and priors are shared. Soft gain scores cannot authorize a backend call. [Gate](../../../app/research2_optimization/gate.py) · [Allocation replay](../../../app/research2_optimization/allocation.py)

Sparse reuse retains the request's stable ordered score indexes from its first BM25 call. Deepening on the same query and scope reads the corresponding prefix without recomputing scores, and Hybrid reuses the sparse state before its dense call. Dense retrieval is never reused across depths. All candidate occurrences materialized in initial and deeper lists are still charged even when their IDs overlap. This is request-scoped reuse, with no cross-query cache and no change to the ranker or to scope order.

## Matched live verification

Twelve previously selected official dev papers, all action/packer/reuse cells, and two randomized measured repetitions produced **576 live trials** after per-configuration warmup. All recorded ranked IDs, packed IDs, tokens and materialized rows matched their sealed or repacked counterparts. In independent dispatches the two reuse-eligible actions made one fewer physical start. The table below gives rank-packer medians over 24 trials per cell.

| Action | Starts before → reuse | Rows, both variants | Retrieval ms before → reuse | Packing ms before → reuse | Full wall ms before → reuse |
|---|---:|---:|---:|---:|---:|
| Stop | 1 → 1 | 5 | .211 → .206 | 3.68 → 3.75 | 3.86 → 3.93 |
| Deepen BM25 | 2 → 1 | 20 | .336 → .211 | 14.73 → 14.55 | 15.00 → 14.74 |
| Complement | 2 → 2 | 15 | 9.24 → 9.62 | 12.28 → 12.28 | 21.12 → 22.10 |
| Bounded Hybrid | 3 → 2 | 25 | 10.04 → 10.09 | 15.80 → 15.95 | 26.13 → 25.68 |

In matched Deepen trials the mean paired retrieval saving was .110 ms (conditional interval .080 to .143 ms saved). The mean paired full-path difference was −.24 ms (−1.34 to +.78). Hybrid's full-path difference was −.54 ms (−1.65 to +.47). The measurement therefore supports dispatch avoidance and a small isolated retrieval-time effect for Deepen on this host. It does not establish end-to-end speedup.

Process CPU time was captured for retrieval and packing. Short intervals are visibly quantized on Windows, so even a zero reading does not mean zero CPU consumption. For rank packing, mean total measured CPU per trial was 35.81 → 29.95 ms for Deepen and 50.13 → 49.48 ms for Hybrid. Native workers can add CPU time concurrently. Matched retrieval CPU intervals for both actions include zero change, and the experiment does not establish a CPU reduction. Peak process working set of the complete live process was **0.71 GiB**. That includes model and batch setup and is not a per-method memory estimate. Setup and warmup are excluded from the table. Replaying synthetic backend service shifts does not measure live workload latency or concurrency. [Live timing table](../../../data/research-2/phase-4b/live-timing-summary.csv) · [Paired live effects](../../../data/research-2/phase-4b/live-timing-paired.csv) · [Runtime receipt](../../../data/research-2/phase-4b/live-runtime.json)

The allocation verifier reconstructed 15,120 replay arrivals with zero budget violations. It reconciled rank-packer reservation, fixed BM25 and Ridge decisions with their original Phase 4 traces. All methods retained the hard future-probe floor. The live measurements are action-conditioned and do not include a continuously serving online allocator.
