# Phase 4F.3B synthetic Groq verification

Two synthetic requests returned HTTP 200 for openai/gpt-oss-120b with finish reason stop. The connectivity fixture returned valid JSON and replayed the persisted checkpoint without another provider call. The assessment request completed at the provider, but the frozen guard detected a different system fingerprint before accepting its response. The assessment body was not retained or validated and generation was not dispatched. The failed receipt was locally marked uncertain. The transport metadata confirms the HTTP response and token usage.

Combined usage was 616 input and 178 completion tokens, including 42 reasoning tokens in the completion count. The provider reported 794 total. The last headers reported 998 requests remaining in the daily request window and 7,475 tokens remaining in the per-minute token window. Daily token headroom was not reported.

Zero retries and no corpus transmission. The research pilot remains unstarted.
