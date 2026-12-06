# Phase 4A query-only routing

## Saved baseline

The corrected Phase 2 report evaluated 35 historical held-out questions. Its dense, BM25, hybrid and adaptive MRR@5 values were 0.4819, 0.5838, 0.6262 and 0.5819 respectively. Hybrid mean retrieval latency was 21.448 ms and adaptive was 21.128 ms. Each of those strategies ran both backends for all 175 timed observations. The saved results do not establish a meaningful latency advantage for adaptive over hybrid. Phase 4A supplies an alternate execution path and contributes no new experimental measurements. [Saved Phase 2 report](data/runs/20261205T155626534119Z-c9e5bc8aeb3e4cf394d0248d42487431/summary.md)

## Runtime path

`QueryRoutedRetrieval.run` validates the output cutoff, normalizes the query, extracts features, and passes the resulting vector to `Router.select`. The selected `Strategy` determines backend dispatch. Dense executes one dense search, BM25 executes one lexical search, and hybrid executes both configured candidate searches and the existing RRF implementation. `RetrievalBackends.from_hybrid` shares that implementation and candidate depths, currently 10 dense and 10 BM25 with one-based ranks and RRF constant 60 at the standard settings. The historical router, pipeline and indexes retain their prior entry points.

`RequestRetrieval` caches raw backend rankings by exact cutoff within one normalized query and one backend configuration. Hybrid can reuse a preceding single-backend result when the backend and candidate depth match. The cache stores successful calls, including empty results. It does not substitute across depths, share across requests or cache fusion. Dense results expose documents with a null score, and BM25 and hybrid retain their existing scores. `SufficiencyAssessor`, `EscalationPolicy` and `GroundedAnswerer` specify boundaries and result types for stages 5–7. No policy, assessment, answerer, or abstention decision executes during an initial run.

`InitialTimings` measures monotonic wall time in nanoseconds for preprocessing, feature extraction, router inference, retrieval and total. Retrieval includes the selected search work, including dense embedding inside the dense backend when present, fusion, and result handling during retrieval. Total is measured directly and also includes request setup and accounting snapshot construction. Backend and fusion operation records include phase, cutoff, elapsed time, cache reuse and success. Call counts reflect backend attempts and exclude cache hits. The request can expose later escalation operations, while the initial accounting remains a fixed snapshot. The timing scope excludes application startup, index load, and future sufficiency, escalation, and generation unless they are separately measured.

## Exact ordered feature schema

All `query-only-v1` values are floats. Indicators are 0 or 1. Characters are Unicode code points after NFKC and whitespace folding. Tokens are Unicode alphanumeric sequences that may have internal hyphen, underscore, period, or slash separators. Case is kept for acronyms and ignored for token uniqueness and English cues. The extractor accepts raw query text or its preprocessing result.

| Position | Feature | Definition |
| ---: | --- | --- |
| 1 | `character_count` | Normalized query length |
| 2 | `token_count` | Number of tokens |
| 3 | `unique_token_count` | Distinct case-folded tokens |
| 4 | `unique_token_ratio` | Distinct tokens divided by tokens |
| 5 | `mean_token_length` | Mean token length in code points |
| 6 | `wh_opening` | Starts with what, which, who, where, when, why, how, whose, or whom |
| 7 | `starts_what_which` | Starts with what or which |
| 8 | `starts_who_where_when` | Starts with who, where, or when |
| 9 | `starts_why` | Starts with why |
| 10 | `starts_how` | Starts with how |
| 11 | `numeric_expression_count` | Bounded digit expressions with optional signed, separator and percentage syntax |
| 12 | `measurement_indicator` | Number with a recognized measurement suffix such as ms or GHz |
| 13 | `comparison_indicator` | Comparison vocabulary such as versus or difference |
| 14 | `definition_indicator` | Definition wording such as what is or refers to |
| 15 | `causal_indicator` | Causal wording such as why or due to |
| 16 | `procedural_indicator` | Procedural wording such as how can or configure |
| 17 | `technical_token_count` | Tokens containing a letter and a digit or internal separator |
| 18 | `acronym_count` | Bounded uppercase ASCII tokens of at least two characters, with digits allowed after the initial letter |
| 19 | `max_acronym_length` | Longest acronym length or zero |
| 20 | `quoted_span_count` | Quoted spans, including curly quotes and backticks |
| 21 | `question_mark_count` | ASCII question marks after normalization |
| 22 | `punctuation_count` | Code points in Unicode punctuation categories |
| 23 | `compositional_marker_count` | Cues such as both, respectively, and given |

These heuristic signals can miss paraphrases and are primarily English-oriented. They do not measure term rarity or query-corpus fit. Document frequency, IDF, corpus vocabulary and similar statistics would require a separate corpus-aware feature schema with an explicit fit scope. Annotation metadata, answers, gold evidence, source IDs, test outcomes and retrieval calls are outside the feature interface.

## Router contracts

All routers expose `select(QueryFeatures) -> Strategy` and a JSON-compatible `descriptor()` using `query-router-v1`. `FixedRouter` supports each strategy. `RuleRouter` uses hybrid for comparison or at least two compositional cues, BM25 for number, quotation or acronym cues, dense for causal, definition or procedure cues, and hybrid otherwise. This ordering is a deterministic comparator. `ClassifierRouter` accepts supplied decision-tree, logistic-regression, random-forest or other lightweight estimators with a one-row `predict` interface and action labels. It checks estimator feature metadata when provided. `router_from_descriptor` resolves a recorded model ID through a trusted caller-supplied registry. It does not load serialized model objects. For future reproducibility, retain model and library provenance and use the same extractor and ordered numeric input in fitting and inference.

## Offline cost and quality objectives

- For one gold chunk, Hit@k and reciprocal rank answer whether and where a relevant result occurs. For multi-item evidence, any-hit can miss essential facts. The coverage utility treats each gold group as an alternative jointly sufficient chain. Each required item has one or more approved chunk equivalents. It reports the highest covered-item fraction over groups and whether any one group is complete. An explicitly mapped chunk can cover more than one item when it actually supplies both facts. Duplicate ranked chunk IDs are removed before the cutoff. Keep raw retrieval metrics and completeness separate when reporting.
- A candidate utility adds weighted reciprocal rank, coverage fraction and full-group credit, then subtracts weighted milliseconds, actual backend calls and escalation probability. The helper has no calibrated weights. Report separate quality and cost measures and compare Pareto trade-offs against fixed hybrid and the other fixed and rule-based baselines. If tuning weights, choose them on training and group-separated validation or based on a predeclared resource constraint. Freeze them and the tie tolerance before held-out evaluation.
- For answerable queries with a hit under any strategy, the preferred actions are all actions within the specified tolerance of maximum utility. Report strategy selection within that set and the continuous utility regret from the maximum. The weights can prefer a cheaper action despite a loss in quality, so report quality regret and group completion alongside cost-aware regret in a future study. All-strategy misses are counted separately and have undefined routing credit and regret in the helper. Missing or out-of-scope gold needs a separate answerability or abstention protocol.
- For later timing, use matched queries, repeated randomized strategy ordering, documented warm-up and hardware, and record which timing includes routing, cache, embedding, and escalation. Estimate escalation probability only from an independently specified policy and suitable validation behavior. Reserve the agreed held-out split and account for document and evidence connections. Phase 4A tests only synthetic outcomes and mocked retrieval.
