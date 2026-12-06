# Phase 4E exploratory router comparison

This experiment uses the sealed Phase 4D training and validation retrieval observations. It does not support confirmatory claims or promote an exploratory model into the application. The 49 held-out questions were excluded from training, scoring, diagnostics, and live execution. The original candidates, annotation ledgers, and parent observations remain unchanged.

## Population and runtime features

The exact question versions, split memberships, evidence-linked components and ordered query-only-v1 vectors are verified against the candidate catalog and sealed Phase 4D records. Each saved vector is re-extracted from the raw question text. Stored supervision is also reproduced from the authorized Phase 4D metric rows. Fitted models receive only the 23 query-only values. Categories, difficulty, answerability, corpus IDs, reference answers, gold evidence and retrieval results are outside the feature matrix. Those fields may be used offline for scoring, constructing targets, or diagnostics.

There are 138 eligible training and 45 eligible validation records. Fitting and grouped CV use the 95 informative training records. This also applies to ridge for comparable fit populations. The 43 training and 13 validation all-strategy misses are retained in saved-ranking retrieval evaluation and recovery analysis. They have no preferred class and no utility-regret value. Classification accuracy uses the 32 informative validation rows. Unique-best accuracy uses only rows with one preferred action for its objective.

## Objectives, targets, and selection

The Phase 4D objectives retain their original semantics. Reciprocal rank maximizes canonical RR@5. Complete evidence maximizes the binary span-group indicator. Quality-first compares group completion, span fraction, RR, fewer actual backend calls, and lower wall time rounded to one millisecond, in that order. Nominal utility adds RR, group completion, and half the span fraction, then subtracts 0.10 times retrieval wall time in units of 100 ms and 0.05 times backend calls. Quality terms are in [0, 1]. Utility is a dimensionless, provisional score. Absolute tolerance is 1e-9 for preferred sets.

Direct classifiers compare two single-label policies over the same preferred strategy set. The original Phase 4D order is dense, BM25, then hybrid. The cost-secondary policy first prefers fewer actual backend calls and then lower retrieval time rounded to whole milliseconds, with the same final ordering. Both policies can bias class counts, and the second uses noisy timing on some ties. Preferred-set accuracy retains all acceptable strategies regardless of the single-label policy.

The study fits decision tree, logistic regression, random forest, and gradient boosting over three settings each, for all four objectives and both label policies. Two multi-output ridge models predict either nominal utility or canonical RR for each of the three strategies and select the largest prediction. Near-ties in prediction use the fixed strategy order. Uniform random is evaluated as its exact expected action distribution, including fractional confusion counts. The oracle uses saved outcomes and is an offline reference. It cannot be deployed as a router.

Training-only grouped cross-validation uses the largest feasible stratified fold count through five. It searches a fixed set of seeds for class representation while keeping leakage-connected components intact. If all strictly stratified options fail, it uses grouped folds and records the fallback. Models and scalers are re-fitted inside each fold. Balanced weights for trees, forests, and logistic regression use only the fold labels. The other families use their declared unweighted fits. Group assignments, fold-level IDs, hyperparameter grids and out-of-fold predictions are retained.

Hyperparameters are selected by the mean objective across held-out training-fold predictions, then by preferred-set accuracy, then by grid order. The two direct live entrants are the training-CV leaders for quality-first and nominal utility. The third is utility ridge. The 45 eligible Phase 4D validation records are scored once for the locked configurations. Earlier Phase 4D summaries had already exposed aggregate exploratory validation behavior, and this validation partition remains development data. All model artifacts were hash-checked and round-tripped against the informative training set. Load the joblib artifacts only from this trusted and verified local run with the recorded dependencies.

## Timing, sensitivity, and diagnostics

The predeclared sample matches ten authorized training and ten validation questions across fixed dense, BM25 and hybrid, the lexical rule and the three learned contenders. Three separate training questions warm the backends and estimator path. Each matched query runs three times in seeded randomized method and query order. The run uses the pinned local model and a checksum-verified disposable copy of the existing 50-paper index. It records Phase 4A preprocessing, feature extraction, inference, retrieval and directly measured total time. Fixed controls also pass through the shared feature path. Backend operation records confirm that an initial dense or BM25 action never spends a call on the other backend.

The saved-ranking comparison replays the authorized independent top-5 outcomes and records original retrieval costs as offline observations. It does not time a saved lookup as live adaptive retrieval. The matched Pareto tables combine quality measured on exactly the same saved-ranking query IDs with actual call counts and median live initial retrieval time. The validation-only matched subset has ten queries. Separate whole-validation quality results have 45. Pareto axes are MRR, complete span coverage, calls, and initial wall time. None of these timings includes sufficiency, escalation or generation.

Timing sensitivity recomputes labels using three observed repetition medians when all methods have matched repeats. It prefers common-query repeats when smoke repeats also exist. Missing repeats are left missing. Weight sensitivity multiplies the two nominal cost terms by 0, 0.5, 1 or 2. It rescales frozen decisions and recalculates the oracle and regret without tuning on validation.

Recovery uses the separately executed expanded top-20 rankings, scored at prefixes 10 and 20 for the original independent-top-5 all-miss records. Reported any support, partial-only support and complete groups are offline opportunities. They do not measure the live escalation pipeline.

Dense and fusion diagnostics compare saved top-5 results. Technical typography, acronym, number, title-case entity and query-length signals are surface heuristics. The query–annotated-quote lexical overlap below 0.25 is a paraphrase proxy and does not identify manually verified paraphrases or entities. Document truncation comes from existing annotation metadata, and query embedding token counts come from the pinned cached tokenizer. Fusion rank shifts report shared top-5 chunks and changes in canonical RR. They do not reconstruct unobserved candidate rankings. Stratified effects, cost-weight sensitivity and component-bootstrap intervals are exploratory and do not establish causes or generalization.

## Execution and artifacts

Run from rag-service with the existing environment and pinned local cache.

```powershell
.venv\Scripts\python.exe -B -m unittest discover -s tests -q
.venv\Scripts\python.exe -B -m app.evaluation.phase4e train
.venv\Scripts\python.exe -B -m app.evaluation.router_live --run '<new Phase 4E run>'
.venv\Scripts\python.exe -B -m app.evaluation.phase4e evaluate --run '<new Phase 4E run>'
.venv\Scripts\python.exe -B -m app.evaluation.phase4e seal --run '<new Phase 4E run>'
```

The seal step requires a final protected-verification record. The sealed folder provides model descriptors and hashes, selection and fold manifests, training and validation metrics, prediction and timing logs, failure recovery, diagnostics, paired statistics, CSV and LaTeX table sources, and a PGFPlots figure source. The publication sources are standalone inputs for later document preparation. The manuscript was not changed.
