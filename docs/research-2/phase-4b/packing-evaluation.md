# Whole-passage packing evaluation

Three packers received exactly the same Phase 4 S/E/C/H/B/D/F rankings for each question, at **640 serialized evidence tokens**. They all include only entire native passages and emit them in original rank order. Each accepted proposal is counted using the frozen MiniLM tokenizer, with no truncation. Exact serialized IDs, text, JSON and special tokens share the same cap. A fully ranked group is scored as packed only if all IDs of at least one mapped sufficient group appear. Alternative gold groups are never merged, and partial quotations receive no complete group credit.

| Packer | Selection mechanism |
|---|---|
| Rank | Existing rank-order first-fit, skipping any unit that would exceed the token ceiling. |
| Diverse | Greedy marginal score per token cost to power 0.75. Base score favors rank and query overlap, then adds uncovered query-term coverage and penalizes pairwise vocabulary Jaccard overlap. Selection uses whole units and can skip a highly ranked passage. |
| Pairs | Adds a small non-query lexical bridge reward to the same selection function, then compares greedy growth from empty against growth from the best feasible seed pair among the first eight ranks. |

Gold remains solely in the evaluator. Query terms, rank, text-derived similarities and serialized token counts are available to the packers. The bridge score is a heuristic and is not a test of entailment or actual evidence linkage. [Packer source](../../../app/research2_optimization/packing.py) · [Evaluation source](../../../app/research2_optimization/repack.py)

| Split and metric | Rank | Diverse | Pairs |
|---|---:|---:|---:|
| Training selection complete | 148/483 (30.64%) | 117/483 (24.22%) | 126/483 (26.09%) |
| Training selection ranked-to-packed losses | 103 | 134 | 125 |
| Development complete | 97/231 (41.99%) | 101/231 (43.72%) | 98/231 (42.42%) |
| Development ranked-to-packed losses | 56 | 52 | 55 |
| Development mean tokens over all 336 action rows | 587.0 | 573.5 | 574.2 |
| Development median packing wall time, offline repacking | 9.89 ms | 13.45 ms | 24.37 ms |
| Development median serialized token checks | 13 | 24 | 51 |

Action rows repeat the same 69 eligible training selection or 33 eligible dev papers seven times. Training selection used equal fold averages, so the pooled training counts above differ slightly from the exact selector arithmetic. Both variants lost coverage in the grouped training evaluation. On development Diverse gained 1.73 points with a paired document-bootstrap interval of −4.76 to +8.66. Pairs gained 0.43 points with interval −6.49 to +7.79. The dev differences do not override training selection. The rank packer was retained.

The original packing receipt matched at every one of the 1,344 reused rankings. Runtime logged zero held-out reads or experiments. These results show that improving lexical diversity or looking ahead to a pair can reduce redundancy yet remove benchmark evidence. They do not establish a better packing objective or a semantic conclusion. [Paired packing intervals](../../../data/research-2/phase-4b/packing-paired.csv) · [Train diagnostics](../../../data/research-2/phase-4b/train-allocation-runtime.json) · [Dev diagnostics](../../../data/research-2/phase-4b/dev-allocation-runtime.json)
