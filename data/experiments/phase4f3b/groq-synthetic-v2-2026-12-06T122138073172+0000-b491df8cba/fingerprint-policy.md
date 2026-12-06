# Versioned Groq receipt guard

`groq-receipt-guard-v2` requires the response model identifier to match the frozen requested identifier exactly. The resumed transport uses the original SHA-256-bound settings and generation prompt version. The durable request identity includes the guard version, settings, schema and prompt. A missing or different model identifier blocks the receipt. Backend fingerprints are recorded for each response and a change sets a reproducibility warning. A missing fingerprint is recorded as unavailable.

Different fingerprints were observed with the same returned model identifier. Stable application parameters and seed do not control backend revisions. Comparisons must retain the fingerprints and should distinguish backend variation from configured treatment differences. This run does not estimate the effect of fingerprints on answers.

The v1 sealed run remains unchanged. Its second request receipt does not contain the assessment body, and the corresponding checkpoint slot contains no serialized result. There is no local response to validate. The provider documentation describes chat completion storage as unsupported, so no attempt was made to obtain or repeat the response through the API.
