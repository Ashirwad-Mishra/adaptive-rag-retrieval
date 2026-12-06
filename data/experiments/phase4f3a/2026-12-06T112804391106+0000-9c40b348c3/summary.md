# Phase 4F.3A preparation and packing study

Offline packing replay using existing Phase 4F.2 retrieval traces. No live provider or generation experiment.

| Split | Profile | Complete | Mean span fraction | Mean items | Mean estimated tokens | Median pack ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| train | phase4bc-interleave-v1 | 87/138 | 0.6985 | 12.00 | 3616 | 0.403 |
| train | preserve-context-v2 | 85/138 | 0.6840 | 12.00 | 3613 | 0.419 |
| train | rank-diversity-v2 | 87/138 | 0.6985 | 12.00 | 3615 | 0.495 |
| train | sticky-diversity-v2 | 87/138 | 0.6985 | 12.00 | 3615 | 0.477 |
| validation | phase4bc-interleave-v1 | 32/45 | 0.7539 | 12.00 | 3637 | 0.373 |
| validation | sticky-diversity-v2 | 32/45 | 0.7539 | 12.00 | 3637 | 0.446 |

The training-only selection was **sticky-diversity-v2**. There were 3 original terminal validation packing losses; removing only the item limit rescued 0, and removing only the character limit rescued 0. See the loss attribution for ordering and displacement.

The consolidated index links 250 benchmark versions, 39 sealed semantic contexts and 21 Dense checks.

The evaluation runner is ready for synthetic dry runs. A real study still requires an authorized, explicitly configured provider transport, a locked budget and the actual human or separately labeled model-assisted evaluation judgments. No generation or human judgments were executed here.
