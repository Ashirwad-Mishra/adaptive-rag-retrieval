# Phase 4F.1B routing collapse and mitigation

This is exploratory development on previously viewed Phase 4D validation outcomes. The 49 held-out questions were not executed or scored. The prior 4D, 4E and 4F.1 artifacts and runtime defaults remain unchanged.

## Opportunity and failure diagnostics

The analysis reports each strategy's unique-best and shared-best frequency under the four Phase 4D objectives, observed RR, complete and fractional span coverage, costs, and query-level Pareto membership. A strategy is dominated only if another ties or improves its RR, complete coverage and fractional coverage, uses no more calls or measured retrieval time, and improves at least one dimension. Training summaries are split into all 138 rows and 95 informative rows. The archived reciprocal-rank ridge's original and standardized coefficients, intercepts, observed and predicted RR margins, and input scaling are retained. Archived classifier probabilities are reported as scores, with no direct comparison to observed utility. Candidate out-of-fold score residuals use the actual output target for RR or utility models. Parent predictions are descriptive and are not out-of-fold predictions on all training cases.

Reusable safeguards report zero selection, concentration at 95% or more, no selection among at least three unique opportunities, absolute mean score bias of at least 0.05 in the appropriate target, and mean regret of at least 0.25 over at least three unique utility opportunities. These thresholds are diagnostic. No score, target, fold, model or runtime choice is adjusted to meet a quota.

## Feature representations and learning

Query-only-v1 is unchanged. Query-only-v2 adds 10 fixed lexical features to the original 23. The extras include content and long-token fractions, token entropy, uppercase and mixed-case fractions, alphanumeric structure, separators, path-like tokens, numeric tokens, and quoted-text fraction. The numeric-only v2 ablation isolates the handcrafted additions. The lexical v2 profile appends separate L2-normalized word uni/bigram and character 3–5-gram TF-IDF blocks. These blocks use minimum document frequency two and vocabulary caps of 160 and 240. Scaling, vocabulary, IDF and class balancing use fit-fold rows only. The representation sees only query text. Reference answers, source identifiers, retrieval outcomes, and annotator fields are outside the query-only runtime inputs.

Semantic MiniLM routing features were considered and deferred to isolate lexical and supervision changes on this small population, without adding a second inference path. The live run measures the existing dense backend's MiniLM inference separately within retrieval. All tested routers use zero routing embeddings and zero embedding reuse. This does not test whether shared semantic representations would help.

| Supervision | Target and scope |
| --- | --- |
| Standard ridge | Predict each route's canonical RR on informative rows |
| Weighted ridge | Same RR target with bounded, mean-normalized inverse training support weights, allocating tied preferred mass fractionally |
| Class-balanced logistic | Canonical preferred label on informative rows with fold-fitted class weights |
| Tie-aware logistic | One unit of training weight per informative query divided equally over its preferred labels |
| Direct utility ridge | Predict nominal Phase 4D utility on all rows, retaining costs on all-miss rows |
| Pairwise ridge | Regress signed RR win, tie, or loss for the three unordered strategy pairs, then aggregate signed votes |
| Decomposed cost-aware ridge | Predict RR, complete and fractional coverage and elapsed time per strategy, then apply nominal utility with known backend call counts |

Utility uses RR + complete coverage + half the fractional coverage, minus 0.10 per 100 ms of retrieval and 0.05 per backend call. Estimated decomposed quality is clipped to its valid interval and predicted latency to a nonnegative value. All-miss rows contribute real costs to utility targets and receive no categorical preference. The model grid is limited to two regularization values per new configuration.

## Controlled comparison and validation

Matched controls compare the same depth-3 decision tree on the same 95 informative rows and historical deterministic targets with either v1 text features or the original retrieval-aware features. A second matched pair uses the same fixed-alpha RR ridge with the same 95 rows. The original 4F.1 tree trained on 138 rows stays separate. Retrieval-aware call counts use its two compulsory shallow backend calls and two more for hybrid. Matched control costs are execution requirements and saved replay, not a second live latency experiment.

All models use the same leakage-component-separated folds. Stratification includes an all-miss stratum solely for partitioning. Grid selection maximizes training-fold MRR or nominal utility as predeclared for the learner, followed by secondary mean quality or cost measures. The quality and utility shortlist positions can select the same candidate. The shortlist was frozen before scoring the previously exposed validation population. Other new models are compared only out of fold. Validation quality includes all 45 authorized rows, while preferred-set accuracy and regret exclude the 13 all-strategy misses. Paired intervals resample leakage components.

The live run uses the exact 20 matched IDs and three warmup IDs from Phase 4F.1, with fresh seeded randomized order and three repetitions. It includes fixed dense, BM25 and hybrid, the archived Phase 4E RR ridge and the training-selected query-only model. Archived ranks are verified against each timed live route. Feature extraction, router inference and complete initial wall time are logged. Dense embeddings are nested within retrieval time. Matched quality-cost tables give separate validation-only and pooled estimates using exactly the same IDs for both endpoints. Costs exclude evidence assessment, generation and escalation.

## Execution

From rag-service with the existing offline environment:

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4f1b train
.venv\Scripts\python.exe -B -m app.evaluation.phase4f1b evaluate --run '<new run>'
.venv\Scripts\python.exe -B -m app.evaluation.phase4f1b seal --run '<new run>'
```

Seal requires the protected-inventory and final test verification record. Local joblib files should only be loaded from the trusted sealed run with its recorded dependencies.
