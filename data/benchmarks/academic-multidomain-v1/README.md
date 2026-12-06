# Academic multidomain benchmark corpus v1

This is a document collection for future Adaptive RAG experiments. It is
separate from the original historical corpus and from the manuscript's
literature review. No questions, answers, extracted chunks, vector indexes,
or benchmark results were generated in Phase 3B.

## Provenance and validation

The [candidate manifest](candidate-manifest.json) was created before PDF
transfer. It contains 50 planned primary candidates and 10 same-domain
reserves, together with verified publication metadata and official
full-text links. The acquisition traverses each domain's plan in order
and uses its reserves only when needed. The [historical review](historical-corpus-review.md)
records the treatment of all ten old files. The arXiv RAGRouter-Bench is a
separately acquired, named preprint edition of a work represented in the
historical corpus by an anonymous submission.

The downloader checks source robots policies, limits redirects to approved
paper endpoints, paces requests per host, applies timeouts and bounded
retries, honors Retry-After, and caps the response at 32 MiB. The acquisition
tests PDF format and extraction, checks the verified title against the first
two pages, and checks duplicates by stable identifiers, normalized title, and
content hash. A paper must have at least five pages, 70% usable pages, and
8,000 extractable characters. Extracted character counts use stripped page
text. Per-page usable, short, and poor-extraction flags are heuristic.
Their presence does not by itself establish an error in reading order or
semantics. Validation warnings and rejected records remain visible.

## Files

- [Corpus manifest](corpus.json) follows the Phase 3A document schema.
- [Complete selected paper table](acquisition-report.md) and [CSV](selected-papers.csv)
  give titles, years, venues, primary domains, stable source IDs and official links.
- [PDF validation](acquisition/pdf-validation.json), [counts](acquisition/summary.json),
  and [rejected records](acquisition/rejected-documents.json) hold the supporting data.
- [Extraction review](acquisition/extraction-review.json) describes flagged pages
  and records the limits of automated text extraction.
- [Domain counts](domain-distribution.csv), [years](publication-year-distribution.csv),
  [CSL JSON references](references.csl.json), and [PDF checksums](SHA256SUMS.txt)
  provide machine-readable release metadata.
- The [10](subsets/corpus-10.json), [25](subsets/corpus-25.json), and
  [50](subsets/corpus-50.json) subset manifests use seed 20261205. The algorithm
  sorts each domain by SHA-256 of the seed and document ID, then takes prefixes
  of a round-robin sequence. The 10-paper subset belongs to this new corpus.
  For future common-query scalability experiments, all gold evidence required to
  answer a retained query must exist in the smallest corpus. The subset
  function supports additional sizes and documents without building indexes.

Chunk counts are estimates based on 800-character windows with 150-character
overlap, calculated separately for each usable extracted page. The corpus
manifest's actual chunk count is null pending extraction and chunking. The
source coverage is balanced by primary topic, but the collection is weighted
toward the selected venues and years. Technically accessible text still needs
human assessment before it can support benchmark questions.

## Local use and resume

Raw PDFs are under source/pdfs and excluded from Git, including those that
have open licenses. Do not redistribute files unless the paper's terms
permit it. ACL and PMLR publish CC BY 4.0 policies for covered proceedings.
The selected USENIX editions are publicly available and the authors retain
copyright. The author-deposited preprint is available under the recorded
arXiv posting license. Open access alone supplies no blanket permission
for redistributing the USENIX or arXiv copies or third-party content.

Run from the rag-service repository with the existing virtual environment.

    .\.venv\Scripts\python.exe -X utf8 -B -m app.benchmark_data.acquisition data\benchmarks\academic-multidomain-v1

The acquisition state pins the candidate manifest. Resume verifies file
hashes and skips verified acquisitions. Use --retry-failed to reattempt
failed network transfers under the same plan. If the official host is
unreachable, use the candidate's verified publication page to obtain the
specified PDF without bypassing access restrictions. Save it locally under
the manifest filename and rerun the command to validate it. A locally
provided file without a verified acquisition date is recorded with null for
that date.
