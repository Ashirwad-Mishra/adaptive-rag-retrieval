# Manuscript compilation report

## Final build

| Check | Result |
| --- | --- |
| Source | [manuscript.tex](manuscript.tex) and [references.bib](references.bib) |
| Output | [manuscript.pdf](manuscript.pdf), 10 A4 pages, 127,662 bytes |
| PDF SHA-256 | `d7ca5d286982214ca337e558d810d213320ac889172164035b728ea49bf0d941` |
| Engine | Tectonic 0.17.0+20260731, XeTeX and BibTeX |
| Layout | Provisional single-column `article`. The ICICC-specific Springer LNNS author kit and final layout remain unverified. |
| Source checks | 4 research questions matched verbatim, 8 numbered equations, eight tables, four numbered figures and 16 cited bibliography members. All source cross-references resolved. |
| PDF checks | All pages contained text. Figure and table captions, author names, bibliography and assigned labels appeared in PDF extraction. Representative title, architecture, results and bibliography pages were visually inspected. |
| Figure checks | Four parseable SVGs plus four corresponding PDF figures. Each PDF contains vector drawing objects and zero raster images. |
| Log on final run | No errors, unresolved references or overfull boxes. The Windows runtime printed a Fontconfig notice and the engine warned about inclusion of vector PDFs marked PDF 1.7 into its PDF 1.5 pipeline. All four figures appeared in the compiled result. |
| Archive integrity | Recomputed 257 listed file hashes across the frozen Phase 2 run, Phase 3 approval files, Phase 4D, 4E, 4F.1, 4F.1B, 4F.2 and 4F.3C runs, the Groq pilot and Qwen3 run. All 257 matched. The previously accepted draft was preserved. |

Run the following from `rag-service/docs/final-research/phase-5` with a populated Tectonic cache.

```powershell
tectonic --only-cached --keep-logs manuscript.tex
```

The installed Tectonic binary initially lacked cached resources. It retrieved only its public typesetting resources, including fonts and BibTeX support. The final compile used the cache. Build intermediates were written to a temporary directory. The deliverable PDF is a review proof. The source includes an explicit `\UseVerifiedLNNS` switch for a verified Springer kit with `llncs.cls` and `splncs04.bst`.

No inference, experiments, application tests, payments, or submission were performed during Phase 5. Remaining camera-ready checks and the mapping to the original reviews are in [Outstanding publication requirements](outstanding-publication-requirements.md).
