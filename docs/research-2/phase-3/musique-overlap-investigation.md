# MuSiQue-Ans overlap investigation

This audit read only the official labelled train/dev releases and computed identity fingerprints. No retrieval, scoring, model selection or test label access was performed. All counts are from the [overlap receipt](../../../data/research-2/phase-3/musique-overlap-v1.json). Original splits and candidate collections were preserved.

| Identity compared between train and dev | Shared distinct keys | Dev rows affected |
|---|---:|---:|
| Exact literal questions | 0 | 0 |
| Normalized questions | 0 | 0 |
| Normalized source-title proxies | 4,262 | 2,403 |
| Normalized candidate paragraphs | 3,696 | 2,250 |
| Gold supporting-paragraph fingerprints | 0 | 0 |
| Entire gold-group fingerprints | 0 | 0 |
| Released decomposition IDs | 0 | 0 |
| Normalized hop-question text | 96 | 921 |

The absence of a shared gold group does not imply isolation. **693 distinct dev gold paragraphs occur among train candidate paragraphs**, and **965 distinct train gold paragraphs occur among dev candidates**. Within official train and dev, literal question duplicate excess is 36 and 5 respectively. Title keys are proxies and exact normalized paragraph matches do not resolve aliases or near-duplicates. Decomposition IDs do not independently verify seed lineage.

Under all-candidate title/paragraph plus question and hop links, the full set of 2,417 dev questions forms **one connected component**. A gold-only plus question and hop linkage yields 278 components, with the largest containing 502 questions, but omits candidate-source leakage. Against unchanged official train, just six dev questions clear the strict observed identity screen, in five components. Holding all dev questions while purging train conflicts leaves 655 train questions, but the dev split still supplies a single strict component. These counts do not certify any confirmatory split.

The current evidence does not establish the Phase 1 floor of 300 questions with independent groups. A future V1 protocol could assess a predeclared subset or zero-shot transfer, but it needs a candidate-source and lineage audit, a sufficient component count and its own freeze. Official test labels remain unavailable according to the [sealed Phase 2 acquisition audit](../phase-2/benchmark-acquisition-report.md). Do not score or replace them. This finding does not block primary QASPER development.
