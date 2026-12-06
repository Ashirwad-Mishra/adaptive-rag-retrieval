# Phase 4D exploratory retrieval

Phase 4D evaluates the existing local indexes against AI-assisted annotations. Only training and validation outcomes were collected. This run does not provide human-validated retrieval or sufficiency findings.

## Population and split

The registry separately binds the historical 100 questions, the immutable 250-candidate catalog, and the three populations derived from the current single-review protocol ledger. A future confirmatory population must be nonempty and meet its declared minimum human-validation tier. Records retain exact question and evidence versions, corpus fingerprint and provenance. The historical population was registered without executing its queries in this phase.

The exploratory split implements fixed-corpus question generalization. It preserves family, exact and near-duplicate, shared and overlapping passage, and identical annotated chunk text relations. Calibration-linked components go only to exploratory training. Seed 42041 assigns remaining components toward 60/20/20 using remaining capacities with category and difficulty balancing. Publication regenerates the proposal from protected inputs. The unseen-document interface also connects source documents. The cross-domain interface holds out complete components touching a specified domain and rejects domain/calibration conflicts. Those alternative protocols were implemented and synthetically checked, without executing queries or freezing confirmatory splits.

The proposed test IDs are used to verify isolation. No proposed test query entered the retrieval or context-review plans. Populations examined during exploratory development cannot later be described as completely untouched confirmatory tests.

## Collection and timing

The collector checks the pinned cached all-MiniLM-L6-v2 model against build provenance, opens Chroma only on hash-verified disposable copies, and loads archived BM25 statistics. It compares dense and lexical membership and rehashes the untouched originals. Collection uses CPU and two Torch intra-op threads. The run records initialization, hardware, model revision and artifact hashes, dependencies, and Git state.

| Configuration | Dense and BM25 output | Hybrid output | Hybrid candidates |
| --- | ---: | ---: | --- |
| independent-top5 | 5 | 5 | 10 dense, 10 BM25 |
| independent-top20-expanded-hybrid | 20 | 20 | 20 dense, 20 BM25 |

RRF uses one-based ranks and constant 60. Dense scores are squared L2 distances. BM25 and RRF scores are raw, higher-is-better values. Cutoff metrics from expanded ranking prefixes belong to that configuration. An expanded prefix is not an independently executed top-5 search.

Smoke selected ten authorized training questions across five domains with seed 42043. It validated membership, ordering and calls, committed a row, closed and reopened SQLite, and verified canonical serialization on a replay that prohibited backend execution. The repeat protocol uses three warmup queries per corpus and three sequential, live primary retrieval repetitions. It shuffles method order with seed 42042. Ranking and query-embedding caches are disabled. The distributions exclude warmup and include mean, median, sample standard deviation, inclusive p95 and range. Timings include actual query embeddings when needed and omit generation.

The 50-paper ranking plan covers all allowed training and validation queries. The common population requires provisional full answerability and exact presence of every annotated item from every alternative group in the smallest corpus. Identical common IDs were used at all three sizes. The subset is selected for evidence availability and does not represent questions without corpus support.

## Metrics and supervision

The conventional metrics use canonical annotated chunk IDs in complete corpus-eligible groups. Precision divides by the requested cutoff, recall by the known canonical set size, and nDCG uses binary known relevance. Unjudged results are counted and treated as nonrelevant only for conventional metric computation. Document-level metrics deduplicate documents in the ranked top-k chunk prefix. Single-gold and multiple-gold breakdowns follow the number of distinct canonical chunks.

Span coverage unions overlapping retrieved ranges on each annotated document and page. Partial coverage averages covered fractions within the best alternative group, and completeness requires every item in one group. Missing-corpus evidence, provisional absence, and partial answers have separate descriptive outcomes. Retrieved evidence quality and the exact supplied reader context remain distinct.

Routing records use the shared 23-value query-only-v1 vector and valid independent top-5 outcomes on the 50-paper corpus. An all-strategy miss means all three routes retrieve neither a canonical hit nor any annotated span overlap. Such examples retain their outcomes and receive no label or regret.

| Routing objective | Definition |
| --- | --- |
| Reciprocal rank | Maximize canonical RR@5 |
| Complete evidence | Maximize the binary complete-span group indicator |
| Quality first | Lexicographic complete group, span fraction, RR, fewer backend calls, then lower wall time rounded to a millisecond |
| Quality-cost utility | RR + complete group + 0.5 × span fraction − 0.10 × wall time in units of 100 ms − 0.05 × actual backend calls |

Quality components are dimensionless in [0, 1]. These provisional weights were not tuned. The cost terms use one-off primary ranking jobs, so live timing noise can affect labels. Tie tolerance is 1e-9. Required deterministic labels select the first preferred strategy in dense, BM25, hybrid order, which can favor earlier strategies in label counts. All preferred strategies and per-action utility regret remain available.

Paired comparisons report mean differences and win/tie/loss counts. Bootstrap draws resample whole leakage components with replacement using seed 42044 and 1,000 draws. Intervals are suppressed below ten observed components. They are exploratory summaries of the selected population.

## Future human sufficiency review

The machine pool retains versioned Phase 4B context payloads, actual supplied IDs and variant checksums. The annotation unit deduplicates cases with the same exact question version and ordered evidence IDs. Reviewer packets preserve the passage text, IDs and provenance while hiding ranking method and automated coverage. A uniform draw is combined with independent stratified supplementary draws favoring disagreement, unresolved evidence and joint evidence. The union inclusion probability is recorded. Copy the blank CSV elsewhere before filling it in. No human judgments are populated.

## Reproduction

From rag-service with the existing interpreter and pinned cache:

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4d collect
.venv\Scripts\python.exe -B -m app.evaluation.phase4d collect --run '<existing unsealed run directory>'
.venv\Scripts\python.exe -B -m app.evaluation.phase4d publish --run '<completed run directory>'
```

Use the second collection command to resume, with identical input and source fingerprints. Record final protected-artifact verification before publication. The final SHA-256 inventory guards all run files, and commands reject mutation of a sealed run. The run contains retrieval and timing observations, per-query metrics, tables, stratified and paired results, routing supervision, the blank human review workflow, and a failure log. No results were inserted into the manuscript.
