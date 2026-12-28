# Phase 3 approval report

**Prepared for review. Provider dispatch and model acquisition are pending approval.** This covers the existing eight-question, 64-job diagnostic and a separate offline semantic judge. The eight questions come from exploratory training and validation. This scope omits the provisional-negative stratum. The sealed 49-question held-out results and the original ten-question plan remain unchanged.

## What would go to Groq

[Exact local review packet](exact-outbound-content.md) · [Machine-readable approval packet](outbound-approval.json)

Approval packet SHA-256

```text
65253a1346fb572e7b53ce1a7ec55e065ece39ebaa1e9d319958c40a305d7729
```

The packet contains the eight verbatim questions, 101 exact passage texts from 15 source publications, page/offset and evidence IDs, CC BY 4.0 license records, exact attribution objects, 96 context memberships, fixed job order, prompt text, schemas and per-variant archived outbound SHA-256 hashes. Review all text and source notices, including 14 excerpt records with automated third-party-content cues. A cue flags a review item. It makes no rights determination. The archive provides exact texts and memberships and hashes the full serialized contexts, whose per-occurrence rank/score preimages are not stored for all jobs. A request can be sent only when the actual context and full attributed outbound prompt both match their archived hashes. No new context, draft reference, gold labels, held-out question, judge prompt, credentials or manuscript text is in this outbound scope.

Destination is the existing Groq chat-completions service with the existing Free project key and `openai/gpt-oss-120b`. Use the frozen schemas and prompt versions, temperature 0, seed 13 where honored, low reasoning effort, output caps 384 assessment / 768 generation, and receipt guard v2. Retrieved-content formatting changes require a new exact-content approval. A rights exception that affects one allowed span blocks the unchanged 64-job scope rather than silently dropping evidence or jobs.

## Current quota and schedule

The available Edge window reached the Groq Console sign-in gate. No current authenticated quota was visible. The historical project receipt showed ceilings of 1,000 requests/day and 8,000 tokens/minute, with 975 requests/day and 2,730 tokens/minute remaining **at that past receipt**. Older owner-provided screenshots showed 30 RPM and 200,000 TPD ceilings. The public Groq page currently displays a generic row of 10 RPM, 100 RPD, 8,000 TPM and 200,000 TPD for the model. Neither the historical record nor the public row establishes this project's current limits or headroom. The Groq remaining-token header measures TPM. It does not show remaining TPD. [Groq rate limits](https://console.groq.com/docs/rate-limits) · [Groq project limits](https://console.groq.com/docs/projects) · [Groq model permissions](https://console.groq.com/docs/model-permissions)

Provide dated Console screenshots or copied values for the following, with secrets hidden.

1. The **organization and project names**, **Free ($0)** billing plan, and confirmation that the existing configured key belongs to that project. An API key name or masked suffix is sufficient for identification. Keep the full key local.
2. **Organization Limits** and **Project Limits / model permissions** for `openai/gpt-oss-120b`. Include RPM, RPD, TPM and TPD, any split input/output minute ceilings, any lower project caps, and whether the model is permitted.
3. **Usage/headroom for the active quota windows**. Include the capture time and time zone or reset timestamp, requests and tokens already used or remaining for the active daily window, and current minute headroom if shown. A recent authorized receipt's remaining-request, remaining-token and reset headers may supplement the Console. Do not run a synthetic request for this. If the UI cannot expose a daily balance, specify that and show the applicable daily usage and window reset or last-known usage instead. Start only a quota tranche whose allowance can be established, or wait for an observable clean window with verified limits and no concurrent project spending.

| Scenario | Provider attempts | Token estimate or reservation | Active paced time at roughly one qualifying request/min |
| --- | ---: | ---: | ---: |
| Pilot-scaled point estimate | 100 | 315,728 reported-usage estimate · 297,596 input + 18,132 completion | About 100 minutes |
| Full first-attempt plan | At most 120 · 56 assessment + 64 generation | 649,692 conservative reservation | Up to about 120 minutes before interruptions |
| First attempts plus permitted contingency | At most 135 · 15 contingent attempts maximum | 769,197 conservative reservation | Up to about 135 minutes before interruptions |

The point estimate multiplies the training micro-pilot by four. Its mix of answerable/unanswerable questions differs from this diagnostic, so it is a planning reference. The observed pilot pace of 39.17 seconds median per job would scale to about 42 minutes if similar pacing held. One qualifying request per minute is a more conservative operational estimate because even the smallest planning reservation is about half an 8,000-token minute window. Actual runtime depends on observed replenishment, contention, slot availability, and provider delays. At a sustained 8,000 TPM, pure token-throughput lower bounds are about **39.5, 81.2 and 96.1 minutes** for the three rows. The original combined study ceiling of 165 remains intact; the narrower 64-job scope reaches only 135.

The 24 previously flagged requests reuse their sealed tokenizer recounts of 5,924–6,449 tokens. Across 152 possible outbound variants, the planning reservation is 3,909–7,967 tokens per request. Each job may issue multiple assessments but at most one of its generation variants. The total uses every eligible assessment and the largest possible generation per job. The 7967 maximum leaves 33 tokens against an 8000-token ceiling under the local reservation model. Use actual admission headroom and preserve any runtime safety margin. If a required exact variant exceeds the effective admissible ceiling, stop and record that job. Waiting helps a depleted window; it cannot enlarge a fully replenished limit.

| Ordered saved tranche | Jobs | First attempts | First-attempt token reserve | Reserve with contingency |
| --- | ---: | ---: | ---: | ---: |
| 1 | 13 | 24 | 130,309 | 154,210 |
| 2 | 11 | 21 | 118,268 | 142,169 |
| 3 | 13 | 23 | 129,283 | 153,184 |
| 4 | 11 | 22 | 118,200 | 142,101 |
| 5 | 12 | 23 | 117,453 | 141,354 |
| 6 | 4 | 7 | 36,179 | 36,179 |

At a verified 200,000 TPD and empty windows, the point estimate needs at least two daily windows, and each full conservative envelope needs at least four. Those are lower bounds, excluding other usage. Keep the six archived tranches as conservative checkpoints. If only one tranche fits per daily window, allow up to five daily resets, plus about 100–135 minutes of active dispatch. Additional resets are possible if there is other usage or a lower cap. Stop on quota exhaustion and resume untouched slots only after appropriate replenishment. No timing or cost estimate guarantees provider admission.

## Resuming safely

The prepared adapter-independent boundary is `app/evaluation/diagnostic_approval.py`. It accepts the frozen packet, a separate exact-hash authorization, a quota-admission callback, and the existing `PreparedRunner` and receipt-guarded Groq transport supplied after approval. The generic future-batch CLI and the sealed two-question micro-pilot script are not dispatch entry points for this scope. There is no live command or active transport in the package.

For the approved handoff, bind the authorization and packet SHA-256 into a dedicated checkpoint under a new diagnostic output directory. Use a single worker and the frozen 64-job order. Bind the same identity on restart. Completed jobs and exact request slots replay locally. Before a fresh reservation, verify the exact question, membership, passage provenance, full attributed request hash, stage, settings, project quota and budget. A quota pause occurs before slot reservation. Apply the existing receipt guard v2 to actual returned model, receipt audit and fingerprints. Retain backend fingerprints as warnings and log real dispatch/receipt/usage data.

On automatic resume, skip completed jobs. Never reuse another run's slots. Leave pending or ambiguous dispatch blocked. A contingency retry applies only to an adapter-certified pre-dispatch failure with an explicit written reason in the ledger. HTTP 429, permission or billing errors, unexpected model identity, missing headroom, or content drift stop dispatch. Do not auto-retry or switch keys or models. The future adapter wiring must preserve the archived v2 settings and verify the remaining daily tranche budget, which a minute header cannot establish by itself.

## Offline judge recommendation

Hardware observed in Phase 2 and rechecked locally for memory: i7-11800H with 16 logical CPUs, about 15.7 GiB installed usable RAM, GTX 1650 Max-Q with 4 GiB VRAM, and no CUDA visible to the current research Python environment. This phase's memory sample showed only about **3.1 GiB available**. Unload unused applications/models or wait for sufficient headroom before local scoring. CPU is the baseline, with no assumption that Ollama can keep the 16K context model entirely in GPU memory. The ranges below are capacity estimates for one model and one request at a time.

| Candidate | Model download | Estimated resident memory at study context | Estimated per unit | Decision |
| --- | ---: | ---: | ---: | --- |
| Qwen3-4B-Instruct-2507 Q4_K_M | 2.5 GB | About 5.3–6.5 GiB | 30–120 s | Preferred. Instruction-only quant, Apache 2.0, differs from GPT-OSS generation. |
| Qwen2.5-3B-Instruct Q4_K_M | 1.9 GB | About 3–4.5 GiB | 20–90 s | Lower-resource option under the Qwen research license. Weaker capacity for technical and joint-evidence judgments. Requires separate approval to substitute. |
| Qwen2.5-7B-Instruct Q4_K_M | 4.7 GB | About 6–8 GiB | 50–180 s | Larger comparator with more memory pressure and no measured benefit on this benchmark. Requires separate approval to substitute. |

For the preferred 4B model, about 2.33 GiB of weights plus about 2.25 GiB of FP16 KV cache at 16,384 tokens leaves runtime buffers on top. Require at least 6 GiB free before loading, preferably 7 GiB, and verify no swapping or automatic context truncation. The model card exposes 36 layers, eight KV heads and 128 dimensions per key and value head. At 20–100 Mbit/s, the 2.5 GB download alone is roughly 3–17 minutes before setup or retries. Runtime estimates assume one request at a time with typical evidence prompts of a few thousand tokens and brief structured outputs. Actual speed is unmeasured. [Preferred Ollama model and weight metadata](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M) · [Model layer](https://ollama.com/library/qwen3:4b-instruct-2507-q4_K_M/blobs/85e4a5b7b8ef) · [Qwen2.5 model tags](https://ollama.com/library/qwen2.5/tags) · [Ollama context limits](https://docs.ollama.com/context-length)

The primary scoring pool includes 20 deduplicated pilot units. The two 20% repeats by type add five pilot calls, making roughly **13–50 minutes** at the preferred estimate. The expanded pool has at most 64 answer/abstention plus 56 assessment units before deduplication, and at most 25 repeat calls. Together with the pilot that gives a ceiling of **170 local calls**, roughly **1.4–5.7 hours**. Run saved pilot outputs first to report parser validity, speed and repeat agreement without changing the frozen rubric. The exact benchmark-construction model identity is unverified. The recommended judge is from a different family than the frozen Groq generator. [Ollama local structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Ollama local-only controls](https://docs.ollama.com/faq)

The [frozen semantic rubric](semantic-rubric.md), [JSON schema](semantic-output.schema.json) and [judge configuration](semantic-judge-config.json) cover correctness, completeness, faithfulness, claim-level citation entailment, context sufficiency, rationale support and justified abstention. Results are **automated/model-assisted judgments**. System blinding, a fixed seed and repeat agreement are procedural controls, not substitutes for independent human verification.

## Single approval response

After reviewing the exact outbound packet and third-party cues, send one response covering both permissions you want to grant:

> I approve transmission to Groq of the exact 64-job packet with SHA-256 65253a1346fb572e7b53ce1a7ec55e065ece39ebaa1e9d319958c40a305d7729, including the reviewed 101 passages and required attribution, on the confirmed Free project only, with a ₹0 cap, at most 120 first attempts and 15 certified pre-dispatch contingencies. I confirm the listed spans and questions can be shared as shown. Attached are the current Console limits and usage/reset details, with secrets hidden. I also approve the specified Qwen3-4B-Instruct-2507 Q4_K_M download and offline pilot and expanded scoring under the frozen rubric.

The two approvals are independent. Providing either is sufficient for its authorized branch when its technical requirements are met. If a passage cannot be cleared, identify its E-number or hash and leave the unchanged diagnostic blocked. Do not send the API key.
