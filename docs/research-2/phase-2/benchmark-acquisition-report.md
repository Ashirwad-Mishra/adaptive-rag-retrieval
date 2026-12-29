# Benchmark acquisition

Both publisher releases were acquired over HTTPS and stored unchanged under [raw](../../../data/research-2/phase-2/raw/). The versioned [release manifest](benchmark-release-v1.json) pins publisher URLs, versions, member names, byte sizes and SHA-256 hashes. The archives remain compressed and are excluded from Git by a local ignore rule. The ZIP also contains MuSiQue-Full and the publisher's seed-question exclusion list. Only the three MuSiQue-Ans partition files are adapted.

| Release | Official source | Compressed bytes | Verification |
|---|---|---:|---|
| QASPER 0.3.0 train/dev | [Allen Institute for AI S3](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-train-dev-v0.3.tgz) | 10,835,856 | Pinned SHA-256, gzip CRC and S3 ETag matching the archive MD5 |
| QASPER 0.3.0 test | [Allen Institute for AI S3](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz) | 3,865,061 | Pinned SHA-256, gzip CRC and S3 ETag matching the archive MD5 |
| MuSiQue v1.0 | [Author repository download record](https://github.com/StonyBrookNLP/musique#data) | 272,049,578 | Pinned SHA-256, all ZIP member CRCs, expected official members and byte size. No independent publisher digest located. |

Dataset-level licensing is CC BY 4.0. Cite the original benchmark papers and retain attribution for source-derived material. The archive license alone does not establish blanket rights to independently redistribute every source work. This phase stored and processed the original releases locally. [QASPER pinned dataset metadata](https://huggingface.co/datasets/allenai/qasper/blob/2614dfd2cfc0da26351d38e2f193eda7791970df/dataset_infos.json) · [QASPER paper](https://aclanthology.org/2021.naacl-main.365/) · [MuSiQue license](https://github.com/StonyBrookNLP/musique/blob/main/LICENSE) · [MuSiQue paper](https://aclanthology.org/2022.tacl-1.31/)

The pre-download checks found 6.37 GB free and approved a 2 GiB acquisition floor against 286,750,495 bytes of archives. No model or software download was required for integration, and acquisition cost ₹0. The [transport and lineage receipt](../../../data/research-2/phase-2/archive-and-lineage-verification-v1.json) records archive member sizes and checks.

From repository root, use the pinned acquisition command. Existing files are verified in place. A fresh download is verified before it is promoted to its final name.

```powershell
.\docs\research-2\phase-2\Acquire-Benchmarks.ps1
.\docs\research-2\phase-2\Acquire-Benchmarks.ps1 -VerifyOnly
```

The released MuSiQue-Ans test member contains 2,459 official question IDs, question texts and paragraph collections. Answers, answerability, support flags and question decompositions are absent. No test labels were inferred from the release name, companion files or external predictions.
