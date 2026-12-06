# Phase 4B and 4C adaptive RAG

The new `AdaptivePipeline` connects query-only routing to evidence sufficiency, bounded escalation, grounded generation, and abstention. It uses existing retrieval backends and the existing text-provider interface through dependency injection. It does not initialize an index, download a model, fetch a benchmark, or select a provider at import time. The historical `RAGPipeline` remains available through its original entry point. [Historical pipeline](app/rag/pipeline.py) · [Diagram source](docs/phase4bc-architecture.mmd)

## Runtime evidence and context

1. Normalize the query and extract `query-only-v1` features. Select the initial strategy before executing retrieval. The retrievers receive normalized text. The assessor and generator receive the original user query.
2. Construct a plan with an output cutoff and one or two backend depths. Dense or BM25 executes alone when selected. Hybrid uses the existing RRF implementation. With the existing configuration, hybrid uses 10 dense and 10 BM25 candidates and RRF constant 60 with one-based ranks. [Query-only retrieval](app/rag/query_routed.py) · [Phase 4A feature schema](PHASE4A-QUERY-ROUTING.md)
3. Combine ranked results across completed rounds by rank, breaking equal ranks by earliest round. An evidence ID is `ev_` plus the first 24 hex characters of SHA-256 over canonical JSON for the whitelisted provenance and exact chunk text. The same input has the same ID regardless of ranking, score, or request. Provenance includes the corpus document ID, basename, page, original chunk ID, and available span offsets. Offsets are supplied by the index. Filename changes can change derived IDs.
4. Deduplicate identical IDs and exact text for the same known source and page. Keep distinct text from different locations or sources, including overlapping chunks with potentially complementary information. Known overlaps between supplied spans are recorded. Whole chunks that do not fit are excluded, and later smaller chunks can still fit. Every exclusion identifies the evidence ID, round, rank, reason, and any retained duplicate. This is a deterministic packing rule. It can exclude necessary evidence when limits are tight, even on answerable queries. [Context construction](app/rag/evidence_context.py)

## Evidence sufficiency

`evidence-assessment-v1` receives the original query, supplied evidence text, IDs, source metadata, rank and available scores, plus execution accounting at the Python boundary. The LLM receives the evidence block with rank, strategy, round and score. Neither path takes gold evidence, answers, human-assigned categories, difficulty, answerability, or evaluation outcomes. Dense results from the current search API carry no score in this path. BM25, RRF and dense scores have different meanings and should be analyzed separately.

| Assessor | Behavior |
| --- | --- |
| `AlwaysSufficient` | Forced positive control. The orchestration still requires nonempty context for generation. |
| `AlwaysInsufficient` | Forced negative control useful for studying escalation and abstention. |
| `LexicalHeuristic` | Empty context or unique query-token overlap below 0.20 gives insufficient. Other results are uncertain. Overlap and rank scores cannot establish semantic support. |
| `LLMAssessor` | Uses `evidence-assessment-prompt-v1` with a supplied existing provider. Tests use mocks. |
| `ClassifierAssessor` | Wraps a supplied estimator and model ID. `evidence-classifier-features-v1` contains ordered context item count, context JSON character count, unique query-token overlap, distinct source/page keys, retained overlap pair count and truncation indicator. Training can reuse the same extractor on separately labeled query–context pairs. No estimator was trained here. Predicted positive IDs are context-level candidates, without attribution to individual facts. |

The assessment states are `sufficient`, `insufficient`, `partially_sufficient`, `uncertain`, and `assessment_error`. Decisions record rationale, supporting IDs, missing information, unresolved requirements, contradictory IDs, optional uncalibrated confidence, and method/version. The prompt requires all essential query requirements to be covered for sufficiency. It treats query and document contents as untrusted data, asks for only one JSON object, and permits only supplied IDs. Validators reject malformed JSON, missing or extra fields, duplicate keys, out-of-context IDs, and incompatible evidence-state combinations. Provider failure is recorded separately from evidence insufficiency. Prompt instructions and output validation are protections for this research interface. Their effectiveness against misleading evidence or malicious prompt content has not been measured. [Assessment contract and prompt](app/rag/sufficiency.py)

### Offline evaluation

Supply aligned human labels for the exact contexts that were assessed. `classification_metrics` reports exact accuracy, a true-row/predicted-column confusion matrix, per-class precision, recall and F1, and macro averages over classes represented in the human targets. Macro averaging uses zero for an undefined per-class value in an included class. Individually undefined ratios and empty aggregates return null. Execution errors may appear in predictions and never serve as a gold class.

- False-sufficient rate uses true insufficient and true partial rows as its denominator. For these rows, it counts predictions of sufficient. True uncertainty is excluded from that denominator.
- False-insufficient rate counts explicit insufficient predictions among true sufficient contexts. Partial, uncertain and error predictions remain visible in separate confusion cells.
- Uncertainty and assessment-error rates use all assessed cases.
- Evidence coverage maps the actual supplied chunk IDs to independently annotated groups. Each group contains jointly required items and each item permits explicitly specified equivalent chunks. It reports best-group fractional coverage and whether any one alternative is complete. Finding a known sufficient group is an evaluation signal. Other contexts can still be semantically sufficient, and group presence alone does not establish entailment or answer correctness. [Offline metrics](app/evaluation/sufficiency_metrics.py)

## Escalation and budgets

A blocked, uncertain, or partial initial result may request another plan. The policy sees its assessment, previous plans, and a planner with no access to retrieval execution. The pipeline checks budgets before spending backend calls or starting another assessment. It reassesses only when the supplied evidence ID set changes. Distinct plans can still produce an unchanged context. This implementation stops on the first such plan, even if a later deeper search might have changed the evidence.

| Policy | Action |
| --- | --- |
| `NoEscalation` | Stop after the initial assessment. |
| `FixedHybridFallback(fallback_k=10)` | Try one hybrid plan at the configured output cutoff using the configured backend depths. An identical initial plan is skipped. |
| `EvidenceGuidedEscalation(max_depth=40)` | After a single route, fuse its cached exact-depth ranking with the complementary backend. The output cutoff can double, capped by the policy maximum. Reported contradictions request twice the default complementary depth within that cap. After a hybrid route, request both backends at double the largest current output or candidate depth, capped at the maximum. |

Request-local cache keys are backend and exact depth. A deeper result requires execution at the new depth. Initial results remain eligible when packing the expanded context. No retrieved, cached, or supplied evidence survives into a new request.

### Configuration schema

`PipelineConfig` has the following complete fields. All default values are provisional research settings. Explicitly inject the router, retrievers, assessor, policy, and generator. To reproduce a later experiment, also record resource versions and hashes, the router descriptor, model/provider configuration, and any custom component options.

| Field | Type | Default |
| --- | --- | --- |
| `schema` | Literal string | `adaptive-rag-config-v1` |
| `initial_k` | Positive integer | 5 |
| `max_escalation_rounds` | Nonnegative integer | 2 |
| `max_backend_calls` | Nonnegative integer covering initial and escalation attempts | 6 |
| `max_assessments` | Nonnegative integer covering all assessor invocations | 3 |
| `max_elapsed_ms` | Finite positive number or null | null |
| `context.max_items` | Positive integer | 12 |
| `context.max_characters` | Integer of at least 2, counting the serialized evidence JSON array including metadata and escaping | 16,000 |
| `allow_partial` | Boolean | false |

Generation has at most one invocation. The elapsed limit is cooperative. It prevents subsequent work from starting after expiry and withholds answers that return after expiry. It cannot interrupt a blocking backend or provider call. The provider or serving environment controls cancellation and transport timeouts. Cache hits and fusion do not consume dense or BM25 call budget. A failed backend attempt does. [Policy implementation](app/rag/escalation.py) · [Budget enforcement](app/rag/adaptive_pipeline.py)

## Generation and abstention

`grounded-response-v1` exposes `answer_text`, structured claims, deduplicated supporting IDs, unresolved information, status, method/version, optional reason and provider metadata. `grounded-generation-prompt-v1` requests individually cited claims using the exact evidence context last assessed. The caller renders citations from validated identifiers. A valid identifier confirms that the cited passage was supplied. It does not establish that the passage entails the claim.

Full responses require sufficient noncontradictory evidence. With partial answers enabled, a partial response requires at least one cited claim and a separate unresolved section. Assessor gaps are carried forward. The system abstains on empty, insufficient, uncertain, or contradictory evidence, critical assessment or retrieval failure, and elapsed budget exhaustion. The generator can explicitly abstain even after positive assessment. Invalid output or provider failure produces `generation_error`. Both abstention and generation error carry a reason and no factual claims. [Generation contract and prompt](app/generation/grounded.py)

## Execution trace schema

`adaptive-rag-trace-v1` serializes through `ExecutionTrace.as_dict()`. Enum values serialize as strings and ordered tuples as arrays in JSON.

| Fields | Meaning |
| --- | --- |
| `schema`, `config`, `policy`, `policy_options` | Trace and run configuration, policy class and built-in settings |
| `initial_strategy`, `initial_plan`, `initial_dense_calls`, `initial_bm25_calls` | Selected initial action, planned output/backend depths, and attempted initial backend calls |
| `retrieval`, `cache_hits`, `cache_misses` | Totals and additional backend calls, plus ordered operations containing phase, component, cutoff, cache reuse, elapsed nanoseconds, and success. Cache misses count actual backend attempts. Fusion is tracked separately from cache accounting. |
| `escalations` | Ordered action plans, assessment-informed reasons, and outcomes including blocked or failed actions |
| `contexts` | Retrieved and supplied IDs, supplied provenance, exclusions, overlap pairs, truncation, serialized characters and estimated context tokens |
| `assessments`, `assessment_calls`, `assessment_provider_calls` | Assessment decisions and method/version, invocation count and actual provider calls |
| `generation_calls`, `generation_provider_calls`, `generation_context_ids`, `generation_provider`, `generation_method`, `generation_version` | Generator/provider attempts, exact generation evidence IDs, usage and method version |
| `timing` | Monotonic disjoint preprocessing, feature extraction, router, retrieval, context, assessment, escalation policy/bookkeeping and generation times, plus directly measured end-to-end total |
| `response_status`, `termination_reason`, `retrieval_stop_reason`, `errors`, `budget_exhausted` | Terminal response status and reason, independent retrieval-loop stop reason, explicit error codes, and the applicable budget exhaustion marker |

Retrieval time covers initial and escalation retrieval, including fusion. Context and assessment times also include their invocations during escalation. The separate escalation time covers policy and budget decisions, so it can be summed with the other disjoint stage timings. Per-operation backend durations are nested diagnostics and must not be added to retrieval or end-to-end wall time. Timing measures synchronous invocation and excludes resource construction. Overhead between stages can make the sum smaller than directly measured total time.

Provider usage records attempted call, provider class, model, estimated input and output tokens, and nullable measured input/output tokens. The current text-provider abstraction does not expose native token counters. Measured values are null and estimates are `ceil(serialized characters / 4)`, which can differ substantially from vendor counts. No monetary costs are inferred. [Trace schema](app/rag/adaptive_pipeline.py) · [Provider accounting](app/generation/structured.py)

## Experimental controls and synthetic examples

| Comparator ID | Initial route | Escalation and response policy |
| --- | --- | --- |
| `fixed_dense` | Dense | No escalation |
| `fixed_bm25` | BM25 | No escalation |
| `fixed_hybrid` | Hybrid | No escalation |
| `historical_adaptive` | Existing post-retrieval feature router | Original pipeline and output format, use its own entry point |
| `query_only_no_escalation` | Injected query-only router | No escalation |
| `query_only_fixed_escalation` | Injected query-only router | Fixed hybrid fallback |
| `query_only_evidence_guided` | Injected query-only router | Evidence-guided escalation with partial answers enabled by default |
| `query_only_evidence_guided_strict_abstention` | Injected query-only router | Evidence-guided escalation with partial answers disabled |

All new profiles retain explicit failure handling. To ablate the semantic sufficiency check, inject the forced positive control with a shared generator and context setup. To study response policy, compare permitted partial answers with strict abstention. The factory does not force unsupported claims. Direct construction allows custom policies and settings. [Comparator factory](app/rag/comparators.py)

The example traces come from synthetic documents and mock providers. One traces BM25-first retrieval, partial assessment, a cached BM25 ranking reused by hybrid, and a cited answer. The second traces an empty-context abstention without a provider call. Recorded timings are runtime observations of fixtures and do not estimate benchmark latency or model costs. Phase 4B and 4C ran no corpus retrieval benchmarks, classifier fitting, threshold optimization, or external generation. [Synthetic execution traces](docs/phase4bc-synthetic-traces.json) · [Completion verification](docs/phase4bc-verification.json)
