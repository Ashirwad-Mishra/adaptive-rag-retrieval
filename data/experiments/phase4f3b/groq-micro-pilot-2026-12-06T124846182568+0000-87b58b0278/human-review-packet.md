# Groq micro-pilot human review

Review answer correctness, citation entailment, completeness and semantic sufficiency independently. Schema checks are machine observations. Human judgment fields are blank.

The second draft question is provisionally unanswerable. This study does not establish corpus-wide absence.

## Question 1 · single_passage

In the diffusion experiment with eight or sixteen experts, how did keeping only the four highest-ranked experts per task compare with using all experts?

### fixed_dense · abstained

- No supplied evidence describes the results of the diffusion experiment comparing keeping only the four highest-ranked experts per task with using all experts when the total number of experts is eight or sixteen.
- Final context SHA-256 `34df0a51c53983e8e1573f36dfe2e8174414c5b68ec45949fe9a938c9cf79ad4`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### fixed_bm25 · answered

- When increasing the number of experts to 8 or 16 but selecting only the four highest‑ranked experts per task, performance is worse than using all experts without selection. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### fixed_hybrid · answered

- Selecting only the four highest‑ranked experts per task (while increasing the total number of experts to 8 or 16) underperforms compared to using all experts directly. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `3071f0e2d41bfc7d2f22390c29b8075581cedb2920ff34358f4178d9f4e18bf4`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### original_retrieval_aware · abstained

- No supplied evidence contains information about the diffusion experiment with eight or sixteen experts and a comparison between keeping only the four highest-ranked experts per task versus using all experts.
- Final context SHA-256 `34df0a51c53983e8e1573f36dfe2e8174414c5b68ec45949fe9a938c9cf79ad4`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only · answered

- When increasing the number of experts to 8 or 16 but selecting only the four highest‑ranked experts per task (keeping active parameters equal to the original FFN), performance underperforms compared to using all experts directly. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_assessed · answered

- When increasing the number of experts to 8 or 16 but selecting only the four highest‑ranked experts per task, performance is worse than using all experts without selection. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_escalation · answered

- When increasing the number of experts to 8 or 16 but selecting only the top 4 per task, performance underperforms compared to using all experts directly. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_strict_abstention · answered

- When increasing the number of experts to 8 or 16 but selecting only the top 4 per task, performance is worse than using all experts directly. ([ev_55f4ed66e8de41cfd2f50c6c](#evidence-ev_55f4ed66e8de41cfd2f50c6c))
- Final context SHA-256 `d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

## Question 2 · unanswerable

At the same total compute including teacher training, what performance gap did Distillation Scaling Laws report between its teacher-student recipe and GBRL on MiniGrid?

### fixed_dense · abstained

- No supplied evidence provides the performance gap between the teacher-student recipe and GBRL on MiniGrid at equal total compute including teacher training.
- Final context SHA-256 `6bd328518b330c73e6c6c552b851061d1b7e915ac2bd023bcbdc287b92b4c8fa`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### fixed_bm25 · abstained

- The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of its performance gap with the teacher-student recipe from Distillation Scaling Laws at equal total compute including teacher training.
- Final context SHA-256 `a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### fixed_hybrid · abstained

- No provided evidence contains information about GBRL performance on MiniGrid or a comparison of the teacher-student recipe versus GBRL at equal total compute including teacher training.
- Final context SHA-256 `fdaedd1271d49b198d887f373a68480ef6d96e54573b7399fcb83ce3284c2aa5`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### original_retrieval_aware · abstained

- The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of performance gaps between the Distillation Scaling Laws teacher-student recipe and GBRL at equal total compute including teacher training.
- Final context SHA-256 `a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only · abstained

- The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of performance gaps between the Distillation Scaling Laws teacher-student recipe and GBRL at equal total compute including teacher training.
- Final context SHA-256 `a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_assessed · abstained

- The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of performance gaps between the Distillation Scaling Laws teacher-student recipe and GBRL at equal total compute including teacher training.
- Final context SHA-256 `a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_escalation · abstained

- No provided evidence contains information about GBRL performance on MiniGrid or a comparison with the Distillation Scaling Laws teacher-student recipe.
- Final context SHA-256 `9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

### query_only_strict_abstention · abstained

- Quantitative performance gap value; Performance comparison between Distillation Scaling Laws' teacher-student recipe and GBRL on MiniGrid; Total compute including teacher training for both methods
- Final context SHA-256 `9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea`.

| Correctness | Citation entailment | Completeness | Semantic sufficiency |
| --- | --- | --- | --- |
| | | | |

## Cited excerpts

<a id="evidence-ev_55f4ed66e8de41cfd2f50c6c"></a>
### ev_55f4ed66e8de41cfd2f50c6c

Upcycling Text-to-Image Diffusion Models for Multi-Task Capabilities · PDF page 8 · offsets 3223–3977.

[Original PMLR paper](https://proceedings.mlr.press/v267/chavhan25a.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

> FFNs were frozen, and only the layer norms preceding them
> were fine-tuned. However, this model failed to converge,
> implying that FFNs play a key role in learning I2I tasks.
> An alternative is to increase experts to 8 or 16, but select
> only the top 4 per task, keeping active parameters equal
> to the original FFN. Table 4 (Top) shows that this strategy
> underperforms compared to using all experts directly.
> For (ii), we lift the parameter constraint from (i) and vary
> G from 1
> N to 1 in Table 4 (Bottom). Increasing the number
> of experts enhances performance across most tasks, particu-
> larly super-resolution (SR) and image inpainting (IP). For
> instance, in the case of G = 1 (experts matching the pre-
> trained FFN size), the MTU model with N = 2 or N = 4
