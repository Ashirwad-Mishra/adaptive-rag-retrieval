# Phase 3A benchmark design and construction plan

## Corpus intake and identity

Build a fixed searchable collection of roughly 30–50 validated research papers.
Use peer-reviewed or clearly identified primary research with a verifiable
publisher, repository, DOI, or stable archive identifier. Cover dense and
sparse information retrieval, hybrid and adaptive RAG, long-context and
multi-document reasoning, evidence attribution, and factuality or abstention.
Include different research teams, venues, years, problem domains, and paper
lengths. Review families of preprints, published versions, and companion papers
for near-duplicate content before selection. Retain one edition when copies
would create leakage. Avoid selecting papers for which access or recorded
provenance cannot be verified.

Record the source URL, acquisition date, rights or access terms, exact bytes,
hash, extraction counters, and status in corpus.json. Record verified title,
authors, publication year, and DOI or a namespaced source identifier when
available. Record unknown facts as JSON null. PDF embedded metadata alone is
insufficient to verify bibliographic claims. Link to restricted papers and
keep their local copies and potentially restricted evidence quotations out
of redistribution. Review license and quotation permissions with the research
team before any release.

A document ID contains the SHA-256 of the acquired PDF bytes. Renaming or
moving the file preserves the ID. Replacing the bytes creates a new identity.
Different PDFs referring to the same DOI or source identifier are flagged for
human edition review. A stable chunk ID hashes its document ID, one-based page,
zero-based half-open character offsets in the persisted page text, exact span
hash, and preprocessing fingerprint. Extraction version, normalization,
chunking settings, and other declared preprocessing parameters enter that
fingerprint. Persist the extracted page strings verbatim after the declared
normalization. Repeated text at different offsets has different IDs. Adding
an unrelated document does not change existing IDs. When text or preprocessing
changes, publish a new version and revalidate evidence. The historical IDs
use their existing scheme.

The local PDF scanner distinguishes failed, corrupt, empty, encrypted, and
unusable extraction cases and flags image-only, short, garbled, and likely
metadata/reference pages. Thresholds are review signals. For the historical
RAG2 IEEE PDF, local inspection showed one visible page, two displayed images,
no fonts and zero extractable text. The original loader returned one empty
page record and the original splitter emitted zero chunks. The saved index
contains no matching document_name. The existing ingest path has no OCR step.

## Questions and evidence

Use a stable ID derived from an immutable intake key and a namespace. Preserve
it through editorial revisions. Use a stable family ID to group paraphrases,
reformulations, template variants built from the same fact, and near-duplicates
confirmed by reviewers. Every validated item needs independent human approval.
Keep the draft, provenance and decisions in the appropriate version-local
artifacts. Structural checks confirm identity and quotations, but a reviewer
must verify answer correctness, evidence necessity, clarity and ambiguity.

Answerability labels are single_passage, multiple_passages (within one
document), multiple_documents, and unanswerable. Every evidence group is
one sufficient alternative. Within each group all its evidence items are
jointly necessary. Across groups any complete group suffices. Each item
contains document, one-based page, chunk, offsets within the page, and an exact
supporting quotation. The union of the annotated chunks is available for
retrieval metrics and does not imply that each chunk alone answers the
question. Unanswerable questions have null gold answer and an empty evidence
list. They retain provenance documents for split grouping and are excluded
from ordinary retrieval denominators. Use them later for abstention evaluation.

| Category | Definition | Synthetic example |
| --- | --- | --- |
| Definition | Meaning of a named term | What does the atlas call a frost clock? |
| Factual | A directly stated property or value | How many bells does the toy clock have? |
| Conceptual | Explain a stated principle or interpretation | Why does the teaching model use two colors to describe states? |
| Causal | Identify a supported cause or mechanism | What made the toy reservoir stop draining? |
| Comparative | Compare entities on a shared dimension | Which mock rotor turns faster under the same load? |
| Procedural | Describe an ordered process | How is the paper lantern assembled in the tutorial? |
| Multi-hop | Combine at least two distinct, necessary evidence units | Join a fictional dispatch table with a separate vessel inventory to identify the assigned cargo. |

Difficulty is separate from category. Easy items have direct evidence and low
inference load. Medium items require careful localization or interpretation.
Hard items require multiple constraints, careful ambiguity resolution, or
several evidence units. Ensure the synthetic multi-hop pattern is only scored
as multi-hop if no one passage answers it and the evidence combination is
genuinely necessary. Have reviewers independently verify unanswerability,
checking plausible alternative expressions and evidence throughout the indexed
corpus. Avoid trivia or artificial template clues that distinguish unanswerable
questions.

## Splits and validation

Protocol A tests new questions over a fixed searchable corpus. Group questions
connected by family, duplicate or near-duplicate wording, evidence group,
shared chunk ID or exact chunk text, or overlapping gold chunk spans on the
same document/page.
Transitive relationships remain together. The lexical near-duplicate detector
uses normalized word sequences and flags a similarity of at least 0.88 for
queries with five or more tokens. Human review should catch semantic
paraphrases that lexical matching misses and confirm suspected false positives.

Protocol B adds edges for every referenced source or gold document, including
documents in alternative evidence sets. Multi-document questions join those
document groups transitively. All indexed documents remain searchable at
inference. Questions originating from held-out documents stay out of router
training and tuning. Both protocols allocate connected components, largest
first with seeded tie ordering, using size/category/difficulty deviations as a
heuristic. Report actual counts, deviations, largest component and document
coverage. Review large components. If a usable holdout is impossible, revisit
future question construction and document selection rather than cutting
components. Use only train/validation during model development. Freeze both
protocol manifests and the approved dataset before opening the test metrics.

## Sufficiency annotation

Assign a stable context ID from benchmark version, question ID, ordered
chunk IDs and ranks. Show annotators the context and question with retrieval
strategy hidden. Collect a human sufficiency verdict, per-group covered
and missing evidence items, and rationale. Give annotators the ability to
mark ambiguous or disputed. For approved use, require a different reviewer.
A covering passage can be a retrieved overlapping chunk that contains the
exact annotated span. Coverage flags disagreements for adjudication and
does not replace human judgment. Include independently labeled sufficient
and insufficient contexts for the same question and vary distractors,
ordering, missing hops, and answerability. Record malformed model output
separately as operational status. It never acts as the human verdict.

## Provisional construction targets and resources

| Category | Questions |
| --- | ---: |
| Definition | 65 |
| Factual | 90 |
| Conceptual | 90 |
| Causal | 65 |
| Comparative | 55 |
| Procedural | 55 |
| Multi-hop | 80 |
| **Total** | **500** |

Start with about 150 easy, 225 medium, and 125 hard items. Within the 500,
target about 50 unanswerable questions distributed across applicable non-multi-hop
categories, and, among the multi-hop items, roughly 50 within-document and
30 cross-document. Aim for 300/100/100 train/validation/test, subject to
group isolation and adequate document diversity. Prioritize verified evidence and
viable held-out groups over meeting counts. Pre-plan cross-paper evidence
within intended document groups to avoid a single giant connected component.

For planning only, budget about 650 drafts for 500 approved items. At 2–4
minutes per screening pass, 6–10 minutes per approved item to establish the
answer and evidence, and 5–8 minutes of additional independent review per
validation/test item, this is about 89–153 person-hours before corpus intake,
disagreements, spot checks on train items, or separate context sufficiency
annotation. Approve train items independently as well and add the associated
review effort, approximately 25–40 hours at five to eight minutes each.
For 200–400 context records, two reviewers spending five to eight minutes
per record add about 33–107 hours. Use a small pilot to calibrate estimates
and agreement.

If LLM-assisted drafting is later authorized, ten drafts per request implies
about 65 initial calls or 78–91 with a 20–40% retry allowance. At an assumed
8,000–16,000 input tokens and 1,000–2,500 output tokens per request, plan
roughly 0.62–1.46 million input and 0.08–0.23 million output tokens for this
drafting pass. Human adjudication is required. No API usage or costs were
measured for Phase 3A.

Reserve roughly 0.1–0.6 GB for PDFs and extracted text, and several GB for
local versioned indexes, snapshots, and experimental outputs. Actual sizes
depend on document length, image content, dimensions, and index duplication.
Watch for duplicate papers, evidence overlap, extraction artifacts,
synthetic phrasing shortcuts, domain imbalance, annotation drift, incomplete
judgments, and evaluation overuse. Report per-document and per-category
counts, the review rubric, adjudication outcomes, and held-out isolation.
