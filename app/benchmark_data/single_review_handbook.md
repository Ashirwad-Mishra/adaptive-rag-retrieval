# Single-review protocol v1

This workspace records independent human judgments against the exact question revision in the sealed Phase 3E.1 input catalog. It has a separate ledger and does not publish an approved benchmark. The original packet, ledger and policy still require two reviewers and explicit adjudication for its approved output. Do not merge ledgers or copy a judgment under another identity.

## Review

1. Start with [blinded calibration](calibration-blind.html) and its matching blank CSV. Its 20 drafts and exclusions come from the original protocol. Read the [Phase 3E.1 reviewer handbook](../human-review-v1/handbook.md) for the shared rubric, evidence and absence protocols, and split constraints.
2. Open [the blinded packet](review-blind.html) for your first pass or [the reference packet](review.html) when assessing draft categories and construction details. Use the filters and short candidate labels. Read the question, reference answer, essential facts, and cited passages. Follow PDF page links to check extraction uncertainty and conditions. For joint evidence, test what each member contributes, whether the full chain answers the question, and whether an alternative suffices independently. Check partial questions at their supported scope and specify the unsupported part. For absence judgments record what was searched within the frozen corpus and why the closest passages do not answer the question.
3. Use slot A and your own stable human pseudonym. Record every assessment and an explicit recommendation. Start and pause the timer around active work or enter your recorded positive duration. For an answerable or partial approval, confirm each essential fact and record the validated evidence or group IDs. For a disputed fact, specify the problem and recommend revision, reject, or mark it uncertain.
4. Save the completed judgment, explicitly back up JSON, and export reviewer CSV. Local browser storage varies across file URLs. Use the JSON backup to transfer between pages or restore records if needed. The CSV fallback uses the same exact identifiers and version. A manual answerable or partial approval requires the standalone line `Essential facts: confirmed` in comments plus valid semicolon-separated evidence references. An absence approval requires a written scope rationale.
5. Import the CSV and reload the packet to see [current progress](progress.html). Refresh the browser after import before another export. Keep your source CSV and JSON backup. Edited packet templates with previously imported records should leave those rows blank. Keep a future reviewer genuinely independent and use slot B, with their own stable pseudonym and separate browser profile or blank CSV. Read the adjudication materials only after independent submissions.

## Commands

Run from `rag-service` using the existing project interpreter.

```powershell
.venv\Scripts\python.exe -B -m app.benchmark_data.single_review init data/benchmarks/academic-multidomain-v1
.venv\Scripts\python.exe -B -m app.benchmark_data.single_review import-review data/benchmarks/academic-multidomain-v1 "C:\path\human-judgments-A.csv"
.venv\Scripts\python.exe -B -m app.benchmark_data.single_review progress data/benchmarks/academic-multidomain-v1
.venv\Scripts\python.exe -B -m app.benchmark_data.single_review import-adjudication data/benchmarks/academic-multidomain-v1 "C:\path\completed-adjudication.csv"
```

## Interpretation

| Tier | Current-version evidence |
| --- | --- |
| Unreviewed | No current judgment or disposition |
| Single-reviewer validated | One qualifying human judgment, including the essential facts and cited evidence or absence rationale as applicable |
| Independently validated | Two distinct reviewers in different slots, both qualifying and agreeing on the structured fields |
| Independently validated and adjudicated | Two distinct qualifying reviewers and explicit approval by a separate adjudicator using the original adjudication guardrails |
| Revision required | A current explicit revision disposition or a qualifying workflow recommendation to revise |
| Rejected | Explicit rejection by a single reviewer, matching independent rejections, or an adjudication rejection |
| Unresolved | Uncertain or disputed judgments, or an approval recommendation without the support required for its tier |

Imported records retain the version, pseudonym and role, recorded duration and timestamp, evidence references, source CSV SHA-256 and the sealed event history. The protocol checks distinguishable identities and slots. Their real-world independence still relies on reviewer practice. The adjudication queue retains pending construction corrections as proposals and does not apply them automatically.

Prioritize independent checks for provisional absence, partial answers and multi-item evidence chains. A single review is one judgment and provides no inter-annotator agreement estimate. The workspace reports neither agreement nor published eligibility. Keep the existing calibration exclusions, document/evidence-connected leakage controls and untouched-test restrictions when designing later splits. This phase assigns no splits.
