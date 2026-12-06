# Phase 3C indexing for academic-multidomain-v1

The release's Phase 3B corpus and subset manifests remain the inputs. The
Phase 3C outputs are in extracted and indexes/retrieval-minilm-v1 within that
release. The 10- and 25-paper resources filter the exact same authoritative
50-paper chunk records. Historical source documents, Chroma collections, and
Phase 2 runs are separate.

## Source text and offsets

PyMuPDF extracts page text without OCR, table conversion, or external
processing. The original extracted string is in page-provenance.json. The
canonical pages.json stores the same string after trimming only its leading
and trailing Unicode whitespace, as in the historical PDF loader. A
half-open offset pair maps this normalized page back to the original
extracted string. An original-document chunk span is the sum of the
original page's left trim and the chunk offsets.

The span-tracking implementation follows the installed LangChain
RecursiveCharacterTextSplitter rules. It keeps the separator at the start,
tries blank lines, newlines, spaces, and characters in order, uses 800
characters with overlap configured at 150, and trims chunk edges. Each
page's emitted chunk texts were compared with the installed historical
splitter before publication. The overlap setting is applied within
recursive windows, so neighboring chunks need not have an exact
150-character overlap. The chunk IDs bind the source document, page,
half-open span, content SHA-256, and preprocessing fingerprint. Flagged
pages and their chunks remain available for review.

## Models and resources

The embedding command loads the pinned local all-MiniLM-L6-v2 snapshot by
its revision directory with offline settings. The shared embedding wrapper
replaces line feeds with spaces for encoding. The model's Normalize module
produces near-unit-length vectors with the wrapper's extra normalization
disabled. The SQLite cache stores checked float32 vectors and original
token counts, keyed by content hash within one complete model and runtime
configuration fingerprint. Input tokenization is recorded before truncation.
Over-limit chunks keep their full stored text for BM25 and evidence review.

Each subset owns its own Chroma directory and collection, and a JSON/gzip
BM25 resource with its own document frequencies, inverse document
frequencies, document lengths, and weights. The latter restores the
existing Okapi scoring implementation without an executable serialization
format. Dense resources use L2 and record the actual 100 construction ef,
100 search ef, and 16 maximum neighbors. BM25 uses the shared tokenizer and
parameters. Hybrid uses the shared RRF implementation and stable tie order.
Builds insert chunks in authoritative order and verify every stored vector,
ID, text and metadata record. The paper and chunk SHA-256s are in the
manifests. HNSW bitwise determinism was not measured.

The closed Chroma SQLite database also passes a full integrity check. During
recovery, that check found invalid derived full-text postings in all three
new databases. The repair rebuilt those postings from the existing SQLite
text and verified that other table contents and the FTS source text were
unchanged. The original SQLite digests and repair provenance are in each
index manifest. The same five diagnostics reproduced all saved rankings.

## Commands

Run from the rag-service repository with the existing local environment.
Use a new version or remove an intentionally discarded in-progress stage
through the normal project workflow. Completed artifact paths are protected
from silent replacement. Reinvoking build verifies existing published
subsets and builds only absent ones.

    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.index_pipeline extract data\benchmarks\academic-multidomain-v1
    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.index_pipeline embed data\benchmarks\academic-multidomain-v1
    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.index_pipeline build data\benchmarks\academic-multidomain-v1
    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.index_pipeline smoke data\benchmarks\academic-multidomain-v1
    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.index_pipeline report data\benchmarks\academic-multidomain-v1

Smoke reopens cleanly shut-down, byte-verified disposable index copies so
published file hashes remain stable. It records five manually written
operational diagnostics. These strings are excluded from any future training,
validation, or test question set. The checks establish resource consistency.
They provide no retrieval-quality or adaptive-routing measurement.

Extraction text, caches, and index files are local and Git-ignored. Respect
the underlying papers' text redistribution terms. The machine-readable and
human-readable indexing reports live alongside the version manifests.
The integrity report records the verified artifact inventory and the
evidence used to check previously completed phases.
