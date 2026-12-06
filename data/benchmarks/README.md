# Versioned benchmark data

Place each future benchmark release in its own directory under this path.
The directory tree below describes the contract. It contains no newly
acquired documents, questions, indexes, or results.

    data/benchmarks/<benchmark-version>/
      corpus.json                     source manifest and preprocessing configuration
      source/pdfs/                    local PDF bytes, subject to access rights
      extracted/pages.json            persisted one-based page text and text hashes
      extracted/chunks.json           stable chunk spans and content fingerprints
      candidates/questions.json       intake records and source provenance
      annotations/questions.json      reviewed answers and gold evidence groups
      annotations/sufficiency.json    independent human context judgments
      splits/                         separate protocol/seed assignment manifests
      validation/                     structural reports and human review records
      indexes/<index-version>/        searchable indexes pinned to this release
      runs/<run-id>/                   results, timing, and experiment provenance

Version 1 uses strict JSON records defined in app/benchmark_data/schema.py.
The extracted and annotation files each use an object with schema_version,
benchmark_version, and records. Unknown bibliographic information is JSON null.
Gold answers and evidence are stored with reviewed questions and retain source
provenance. Release manifests reference stable IDs and SHA-256s. Keep licensed
PDFs, nonredistributable quotations, and generated bulk artifacts local unless
release permissions have been verified. Never point these paths at the
historical data/evaluation or data/chroma directories.

Run from rag-service. These commands print JSON and take no action on source
documents, indexes, or question files. Save stdout to a new file inside an
appropriate version's splits or validation directory when preparing a release.

    .\.venv\Scripts\python.exe -B -m app.benchmark_data inspect-pdf <file>
    .\.venv\Scripts\python.exe -B -m app.benchmark_data check-corpus <version-dir> --scan-pdfs
    .\.venv\Scripts\python.exe -B -m app.benchmark_data plan-split <version-dir> --protocol fixed_corpus --seed 42 --ratios .6 .2 .2
    .\.venv\Scripts\python.exe -B -m app.benchmark_data validate <version-dir> --protocol fixed_corpus --split-manifest <split-file>

Use unseen_document for the document-disjoint protocol. Hard validation
failures return a nonzero status. Inspect warnings and carry out human review
before approving any records. See [design and construction plan](../../PHASE3A-BENCHMARK-DESIGN.md).
