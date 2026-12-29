# Confidential · Phase P6-A

Targeted reading and independent checks of Claude P5-A and Gemini P5-B4. Start with the [summary](FINAL_SUMMARY.md).

- [Private retrieval, B1, and automatic certificates](MATHEMATICAL_VERIFICATION.md)
- [Compressed execution and SMT inspection](COMPRESSED_EXECUTION_CORRECTNESS.md)
- [Minimal counterexamples](COUNTEREXAMPLES.md) and [consolidated decisions](CONSOLIDATED_CANDIDATE_DECISIONS.md)
- [Integrity](integrity.json) and [raw finite checks](verification-results.json)

From rag-service, run the minimal standard-library check with:

    python -B docs/patent-research/phase-p6a/verify_small.py

The script prints JSON and reads no project data. No archived result was overwritten and no original benchmark was run. P3 remains unverified and P4 remains sealed.
