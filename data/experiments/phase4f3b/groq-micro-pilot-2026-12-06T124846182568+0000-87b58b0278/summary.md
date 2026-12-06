# Groq two-question matched micro-pilot

16/16 jobs finished. 0 jobs reported runtime errors. 25 pilot attempts and 29 cumulative attempts were reserved.
Groq reported 74399 input and 4533 completion tokens for 78932 total. Reported reasoning tokens are included in completion usage.

| System | Finished | Answered | Abstained | Escalated | Backend calls | Provider attempts | Input | Completion | Median E2E (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed_dense | 2/2 | 0 | 2 | 0 | 2 | 2 | 5095 | 259 | 1546.16 |
| fixed_bm25 | 2/2 | 1 | 1 | 0 | 2 | 2 | 4826 | 316 | 20674.52 |
| fixed_hybrid | 2/2 | 1 | 1 | 0 | 4 | 2 | 4965 | 259 | 22548.4 |
| original_retrieval_aware | 2/2 | 0 | 2 | 0 | 4 | 2 | 5021 | 273 | 20094.59 |
| query_only | 2/2 | 1 | 1 | 0 | 2 | 2 | 4826 | 306 | 21613.1 |
| query_only_assessed | 2/2 | 1 | 1 | 0 | 2 | 4 | 9750 | 764 | 40040.47 |
| query_only_escalation | 2/2 | 1 | 1 | 1 | 5 | 6 | 22445 | 1234 | 91666.58 |
| query_only_strict_abstention | 2/2 | 1 | 1 | 1 | 5 | 5 | 17471 | 1122 | 74108.2 |

End-to-end timings include quota pacing and sequential run order. The comparison is descriptive and uses two training questions.
The second question is provisionally unanswerable. No corpus-wide absence determination or human semantic judgments were made.
The reported citation check validates identifiers and leaves entailment for human review.

[Human review packet](human-review-packet.md) · [Machine observations](matched-observations.json)
