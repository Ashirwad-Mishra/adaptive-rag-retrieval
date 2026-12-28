# Adaptive Retrieval-Augmented Generation with Query-Aware Retrieval Selection and Evidence-Guided Escalation

**Ashirwad Mishra and Shipra Gautam**  
Department of Computer Science and Engineering, ABES Engineering College, Ghaziabad, India  
ashirwad.23b0101167@abes.ac.in · shipra.gautam@abes.ac.in

> Editorial working draft for author review and conference AI-assistance compliance.

## Abstract

Retrieval-augmented generation over academic papers must choose where to search and whether the evidence warrants further retrieval. We study these decisions separately in a fixed-corpus pipeline. A query-only Ridge model predicts reciprocal rank for dense, BM25 and fixed reciprocal rank fusion (RRF). A separate assessment controls bounded expansion of the supplied evidence, grounded generation and abstention. On 44 eligible frozen held-out questions from 250 AI-assisted drafts over 50 papers, Ridge reached an observed MRR@5 of 0.4682 at 1.3636 mean backend calls, compared with 0.3936 at 2.0455 calls for the reproduced retrieval-aware tree. The three prespecified MRR contrasts did not establish superiority after Holm adjustment. BM25 used fewer calls than Ridge and fixed hybrid supplied more complete evidence groups initially. Lexical-guided and unconditional expansion each reached 0.7045 complete annotated coverage, versus 0.5909 without expansion. The lexical policy halved mean total backend calls relative to unconditional expansion. A two-question provider pilot yielded operational observations, and the frozen offline judge yielded no accepted semantic judgments. The findings concern ranking, coverage and cost on this benchmark. Semantic sufficiency, citation entailment and answer quality remain unresolved.

## Keywords

Retrieval-augmented generation · Adaptive retrieval · Query routing · Evidence sufficiency · Grounded generation

## Introduction
Academic questions range from exact definitions to synthesis across multiple papers. Sparse and dense search can recover different evidence, while running both for every question adds cost before the answer is attempted. We isolate initial retrieval choice from later evidence expansion. This lets us compare a query-only policy with fixed retrieval and a reproduced retrieval-aware router under a common evaluation protocol.

- An evaluated query-only policy that fits separate RR@5 targets for dense, BM25 and fixed RRF and selects the initial plan before invoking a backend.
- A fixed-corpus pipeline that couples initial retrieval with evidence packing, a bounded expansion policy, and structured generation or abstention. The live pilot exercises this interface on two training questions.
- A matched study of ranking utility, exact annotated evidence coverage, latency and executed backend attempts, with paired frozen comparisons and ablations.

### Research questions
1. How do dense, BM25, and hybrid retrieval perform on different types of questions in the evaluation corpus?
2. Can query-level and retrieval-level features be used to dynamically select a retrieval strategy?
3. Can an evidence sufficiency check identify cases where the initial retrieval does not provide enough information and trigger an additional retrieval step?
4. Does the current adaptive retrieval approach outperform the fixed retrieval baselines on the held-out evaluation set?

## Related Work and Research Gap
Retrieval-augmented generation conditions answers on retrieved text ([Lewis et al., 2020](#ref-lewis)). BM25 and dense retrieval provide complementary lexical and semantic signals, and reciprocal rank fusion combines their ranks without calibrating scores ([Robertson and Zaragoza, 2009](#ref-bm25); [Karpukhin et al., 2020](#ref-dpr); [Cormack et al., 2009](#ref-rrf)). Adaptive-RAG routes among workflow depths, RetrievalQA examines when retrieval is needed, and the RAGRouter-Bench preprint routes among broader RAG paradigms using query and corpus features ([Jeong et al., 2024](#ref-adaptive); [Zhang et al., 2024](#ref-retrievalqa); [Wang et al., 2026](#ref-ragrouter)). Arabzadeh et al. distinguish query-only sparse/dense selection from a sparse-first hybrid decision. LiteGator also uses a sparse probe before adding dense search. MoR weights and can prune retrievers using pre-retrieval signals, and its post-retrieval variant combines evidence from candidate results ([Arabzadeh et al., 2021](#ref-arabzadeh2021strategy); [Darmanto and Atimi, 2025](#ref-darmanto2025litegator); [Kalra et al., 2025](#ref-kalra2025mor)).

RetrievalRouter selects an initial pipeline from the query and learns a soft target from the full per-pipeline nDCG and latency rewards. LTRR predicts per-retriever downstream answer utility with candidate-retrieval features in its evaluated design. Query-performance prediction also estimates a retriever's effectiveness before search ([Kuru et al., 2026](#ref-kuru2026retrievalrouter); [Kim and Diaz, 2026](#ref-kim2026ltrr); [Bigdeli et al., 2025](#ref-bigdeli2025qsd)). Here the supervised outputs are three RR@5 values for fixed backends, using query text alone at inference. Retrieval cost is measured separately.

IRCoT, FLARE and Self-RAG interleave retrieval with reasoning or generation ([Trivedi et al., 2023](#ref-ircot); [Jiang et al., 2023](#ref-flare); [Asai et al., 2024](#ref-selfrag)). CRAG corrects retrieved context, while S2G-RAG explicitly judges packed evidence and rewrites queries to fill gaps until a stop or budget condition. BCAS measures agent search calls and token budgets ([Yan et al., 2026](#ref-yan2026crag); [Li et al., 2026](#ref-li2026s2grag); [McCleary and Ghawaly, 2026](#ref-mccleary2026bcas)). Our local follow-up tries complementary or deeper search over the same index, with a dense or BM25 attempt as the unit of backend work.

The open empirical question is how query-only RR@5 prediction trades ranking utility against backend cost on a fixed academic corpus, and how much complete annotated evidence a separately controlled expansion adds. We compare fixed and routed initial retrieval and replay no expansion, lexical-guided expansion and unconditional expansion on matched questions. Related systems inform the comparison of designs without entering the experimental baseline set.

## Problem Formulation and Adaptive RAG Architecture
Given query $q$, a fixed indexed corpus and actions $A=\{D,B,H\}$, the policy selects initial retrieval action $a_0$, observes an ordered ranking and packs a verifiable evidence set. An assessment can trigger additional search under a bounded plan. The final output is a cited answer, abstention or a recorded error. [Figure 1](#fig-architecture) shows the route to these outcomes. The retrieval study isolates initial choice, the policy study measures local evidence expansion, and the provider pilot exercises the full pipeline.

<a id="fig-architecture"></a>

![Query-only routing and bounded evidence expansion. Plan, budget and progress checks govern the loop. The strict answer policy requires sufficient assessed evidence and no contradiction. Error and abstention paths stay distinct from cited answers.](figures/architecture.svg)

**Figure 1.** Query-only routing and bounded evidence expansion. Plan, budget and progress checks govern the loop. The strict answer policy requires sufficient assessed evidence and no contradiction. Error and abstention paths stay distinct from cited answers. [Vector PDF](figures/architecture.pdf)

### Retrieval and reciprocal-rank prediction
Sentence encoders support fixed-vector similarity search ([Reimers and Gurevych, 2019](#ref-sbert)). The dense backend orders passages by squared L2 distance in the archived MiniLM index. BM25 scores tokenized text with the archived Okapi implementation. Hybrid fuses one-based dense and BM25 ranks according to [(1)](#eq-rrf) [\[5\]](#ref-rrf). The initial result cutoff is five, with ten initial candidates per backend for hybrid. The cost definition in [(2)](#eq-cost) counts actual dense and BM25 calls, including any calls for routing features, while excluding cache hits as new calls. Latency is separately measured wall time.


<a id="eq-rrf"></a>

$$
\operatorname{RRF}(d)=\sum_{\substack{a\in\{D,B\}\\d\in L_a}}\frac{1}{60+\operatorname{rank}_{L_a}(d)}. \tag{1}
$$


<a id="eq-cost"></a>

$$
C(q)=\sum_{j=1}^{J(q)}\mathbf{1}\{\mathrm{backend}_j\in\{D,B\},\ \mathrm{executed}_j\},\quad
t(q)=t_{\mathrm{end}}-t_{\mathrm{start}}. \tag{2}
$$


Each training target contains the three independently observed RR@5 values in dense, BM25 and hybrid order. For question $i$, $R_i$ denotes the set of annotated relevant chunk IDs and $L_{ia}$ the independently executed initial ranking for action $a$. The first relevant rank determines the target for that action. A single-label classifier reduces the target to a selected winning action, so different tie resolutions can change the label and rankings with the same winner can have very different gaps. The vector target preserves exact ties, near-wins and zero-return actions. Ridge estimates a value for each action from query text before search. The predictions are unconstrained ranking signals. This setup directly optimizes the action choice for predicted reciprocal rank and allows a separate empirical accounting of search cost. The development-only utility comparator additionally weights complete and partial coverage, time and backend calls. The target, Ridge loss and decision rule appear in [(3)](#eq-rr), [(4)](#eq-ridge) and [(5)](#eq-route).

The frozen extractor normalizes text to Unicode NFKC, collapses whitespace and preserves case and punctuation. Word/number tokens may contain internal hyphens, underscores, periods or slashes. The 23 features, in order, are grouped below. Counts are taken from normalized query text or its tokens. The opening and lexical marker tests use case-folded text.

- Shape (1–5). Character count, token count, unique case-folded token count, unique/token ratio, and mean token length.
- Opening (6–10). First token is an interrogative (what, which, who, where, when, why, how, whose or whom), starts what/which, starts who/where/when, starts why, and starts how.
- Numeric and lexical cues (11–16). Numeric expression count (including matched signs, separators or percent marks), measurement indicator (number and recognized unit or percent), comparison indicator, definition indicator, causal indicator, and procedural indicator. The last four are fixed phrase-pattern flags.
- Technical and formatting cues (17–22). Count of letter-bearing tokens with an internal separator or a digit, acronym count, longest acronym length (zero if absent), quoted-span count, question mark count, and Unicode punctuation count. Acronyms are uppercase-led groups of at least two uppercase letters or digits.
- Composition (23). Count matches for and, both, respectively, then, if, given, combine, across, while and assuming.

For feature $j$, the scaler uses $z_{ij}=(\phi_j(q_i)-\mu_j)/s_j$. The mean $\mu_j$ and population standard deviation $s_j$ come from the fit partition alone, with scale one for a constant column. Every development fold fits a fresh scaler and Ridge on its fit rows and transforms its score rows using those parameters. The final archived pipeline refits on all 95 informative training rows. Validation, test and deployment queries use the corresponding fitted transformation without updating it.


<a id="eq-rr"></a>

$$
y_{ia}=\operatorname{RR@5}(L_{ia})=
\begin{cases}1/\min\{r\leq 5 : L_{ia}[r]\in R_i\},&\text{if a relevant chunk is found},\\0,&\text{otherwise}.\end{cases} \tag{3}
$$


<a id="eq-ridge"></a>

$$
\widehat{\boldsymbol y}_i=W^\top z_i+\beta,\qquad
(\widehat W,\widehat\beta)=\arg\min_{W,\beta}\left[\sum_i\|\boldsymbol y_i-(W^\top z_i+\beta)\|_2^2+10\|W\|_{\mathrm F}^2\right]. \tag{4}
$$


<a id="eq-route"></a>

$$
\begin{aligned}
m_a(x)&=\mathbb{E}[Y_a\mid \phi(Q)=x],\qquad
a^*(q)\in\arg\max_{a\in A}m_a(\phi(q)),\\
\widehat y_a(q)&=\widehat w_a^{\top}z(q)+\widehat\beta_a,\qquad
M(q)=\max_{b\in A}\widehat y_b(q),\\
\widehat a(q)&=\operatorname{first}_{D,B,H}\{a\in A:M(q)-\widehat y_a(q)\leq 10^{-9}\}.
\end{aligned} \tag{5}
$$


<a id="eq-utility"></a>

$$
U_{ia}=y_{ia}+G_{ia}+0.5 S_{ia}-0.10\,\frac{t_{ia}}{100\,\mathrm{ms}}-0.05 C_{ia}. \tag{6}
$$


Here $m_a$ is the population target, and the fitted linear model estimates it from the informative training distribution. Ridge prediction need not be a calibrated value for any particular query or for all-action misses. The action order resolves exact or numerical prediction ties within the stated tolerance.

The reproduced original Decision Tree uses query cues, dense and BM25 score summaries and chunk-overlap features. A shared implementation negates dense distance once, keeps the BM25 score orientation and supplies features in the same order during training and inference. Backends are run to obtain those features, with deeper calls charged where actually executed. The historical implementation used a single preferred label and admitted all-miss credit in its tie-aware score. The frozen protocol retains informative ties as a set for tie-aware evaluation and excludes all-miss queries from routing accuracy and regret. Its chosen family and settings were frozen before evaluating held-out outcomes. Depth three and seed 13 reproduce the archived comparator. The sources establish the setting but do not document a historical depth-selection study.

### Evidence sufficiency and bounded escalation
Let $E_t$ be supplied evidence at step $t$. An assessment returns sufficient, partial, insufficient, uncertain or an explicit error, with reported supporting or contradictory identifiers and unresolved requirements when available. Supporting annotations define alternative groups of spans. Complete coverage requires supplying every span in at least one group. Partial coverage is the largest group mean of covered span-offset fractions, taking the union of overlapping offsets on the same document and page, as formalized in [(7)](#eq-coverage). Annotated groups are used for evaluation and by the offline coverage oracle.

<a id="eq-coverage"></a>

$$
\begin{aligned}
m(s,E)&=\frac{|\text{offsets of }s\text{ covered by }E|}{|s|},\\
G(q,E)&=\max_{g\in\mathcal{G}_q}\mathbf 1\{\forall s\in g:m(s,E)=1\},\\
S(q,E)&=\max_{g\in\mathcal{G}_q}|g|^{-1}\sum_{s\in g}m(s,E).
\end{aligned} \tag{7}
$$

At step $t$, $E_t$ is the supplied context, $s_t$ the assessment state, $\mathcal{P}_t$ the executed plans through that step and $p_{t+1}=\pi(s_t,\mathcal{P}_t)$ the policy's proposed plan, or $\varnothing$. With $t=0$ for initial retrieval, the runtime admits another search only if a new plan exists, the round and assessment budgets permit a further round and reassessment, the observed backend calls plus the plan's uncached backend attempts fit the call budget, and the elapsed-time budget has not expired. An assessment error stops collection, as does a sufficient result on nonempty evidence. After search the packer rebuilds the context. Unchanged supplied ID sets stop further reassessment. The evaluated ladder has an initial cutoff of five, a complementary or hybrid cutoff of ten, and a second hybrid plan with twenty candidates per backend. Lexical guidance uses the archived default overlap cutoff of 0.20 on unique case-folded query and context tokens. Empty evidence or overlap below the cutoff yields insufficient, and other cases yield uncertain. On an expanded path uncertainty stops the lexical ladder. The cutoff is a documented heuristic, with no tuning or semantic calibration evidence. The provider runner caps rounds, assessments and backend attempts as listed in the configuration table.

In [(8)](#eq-escalate), $N_t$ is the number of assessments already made, $C_t$ is the number of actual dense and BM25 attempts, $\Delta C$ counts the cache misses for the proposed backend/depth requests, and $B$ denotes the corresponding configured limits.

<a id="eq-escalate"></a>

$$
\begin{aligned}
I_t=\mathbf 1\{&
s_t\ne\mathrm{error},\ \neg(s_t=\mathrm{sufficient}\land E_t\ne\varnothing),\\
& p_{t+1}\ne\varnothing,\ p_{t+1}\notin\mathcal P_t,\ 
t<B_{\mathrm{round}},\ N_t<B_{\mathrm{assess}},\\
& C_t+\Delta C(p_{t+1}\mid\mathcal P_t)\le B_{\mathrm{calls}},
\ \mathrm{elapsed}_t<B_{\mathrm{time}}\},\\
E_{t+1}={}&\operatorname{Pack}(L_0,\ldots,L_{t+1})\quad\text{if } I_t=1.
\end{aligned} \tag{8}
$$

### Context packing, grounded generation and abstention
Multi-passage generation and sensitivity to evidence position motivate explicit packing ([Izacard and Grave, 2021](#ref-fid); [Liu et al., 2024](#ref-lost)). The original packer interleaves candidate lists by rank and round and removes duplicate evidence. Sticky diversity reserves up to four prior supplied items when available, penalizes repeated sources by $\min(3,n_s)$ for $n_s$ retained items from the source, and filters redundant contained spans. Each evidence item carries a stable identifier linked to source and offsets. The provider packer limits the item count and serialized characters, so some retrieved spans may be absent from the text supplied to the generator. The strict policy requires a sufficient final assessment without reported contradictory evidence. The structured output parser enforces format and checks citation IDs against supplied evidence. It cannot infer whether the cited passage entails a claim.

## Corpus and Benchmark Construction
The expanded English-language academic corpus spans natural language processing and RAG, machine learning, cybersecurity and privacy, distributed systems and cloud, and networks and IoT. PyMuPDF extracted 1,079 pages from 50 PDFs without OCR. The 6,999 chunks preserve document, page, text offsets and text hashes. Nested corpus conditions use 10, 25 and 50 papers, with 1,236, 3,179 and 6,999 chunks. The archive records source versions and licenses. Permission for provider sharing was checked separately for the pilot passages.

The catalog contains 250 AI-assisted drafts, with 50 per domain. It includes factual (50), conceptual (45), multi-hop (37), causal (31), comparative (30), definition (29) and procedural (28) questions. Each record includes a proposed reference, answerability and canonical evidence identifiers and spans as applicable. The grouped exploratory split assigns 151 training, 50 validation and 49 test IDs while keeping known linked question and evidence components together. Source documents can still occur across splits. Benchmark annotations were not independently human validated. Provisional negative labels do not establish corpus-wide absence.

## Experimental Methodology
The archived legacy run documents 100 questions, split into 65 training and 35 test, and supplies the historical metrics used here. A local Springer manuscript copy and the original reviewer notice describe 110 questions with 45 held out. The Springer results table repeats the same hybrid and adaptive retrieval values as the 35-question archive. The available copies and archived artifacts do not establish a separate 45-question run or the byte identity of the submitted file. The discrepancy remains open. Historical selected-search latency is reported separately from expanded initial retrieval wall time.

Of 151 assigned train IDs, 138 were eligible for retrieval quality. The 43 all-action misses among them remained in retrieval-quality denominators, leaving 95 informative rows for routing fit and model selection. The archived reciprocal-rank configuration used five stratified folds by question/evidence dependency component, seed 42051. Preferred labels under the archived action order supplied the stratification for these folds. Model fitting used the three RR targets. The prespecified grid tested Ridge penalties 1, 10 and 50. The mean observed out-of-fold MRR@5 after routing was 0.4958, 0.5063 and 0.5042 respectively. Selection ranked that objective first, preferred-set accuracy second and grid order last. Thus the training folds selected 10. The validation comparison used 45 quality rows and 32 routing-informative rows and subsequently informed the archived choice of Ridge as the primary family and the follow-up timing. The expanded holdout was used only after this freeze.

The final study uses the frozen development-selected model and independently executed fixed rankings. The holdout includes 49 IDs. Retrieval quality uses the 44 archived fully answerable, eligible IDs, including nine all-strategy misses. The remaining IDs are outside the primary quality denominator. The primary metric is mean reciprocal rank at five. Secondary metrics include Hit@1, Hit@5, precision and recall at five, nDCG@5, and complete annotated group coverage. Recall is the retrieved fraction of each query's canonical relevant chunks, averaged over eligible queries. Routing uses preferred-set accuracy and mean regret against the best observed RR@5. The oracle selects using observed fixed rankings and is a diagnostic reference without measured implementation latency. Error and unscored cases retain their original status. Resource totals and separate all-cohort rows are archived.

<a id="tab-config"></a>

**Table 1.** Archived experiment and provider configuration.

| Component | Setting |
| --- | --- |
| Corpus and chunking | English PDF text, 800 characters, 150-character overlap |
| Dense | all-MiniLM-L6-v2, Chroma squared L2, top 5 |
| Sparse | Okapi BM25, k1 = 1.5, b = 0.75, epsilon = 0.25, top 5 |
| Hybrid | RRF constant 60, 10 per backend initially, top 5 output |
| Primary router | 23 query features, fitted scaler, Ridge alpha = 10 |
| Original comparator | 22 shared features, Decision Tree depth 3, seed 13 |
| Escalation | Study depths 5/10/20. Provider cap 2 rounds, 3 assessments, 6 backend attempts |
| Packer | Sticky diversity, 12 items, 16,000 serialized characters |
| Provider pilot | Groq openai/gpt-oss-120b, temperature 0, seed 13, low reasoning effort |
| Provider completion caps | 384 assessment / 768 generation tokens, strict JSON |
| Frozen local runtime | Windows CPU, Python 3.12.10, Torch 2.13.0, Chroma 1.5.9, scikit-learn 1.9.0, rank-bm25 0.2.2 |
| Frozen timing and statistics | 3 warmups, 3 randomized repeats, 2 Torch threads. 1,000 component bootstrap resamples |

The frozen collection manifest records Windows 11 build 26300, AMD64, GenuineIntel family 6 model 141 stepping 1, 16 logical CPUs, CPU execution and two Torch intra-op threads. It leaves run-time RAM unspecified. A separate archived semantic feasibility inventory reports 16,866,881,536 physical memory bytes and an NVIDIA GeForce GTX 1650 with Max-Q Design with 4,096 MiB VRAM. These inventory observations do not establish memory available during retrieval or GPU use in the retrieval run. The frozen collection does not identify an exact CPU SKU.

The frozen configuration binds the model, index and prompts to their SHA-256 hashes. The Groq pilot used evidence-assessment-prompt-v2 and grounded-generation-prompt-v2. The audit accompanying this manuscript lists the archived manifests, result rows and statistical settings.

### Statistical analysis
The primary estimand is the mean paired MRR@5 difference on matched query IDs. The analysis resamples linked components for nominal bootstrap intervals and uses a two-sided component sign-flip test. The frozen MRR family compares ridge with reproduced original, BM25 and hybrid under Holm correction. The separately prespecified lexical coverage comparison uses its unadjusted sign-flip test. Secondary and category contrasts are descriptive. Initial retrieval wall time includes query preprocessing, feature extraction, model inference and backend search as applicable, after warmup and within the matched repeats. Index loading, escalation, provider calls and quota pacing fall outside that boundary.

## Results and Comparative Analysis
### Historical and development results
In the historical archive, hybrid led on Recall@5 and MRR@5, and adaptive routed below hybrid on both metrics (Table [2](#tab-legacy)). In the corrected historical replay, legacy tie-aware route accuracy was 0.7429, dropping to 0.6786 among cases with any hit and to 0.3333 among unique-best cases. The historical score-orientation issue, shared evidence sources and selected-search timing limit comparison with the frozen experiment.

<a id="tab-legacy"></a>

**Table 2.** Historical test on 35 queries. Latency is selected-search time.

| Method | Recall@1 | Recall@5 | MRR@5 | Reported ms |
| --- | --- | --- | --- | --- |
| Dense | 0.3714 | 0.6286 | 0.4819 | 48.26 |
| BM25 | 0.5143 | 0.7143 | 0.5838 | 35.33 |
| Hybrid | 0.5143 | 0.7714 | 0.6262 | 85.44 |
| Adaptive | 0.5143 | 0.6857 | 0.5819 | 46.94 |

At 50 papers, the independent development ranking comparison scored 183 queries. BM25 had MRR@5 0.381, dense 0.188 and hybrid 0.331. On the eligible validation subset, ridge scored 0.3867, BM25 0.3689 and hybrid 0.3144. The follow-up live timing used a different subset. The matched-feature development study showed that a retrieval-aware ridge could score 0.3944 on the validation set while using 2.622 backend calls on average, against archived query-only ridge 0.3867 and 1.222 calls. These exploratory results motivated retaining multiple comparators and did not alter the frozen held-out model.

### Frozen held-out retrieval
Table [3](#tab-holdout) and [Figure 2](#fig-heldout) compare matched quality and initial wall time. Ridge leads the executable arms by observed MRR@5. Hybrid has higher complete evidence coverage than ridge, and BM25 uses fewer calls and has lower median latency. Ridge chose BM25 28 times and hybrid 16 times and never chose dense, but dense contributes to hybrid. Its preferred-set accuracy is 0.7143 and RR regret 0.1633 among 35 routing-informative queries. These measurements show how a change in routing can improve first relevant rank without maximizing multi-span coverage or reducing cost below a single sparse call.


<a id="tab-holdout"></a>

**Table 3.** Matched frozen initial retrieval on 44 eligible queries. Timing uses 132 repeats per executable arm. Complete is annotated group coverage. Calls are means.

| Method | Hit@1 | Hit@5 | P@5 | R@5 | MRR@5 | nDCG@5 | Complete | Calls | Median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dense | 0.1818 | 0.4318 | 0.0909 | 0.4091 | 0.2875 | 0.3077 | 0.3864 | 1.0000 | 11.67 | 13.73 |
| BM25 | 0.3182 | 0.6136 | 0.1227 | 0.5682 | 0.4303 | 0.4497 | 0.5455 | 1.0000 | 17.96 | 27.37 |
| Hybrid | 0.2500 | 0.6591 | 0.1364 | 0.6136 | 0.3886 | 0.4305 | 0.6136 | 2.0000 | 30.47 | 41.89 |
| Original adaptive | 0.2727 | 0.5682 | 0.1182 | 0.5341 | 0.3936 | 0.4170 | 0.5227 | 2.0455 | 31.50 | 47.77 |
| Query-only tree | 0.3409 | 0.6136 | 0.1227 | 0.5568 | 0.4485 | 0.4548 | 0.5227 | 1.0682 | 18.06 | 30.38 |
| Query-only ridge | 0.3409 | 0.6818 | 0.1409 | 0.6250 | 0.4682 | 0.4870 | 0.5909 | 1.3636 | 21.87 | 43.38 |
| Cost-aware query-only | 0.3182 | 0.6136 | 0.1273 | 0.5795 | 0.4341 | 0.4585 | 0.5682 | 1.0000 | 18.77 | 26.58 |
| Retrieval-aware ridge | 0.3182 | 0.6364 | 0.1318 | 0.6023 | 0.4299 | 0.4563 | 0.6136 | 2.6364 | 33.01 | 85.07 |
| RR oracle | 0.5000 | 0.7500 | 0.1545 | 0.6932 | 0.5981 | 0.5932 | 0.6591 | — | — | — |


<a id="fig-heldout"></a>

![Frozen matched held-out quality and initial retrieval latency. Bars show means for MRR@5 and medians for time. The observed-quality oracle has no executable time.](figures/heldout-quality-latency.svg)

**Figure 2.** Frozen matched held-out quality and initial retrieval latency. Bars show means for MRR@5 and medians for time. The observed-quality oracle has no executable time. [Vector PDF](figures/heldout-quality-latency.pdf)


The small category cells in Table [4](#tab-category) show different leaders. BM25 leads comparative and definition questions, while hybrid leads conceptual and multi-hop questions. Dense outperforms BM25 on multi-hop, but trails hybrid in that cell. The pattern is descriptive within the indexed corpus.

<a id="tab-category"></a>

**Table 4.** Fixed-strategy held-out MRR@5 by category. Small cells are descriptive.

| Question type | Eligible | Dense | BM25 | Hybrid |
| --- | --- | --- | --- | --- |
| causal | 5 | 0.2000 | 0.3000 | 0.1833 |
| comparative | 6 | 0.2500 | 0.8333 | 0.4306 |
| conceptual | 9 | 0.4167 | 0.5000 | 0.5593 |
| definition | 6 | 0.2000 | 0.4833 | 0.3528 |
| factual | 6 | 0.2000 | 0.2778 | 0.2917 |
| multi hop | 6 | 0.4167 | 0.2778 | 0.4500 |
| procedural | 6 | 0.2500 | 0.2833 | 0.3333 |

### Paired performance
Table [5](#tab-paired) reports paired effects on 44 queries across 33 dependency components. The observed MRR advantages over reproduced original, BM25 and hybrid are positive and all three confidence intervals cross zero. The paired tests did not establish superiority at the prespecified $\alpha=0.05$ level. These results do not establish equivalence either. The lexical coverage contrast has a positive nominal percentile interval but misses the significance threshold on the prespecified sign-flip test. The analyses summarize different sampling or null procedures and both results are retained.

<a id="tab-paired"></a>

**Table 5.** Frozen paired contrasts. The nominal component-bootstrap intervals are unadjusted. Holm applies to the MRR family.

| Contrast | Endpoint | Mean difference | 95% interval | Sign-flip p | Holm p |
| --- | --- | --- | --- | --- | --- |
| Ridge − original adaptive | MRR@5 | 0.0746 | [-0.0180, 0.1797] | 0.1533 | 0.4600 |
| Ridge − BM25 | MRR@5 | 0.0379 | [-0.0346, 0.1087] | 0.3678 | 0.4769 |
| Ridge − hybrid | MRR@5 | 0.0795 | [-0.0429, 0.1965] | 0.2385 | 0.4769 |
| Lexical-guided − no escalation | Complete coverage | 0.1136 | [0.0256, 0.1962] | 0.0619 | — |

## Ablation Studies
Removing retrieval-score features by comparing the frozen query-only router with the matched retrieval-aware ridge is associated with +0.0383 observed held-out MRR@5 and 1.2727 fewer backend calls per query. The broader comparison with the original tree combines feature and estimator changes. The matched ridge contrast helps separate representation cost but does not isolate every training decision.

On the 44 eligible frozen queries, lexical-guided and unconditional expansion each recovered five of 18 initially incomplete groups and reached 0.7045 complete annotated coverage. Each expanded all 44 queries. Mean total backend calls were 2.0000 and 4.0000 respectively, a 50% reduction, and median local wall time was 32.45 and 62.28 ms respectively. The comparison counts initial and expansion attempts together. The observed saving therefore concerns bounded follow-up work, with no evidence that the heuristic selectively detected which queries needed the first escalation. Development coverage differed between the expansion policies (0.6000 lexical and 0.7111 unconditional on 45 eligible cases, versus 0.5111 without expansion). The frozen equality of coverage is cohort-specific. Semantic sufficiency precision, recall, F1 and false escalation remain unmeasured.


<a id="tab-escalation"></a>

**Table 6.** Frozen local policy study on 44 eligible queries. Recovered counts initial incomplete to final complete cases. Wall time includes local policy work.

| Policy | Complete | Recovered | Escalated | Mean calls | Median ms |
| --- | --- | --- | --- | --- | --- |
| BM25 | 0.5455 | 0 | 0 | 1.0000 | 18.11 |
| Dense | 0.3864 | 0 | 0 | 1.0000 | 11.74 |
| Hybrid | 0.6136 | 0 | 0 | 2.0000 | 30.90 |
| Coverage oracle | 0.7045 | 5 | 6 | 1.4773 | — |
| Assessment only | 0.5909 | 0 | 0 | 1.3636 | 23.19 |
| Lexical-guided | 0.7045 | 5 | 44 | 2.0000 | 32.45 |
| No escalation | 0.5909 | 0 | 0 | 1.3636 | 24.03 |
| Unconditional | 0.7045 | 5 | 44 | 4.0000 | 62.28 |


<a id="fig-policy"></a>

![Frozen held-out local policy replay. Complete group coverage and mean actual calls use the same 44 eligible queries.](figures/heldout-escalation.svg)

**Figure 3.** Frozen held-out local policy replay. Complete group coverage and mean actual calls use the same 44 eligible queries. [Vector PDF](figures/heldout-escalation.pdf)


The offline packing replay returned 31 of 44 complete groups and mean span fraction 0.7663 for either packer. Median final packing time was 0.8044 ms for the original and 1.0642 ms for sticky diversity. This controls the recorded retrieval inputs, not downstream answer quality. The strict-abstention comparison is restricted to one affected pilot case with matched final context.

## Computational Efficiency and Scalability
The ridge needs fewer backend calls than the original retrieval-aware tree or fixed hybrid on the frozen quality cohort. Its p95 initial latency exceeds the fixed hybrid p95 in that timing run, despite its lower median. The cost-aware query router approaches a single-backend operating point and chose BM25 for 43 of 44 eligible cases. No single executable policy dominates all ranking, coverage and latency dimensions.

On the matched 87-query scaling subset, BM25 led MRR@5 at all corpus sizes, while its median latency rose from 3.312 ms to 20.239 ms. Dense median latency changed from 11.651 to 12.050 ms, and hybrid rose from 15.078 to 32.398 ms. Each timing cell contains 261 observations. Table [7](#tab-scaling) and [Figure 4](#fig-scaling) report the nested conditions. This CPU study describes those corpora and runtime, without extrapolating to another corpus, hardware configuration or workload.


<a id="tab-scaling"></a>

**Table 7.** Exploratory nested-corpus study. Each cell shows MRR@5 / median retrieval ms. Quality and timing match 87 queries.

| Papers | Dense | BM25 | Hybrid |
| --- | --- | --- | --- |
| 10 | 0.238 / 11.651 | 0.471 / 3.312 | 0.403 / 15.078 |
| 25 | 0.232 / 12.050 | 0.459 / 8.956 | 0.397 / 21.177 |
| 50 | 0.230 / 12.050 | 0.444 / 20.239 | 0.407 / 32.398 |


<a id="fig-scaling"></a>

![Exploratory matched corpus scaling. Median initial wall time by nested paper count for three retrieval methods.](figures/corpus-scaling.svg)

**Figure 4.** Exploratory matched corpus scaling. Median initial wall time by nested paper count for three retrieval methods. [Vector PDF](figures/corpus-scaling.pdf)


## End-to-End Operational Evaluation
The archived Groq pilot used the frozen structured prompt versions and two training questions across eight systems, including a provisionally unanswerable case. The 16 jobs completed with six answers and ten abstentions. There were ten assessment requests and 25 provider attempts, reporting 74,399 input and 4,533 completion tokens, of which 1,433 were reasoning tokens. All six answered jobs passed structural citation-ID checks. Seventeen distinct backend fingerprints appeared across the 25 attempts under the same requested model identity, limiting exact backend reproducibility. Table [8](#tab-pilot) gives measured wall times, which include provider pacing where applicable. The strict policy avoided one generation call on an identical final context, with 5,075 reported tokens on the omitted call. This is an operational case observation. No independent judgment establishes that the abstention was correct or that the citations entailed the claims. The expanded provider run remains unexecuted.

<a id="tab-pilot"></a>

**Table 8.** Training-only Groq pilot, two jobs per system. End-to-end times include provider pacing and are descriptive.

| System | Answer | Abstain | Expand | Calls | Requests | Input | Completion | Median s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Dense | 0 | 2 | 0 | 2 | 2 | 5095 | 259 | 1.55 |
| BM25 | 1 | 1 | 0 | 2 | 2 | 4826 | 316 | 20.67 |
| Hybrid | 1 | 1 | 0 | 4 | 2 | 4965 | 259 | 22.55 |
| Original adaptive | 0 | 2 | 0 | 4 | 2 | 5021 | 273 | 20.09 |
| Query-only | 1 | 1 | 0 | 2 | 2 | 4826 | 306 | 21.61 |
| Query-only + assess | 1 | 1 | 0 | 2 | 4 | 9750 | 764 | 40.04 |
| Query-only + escalate | 1 | 1 | 1 | 5 | 6 | 22445 | 1234 | 91.67 |
| Query-only + strict | 1 | 1 | 1 | 5 | 5 | 17471 | 1122 | 74.11 |

## Semantic Evaluation Limitations
A frozen offline Qwen3-4B-Instruct-2507 judge returned 25 JSON- and schema-valid outputs across 20 primary and five repeat slots. No judgment or repeat pair was accepted. First-error checks recorded 16 applicability rejections and nine claim/reference coverage rejections. All nine coverage-first outputs came from assessment-only inputs with no claim or reference-fact IDs. The returned rows added IDs and scored answer-only fields, so the earlier coverage check masked the applicability violations.

A separate validator inconsistency concerns `reference_conflict`. Its schema expresses applicability through `present`, including `not_applicable`, but the validator applies a generic rationale check to `label`. With no `label` in that object, the generic check can require a nonempty rationale even when `present` is `not_applicable`. This code-level inconsistency does not explain the recorded first-error counts. The frozen outputs remain as recorded.

Citation evaluation distinguishes supplied-ID membership from claim entailment ([Gao et al., 2023](#ref-alce)). Prior work tests sufficiency and selective generation on labelled contexts, grounded scientific synthesis with expert evaluation, and judge reliability on controlled comparisons ([Joren et al., 2025](#ref-joren2025suffcontext); [Asai et al., 2026](#ref-asai2026openscholar); [Tan et al., 2025](#ref-tan2025judgebench)). Unanswerable-question and multidimensional RAG evaluations further separate abstention and grounding outcomes ([Rajpurkar et al., 2018](#ref-squad); [Es et al., 2024](#ref-ragas)). The present pilot establishes operational conformance only. No accepted scores support claims about correctness, entailment, semantic sufficiency or abstention accuracy.

## Discussion and Threats to Validity
**RQ1.** Fixed retrieval methods vary by question category within the frozen corpus. Small strata and uncertain draft labels limit generalization. **RQ2.** Both feature regimes support routing. The query-only Ridge has higher observed MRR and fewer mean calls than the reproduced original, with paired uncertainty about the MRR difference. **RQ3.** Bounded expansion recovered annotated evidence with fewer calls than unconditional expansion. Both policies expanded every eligible question, so this comparison does not validate semantic insufficiency detection. **RQ4.** Ridge had the strongest observed MRR among executable arms, but the prespecified contrasts provide insufficient evidence of superiority. BM25 and hybrid remain useful for lower cost and more complete initial evidence, respectively.

[Table 9](#tab-framework) compares designs on their respective experimental boundaries.

AI-assisted drafts may contain ambiguous questions or incomplete support. Grouped splitting separates linked components, with possible source overlap. A fixed corpus and small strata limit generalizability. Canonical matches can miss unannotated support. The primary comparison was frozen after development selection. CPU, cache and retrieval depth constrain the timing results. The training-question pilot also reflects provider pacing and backend variation. Structural checks and judge rejections do not establish correctness, entailment or corpus-wide unanswerability.

<a id="tab-framework"></a>

**Table 9.** Framework designs and measurement boundaries. Published systems were not run in this study.

| Framework | Decision and signal | Evidence follow-up | Measured outcome |
| --- | --- | --- | --- |
| RetrievalRouter ([Kuru et al., 2026](#ref-kuru2026retrievalrouter)) | Query-only pipeline choice. Soft nDCG/latency rewards. | Runs the chosen pipeline. | Ranking and retrieval latency. |
| LTRR ([Kim and Diaz, 2026](#ref-kim2026ltrr)) | Candidate-search features. Downstream answer utility. | Supplies the chosen result set or skips retrieval. | Answer utility. |
| LiteGator ([Darmanto and Atimi, 2025](#ref-darmanto2025litegator)) | BM25 probe plus query features. Binary SVM. | Optionally adds dense results. | Recall and latency. |
| MoR ([Kalra et al., 2025](#ref-kalra2025mor)) | Query/corpus and result signals. Retriever weights. | Prunes or fuses retriever outputs. | Ranking and equivalent retriever use. |
| S2G-RAG ([Li et al., 2026](#ref-li2026s2grag)) | Judges supplied evidence and gaps. | Gap queries and sentence extraction under a turn cap. | QA, title coverage and time. |
| BCAS ([McCleary and Ghawaly, 2026](#ref-mccleary2026bcas)) | Agent policy with exposed tool and token budgets. | Iterative searches under limits. | Answer accuracy, searches and tokens. |
| Present study | Query-only RR@5 estimate for three fixed actions. | Separate gate, packing and bounded complementary search. | Initial rank, supplied-span coverage and backend attempts. |

### Data and code availability
The study archive includes the corpus provenance manifest, versioned draft benchmark, split identifiers, frozen model descriptors, code, run manifests, result tables and integrity inventories. External redistribution of source full text depends on the individual source license. The companion audit identifies the originating artifacts without redistributing passages or provider payloads.

## Conclusion and Future Work
The controlled study separates the cost of initial backend choice from the cost of later evidence expansion. The query-only Ridge improved observed MRR and median initial time relative to the reproduced retrieval-aware route. Fixed BM25 used fewer calls, and fixed hybrid provided better initial complete coverage. On the frozen cohort the lexical policy matched unconditional complete coverage at half the mean total backend calls. Paired uncertainty and the lack of accepted semantic judgments limit the conclusions to this corpus and evaluation protocol. Further work requires independently checked evidence annotations, validation on source-disjoint corpora, and a semantic evaluator verified against explicit judgments before comparing generated answers or abstentions.


## References

<a id="ref-lewis"></a>

- Patrick Lewis, Ethan Perez, Aleksandra Piktus, Fabio Petroni, Vladimir Karpukhin, Naman Goyal, Heinrich Küttler, Mike Lewis, Wen-tau Yih, Tim Rocktäschel, Sebastian Riedel, Douwe Kiela. 2020. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks. Advances in Neural Information Processing Systems, 33. [Record](https://proceedings.neurips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html)

<a id="ref-bm25"></a>

- Stephen Robertson, Hugo Zaragoza. 2009. The Probabilistic Relevance Framework: BM25 and Beyond. Foundations and Trends in Information Retrieval. [Record](https://doi.org/10.1561/1500000019)

<a id="ref-dpr"></a>

- Vladimir Karpukhin, Barlas Oguz, Sewon Min, Patrick Lewis, Ledell Wu, Sergey Edunov, Danqi Chen, Wen-tau Yih. 2020. Dense Passage Retrieval for Open-Domain Question Answering. Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing, 6769–6781. [Record](https://aclanthology.org/2020.emnlp-main.550/)

<a id="ref-rrf"></a>

- Gordon V. Cormack, Charles L. A. Clarke, Stefan Buettcher. 2009. Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods. Proceedings of the 32nd International ACM SIGIR Conference on Research and Development in Information Retrieval, 758–759. [Record](https://dl.acm.org/doi/10.1145/1571941.1572114)

<a id="ref-adaptive"></a>

- Soyeong Jeong, Jinheon Baek, Sukmin Cho, Sung Ju Hwang, Jong Park. 2024. Adaptive-RAG: Learning to Adapt Retrieval-Augmented Large Language Models through Question Complexity. Proceedings of the 2024 Conference of the North American Chapter of the Association for Computational Linguistics: Human Language Technologies (Volume 1: Long Papers), 7036–7050. [Record](https://aclanthology.org/2024.naacl-long.389/)

<a id="ref-retrievalqa"></a>

- Zihan Zhang, Meng Fang, Ling Chen. 2024. RetrievalQA: Assessing Adaptive Retrieval-Augmented Generation for Short-form Open-Domain Question Answering. Findings of the Association for Computational Linguistics: ACL 2024, 6963–6975. [Record](https://aclanthology.org/2024.findings-acl.415/)

<a id="ref-ragrouter"></a>

- Ziqi Wang, Xi Zhu, Shuhang Lin, Haochen Xue, Minghao Guo, Yongfeng Zhang. 2026. RAGRouter-Bench: A Dataset and Benchmark for Adaptive RAG Routing. arXiv preprint 2602.00296. [Record](https://arxiv.org/abs/2602.00296)

<a id="ref-arabzadeh2021strategy"></a>

- Negar Arabzadeh, Xinyi Yan, Charles L. A. Clarke. 2021. Predicting Efficiency/Effectiveness Trade-offs for Dense vs. Sparse Retrieval Strategy Selection. Proceedings of the 30th ACM International Conference on Information and Knowledge Management, 2862–2866. [Record](https://doi.org/10.1145/3459637.3482159)

<a id="ref-darmanto2025litegator"></a>

- Ar-Razy Muhammad Darmanto, Rizqia Lestika Atimi. 2025. LiteGator: A Lightweight and Budget-Aware Retriever Routing Framework for Low-Resource Question Answering. Proceedings of the International Conference on Applied Science and Technology on Engineering Science 2025 (iCAST-ES 2025), 687–695. [Record](https://www.atlantis-press.com/proceedings/icast-es-25/126020510)

<a id="ref-kalra2025mor"></a>

- Jushaan Singh Kalra, Xinran Zhao, To Eun Kim, Fengyu Cai, Fernando Diaz, Tongshuang Wu. 2025. MoR: Better Handling Diverse Queries with a Mixture of Sparse, Dense, and Human Retrievers. Proceedings of the 2025 Conference on Empirical Methods in Natural Language Processing, 11971–11990. [Record](https://aclanthology.org/2025.emnlp-main.601/)

<a id="ref-kuru2026retrievalrouter"></a>

- Emre Kuru, Mehmet Onur Keskin, Reza Farahbakhsh, Noel Crespi. 2026. RetrievalRouter: Joint Modality and Architecture Selection for Document Retrieval. Proceedings of the 2026 Conference on Empirical Methods in Natural Language Processing, 35968–35982. [Record](https://aclanthology.org/2026.emnlp-main.1580/)

<a id="ref-kim2026ltrr"></a>

- To Eun Kim, Fernando Diaz. 2026. LTRR: Learning To Rank Retrievers for LLMs. Proceedings of the 49th International ACM SIGIR Conference on Research and Development in Information Retrieval, 3872–3877. [Record](https://doi.org/10.1145/3805712.3809954)

<a id="ref-bigdeli2025qsd"></a>

- Amin Bigdeli, Sajad Ebrahimi, Negar Arabzadeh, Sara Salamat, Shirin Seyedsalehi, Maryam Khodabakhsh, Fattane Zarrinkalam, Ebrahim Bagheri. 2025. Query Performance Prediction Using Neural Query Space Proximity. ACM Transactions on Intelligent Systems and Technology. [Record](https://doi.org/10.1145/3762197)

<a id="ref-ircot"></a>

- Harsh Trivedi, Niranjan Balasubramanian, Tushar Khot, Ashish Sabharwal. 2023. Interleaving Retrieval with Chain-of-Thought Reasoning for Knowledge-Intensive Multi-Step Questions. Proceedings of the 61st Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), 10014–10037. [Record](https://aclanthology.org/2023.acl-long.557/)

<a id="ref-flare"></a>

- Zhengbao Jiang, Frank Xu, Luyu Gao, Zhiqing Sun, Qian Liu, Jane Dwivedi-Yu, Yiming Yang, Jamie Callan, Graham Neubig. 2023. Active Retrieval Augmented Generation. Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing, 7969–7992. [Record](https://aclanthology.org/2023.emnlp-main.495/)

<a id="ref-selfrag"></a>

- Akari Asai, Zeqiu Wu, Yizhong Wang, Avirup Sil, Hannaneh Hajishirzi. 2024. Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection. International Conference on Learning Representations. [Record](https://proceedings.iclr.cc/paper_files/paper/2024/hash/25f7be9694d7b32d5cc670927b8091e1-Abstract-Conference.html)

<a id="ref-yan2026crag"></a>

- Shi-Qi Yan, Jia-Chen Gu, Yun Zhu, Zhen-Hua Ling. 2026. Corrective Retrieval Augmented Generation. Findings of the Association for Computational Linguistics: IJCNLP-AACL 2026, 2991–3003. [Record](https://aclanthology.org/2026.findings-aacl.151/)

<a id="ref-li2026s2grag"></a>

- Minghan Li, Junjie Zou, Xinxuan Lv, Chao Zhang, Guodong Zhou. 2026. S2G-RAG: Structured Sufficiency and Gap Judging for Iterative Retrieval-Augmented QA. Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Volume 1: Long Papers), 25846–25862. [Record](https://aclanthology.org/2026.acl-long.1185/)

<a id="ref-mccleary2026bcas"></a>

- Kyle A. McCleary, James M. Ghawaly. 2026. Quantifying the Accuracy and Cost Impact of Design Decisions in Budget-Constrained Agentic LLM Search. Proceedings of the Fifteenth Language Resources and Evaluation Conference, 10291–10300. [Record](https://aclanthology.org/2026.lrec-1.808/)

<a id="ref-sbert"></a>

- Nils Reimers, Iryna Gurevych. 2019. Sentence-BERT: Sentence Embeddings using Siamese BERT-Networks. Proceedings of the 2019 Conference on Empirical Methods in Natural Language Processing and the 9th International Joint Conference on Natural Language Processing, 3982–3992. [Record](https://aclanthology.org/D19-1410/)

<a id="ref-fid"></a>

- Gautier Izacard, Edouard Grave. 2021. Leveraging Passage Retrieval with Generative Models for Open Domain Question Answering. Proceedings of the 16th Conference of the European Chapter of the Association for Computational Linguistics: Main Volume, 874–880. [Record](https://aclanthology.org/2021.eacl-main.74/)

<a id="ref-lost"></a>

- Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, Fabio Petroni, Percy Liang. 2024. Lost in the Middle: How Language Models Use Long Contexts. Transactions of the Association for Computational Linguistics, 12, 157–173. [Record](https://aclanthology.org/2024.tacl-1.9/)

<a id="ref-alce"></a>

- Tianyu Gao, Howard Yen, Jiatong Yu, Danqi Chen. 2023. Enabling Large Language Models to Generate Text with Citations. Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing, 6465–6488. [Record](https://aclanthology.org/2023.emnlp-main.398/)

<a id="ref-joren2025suffcontext"></a>

- Hailey Joren, Jianyi Zhang, Chun-Sung Ferng, Da-Cheng Juan, Ankur Taly, Cyrus Rashtchian. 2025. Sufficient Context: A New Lens on Retrieval Augmented Generation Systems. International Conference on Learning Representations. [Record](https://proceedings.iclr.cc/paper_files/paper/2025/hash/33dffa2e3d2ab74a783d1a8c292f66d9-Abstract-Conference.html)

<a id="ref-asai2026openscholar"></a>

- Akari Asai, Jacqueline He, Rulin Shao, Weijia Shi, Amanpreet Singh, Joseph Chee Chang, Kyle Lo, Luca Soldaini, Sergey Feldman, Mike D'Arcy, David Wadden, Matt Latzke, Jenna Sparks, Jena D. Hwang, Varsha Kishore, Minyang Tian, Pan Ji, Shengyan Liu, Hao Tong, Bohao Wu, Yanyu Xiong, Luke Zettlemoyer, Graham Neubig, Daniel S. Weld, Doug Downey, Wen-tau Yih, Pang Wei Koh, Hannaneh Hajishirzi. 2026. Synthesizing scientific literature with retrieval-augmented language models. Nature, 650, 857–863. [Record](https://www.nature.com/articles/s41586-025-10072-4)

<a id="ref-tan2025judgebench"></a>

- Sijun Tan, Siyuan Zhuang, Kyle Montgomery, William Tang, Alejandro Cuadron, Chenguang Wang, Raluca Popa, Ion Stoica. 2025. JudgeBench: A Benchmark for Evaluating LLM-Based Judges. International Conference on Learning Representations. [Record](https://proceedings.iclr.cc/paper_files/paper/2025/hash/9e720fce64f91114c49cfd640d821da3-Abstract-Conference.html)

<a id="ref-squad"></a>

- Pranav Rajpurkar, Robin Jia, Percy Liang. 2018. Know What You Don't Know: Unanswerable Questions for SQuAD. Proceedings of the 56th Annual Meeting of the Association for Computational Linguistics (Volume 2: Short Papers), 784–789. [Record](https://aclanthology.org/P18-2124/)

<a id="ref-ragas"></a>

- Shahul Es, Jithin James, Luis Espinosa Anke, Steven Schockaert. 2024. RAGAs: Automated Evaluation of Retrieval Augmented Generation. Proceedings of the 18th Conference of the European Chapter of the Association for Computational Linguistics: System Demonstrations, 150–158. [Record](https://aclanthology.org/2024.eacl-demo.16/)
