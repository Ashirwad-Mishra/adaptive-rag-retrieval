# Adaptive RAG reproducibility

Phase 1 corrects the feature contract and how new runs are recorded. The current
100-question benchmark, the older 20-question artifacts, and the committed
30-question comparator retain their original contents and split assignments.
No full evaluation was performed in Phase 1.

## Feature contract

Schema version **1** defines 22 ordered, finite real values.

| Positions | Features |
| --- | --- |
| 1–10 | query_length, unique_terms, unique_ratio, question_mark, contains_what, contains_why, contains_how, contains_compare, contains_advantage, contains_definition |
| 11–15 | dense_top_score, dense_second_score, dense_score_gap, dense_score_mean, dense_score_std |
| 16–20 | bm25_top_score, bm25_second_score, bm25_score_gap, bm25_score_mean, bm25_score_std |
| 21–22 | overlap_count, overlap_ratio |

The shared extractor takes Chroma distances and BM25 scores in their returned
order. It negates each dense distance once and preserves BM25 scores. For a
single result the second score equals the first. Empty lists have zero-valued
statistics. The standard deviation is the population standard deviation and
overlap_ratio is Jaccard similarity over unique chunk IDs. The router requires
all 22 keys, rejects extras and non-finite or nonnumeric values, and orders
them canonically regardless of mapping insertion order.

New feature datasets are JSON objects with feature_schema_version, feature_names,
and rows. A row needs an explicit train or test split. Only train rows are used
for fitting. Unknown or missing split markers are errors. The pipeline accepts the
exact unversioned Phase 0 feature dataset by matching its SHA-256. This file was
already produced with negated dense scores and has explicit splits. Other
unversioned files require a verified migration or a future regeneration. The
versioned format also rejects unknown versions and declared feature-name orders.
The default pipeline uses the audited baseline file when present and accepts a
specific v1 run artifact through its feature_path argument. The router is fitted
in memory. There is no serialized model loader. New result reports and feature
datasets identify the schema used by that run.

## Environment and configuration

The installed package snapshot in environment-snapshot.json describes the
environment observed during Phase 1. It includes the local embedding cache
revision and the stored configuration of the preserved experiment collection.
These observations do not establish the historical run environment or the
embedding revision used to build the preserved index. requirements.txt pins
direct runtime dependencies and required backend packages. The test suite
uses unittest from Python 3.12. No environment changes were made.

app/research_config.py contains the shared chunking, retrieval, fusion, and
router parameters. The 800-character chunks, 150-character overlap,
all-MiniLM-L6-v2 embedding, cutoff 5, hybrid candidate depths 10 and 10,
RRF constant 60, and the depth-3 tree with seed 13 remain in effect.
The training label and tie order, metric and latency accounting, and live
evidence checking, prompt, and escalation behavior are preserved.

## Entry points

Run commands from the rag-service directory. The isolated test command is

    .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v

For a future authorized benchmark, the authoritative entry point is

    .\.venv\Scripts\python.exe -B -m app.evaluation.evaluate_retrievers

Use --help for the question file, documents, existing index, and output-root
arguments. The former data/evaluation/evaluate_retrievers.py entry point
delegates to the same command. app.adaptive.build_feature_dataset uses the
same command and produces a versioned feature export alongside the report.
calculate_baseline.py continues to summarize the historical 20-question
results. The consolidated report includes all query rows, held-out summaries,
corpus counts, category and routing diagnostics, and failure cases.

Each invocation uses a unique directory under data/runs by default. It captures
the dataset bytes actually used, corpus PDF and index SHA-256 hashes,
configuration, package versions, current host information, Git commit and dirty
status, output paths, and lifecycle status. It records only the failure type
when an exception occurs. Existing historical outputs are never target paths.
The evaluator opens a verified temporary copy of the saved Chroma index,
requires its saved chunk IDs and text to match the corpus, and performs no
index rebuild. The source inputs should be kept quiescent for future benchmark
runs. Provider credentials and environment variables are excluded from
manifests. Model and historical environment provenance remain incomplete.
