# Offline author review packet

**Local working material.** Part I contains held-out questions and draft annotations. Complete and lock Part I before held-out retrieval. Part II contains archived outputs from two exploratory training questions.

Copy **author-judgments-template.csv** to a private local **author-judgments.csv**. Open the copy in a local spreadsheet editor with UTF-8 CSV support. Match rows using the short IDs. Save as CSV. Leave pending rows empty. Enter an author ID and ISO date (YYYY-MM-DD) only for reviews performed.

Use **accept**, **correct** or **reject** for holdout rows. Check question wording, answer, answerability, and whether each evidence group supports the answer. For corrections, enter only the fields that change, identify replacement evidence by exact source, page and normalized offsets, and give a reason. Record uncertainty about absences explicitly.

Use **reviewed** for completed pilot rows and fill the applicable rubric fields below. A blank row is pending. These are author judgments. Keep any later independent review in a separate ledger.

## Part I · 49 held-out benchmark questions

Passages are verbatim slices of the archived normalized PDF text. PDF page numbers are 1-based. Offsets are zero-based and half-open. Items within a group are jointly required. Groups are alternatives. Partial or background excerpts appear separately.

### H01 · A054 · cybersecurity_privacy

Question ID question-v1:03b3e0f3b7b127975da3417df2cf8ef3c89388f289fb02cf5598ac0223e91461 · Version annotation-question-v1:90f637b4cbcc3444051caa2cb3ec69b428cf5b2a9136653d8c201837df92539b

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty medium

**Question** · In the FastLloyd study, what trade-offs do existing approaches present when trying to cluster data across organizations and protect the resulting output?

**Proposed reference answer**

~~~
Secure computation can have high overhead and not protect output privacy. Differentially private alternatives can rely on a trusted central curator or lose utility when using local noise.
~~~

**Support group 1, item 1** · FastLloyd: Federated, Accurate, Secure, and Tunable k-Means Clustering with Differential Privacy · security25-diaa-fastlloyd-federated-accurate-secure-and-tunable-k.pdf · PDF page 2 · offsets [423, 721)

Document ID doc-v1:b7f9b860753b5a76f6aa8c4fa5072022c35cfe7dc3a610130eba3a0f31274a18 · Evidence ID pilot-evidence-v1:d01018f8391e194335e88bfdf03d23c8cdf58dbf2f3003d5a1e837a0614806ce · Chunk ID chunk-v1:e5eb04dcb12b9b7db846c23ce8daa48babe56fefbea38859a86526e23f9880ac

~~~
Existing federated
approaches using secure computation suffer from substantial
overheads and do not offer output privacy. At the same time,
differentially private (DP) k-means algorithms either assume
a trusted central curator or significantly degrade utility by
adding noise in the local DP model.
~~~

**Author fields (H01)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H02 · A090 · networks_iot

Question ID question-v1:0a64e6f5841b0cbbf1ba79fe3d18f83ddb61cadd327e949aa50ed9a92f80eecd · Version annotation-question-v1:742a68293ae7c8a7e23642c602c284fb231d9222ce0774fb57357bde4f1df2d7

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · What maximum clock-synchronization error did the SyncWise paper report in large-scale simulation?

**Proposed reference answer**

~~~
Below 10 nanoseconds.
~~~

**Support group 1, item 1** · SyncWise: Error-Aware Time Synchronization for Reconfigurable Data Center Networks · nsdi26-lei-syncwise-syncwise-error-aware-time-synchronization-for-reconfi.pdf · PDF page 2 · offsets [1268, 1378)

Document ID doc-v1:ce2cd7f97842541ec5312f505d30652c584ae5104e0dc7ba4663906400561822 · Evidence ID pilot-evidence-v1:cbbc0c0230a88f5abbb3d97e8900b6a2b6e75fdbed6a91abec67157622f25e6d · Chunk ID chunk-v1:3d7d05c7396aaf81d99e02015cd602e90c980174d8681f8a5f3e17d63805487a

~~~
Large-scale simulations demonstrate that SyncWise
is the first protocol to attain sub-10 ns maximum sync error
~~~

**Author fields (H02)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H03 · A058 · cybersecurity_privacy

Question ID question-v1:0b122f3918c2d0e6b60d335cc1cf84a5d71fc38afd2d006d0cd6fd53269f55bc · Version annotation-question-v1:1c7d4effe568c33196eefb1a43751ca611503eb84955ddaf06e88358468ff90a

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty medium

**Question** · What must two organizations produce before training together when one has many more labeled records than the other, and how does that set relate to the original inputs?

**Proposed reference answer**

~~~
They use secure alignment to obtain data shares for records in the intersection of their inputs, then train on that joint set. The starting record counts do not determine intersection membership.
~~~

**Support group 1, item 1** · Suda: An Efficient and Secure Unbalanced Data Alignment Framework for Vertical Privacy-Preserving Machine Learning · security25-song-lushan-suda-an-efficient-and-secure-unbalanced-data.pdf · PDF page 2 · offsets [3603, 3832)

Document ID doc-v1:778d9f4ddadf3cb476be6ae7d50877d8f749a67a51748e1d66c4bd10e1fdcea7 · Evidence ID pilot-evidence-v1:f1e1d9254f1662e5fcf9f2b0407db07646df05b7def599b179177a096c758bbe · Chunk ID chunk-v1:3f52b06511b3e7bfe52f1cd39a4d51db428b8be1bedc9a36d62ec2806946c582

~~~
em-
ploy secure data alignment to securely align their data to form
a training set, which consists of data shares in the intersection
of their data. Then, the parties collaboratively perform secure
training over the training set.
~~~

**Author fields (H03)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H04 · A045 · cybersecurity_privacy

Question ID question-v1:0c2a3af9957894c56c1f3712941e7b57d3d74c25f102ca90d4aa51f46913aeee · Version annotation-question-v1:404318f273db8181bc28ff4a3c953d8957565675a7f823e3c9ff463d6173220b

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · A site publishes a public JSON declaration but blocks scripts from the study's extension. What evidence can still be obtained, and why would it be wrong to treat it as the missing API result?

**Proposed reference answer**

~~~
The optional public file can declare GPC support. The blocked extension cannot obtain the USP and GPP API responses through its normal injection method, so the declaration cannot substitute for observed opt-out state through those APIs.
~~~

**Support group 1, item 1** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 13 · offsets [2714, 2843)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:c0d7172690d66a161fdf40e6a22fb4b7d12e2050c38246f9317fd96f714696c8 · Chunk ID chunk-v1:d74e265e129f0a5f76c02716bf6a67c8223e8edc12cc73148903fc53951f022a

~~~
The optional .well-known/gpc.json allows sites
to declare to the world that they are respecting GPC by
posting a public JSON file
~~~

**Support group 1, item 2** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 9 · offsets [5274, 5386)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:6b74762facd6cff1059c21b19b1b26593c2f1bd4d1a91fee5f0d50d6f75f1aae · Chunk ID chunk-v1:29777f1d4125e3f2090a7b82a965e150816bb7f2c3adeb79c0981cdeabd5e409

~~~
our extension
cannot analyze sites that block script injection as we use such
to call the USPAPI and GPP CMPAPI.
~~~

**Author fields (H04)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H05 · B017 · nlp_llm_rag

Question ID question-v1:0d5ac84ff15dc850e42e25994b106537107356964d64e4406f47287dac3ded88 · Version annotation-question-v1:bbc975679ceee6138af6b7f57ada2fefd9c621882bc07aec7550a6b16cee57a5

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · Why do topic shifts in TopiOCQA require fresh search evidence as a dialogue progresses?

**Proposed reference answer**

~~~
Later turns may change topics, so the system must retrieve and reason over information that was not pertinent to earlier turns.
~~~

**Support group 1, item 1** · ChatR1: Reinforcement Learning for Conversational Reasoning and Retrieval Augmented Question Answering · acl26-2026-acl-long-103-chatr1-reinforcement-learning-for-conversational-reas.pdf · PDF page 5 · offsets [985, 1188)

Document ID doc-v1:c4ea4f45ba0f631270286f43c1f435f52554c16925f89cd248c27dbf6486ddc6 · Evidence ID pilot-evidence-v1:e920a5d7efb9ea5c0bfc7bde1c772cb764a66aeab6bfb4973f6b410958bf6dde · Chunk ID chunk-v1:156e42fc6ff48dc625778b7a5d2cfe3c21ed5ae8c5d6244e9bc06fc3b417a054

~~~
TopiOCQA (Adlakha
et al., 2022) contains open-domain conversations
where questions often involve topic shifts, requir-
ing models to retrieve and reason over new informa-
tion as the dialogue progresses.
~~~

**Author fields (H05)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H06 · B050 · cybersecurity_privacy

Question ID question-v1:0f61a40932936dc6b479316c65495f0da3fe5f66b9774a69cb4fa591929ff9db · Version annotation-question-v1:576098d5da4b8d3321b27e604374c2cdf9ef279e8d4e4aed079f20e19bafce01

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · How many browser-extension developers participated in the semi-structured study that included two coding tasks?

**Proposed reference answer**

~~~
Twenty-one developers.
~~~

**Support group 1, item 1** · "I have no idea how to make it safer": Studying Security and Privacy Mindsets of Browser Extension Developers · security25-agarwal-shubham-i-have-no-idea-how-to-make.pdf · PDF page 2 · offsets [3977, 4209)

Document ID doc-v1:a6d0f5cd1b08be00678a1f7923cf004a6f8b975b9f0b3a3d6a450518d3ffcb12 · Evidence ID pilot-evidence-v1:94228df13112890215c69eeb88cd601a94c673e8d05f7249bb5b1d39d9cc67f0 · Chunk ID chunk-v1:97ef681fe47a6b106929a4f8bc6db86f9f3610410f8b1ade654eb907e5455bdb

~~~
we perform a
semi-structured interviews with extension developers (N=21)
to assess the S&P awareness through two coding tasks and
additional interview questions on security mindsets and past
experiences with the extension ecosystem.
~~~

**Support group 2, item 1** · "I have no idea how to make it safer": Studying Security and Privacy Mindsets of Browser Extension Developers · security25-agarwal-shubham-i-have-no-idea-how-to-make.pdf · PDF page 9 · offsets [797, 905)

Document ID doc-v1:a6d0f5cd1b08be00678a1f7923cf004a6f8b975b9f0b3a3d6a450518d3ffcb12 · Evidence ID pilot-evidence-v1:12579943bdbf77439e9a2e5b6981a49e3ee637f929a0670f6727b42de60b016b · Chunk ID chunk-v1:99214900cee43158123c412be5932ea41f2e2ad6b5660d4afe11895fae2ecf26

~~~
We successfully
interviewed 21 of these interested participants, from 15 dif-
ferent countries in the world.
~~~

**Author fields (H06)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H07 · P03 · nlp_llm_rag

Question ID question-v1:102459e7a0df4a7e06e1a44dd87c1799ed01b0e22014e8de7b08ac7674fa9aeb · Version annotation-question-v1:e5b512e3515a52e11d329a3feda3ba79e4ec1049348b569a00ee43f09db2387a

**Draft answerability** · fully_answerable · Archive label single_passage · Category causal · Difficulty medium

**Question** · How can positional bias make it harder for a long-document summarizer to surface relevant support?

**Proposed reference answer**

~~~
Attention can favor tokens near the beginning or end of the context, so useful support in the middle can be overlooked.
~~~

**Support group 1, item 1** · Unstructured Evidence Attribution for Long Context Query Focused Summarization · acl25-2025-emnlp-main-95-unstructured-evidence-attribution-for-long-context-qu.pdf · PDF page 3 · offsets [366, 515)

Document ID doc-v1:9297ee320ab3407cfea09c2f5fa07df9ac69a0a573ab4b6e83426f066a350825 · Evidence ID pilot-evidence-v1:a1e3bf96f6412638c321df3cc4f2800d1795bc9bd684273a9859fde9b00f7f65 · Chunk ID chunk-v1:1f393d7c8080bc5c2331890103c862daf17e75cbaec4433de879cfde7abaccc5

~~~
LLMs suffer from positional preferences in their
learned attention (Liu et al., 2024b), oftentimes pre-
ferring early or late tokens in their context
~~~

**Author fields (H07)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H08 · B051 · cybersecurity_privacy

Question ID question-v1:1354b853ed8c044faadabaeb4b17c6dcc30174074e030feda986a873a4f3b350 · Version annotation-question-v1:cf42bf892124de6385ac9296430b05fdc58b6e6ce5e7358c3d47c02eff86ce8a

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · What gap did the browser-extension interviews reveal between developers' security intentions and implementation?

**Proposed reference answer**

~~~
Developers often considered security and privacy implicitly but lacked enough knowledge to implement corresponding mechanisms.
~~~

**Support group 1, item 1** · "I have no idea how to make it safer": Studying Security and Privacy Mindsets of Browser Extension Developers · security25-agarwal-shubham-i-have-no-idea-how-to-make.pdf · PDF page 2 · offsets [4238, 4402)

Document ID doc-v1:a6d0f5cd1b08be00678a1f7923cf004a6f8b975b9f0b3a3d6a450518d3ffcb12 · Evidence ID pilot-evidence-v1:3d4da4513da32e8080859b531030a0b54bfd924e0245286c09709b856bf96820 · Chunk ID chunk-v1:97ef681fe47a6b106929a4f8bc6db86f9f3610410f8b1ade654eb907e5455bdb

~~~
developers often implicitly con-
sider the S&P aspects of their extensions’ behavior; however,
they lack sufficient knowledge to implement corresponding
mechanisms.
~~~

**Author fields (H08)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H09 · B062 · distributed_cloud

Question ID question-v1:13cb8a56cdaaac66d2e6c340edae49858b795aac65e3240c6c3580a429388fbd · Version annotation-question-v1:0846c29156499976c3485b97279b92c3a7dd3e8f22e9a256f7eafd73c579e8ef

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty medium

**Question** · What best-effort throughput improvement did GPREEMPT report over block-level waiting, and what uplift did its pre-preemption ablation isolate?

**Proposed reference answer**

~~~
The reported improvements were 17–26% over block-level wait-based preemption and 4–10% from scheduled pre-preemption relative to the version without it.
~~~

**Support group 1, item 1** · GPREEMPT: GPU Preemptive Scheduling Made General and Efficient · atc25-fan-gpreempt-gpu-preemptive-scheduling-made-general-and.pdf · PDF page 7 · offsets [4166, 4516)

Document ID doc-v1:8bb9162e939041d837a1bc6272ab2d078b9f3fb4a752a49c9660baf4e5f64a1d · Evidence ID pilot-evidence-v1:dd02db52ab3d1a1dddd8164a11326290c2672ff9047e7b7ad1732943aaafb884 · Chunk ID chunk-v1:638c28751d71323e1cc58b617082d141fdce5446bf084218cfbbca2ed7072ea9

~~~
Compared with the block-level wait-
based preemption approach, GPREEMPT improved BE task
throughput by 17%-26%. To validate the effectiveness of
scheduled pre-preemption, we compare GPREEMPT with a
version (GP(w/o sched)) that removes this technique. This
optimization results in a throughput improvement of 4%-10%
across varying LC task frequencies.
~~~

**Author fields (H09)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H10 · A095 · networks_iot

Question ID question-v1:2e39cff948339719711c7db09d19ecdc2ada52c3a41d21d0fa4e3df3cd4eeb7b · Version annotation-question-v1:2a74c875faaa582ac62211dbb748ce92857858d27b236313e38ebfe68f3e41c8

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty medium

**Question** · What observations does the network state embedder use to learn to predict its next token?

**Proposed reference answer**

~~~
It uses a window of historical round-trip-timescale network statistics and applies self-attention to the previous observations for next-state-token prediction.
~~~

**Support group 1, item 1** · UNUM: A New Framework for Network Control · nsdi26-chen-jiayi-unum-a-new-framework-for-network-control.pdf · PDF page 3 · offsets [620, 814)

Document ID doc-v1:9d2ab570c9efc03f148cab982f02241604e9c00930f5afe6a4928884c68b76b7 · Evidence ID pilot-evidence-v1:645e73c67d1a0c6b4bcc364a4f564d2ea78f73fceb1da2b00d5496fcb79eb2a0 · Chunk ID chunk-v1:14a3743fbcd35a8c18e6734d844548a2501844f371bd19717acda6355439415a

~~~
RTT-timescale network statistics and is pre-trained using next
token prediction — where the next state token is derived based
on applying self-attention to a window of past RTTs’ observa-
tions.
~~~

**Author fields (H10)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H11 · A075 · distributed_cloud

Question ID question-v1:2f20ce050b994fe766c8daeb80850f8dab2f339171debffee7f502b4f4b4169e · Version annotation-question-v1:eef6ae7cbebfdc8ea4d703168c58a1d15d77391fb293b0404100f34f309ad1da

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What makes a checkpoint atomic in the proposed portable distributed-training format?

**Proposed reference answer**

~~~
Its checkpoint structure is independent of a particular parallelism strategy or hardware setup and can be adapted to several strategies.
~~~

**Support group 1, item 1** · Universal Checkpointing: A Flexible and Efficient Distributed Checkpointing System for Large-Scale DNN Training with Reconfigurable Parallelism · atc25-lian-universal-checkpointing-a-flexible-and-efficient-dist.pdf · PDF page 3 · offsets [3322, 3526)

Document ID doc-v1:c70eedd045aac3d0d51f93842891761996bdfa6d38fb1b1c75803c6f7ad94b0f · Evidence ID pilot-evidence-v1:fcd4f9b534e01b1c79f519f6d7dd3d993fd7a629567d18704a16e3568f5709bf · Chunk ID chunk-v1:bc8732e1afe481fa733683609953d16c2f9259cf0c5fdc6b20bafd814c9ba05a

~~~
a new checkpoint structure that decou-
ples the checkpoint file from any specific parallelism strategy
and hardware configurations, while being flexible to adapt to
a wide range of parallelism strategies.
~~~

**Author fields (H11)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H12 · B042 · cybersecurity_privacy

Question ID question-v1:350d43b229fb071d52d392a9f4f414338ccf2b137ec848f95b751b6b48e8a8f5 · Version annotation-question-v1:66ed0a66582a2ab004a6110ec0d5e3d64865210b4274dd9d4f45da202a8dd1dc

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What value did the privacy crawl assign to a present OptanonConsent cookie when its GPC-enabled field was missing?

**Proposed reference answer**

~~~
The study assigned it the no_gpc value.
~~~

**Support group 1, item 1** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 9 · offsets [547, 618)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:ac56444ffb885933a83a6def31f31f5be78508931fb9b1a8e2b1a59f220071c6 · Chunk ID chunk-v1:d7d759c20b98fd9bcfdb0f46c4b59cf332560165c40d974f5c0e6e221d134ca3

~~~
If it did not have an isGpcEnabled field, we gave
it a value of no_gpc.
~~~

**Author fields (H12)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H13 · A013 · nlp_llm_rag

Question ID question-v1:37956a435b2343846fb0bb6f1520549a313ae9efc13bdd5e8f680f0bb53433d1 · Version annotation-question-v1:586f73da3c65204824acab7e4ea3219f9d9823ff28c0fdbd546a52868d16a4c5

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty easy

**Question** · In a confidence-gain reranker, which retrieved documents are passed on to the generator?

**Proposed reference answer**

~~~
Only documents whose predicted gain score exceeds the chosen threshold are added to the generator's context.
~~~

**Support group 1, item 1** · InfoGain-RAG: Boosting Retrieval-Augmented Generation through Document Information Gain-based Reranking and Filtering · acl25-2025-emnlp-main-365-infogain-rag-boosting-retrieval-augmented-generation-.pdf · PDF page 2 · offsets [550, 659)

Document ID doc-v1:00be7a5f44ed4b726668861dddca97875127abbdaed1083bf8b2a6ba1df86452 · Evidence ID pilot-evidence-v1:8b7452f8704e5e55221a3726076de3c6d106d66f26d01eb3fba7da8f9ca00e1b · Chunk ID chunk-v1:e358fcf6ebbde6ca66919068d7c1927db6576f51f563f1153db0d01cd96dd27e

~~~
Only those with a score greater than a certain
threshold will be augmented into the LLM for final
generation.
~~~

**Author fields (H13)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H14 · B023 · machine_learning

Question ID question-v1:3b19c76b39b36675ed5f41a8e3466d3a6c2a28f6edb90ea74a20be0a4662bcb7 · Version annotation-question-v1:490acb0eac7bbfb56869f3aedc4115b9594cb22b6a41a9712b405305274aaeca

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · What fitting complexity does the graph-augmentation study give for T mixture-estimation iterations?

**Proposed reference answer**

~~~
O(NKTd²), with N training graphs, K components, and d the hidden representation dimension.
~~~

**Support group 1, item 1** · Graph Neural Network Generalization With Gaussian Mixture Model Based Augmentation · ml25-abbahaddou25a-graph-neural-network-generalization-with-gaussian-mix.pdf · PDF page 6 · offsets [1451, 1688)

Document ID doc-v1:28d7101a7886bdcf615fc7358c8e184d6a2a2f362105c684f89c35f4707787c3 · Evidence ID pilot-evidence-v1:51ad030ae533b9a5eefb27846289bf0be2e06e6c24c382dc6f5669926d8972fd · Chunk ID chunk-v1:59dca5b901cb120c07cf66773c2f943484b46f78399f31a2387055fb2711404c

~~~
the num-
ber of training graphs in the dataset, d is the dimension of
graph hidden representations {hG, G ∈Dtrain}, and K is
the number of Gaussian components in the GMM, then the
complexity to fit a GMM on T iterations is O(N ·K ·T ·d2)
~~~

**Author fields (H14)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H15 · A044 · cybersecurity_privacy

Question ID question-v1:412992ae2ca739ce1ee60d1389d830fedc693fe679db2c220efa2b729b193d0b · Version annotation-question-v1:e760f750833ba5fee05bba26289757a3771d9e409c37c551803ed8c0919ec2e2

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · Why could JavaScript injection restrictions prevent the crawler from measuring some websites' privacy signals?

**Proposed reference answer**

~~~
The extension relied on script injection to call the USP and GPP APIs, so it could not analyze sites that blocked that injection.
~~~

**Support group 1, item 1** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 9 · offsets [5274, 5386)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:6b74762facd6cff1059c21b19b1b26593c2f1bd4d1a91fee5f0d50d6f75f1aae · Chunk ID chunk-v1:29777f1d4125e3f2090a7b82a965e150816bb7f2c3adeb79c0981cdeabd5e409

~~~
our extension
cannot analyze sites that block script injection as we use such
to call the USPAPI and GPP CMPAPI.
~~~

**Author fields (H15)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H16 · B098 · networks_iot

Question ID question-v1:495ffd412e5bca09d845471fd21a28e18954d41985eaf44e55816198a745fa09 · Version annotation-question-v1:f24e4dd29297cd5cf95a23dc25a3c92c0125f44dfc304ecf29ee871577ef2705

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty medium

**Question** · When testing the network embedder, how did longer input history change the prediction of the first future token?

**Proposed reference answer**

~~~
Longer input histories led to more accurate first-token bucket predictions, with smaller errors and tighter cumulative error distributions.
~~~

**Support group 1, item 1** · UNUM: A New Framework for Network Control · nsdi26-chen-jiayi-unum-a-new-framework-for-network-control.pdf · PDF page 7 · offsets [4116, 4408)

Document ID doc-v1:9d2ab570c9efc03f148cab982f02241604e9c00930f5afe6a4928884c68b76b7 · Evidence ID pilot-evidence-v1:fad635bc57e585cb073ad237638cd2d147a017d81873b06e4a546e0aeb41bfc8 · Chunk ID chunk-v1:81cf4a4331abf6fad0f5733f0ead0a8709fada4316ae5fc30feb5574a83fc361

~~~
We only compare the commonly predicted
first future token’s bucket prediction accuracy.
Results. Figure 7 shows that increasing the history context
leads to higher prediction accuracy. Models trained with
longer input histories consistently achieve smaller prediction
errors and tighter CDFs.
~~~

**Author fields (H16)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H17 · P30 · cybersecurity_privacy

Question ID question-v1:4ab1c8dade5c4b5d573ef4f1c4f92fbf98ef94e7c879cab09412fa9f27f67675 · Version annotation-question-v1:d1464f48f9ac29f3fe97eb7d5ba9e710d56e9ce74d6117d550932a38e809f541

**Draft answerability** · missing_experimental_measurement · Archive label unanswerable · Category factual · Difficulty easy

**Question** · What April 2024 opt-out percentage did the GPC crawl report for websites visited by screen-reader users whose browsers sent the GPC signal?

**Proposed reference answer**

~~~
[No reference answer supplied in the archive.]
~~~

**Archived supporting groups** · None.

**Draft interpretation** · The GPC work uses site crawls and privacy strings. Accessibility matches in other papers and product-link strings do not establish the requested screen-reader subgroup or metric.

**Partial or background context 1** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 2 · offsets [570, 745)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:1284a1d487d934038770e08bdba5c69e8b3ac399d91f03b978bc08a47357c340 · Chunk ID chunk-v1:d4267124e1af25cda282d90a169e7f7f96ec898677fc3dda1314ebdf928bf2cc

~~~
Using longitudinal data collected by crawling a set
of 11,708 sites, we show the extent to which sites are respect-
ing California residents’ opt out rights expressed via GPC.
~~~

**Archive search record** · pilot/pilot-v2/unanswerable-search.json · Treat absence as provisional.

**Author fields (H17)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H18 · B009 · nlp_llm_rag

Question ID question-v1:4b670e46ab7badf57b98b89307f0e5c10a08fac7523f1fc7d7d5d5ff61cce109 · Version annotation-question-v1:ffcb684e7af6139124cd241979eb249c14d1b65036da6154278ca706716de876

**Draft answerability** · fully_answerable · Archive label single_passage · Category causal · Difficulty medium

**Question** · Why can a retrieved passage reporting a benefit in a subgroup look inconsistent with another passage reporting no overall benefit?

**Proposed reference answer**

~~~
The first passage may apply only under a population or seasonal condition. Ignoring the qualifier leads the system to generalize the subgroup result to the overall setting.
~~~

**Support group 1, item 1** · Disco-RAG: Discourse-Aware Retrieval-Augmented Generation · acl26-2026-acl-long-189-disco-rag-discourse-aware-retrieval-augmented-generat.pdf · PDF page 2 · offsets [522, 754)

Document ID doc-v1:d418fbd6fdac7686d5bfbbd7ea11f5fa8d40132f5c8e7d14fccedce583183195 · Evidence ID pilot-evidence-v1:3abbc43999e642e34686d1467cb29e5a884f02ada88579bff7a2fa97166de845 · Chunk ID chunk-v1:bb0bbb98894611bde49520ee20d328b0e6d52db5dc2f7e9af544ea4312fd8c18

~~~
Chunk A mentions a 12% lower
incidence, while Chunk B notes no significant over-
all effect. Without recognizing that the former is a
conditional finding (e.g., among deficient adults in
winter), standard RAG tends to overgeneralize
~~~

**Author fields (H18)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H19 · A084 · networks_iot

Question ID question-v1:5668e0fdaee2194e22a956f90b9b91545e989258300fb264d0fbc88edfa25d5d · Version annotation-question-v1:84c87a29daa0bd69b101c6c7bec702ae20e5a03ec5e81721d3ffa9e347b1e824

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty hard

**Question** · In a wireless contention measurement, what condition can make stations disagree about the events even though each station uses carrier sensing?

**Proposed reference answer**

~~~
Hidden terminals or partial visibility can break the assumption that stations observe the same transmissions and idle slots.
~~~

**Support group 1, item 1** · BLADE: Adaptive Wi-Fi Contention Control for Next-Generation Real-Time Communication · nsdi26-guo-fengqian-blade-adaptive-wi-fi-contention-control-for.pdf · PDF page 8 · offsets [4071, 4482)

Document ID doc-v1:11a04d8066d50ac52fc9b218cb996b685ad6affef10deb765e644cc0878dc8d4 · Evidence ID pilot-evidence-v1:0f3f4291838f91f21511ec461a09f6d153f590728431ce28582407f7ed8c4f02 · Chunk ID chunk-v1:39e30f03c9c74250d3c6e94fd7c20ea57ee711d924577cb67c980c76c9a38740

~~~
For devices that can carrier-sense
each other (i.e., within the same carrier-sense domain), MAR
is consistently observable: when any device transmits, others
detect it via CCA and freeze backoff, leading to a shared se-
quence of transmission events and idle slots. Hidden terminals
and partial visibility can violate this assumption; we discuss
mitigation via RTS/CTS and empirically validate robustness
in §H.
~~~

**Author fields (H19)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H20 · B015 · nlp_llm_rag

Question ID question-v1:589189f15eada52dee58fbe55118c84b54d12bed443e7f94e9fd34cf1b53dae4 · Version annotation-question-v1:bbd40c0ccca86e8a61c5bb4b2d36c58687b40239079add87f4cbc797a113d567

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty medium

**Question** · How does the fine-grained video retrieval system choose which video frames become retrieval queries?

**Proposed reference answer**

~~~
It compares each frame with the previous frame using histogram-based similarity and keeps frames whose similarity falls below a threshold.
~~~

**Support group 1, item 1** · FastV-RAG: Towards Fast and Fine-Grained Video QA with Retrieval-Augmented Generation · acl26-2026-acl-long-38-fastv-rag-towards-fast-and-fine-grained.pdf · PDF page 3 · offsets [2845, 3138)

Document ID doc-v1:2b6ec73c6d0ba72520f3513da8b315dabe00b40df0b9e12f75330d9501aef880 · Evidence ID pilot-evidence-v1:baafc29b2dd95f0370471fb7916b3c3ecf92e1807f329d3bc86c7215776456cb · Chunk ID chunk-v1:5f2c8c9e07483cb03efaae17e87b7ef0654fba17e2d5e949492df6c4a6701f39

~~~
For each frame in video
V , we compute its similarity with the previous
frame. If the similarity falls below a predefined
threshold, the frame is added to the keyframe set
F, as shown in Eq. (1):
sim(fi, fi−1) < θ, F ←F ∪{fi}.
(1)
Here, histograms are used to represent inter-frame
similarity.
~~~

**Author fields (H20)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H21 · A078 · distributed_cloud

Question ID question-v1:64cae0af663f5d0dbc41e0ea91a7ba453b369823bfebadd1c468d3e069a03ba3 · Version annotation-question-v1:2fe5be6e614c8b6fd65ec0df8a41bc8fbeb698b68a8afa07abccd7329782f050

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · What share of image-provisioning latency did decompression and unpacking consume in the Poby analysis?

**Proposed reference answer**

~~~
More than 68.8% of overall image-provisioning latency.
~~~

**Support group 1, item 1** · Poby: SmartNIC-accelerated Image Provisioning for Coldstart in Clouds · atc25-chang-poby-smartnic-accelerated-image-provisioning-for-cold.pdf · PDF page 3 · offsets [0, 141)

Document ID doc-v1:206d9f8e9b65905dfe74755ee4e4bf25fde798c1237a270c8372cdd489053565 · Evidence ID pilot-evidence-v1:bc49327d8e20539525c81b1313a0b1c22457a3d772007f10e1600c728c95d93b · Chunk ID chunk-v1:d566570795a255f50cb69c96a9ee735ad0e50bf6c9434dd95679f3263b21b265

~~~
decompresses and unpacks image files to initiate the container
booting process, consumes over 68.8% of the overall image
provisioning latency
~~~

**Author fields (H21)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H22 · A036 · machine_learning

Question ID question-v1:6d82fecba1ff8ab03ce6bd40bb126f1086a6109857594d9e62a3cfbcf0fd0b1f · Version annotation-question-v1:5c16105fbda7e21194436f871e8d92706cc9eea13f6a9b10f3c6dad003bbe5dd

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty medium

**Question** · How is fitted-noise initialization updated during post-training of the recurrent models?

**Proposed reference answer**

~~~
It estimates mean and variance from final training states with a moving average per layer and head, then samples each initial state component from the corresponding Gaussian.
~~~

**Support group 1, item 1** · Understanding and Improving Length Generalization in Recurrent Models · ml25-buitrago25a-understanding-and-improving-length-generalization-in-.pdf · PDF page 6 · offsets [3336, 4008)

Document ID doc-v1:92392f4dc10de41ef02e2a624f0243d4bbeb1ff988426e03d43f96b95f8498ee · Evidence ID pilot-evidence-v1:5324f90c9675a1a8e5ca412d446539c78ca05f60ce747924520a2d1f2231445c · Chunk ID chunk-v1:0a902b39c4db08618c7045ffeeb52a6d0d1f7319738d18db86856098d3a1295d

~~~
we sample from a Gaussian distribution with mean
and standard deviation fitted to the final states seen during
training. More concretely, during training for each layer l
and head h we dynamically compute the mean and variance
of the final states using a moving average with β = 0.1:
µ(li) ←(1 −β)Mean(h(li)
T ) + βµ(li)
(5)
σ2(li) ←(1 −β)Variance(h(li)
T ) + βσ2(li)
(6)
where the Mean and Variance are taken across the head
dimension and state expansion dimension N. Then, at each
training step the values of the initial state of the layer l and
head h are sampled independently from a Gaussian with the
updated parameters N

µ(li), σ2(li)
.
We apply this intervention
~~~

**Author fields (H22)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H23 · A030 · machine_learning

Question ID question-v1:6db7280c436f738c24a60a7cbead16711a87780947d0845689dabbe8046e5ab7 · Version annotation-question-v1:49be07179b30112a9d8745e4dcf5d990e4e00862c49f698a27e2e2a83bce9564

**Draft answerability** · fully_answerable · Archive label single_passage · Category causal · Difficulty medium

**Question** · Why can resizing each feed-forward expert hurt a deep diffusion backbone if the surrounding layers are left alone?

**Proposed reference answer**

~~~
The authors say the mismatch can destabilize training and degrade generation quality in very deep networks.
~~~

**Support group 1, item 1** · Upcycling Text-to-Image Diffusion Models for Multi-Task Capabilities · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [5306, 5463)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Evidence ID pilot-evidence-v1:daff45d36f87e5ab35ce63f0c9f2c02e9bf74ef75767a2999ae74f3d207d5e5c · Chunk ID chunk-v1:7b25c7ac5a0e0d89bce95cccf4dc53edf5fd45feef789984722cfd6f241f466a

~~~
This occurs because, in very deep
networks, changing expert dimensions without adjusting
the surrounding layers can destabilize training and degrade
quality.
~~~

**Author fields (H23)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H24 · B066 · distributed_cloud

Question ID question-v1:76fd5e9af31c926cd781d5335fbf8d6175b50b9789a6f75a57ccfa9854fa7ba7 · Version annotation-question-v1:992dfec592afd69a36f51375926c4dbcef4aaaa525b963436192b2cca2232d14

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty easy

**Question** · How does the scope of locking differ between the pessimistic and optimistic transaction schemes described for remote memory?

**Proposed reference answer**

~~~
The pessimistic scheme locks all objects involved; the optimistic scheme locks the write set to improve parallelism in low contention.
~~~

**Support group 1, item 1** · Fast Distributed Transactions for RDMA-based Disaggregated Memory · atc25-lu-fast-distributed-transactions-for-rdma-based-disaggre.pdf · PDF page 4 · offsets [825, 1073)

Document ID doc-v1:a876c879cf93008f225796cb2252f0a38e8b13ea1310272657f716c78b17914d · Evidence ID pilot-evidence-v1:b280934adc52bb2f1f588a4728c833806dad1b217bb3a6e0dceb600e3c91ea12 · Chunk ID chunk-v1:d1da0c41371b49408ba3838c2d12b3f4397e27be360f404537bf17b8e0774fb5

~~~
The former locks all
objects involved in a transaction to guarantee data consistency
in high-contention scenarios, while the latter only locks the
write set of a transaction to improve the parallelism of dtxn
processing in low-contention scenarios.
~~~

**Author fields (H24)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H25 · A060 · cybersecurity_privacy

Question ID question-v1:78ba81cc7fe1323f8a30da2670d4948f28fa57f8d0df00edd4725e58271b1105 · Version annotation-question-v1:4caa58a5e251f491f45eb955d4df1e15ca25f910e13bdf6a670c71eb683911f1

**Draft answerability** · correctable_false_premise · Archive label single_passage · Category causal · Difficulty medium

**Question** · Why does a public GPC JSON file prove that the site has implemented all three other privacy signals?

**Proposed reference answer**

~~~
It does not prove that. It is an optional public declaration, and the study found limited overlap with other strings. Sites can use a custom implementation without the other three strings.
~~~

**Support group 1, item 1** · Websites' Global Privacy Control Compliance at Scale and over Time · security25-hausladen-websites-global-privacy-control-compliance-at-scale.pdf · PDF page 13 · offsets [3115, 3389)

Document ID doc-v1:de22deab0c18299fa57e3e30307576ac7c0be2a84d4374a4902ba705ff332e09 · Evidence ID pilot-evidence-v1:623ba9f10bd41ce190214a7f1fc2331c7958901fb5a57fff941fa59e3741caf1 · Chunk ID chunk-v1:d74e265e129f0a5f76c02716bf6a67c8223e8edc12cc73148903fc53951f022a

~~~
There is not much overlap of sites with a
.well-known/gpc.json and other privacy strings. This find-
ing could mean that a number of sites use custom implemen-
tations for GPC compliance as they do not implement the
USPS, GPP String, or OptanonConsent cookie but still claim
~~~

**Author fields (H25)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H26 · P35 · distributed_cloud

Question ID question-v1:7b69490f290817ed31306aa1675c9ec82e63c460c81d5f852d391c07fe5e2777 · Version annotation-question-v1:04d50f9e52f41982afb8c0c3079b456ed7da30bb010f445470419f32a16b0ce9

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · HDTX aims to reduce traffic between compute and memory nodes while keeping lock monitoring off the memory-node CPUs. Which design addresses each requirement?

**Proposed reference answer**

~~~
It orchestrates RDMA primitives to offload work and reduce transfers across the two kinds of node. Its lock presentation uses Lamport's Bakery algorithm so compute nodes can inspect lock status without involving memory-node CPUs.
~~~

**Support group 1, item 1** · Fast Distributed Transactions for RDMA-based Disaggregated Memory · atc25-lu-fast-distributed-transactions-for-rdma-based-disaggre.pdf · PDF page 2 · offsets [1067, 1237)

Document ID doc-v1:a876c879cf93008f225796cb2252f0a38e8b13ea1310272657f716c78b17914d · Evidence ID pilot-evidence-v1:a991c9b89700f54266fff4e70e326c1015c49bbe729e5d144fe9b78adf62aefa · Chunk ID chunk-v1:d41b808a4b58b61d09f631029acb88caaba260af81e087214dc523712fa3788a

~~~
Second,
we propose an RDMA-enabled offloading mechanism to re-
duce data transfers across computing and memory nodes by
carefully orchestrating different RDMA primitives.
~~~

**Support group 1, item 2** · Fast Distributed Transactions for RDMA-based Disaggregated Memory · atc25-lu-fast-distributed-transactions-for-rdma-based-disaggre.pdf · PDF page 8 · offsets [1761, 1967)

Document ID doc-v1:a876c879cf93008f225796cb2252f0a38e8b13ea1310272657f716c78b17914d · Evidence ID pilot-evidence-v1:4dafe3efcb12d06c941b2323dfb5e8b94f4d87fb6f7f36257f21bf31b54cc096 · Chunk ID chunk-v1:8f7eea8ba975f10cb456d4f117cea4b54a06118a3972c21a7ad83dd195f72acb

~~~
The Lamport’s Bakery algorithm is applicable to the lock
management in a DM architecture since it allows computing
nodes to collect the status of locks on memory nodes, without
involving memory nodes’ CPUs.
~~~

**Author fields (H26)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H27 · A024 · machine_learning

Question ID question-v1:7d52a465b1b8749ab8d5b69bcebf5df1c1b8f4037ef5b57f489ec9df8c3b89bd · Version annotation-question-v1:ed97d8ed1b7851844d62c33abfdf612fbde4067206204c850683f784fdcaa227

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · What can change when the graph study calls a test graph out of distribution?

**Proposed reference answer**

~~~
Graph structure, node features, or edge types can differ substantially from the training data.
~~~

**Support group 1, item 1** · Graph Neural Network Generalization With Gaussian Mixture Model Based Augmentation · ml25-abbahaddou25a-graph-neural-network-generalization-with-gaussian-mix.pdf · PDF page 1 · offsets [3017, 3146)

Document ID doc-v1:28d7101a7886bdcf615fc7358c8e184d6a2a2f362105c684f89c35f4707787c3 · Evidence ID pilot-evidence-v1:5cbecb1954ac9506d0b6e5b91d5cd31177f071e6c18d11b75f3157dfa1b4b122 · Chunk ID chunk-v1:89f2c9e5d4c38bdc89a10f95b7b7f8712035c61d13c1bb5e36e43946c7fccc8e

~~~
OOD graphs are those that differ
significantly from the training data in terms of graph struc-
ture, node features, or edge types
~~~

**Author fields (H27)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H28 · P19 · machine_learning

Question ID question-v1:7ec11eceb1c6a93860be0cdbda9be5aa9b3f572e0a727fbbb8285e3572e667b1 · Version annotation-question-v1:0be38adcdeddfb37aae9854cb75d460a98b7665009630a3fcb25921f0225bb09

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · How did the researchers implement State Passing, and why would the abstract’s 2k-to-128k result be insufficient on its own to attribute that result to State Passing alone?

**Proposed reference answer**

~~~
State Passing initializes from the final state of a different sequence, implemented by shuffling sequences and using final states from the previous batch. The abstract associates length generalization from 2k to 128k with the studied interventions, which include Gaussian-noise initialization as well as State Passing. It reports as little as 500 post-training steps, approximately 0.1% of the pretraining budget. The abstract alone does not isolate State Passing’s contribution.
~~~

**Support group 1, item 1** · Understanding and Improving Length Generalization in Recurrent Models · ml25-buitrago25a-understanding-and-improving-length-generalization-in-.pdf · PDF page 6 · offsets [4657, 4859)

Document ID doc-v1:92392f4dc10de41ef02e2a624f0243d4bbeb1ff988426e03d43f96b95f8498ee · Evidence ID pilot-evidence-v1:707c274a0e065f8a897132a5ca27847c71b187872ab8466ea8a3eff3f2da0cce · Chunk ID chunk-v1:7510872f301586bd281c6480ae87815b5613b2a13a623e121afc8167dadf5224

~~~
In this intervention, we initialize the state to the final state of
a different sequence (for convenience, we shuffle all the se-
quences and use the final states of the previous batch during
training).
~~~

**Support group 1, item 2** · Understanding and Improving Length Generalization in Recurrent Models · ml25-buitrago25a-understanding-and-improving-length-generalization-in-.pdf · PDF page 1 · offsets [863, 1318)

Document ID doc-v1:92392f4dc10de41ef02e2a624f0243d4bbeb1ff988426e03d43f96b95f8498ee · Evidence ID pilot-evidence-v1:6b471f46d6fa61fea09f4b357ef886376d03a7fdc24e254b3be7d3192096dfa8 · Chunk ID chunk-v1:df94029e8021803f4486c194d6096c5af5aef3aa91de446e0c24ee7b60dc637d

~~~
Furthermore, we investigate simple training in-
terventions that aim to increase the coverage of
the states that the model is trained on, e.g. by
initializing the state with Gaussian noise or with
the final state of a different input sequence. With
only 500 post-training steps (∼0.1% of the pre-
training budget), these interventions enable length
generalization for sequences that are orders of
magnitude longer than the training context (e.g.
2k −→128k
~~~

**Author fields (H28)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H29 · A057 · cybersecurity_privacy

Question ID question-v1:845e9821de140eebd83ca783a6cadc4a9d6df50e88a1ce5354b5efe9fb9c0f42 · Version annotation-question-v1:61ae03ac49d09e31c50884bb92193eee2d6caaac933a15007efc22c565a955b2

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · How many regulations did the privacy-policy study use to construct its set of practices to evaluate?

**Proposed reference answer**

~~~
Ten regulations in the European Union and United States.
~~~

**Support group 1, item 1** · Evaluating Privacy Policies under Modern Privacy Laws At Scale: An LLM-Based Automated Approach · security25-xie-evaluating-privacy-policies-under-modern-privacy-laws.pdf · PDF page 2 · offsets [1208, 1346)

Document ID doc-v1:1af6d752087a45fde654dd906158bc59fafe5a58b33e80a20481de1d1e9a0bb1 · Evidence ID pilot-evidence-v1:9e2097aced65cba9aa648ae9a592a78d719e2b68972e656324ee4568f233783c · Chunk ID chunk-v1:c3dc63342b1eeb02cf07b2354d7a889229858138fd719dc84a804c0c1ed353cb

~~~
We ﬁrst systematize the privacy practices
discussed by 10 notable privacy regulations currently in effect
in the European Union and the US
~~~

**Author fields (H29)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H30 · P44 · networks_iot

Question ID question-v1:84d2864c0744a55547128df29a37cc9960b3e7cfabc1d486ec35c13179e83607 · Version annotation-question-v1:8c95f7c3de4d2538ea5fb5f1a3ae2c2c026ec1ec4a234cc9097e1055be8be533

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · In the RFID experiments, why is a tag's measured RSSI an unreliable stand-in for changes in link quality?

**Proposed reference answer**

~~~
The reader-measured RSSI has a power-dependent bias linked to the nonlinear radar cross section response of passive tags, so the reading can change for reasons beyond the channel.
~~~

**Support group 1, item 1** · Decoding RSSI Compression in RFID: Dynamic RCS Modeling and Tag-Intrinsic Power Metrics for Reliable Backscatter Networks · nsdi26-liu-jia-decoding-rssi-compression-in-rfid-dynamic-rcs.pdf · PDF page 2 · offsets [2430, 2638)

Document ID doc-v1:e681c36244eb98a7edd0fb29f2e57433f16c2cec3b0e7ce3398ccbc6dab3e60b · Evidence ID pilot-evidence-v1:e57560b825475f84534816c68335cbe966aeb7c504cca26a9b61d7b49ea34bc9 · Chunk ID chunk-v1:631a2dc7515a15dd3a5577c2cc61f171736e89bbf52f8358dde5caa458b1b50b

~~~
One newly observed anomaly is RSSI compression – a
power-dependent bias in reader-measured Received Signal
Strength Indicator (RSSI) caused by the nonlinear Radar
Cross Section (RCS) response of passive tags.
~~~

**Author fields (H30)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H31 · A051 · cybersecurity_privacy

Question ID question-v1:858c832f4209106ed5a6410945a898ac9e7a8691bdfe11bf93ba0db708b2dc60 · Version annotation-question-v1:3ed9cd74d778b6cc9566507b9f42a69557a4052b36bb22b0c6fef2790a5b39e8

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty medium

**Question** · Which sensitivity-aware reporting mechanism does the utility-optimized privacy study recommend when its sensitive subset is small versus when it is large?

**Proposed reference answer**

~~~
It recommends utility-optimized Subset Selection for a small sensitive subset, and leans toward utility-optimized Local Hashing for a large subset because similar utility makes message cost more important.
~~~

**Support group 1, item 1** · Addressing Sensitivity Distinction in Local Differential Privacy: A General Utility-Optimized Framework · security25-he-xingyu-addressing-sensitivity-distinction-in-local-different.pdf · PDF page 11 · offsets [2667, 3041)

Document ID doc-v1:ce72fa4f5b6e41ede1b4ad7e819b40e5dcff733df84bd6a8283eca31d14fbb5b · Evidence ID pilot-evidence-v1:cb58ebf191612b2c253172e3e4dafeebb1bd72e1a849560136250646c28c0bab · Chunk ID chunk-v1:3407e315399c2c8b491817f31520422e5e56955042add448d9201fa538f1b7a7

~~~
Low-sensitive data scenarios. When s is small, the
uSS mechanism demonstrates optimal data utility cou-
pled with low communication cost, making it our recom-
mended choice.
• High-sensitive data scenarios. When s is large, the
uSS, uUE and uLH mechanisms exhibit very similar
data utility. Considering the communication cost, our
recommendation leans towards uLH mechanism.
~~~

**Author fields (H31)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H32 · A082 · networks_iot

Question ID question-v1:89246d5220c770742e64b907daa57ffe3e1c352965acceb5e9b4f0fa31e304c3 · Version annotation-question-v1:482833804cb46c5c1f55a220efd4e754c30a4e2163dd2d68026f5a3d43277599

**Draft answerability** · fully_answerable · Archive label single_passage · Category causal · Difficulty medium

**Question** · Why can high Wi-Fi airtime utilization be misleading as a measure of the number of devices competing for transmission?

**Proposed reference answer**

~~~
A few devices can occupy most of the airtime using large physical-layer packets, even without intense access competition.
~~~

**Support group 1, item 1** · BLADE: Adaptive Wi-Fi Contention Control for Next-Generation Real-Time Communication · nsdi26-guo-fengqian-blade-adaptive-wi-fi-contention-control-for.pdf · PDF page 8 · offsets [2655, 2877)

Document ID doc-v1:11a04d8066d50ac52fc9b218cb996b685ad6affef10deb765e644cc0878dc8d4 · Evidence ID pilot-evidence-v1:3105013dcf3bff8273d0bfbb5df8df899c5cc811163633176938a43942ab8f2a · Chunk ID chunk-v1:17ffffdc90e338e356b565840326d8c8149a920d436f20c275c5849800521d13

~~~
time utilization rate (the fraction of airtime occupied by trans-
missions) can be deceptive, since high utilization rate may
simply caused by large PPDUs from few devices rather than
actual competition for channel access.
~~~

**Author fields (H32)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H33 · A029 · machine_learning

Question ID question-v1:8b49359ceceec248a917eb98930d4cad9d0a6065877141ae42d2443f57af2129 · Version annotation-question-v1:1f6fb108c36534b7d285e15107243526660e05a3ef537e6df369c664aaa6d308

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · In latent image-to-image training, what does the model treat as the text condition and the image condition?

**Proposed reference answer**

~~~
The edit prompt is the text condition and the input image is the image condition.
~~~

**Support group 1, item 1** · Upcycling Text-to-Image Diffusion Models for Multi-Task Capabilities · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 3 · offsets [4789, 5058)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Evidence ID pilot-evidence-v1:b86ec8972e1bcf33c9c6eb1f53f49937c7c82a65d99d223da05e23738752196b · Chunk ID chunk-v1:d89e658c5f77d3ec6d6f6ee85b1e19f13e6cbca441081aa27d5aeb0349ad09e1

~~~
The objective of image-to-image (I2I) generation
tasks is to transform an input image cI into a target image
ctarget based on an edit prompt cT . In I2I literature (Brooks
et al., 2022), cT and cI are commonly referred to as the
text and image conditions, respectively.
~~~

**Author fields (H33)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H34 · A088 · networks_iot

Question ID question-v1:92e569395899ab739c96067abd3e7d84d8ee9dfb7175f73104aa52b19d46dd60 · Version annotation-question-v1:7cf6528985b346e21fd3e310397e401e147eff77e5543b67ec972609ed66e197

**Draft answerability** · fully_answerable · Archive label single_passage · Category comparative · Difficulty medium

**Question** · What different problems can follow when distorted RFID readings overestimate versus underestimate link quality?

**Proposed reference answer**

~~~
An overestimate can lead to missed tag reads. An underestimate can trigger unnecessary retransmissions and add contention.
~~~

**Support group 1, item 1** · Decoding RSSI Compression in RFID: Dynamic RCS Modeling and Tag-Intrinsic Power Metrics for Reliable Backscatter Networks · nsdi26-liu-jia-decoding-rssi-compression-in-rfid-dynamic-rcs.pdf · PDF page 2 · offsets [3261, 3455)

Document ID doc-v1:e681c36244eb98a7edd0fb29f2e57433f16c2cec3b0e7ce3398ccbc6dab3e60b · Evidence ID pilot-evidence-v1:19c2773f48b96653b5e1f54f8b0e1b5c6eae5f90b9135554c807a74ea3f83a59 · Chunk ID chunk-v1:31a846b107c8eb6d613b4db1b9f838f7937236532294553bc30cc4a2f8f5107c

~~~
compressed RSSI values cause the system to overestimate
link quality (leading to missed tag reads) or underestimate
it (triggering unnecessary retransmissions that increase net-
work contention)
~~~

**Author fields (H34)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H35 · P41 · networks_iot

Question ID question-v1:93b42f9ca2b2321ca1ff81a7d5f26fa655aaeeaabace9ea6ce73efa5ffbef634 · Version annotation-question-v1:8b0509d4987da255f3e028f1b75da16453e045baa7dd59309473520e3589a25c

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What does Interrogation Threshold Power measure for an RFID tag in the channel study?

**Proposed reference answer**

~~~
The minimum power needed to overcome path loss and activate the tag. It isolates the channel contribution.
~~~

**Support group 1, item 1** · Decoding RSSI Compression in RFID: Dynamic RCS Modeling and Tag-Intrinsic Power Metrics for Reliable Backscatter Networks · nsdi26-liu-jia-decoding-rssi-compression-in-rfid-dynamic-rcs.pdf · PDF page 7 · offsets [900, 1126)

Document ID doc-v1:e681c36244eb98a7edd0fb29f2e57433f16c2cec3b0e7ce3398ccbc6dab3e60b · Evidence ID pilot-evidence-v1:6c1d36c83e229c723739b343b6fe7daf4a7abe1489fcaa6bdf4eaa9a07dc62e8 · Chunk ID chunk-v1:702e7d78fb34ef2f7842c8f05828e68d7e787313aad818ea679d36a3fa0a70b9

~~~
Channel-specific assessment: Unlike RSSI, which com-
bines the effects of the channel, tag, and reader, ITP isolates
the channel’s contribution. It represents the minimum power
needed to overcome path loss and activate the tag
~~~

**Author fields (H35)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H36 · P11 · machine_learning

Question ID question-v1:ac717dd75fbd01ed80cf349b9f767ec08b24e419efaa54c59a3ecb57099f3cc8 · Version annotation-question-v1:308f100c2bcc646de85c122ec9aee2b21055ea2d1c06d99ce651ad92ead5c0dc

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What does it mean for a recurrent model to fail at length generalization?

**Proposed reference answer**

~~~
Its performance drops when it processes sequences substantially longer than the contexts it saw during training.
~~~

**Support group 1, item 1** · Understanding and Improving Length Generalization in Recurrent Models · ml25-buitrago25a-understanding-and-improving-length-generalization-in-.pdf · PDF page 1 · offsets [369, 492)

Document ID doc-v1:92392f4dc10de41ef02e2a624f0243d4bbeb1ff988426e03d43f96b95f8498ee · Evidence ID pilot-evidence-v1:487fa9f99ed7c22c82ff314e298199df269b4e291a08e297ea642a69d1040a54 · Chunk ID chunk-v1:24c62ad609d878f46d896e2d75bb2b7e60582dc99a4809731233d55e1a8526e0

~~~
their performance sometimes drops consider-
ably beyond their training context lengths—i.e.
they fail to length generalize.
~~~

**Author fields (H36)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H37 · A020 · nlp_llm_rag

Question ID question-v1:b673e91a9bea03457d3f294e0f08d067175f1c13c89bc5ea367859c3e7c5196f · Version annotation-question-v1:fc41e7a0c23f37ab778b8fc89ed8bcacb4f2b0c0981deff08ca573d8ed7ae3b0

**Draft answerability** · missing_experimental_measurement · Archive label unanswerable · Category factual · Difficulty hard

**Question** · What was ChatR1's p99 serving latency on an NVIDIA L4 for TopiOCQA with the search tool enabled?

**Proposed reference answer**

~~~
[No reference answer supplied in the archive.]
~~~

**Archived supporting groups** · None.

**Draft interpretation** · Matching task and search settings were located, but the stated serving percentile and hardware condition were not located.

**Archive search record** · expansion/first-100-v1/release/unanswerable-search.json · Treat absence as provisional.

**Author fields (H37)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H38 · P39 · distributed_cloud

Question ID question-v1:c36ed2341febc98ea8ec284b64899bdeffbd257a46bd6c953ebe87835b208833 · Version annotation-question-v1:e9669fc3aca2cef1184aa5539b0ca71d759d6ea073945042cbf36e969029af78

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · Why does Universal Checkpointing avoid needing a custom converter for every pair of parallelism strategies, and which mechanisms keep the reconfiguration overhead low?

**Proposed reference answer**

~~~
It gets from a source strategy to a target through atomic checkpoints as an intermediate representation. Nested parallel reconfiguration, redundancy-bypassing loading, and lazy invocation reduce overhead.
~~~

**Support group 1, item 1** · Universal Checkpointing: A Flexible and Efficient Distributed Checkpointing System for Large-Scale DNN Training with Reconfigurable Parallelism · atc25-lian-universal-checkpointing-a-flexible-and-efficient-dist.pdf · PDF page 7 · offsets [1012, 1288)

Document ID doc-v1:c70eedd045aac3d0d51f93842891761996bdfa6d38fb1b1c75803c6f7ad94b0f · Evidence ID pilot-evidence-v1:2aeac407a39530918ab6c09e722c57d515236322592ef31a8688165788d453b6 · Chunk ID chunk-v1:5355a2da5b7a5795b00a27eae5a76de5eabae087b97f3de8c2f85924734d788f

~~~
transform atomic
checkpoints into specific parallelism strategies (§ 5.3.2). As
such, UCP acts as a common interchange format between
different distributed training techniques, and one does not
need to implement individual converters from each Source to
Target parallel config
~~~

**Support group 1, item 2** · Universal Checkpointing: A Flexible and Efficient Distributed Checkpointing System for Large-Scale DNN Training with Reconfigurable Parallelism · atc25-lian-universal-checkpointing-a-flexible-and-efficient-dist.pdf · PDF page 3 · offsets [4232, 4391)

Document ID doc-v1:c70eedd045aac3d0d51f93842891761996bdfa6d38fb1b1c75803c6f7ad94b0f · Evidence ID pilot-evidence-v1:3aaf5dac7f12e51fa5281e94c578fa1dccbdd4ecfb695666249aaead5e275c98 · Chunk ID chunk-v1:48ecacdafe9d16baef4e3278eaf28e28eefeec2da63b218e2cf497712b404129

~~~
via nested parallel reconfiguration,
redundancy-bypassing loading, and lazy reconfiguration invo-
cation, which makes impact of UCP on the training negligible.
~~~

**Author fields (H38)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H39 · B008 · nlp_llm_rag

Question ID question-v1:c44681e3cfb9c6f7cfffd2940591fe1be0a4480458946fb47fa14ae3687ea753 · Version annotation-question-v1:f528ae4baded803b49e18677e29ffbbe34665518547e8b13e565c1d48430172e

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · In long-context summarization, how consistent were the improvements from fine-tuning for smaller models and for the reported multi-document datasets?

**Proposed reference answer**

~~~
The results were more mixed across datasets for smaller models. SummHay and SQuALITY consistently improved over the unstructured baseline in the reported comparison.
~~~

**Support group 1, item 1** · Unstructured Evidence Attribution for Long Context Query Focused Summarization · acl25-2025-emnlp-main-95-unstructured-evidence-attribution-for-long-context-qu.pdf · PDF page 14 · offsets [774, 1129)

Document ID doc-v1:9297ee320ab3407cfea09c2f5fa07df9ac69a0a573ab4b6e83426f066a350825 · Evidence ID pilot-evidence-v1:94367d6e3ff05bdbc6f17d8c82685fdaaf6c9f671fb2009d3b8422a1cecaa8c3 · Chunk ID chunk-v1:ea6cebd1c33327f4ea8b914d8de81de64a552b403c345aacb484de73f05c3bee

~~~
The results on smaller models
are more mixed across datasets, likely due to the
difficulty for smaller models to learn the unstruc-
tured evidence task in general. Learning from SUn-
sET appears to be especially useful for improving
summaries on multi-document datasets (SummHay
and SQuALITY), which always see improvements
over the unstructured baseline.
~~~

**Author fields (H39)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H40 · A017 · nlp_llm_rag

Question ID question-v1:c825b0d239fc373fd5a9ca0d27fd2ac0cb14c76d1950db91fd08cb2a16775671 · Version annotation-question-v1:56b25eb14c2cfa6e7a9932fccc9bddbd4935a23154cdb51282c1a07a9290ebde

**Draft answerability** · fully_answerable · Archive label single_passage · Category procedural · Difficulty medium

**Question** · When several plausible video answers survive reliability filtering, how does the system choose the final candidate based on visual evidence?

**Proposed reference answer**

~~~
It aligns an entity from each surviving candidate with the video frames, uses its maximum CLIP similarity across frames, and selects the candidate with the highest resulting score.
~~~

**Support group 1, item 1** · FastV-RAG: Towards Fast and Fine-Grained Video QA with Retrieval-Augmented Generation · acl26-2026-acl-long-38-fastv-rag-towards-fast-and-fine-grained.pdf · PDF page 5 · offsets [2553, 3138)

Document ID doc-v1:2b6ec73c6d0ba72520f3513da8b315dabe00b40df0b9e12f75330d9501aef880 · Evidence ID pilot-evidence-v1:ebd3e22e3eb29b20538a299f6cac934f4b50a25edceeb75903214e03c64ed491 · Chunk ID chunk-v1:07fca67cd14de7a2f30583a5fe6fc9adb0a7640c14c1d07a501914816ede17c0

~~~
Even within AH, the entities described in the
candidate answers may still differ subtly from the
actual video entities. To mitigate this discrepancy,
we compute an entity alignment score for each can-
didate answer ai ∈AH by measuring the similarity
between its corresponding entity ei and the associ-
ated video frames fi using CLIP:
sim(ei, fj) = cos
 CLIP(ei), CLIP(fj)

.
(14)
The maximum similarity over all frames is taken
as the alignment score:
Scorealignment(ai) = max
fi∈F sim(ei, fi).
(15)
The candidate with the highest alignment score is
then selected as the final answer
~~~

**Author fields (H40)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H41 · B021 · machine_learning

Question ID question-v1:c966ac9dddf16e0d6a884873a45ee9f270c083ecfa35201e98c2530b3a8a0e6b · Version annotation-question-v1:98fbc8fd933ec27c8f4701a6bec0a825c94825ec4c0406209db7309e49106af8

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What is a permutation-invariant readout in a graph classifier used to turn into a single representation?

**Proposed reference answer**

~~~
It aggregates the final node embeddings of a graph into a graph-level vector, for example by summing them.
~~~

**Support group 1, item 1** · Graph Neural Network Generalization With Gaussian Mixture Model Based Augmentation · ml25-abbahaddou25a-graph-neural-network-generalization-with-gaussian-mix.pdf · PDF page 2 · offsets [4614, 4707)

Document ID doc-v1:28d7101a7886bdcf615fc7358c8e184d6a2a2f362105c684f89c35f4707787c3 · Evidence ID pilot-evidence-v1:1fe63127e11ab383eb00abe96628d9e499d19bab052fea94eb2505153ba3767c · Chunk ID chunk-v1:21f8e9afb475e37d9f17d849f3bdc4fba79e1a4215b2961e5cb7430d8a52e694

~~~
a permutation-invariant readout function, e.g., a Sum
operator, to the final node embeddings.
~~~

**Author fields (H41)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H42 · B063 · distributed_cloud

Question ID question-v1:cd509303a57cdfb5859bc4027a6b5a3d61b1691123d8eb2b87f2f7d8bdec5003 · Version annotation-question-v1:340c4ba1d054849f9509343b1dfba2ee6f6395751516c6e29ad411b8622aec63

**Draft answerability** · fully_answerable · Archive label single_passage · Category causal · Difficulty medium

**Question** · What mainly accounted for the extra latency when latency-critical GPU tasks shared the device with other tasks in the reported evaluation?

**Proposed reference answer**

~~~
The authors mainly attributed it to cache interference during co-location.
~~~

**Support group 1, item 1** · GPREEMPT: GPU Preemptive Scheduling Made General and Efficient · atc25-fan-gpreempt-gpu-preemptive-scheduling-made-general-and.pdf · PDF page 7 · offsets [3908, 3980)

Document ID doc-v1:8bb9162e939041d837a1bc6272ab2d078b9f3fb4a752a49c9660baf4e5f64a1d · Evidence ID pilot-evidence-v1:4e8f466fe39f66842994269f58bea307729e9d3194da02b6727e52d64dbb5754 · Chunk ID chunk-v1:638c28751d71323e1cc58b617082d141fdce5446bf084218cfbbca2ed7072ea9

~~~
The latency is
mainly caused by cache interference when colocating tasks
~~~

**Author fields (H42)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H43 · A048 · cybersecurity_privacy

Question ID question-v1:d0a53b894553491c5eea73e349da2553cbd25c70a7c427e9d1ea4fb97d4c149f · Version annotation-question-v1:d019dee30489a55c1fe49e6eef450cdf59d7ecec18db74f58425bfd4e0502f29

**Draft answerability** · fully_answerable · Archive label single_passage · Category factual · Difficulty easy

**Question** · What per-report communication order does the paper give for generalized randomized response over a size-d value domain?

**Proposed reference answer**

~~~
O(log d).
~~~

**Support group 1, item 1** · Further Study on Frequency Estimation under Local Differential Privacy · security25-fang-further-study-on-frequency-estimation-under-local.pdf · PDF page 4 · offsets [3600, 3674)

Document ID doc-v1:a387b0979e2eb5d95ff1da1ac59ed1fbaddbebd1d4c30405036110fa91a3d68e · Evidence ID pilot-evidence-v1:48296451b5658d08e442339a4fe56fda35a950cfd7cc1f25f1be6ddc08941e5e · Chunk ID chunk-v1:dd86873e633bc269dda28b6df48c54296a4aacbd174ae1978aad785beab1aa5c

~~~
As the output of each user is y ∈[d], the communica-
tion cost is O(log d)
~~~

**Author fields (H43)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H44 · B056 · cybersecurity_privacy

Question ID question-v1:d8cb31b8d54db43e47205e97c97a2e456e4af698e979b4d80365b0e37d7e646c · Version annotation-question-v1:d6962d35642d543bfa3c7bc36d6906fe1fa5223eec759cd18c7e2e6522a5fe19

**Draft answerability** · fully_answerable · Archive label single_passage · Category definition · Difficulty easy

**Question** · What is the unbalanced input setting in two-party privacy-preserving data alignment?

**Proposed reference answer**

~~~
One party, typically the server, holds N records while the client's dataset has n records with n much smaller than N.
~~~

**Support group 1, item 1** · Suda: An Efficient and Secure Unbalanced Data Alignment Framework for Vertical Privacy-Preserving Machine Learning · security25-song-lushan-suda-an-efficient-and-secure-unbalanced-data.pdf · PDF page 2 · offsets [3396, 3490)

Document ID doc-v1:778d9f4ddadf3cb476be6ae7d50877d8f749a67a51748e1d66c4bd10e1fdcea7 · Evidence ID pilot-evidence-v1:5b61fe9c83f23cd2b0d213b76de4f4870b420ecf3c2ba31f1d08129d59e13f66 · Chunk ID chunk-v1:3f52b06511b3e7bfe52f1cd39a4d51db428b8be1bedc9a36d62ec2806946c582

~~~
the server PS holds larger data with size N, and the
client PC holds smaller data with size n.
~~~

**Author fields (H44)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H45 · B016 · nlp_llm_rag

Question ID question-v1:dced88f0511cd44b276152f944292a692f3f4b7e549b01855cb9bf0533c363e9 · Version annotation-question-v1:e3b10f4f6ba5762f1bb12c7b8bcbd3a9fa054f7fff088308adedfd8ab7ded299

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · In a video question-answering pipeline, why would using the frame-change score directly to break a tie between answer candidates confuse two stages?

**Proposed reference answer**

~~~
The frame-change score selects keyframes for evidence retrieval by comparing neighboring frames. Candidate ranking later compares each answer's entity with video frames using CLIP similarity, which measures a different relationship.
~~~

**Support group 1, item 1** · FastV-RAG: Towards Fast and Fine-Grained Video QA with Retrieval-Augmented Generation · acl26-2026-acl-long-38-fastv-rag-towards-fast-and-fine-grained.pdf · PDF page 3 · offsets [2845, 3138)

Document ID doc-v1:2b6ec73c6d0ba72520f3513da8b315dabe00b40df0b9e12f75330d9501aef880 · Evidence ID pilot-evidence-v1:baafc29b2dd95f0370471fb7916b3c3ecf92e1807f329d3bc86c7215776456cb · Chunk ID chunk-v1:5f2c8c9e07483cb03efaae17e87b7ef0654fba17e2d5e949492df6c4a6701f39

~~~
For each frame in video
V , we compute its similarity with the previous
frame. If the similarity falls below a predefined
threshold, the frame is added to the keyframe set
F, as shown in Eq. (1):
sim(fi, fi−1) < θ, F ←F ∪{fi}.
(1)
Here, histograms are used to represent inter-frame
similarity.
~~~

**Support group 1, item 2** · FastV-RAG: Towards Fast and Fine-Grained Video QA with Retrieval-Augmented Generation · acl26-2026-acl-long-38-fastv-rag-towards-fast-and-fine-grained.pdf · PDF page 5 · offsets [2673, 3138)

Document ID doc-v1:2b6ec73c6d0ba72520f3513da8b315dabe00b40df0b9e12f75330d9501aef880 · Evidence ID pilot-evidence-v1:677ca395c5c5e0d847aa3afc92721fafc5e82314fba8d90b027e82458e6fa434 · Chunk ID chunk-v1:07fca67cd14de7a2f30583a5fe6fc9adb0a7640c14c1d07a501914816ede17c0

~~~
To mitigate this discrepancy,
we compute an entity alignment score for each can-
didate answer ai ∈AH by measuring the similarity
between its corresponding entity ei and the associ-
ated video frames fi using CLIP:
sim(ei, fj) = cos
 CLIP(ei), CLIP(fj)

.
(14)
The maximum similarity over all frames is taken
as the alignment score:
Scorealignment(ai) = max
fi∈F sim(ei, fi).
(15)
The candidate with the highest alignment score is
then selected as the final answer
~~~

**Author fields (H45)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H46 · A096 · networks_iot

Question ID question-v1:dd6c7b8f36a781ba62111ffe297d4fb1e7be3c70a3cd1d9c98a4d74732692654 · Version annotation-question-v1:fa440a235c9d560b3151597836c4b80cae27b268ebd090df190f6f472adbdd72

**Draft answerability** · partial_answerability · Archive label unanswerable · Category factual · Difficulty hard

**Question** · What connection scale per SmartNIC did BIFROST report, and what was the corresponding scale on a ConnectX-7 under identical conditions?

**Proposed reference answer**

~~~
[No reference answer supplied in the archive.]
~~~

**Archived supporting groups** · None.

**Draft interpretation** · The paper reports concurrent connection scale, but a matched ConnectX-7 result was not located.

**Draft supported portion** · The paper reports O(100,000) concurrent connections per SmartNIC in its configuration.

**Draft missing portion** · The paper reports concurrent connection scale, but a matched ConnectX-7 result was not located.

**Partial or background context 1** · Bifrost: Alibaba's Next-Generation VPC Network with High-Performance Multipath Reliable Transport · nsdi26-fan-bifrost-alibaba-s-next-generation-vpc-network.pdf · PDF page 2 · offsets [1675, 1728)

Document ID doc-v1:aa8093d5ec4ff91160a63832a6fe7a8d342fff88668820744c48fdaa15d2ee1f · Evidence ID pilot-evidence-v1:1bcb6e12542a0663058a5342cf979ce5ded39ff0fe1950e46eb3aa887ba891c6 · Chunk ID chunk-v1:430ac1e768744fda34b335f2192692975a92b79252c34f404a832a006f378af4

~~~
supports O(100k) concurrent connections per SmartNIC.
~~~

**Archive search record** · expansion/first-100-v1/release/unanswerable-search.json · Treat absence as provisional.

**Author fields (H46)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H47 · B099 · networks_iot

Question ID question-v1:e1fbd35198f6d419b8799b132c1b474ef2710d74abd3e7a1fc229767e5ce3ab2 · Version annotation-question-v1:a4f81b005d4b3bb50b407e4ed2c371e4034321a5e04d838d88e4ae164576a6d8

**Draft answerability** · missing_experimental_measurement · Archive label unanswerable · Category factual · Difficulty hard

**Question** · What tenth-percentile per-flow delay did Santa report for a 25 Gbps bottleneck carrying exactly fifty BBR and fifty CUBIC flows on a campus deployment?

**Proposed reference answer**

~~~
[No reference answer supplied in the archive.]
~~~

**Archived supporting groups** · None.

**Draft interpretation** · The congestion isolation study was searched for the combined bottleneck, flow mix, percentile and field deployment; the stated measurement was not located.

**Archive search record** · expansion/second-100-v1/release/unanswerable-search.json · Treat absence as provisional.

**Author fields (H47)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H48 · A067 · distributed_cloud

Question ID question-v1:e3f27a0a7005c3c0f7169c27512828697198a9b0963b835185cd4311922bd849 · Version annotation-question-v1:2893603c93e26925a9842a359206302f7d59290c52006d73d0da9e1469c02134

**Draft answerability** · fully_answerable · Archive label single_passage · Category conceptual · Difficulty medium

**Question** · How are requests of the same priority ordered within a lock queue in the disaggregated memory design?

**Proposed reference answer**

~~~
They are served first in, first out using Lamport’s Bakery algorithm.
~~~

**Support group 1, item 1** · Fast Distributed Transactions for RDMA-based Disaggregated Memory · atc25-lu-fast-distributed-transactions-for-rdma-based-disaggre.pdf · PDF page 8 · offsets [1548, 1673)

Document ID doc-v1:a876c879cf93008f225796cb2252f0a38e8b13ea1310272657f716c78b17914d · Evidence ID pilot-evidence-v1:07a426be59f64de2c95a504fa8d8f8bcfceb2f9e496283a7c14f021a6d289316 · Chunk ID chunk-v1:8f7eea8ba975f10cb456d4f117cea4b54a06118a3972c21a7ad83dd195f72acb

~~~
Specifically, we queue requests with the same
priority in a first-in-first-out (FIFO) manner using Lamport’s
Bakery algorithm
~~~

**Author fields (H48)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

### H49 · A085 · networks_iot

Question ID question-v1:ecc711ee46e0db09c7a079d73f86b1a41598c7939745836984b5547aa74369f9 · Version annotation-question-v1:ad9069d845a0e31ebd6f856594b0d63569bde54bdc3ed43b814d9942a412c69a

**Draft answerability** · fully_answerable · Archive label multiple_passages · Category multi_hop · Difficulty hard

**Question** · A busy Wi-Fi site with a few large transmissions adds a second group of stations that cannot sense one another. Why is high airtime alone insufficient to diagnose competition, and under what assumption can stations agree on an event-count-based alternative?

**Proposed reference answer**

~~~
Large packets from a few stations can inflate airtime even without intense competition. The event-count signal is shared inside one carrier-sense domain, but hidden terminals or partial visibility can break agreement.
~~~

**Support group 1, item 1** · BLADE: Adaptive Wi-Fi Contention Control for Next-Generation Real-Time Communication · nsdi26-guo-fengqian-blade-adaptive-wi-fi-contention-control-for.pdf · PDF page 8 · offsets [2655, 2877)

Document ID doc-v1:11a04d8066d50ac52fc9b218cb996b685ad6affef10deb765e644cc0878dc8d4 · Evidence ID pilot-evidence-v1:3105013dcf3bff8273d0bfbb5df8df899c5cc811163633176938a43942ab8f2a · Chunk ID chunk-v1:17ffffdc90e338e356b565840326d8c8149a920d436f20c275c5849800521d13

~~~
time utilization rate (the fraction of airtime occupied by trans-
missions) can be deceptive, since high utilization rate may
simply caused by large PPDUs from few devices rather than
actual competition for channel access.
~~~

**Support group 1, item 2** · BLADE: Adaptive Wi-Fi Contention Control for Next-Generation Real-Time Communication · nsdi26-guo-fengqian-blade-adaptive-wi-fi-contention-control-for.pdf · PDF page 8 · offsets [4071, 4482)

Document ID doc-v1:11a04d8066d50ac52fc9b218cb996b685ad6affef10deb765e644cc0878dc8d4 · Evidence ID pilot-evidence-v1:0f3f4291838f91f21511ec461a09f6d153f590728431ce28582407f7ed8c4f02 · Chunk ID chunk-v1:39e30f03c9c74250d3c6e94fd7c20ea57ee711d924577cb67c980c76c9a38740

~~~
For devices that can carrier-sense
each other (i.e., within the same carrier-sense domain), MAR
is consistently observable: when any device transmits, others
detect it via CCA and freeze backoff, leading to a shared se-
quence of transmission events and idle slots. Hidden terminals
and partial visibility can violate this assumption; we discuss
mitigation via RTS/CTS and empirically validate robustness
in §H.
~~~

**Author fields (H49)** · Decision ____ · Corrected question / answer / classification ____ · Revised evidence locator ____ · Reason ____

## Part II · Archived two-question micro-pilot

Judge these outputs separately from the held-out questions. System identities are masked in this packet. The sealed mapping can be joined afterward using the archive unit IDs.

### Pilot questions and draft references

**T1** · question-v1:00620dbc777fc75ea74015e682dc72f51b31a9b0d6f4d9fa6473b16f83f9a580

In the diffusion experiment with eight or sixteen experts, how did keeping only the four highest-ranked experts per task compare with using all experts?

Draft answerability **fully_answerable**. The negative remains provisional.

Draft reference answer

~~~
Keeping the top four per task underperformed using all experts directly in that comparison.
~~~

Archived essential facts

- F1. Top-four per task versus all experts
- F2. all used experts performed better in the reported comparison.

**T2** · question-v1:f3cd821dd926ef94de4d654aad599ee028ca1800ec2210cec5df6c4fb537895a

At the same total compute including teacher training, what performance gap did Distillation Scaling Laws report between its teacher-student recipe and GBRL on MiniGrid?

Draft answerability **unsupported_comparison**. The negative remains provisional.

Draft reference answer

~~~
[No draft reference answer.]
~~~

### Pilot scoring fields

- Answer correctness: correct, incorrect or uncertain. Reference completeness: complete, partial, none or uncertain. Record supported F IDs when available. Use not_applicable for abstentions.

- Citation entailment: assign each numbered claim entailed, unsupported, contradicted or uncertain against its cited passages. Example CSV notation: 1=entailed|2=unsupported. For abstentions, record appropriate, inappropriate or uncertain against the supplied context and mark claim fields not_applicable.

- Evidence sufficiency: sufficient, partially_sufficient, insufficient or uncertain for the exact supplied context. Rate the assessment rationale as supported, partly_supported, unsupported or uncertain. If comparing before and after escalation, record the other context ID, whether support improved, stayed the same, worsened or is uncertain, and why.

### Answers and abstentions

#### P01 · T1 · Context [C01](#c01)

Archive unit 9412a101c04103106e60abefd7a6ecff7b00a80c637b81b34a81fa7df59ddbcd · Exact context SHA-256 34df0a51c53983e8e1573f36dfe2e8174414c5b68ec45949fe9a938c9cf79ad4

**Recorded status** · abstained

**Unresolved**

~~~
No supplied evidence describes the results of the diffusion experiment comparing keeping only the four highest-ranked experts per task with using all experts when the total number of experts is eight or sixteen.
~~~

**Author fields (P01)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P02 · T1 · Context [C02](#c02)

Archive unit 1dfb30368a6e71ec5fdca890dd2ccb7b5673bac8e5d2a4f49f6928ce0405067f · Exact context SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

**Recorded status** · answered

**Claim 1** · Citation IDs ev_55f4ed66e8de41cfd2f50c6c

~~~
When increasing the number of experts to 8 or 16 but selecting only the four highest‑ranked experts per task, performance is worse than using all experts without selection.
~~~

**Author fields (P02)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P03 · T1 · Context [C03](#c03)

Archive unit dee1f346016c372f7e3d40726ddb68149c189d9f3a5a8b7bb3f3d0270dbda3ff · Exact context SHA-256 3071f0e2d41bfc7d2f22390c29b8075581cedb2920ff34358f4178d9f4e18bf4

**Recorded status** · answered

**Claim 1** · Citation IDs ev_55f4ed66e8de41cfd2f50c6c

~~~
Selecting only the four highest‑ranked experts per task (while increasing the total number of experts to 8 or 16) underperforms compared to using all experts directly.
~~~

**Author fields (P03)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P04 · T1 · Context [C01](#c01)

Archive unit 0658b5e7f9554b2b4a2214a3d0bcdf7046ddda593175cbf8cbee6e8f267c821e · Exact context SHA-256 34df0a51c53983e8e1573f36dfe2e8174414c5b68ec45949fe9a938c9cf79ad4

**Recorded status** · abstained

**Unresolved**

~~~
No supplied evidence contains information about the diffusion experiment with eight or sixteen experts and a comparison between keeping only the four highest-ranked experts per task versus using all experts.
~~~

**Author fields (P04)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P05 · T1 · Context [C02](#c02)

Archive unit 2892946a81402ab588ae560e88f54ef0a7d59ab081ab2f6b5dbf07fd4b7e8685 · Exact context SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

**Recorded status** · answered

**Claim 1** · Citation IDs ev_55f4ed66e8de41cfd2f50c6c

~~~
When increasing the number of experts to 8 or 16 but selecting only the four highest‑ranked experts per task (keeping active parameters equal to the original FFN), performance underperforms compared to using all experts directly.
~~~

**Author fields (P05)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P06 · T1 · Context [C02](#c02)

Archive unit 39b9f8457f545bd96086db976aafdf84dd9dcc51a95142d47d89ca599d03555c · Exact context SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

**Recorded status** · answered

**Claim 1** · Citation IDs ev_55f4ed66e8de41cfd2f50c6c

~~~
When increasing the number of experts to 8 or 16 but selecting only the top 4 per task, performance underperforms compared to using all experts directly.
~~~

**Author fields (P06)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P07 · T1 · Context [C02](#c02)

Archive unit f5511854a478e1278d4c7ed1089592e89bed7f26abc89e99a770ae73690c4f59 · Exact context SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

**Recorded status** · answered

**Claim 1** · Citation IDs ev_55f4ed66e8de41cfd2f50c6c

~~~
When increasing the number of experts to 8 or 16 but selecting only the top 4 per task, performance is worse than using all experts directly.
~~~

**Author fields (P07)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P08 · T2 · Context [C04](#c04)

Archive unit 4aac1c21ffb04db3afc202cd4e830379acabbd6c1e8d1ece3dc5f88071a87e92 · Exact context SHA-256 6bd328518b330c73e6c6c552b851061d1b7e915ac2bd023bcbdc287b92b4c8fa

**Recorded status** · abstained

**Unresolved**

~~~
No supplied evidence provides the performance gap between the teacher-student recipe and GBRL on MiniGrid at equal total compute including teacher training.
~~~

**Author fields (P08)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P09 · T2 · Context [C05](#c05)

Archive unit 0194cd1f5b2d8ae9681f18586720adb11d7d8633d5cbdad8f0c6f3bfaff10699 · Exact context SHA-256 a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0

**Recorded status** · abstained

**Unresolved**

~~~
The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of its performance gap with the teacher-student recipe from Distillation Scaling Laws at equal total compute including teacher training.
~~~

**Author fields (P09)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P10 · T2 · Context [C06](#c06)

Archive unit 669d63c0f6f6c838ae74bc14a984e1d8701593efb2e8c96a73f9af401388103e · Exact context SHA-256 fdaedd1271d49b198d887f373a68480ef6d96e54573b7399fcb83ce3284c2aa5

**Recorded status** · abstained

**Unresolved**

~~~
No provided evidence contains information about GBRL performance on MiniGrid or a comparison of the teacher-student recipe versus GBRL at equal total compute including teacher training.
~~~

**Author fields (P10)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P11 · T2 · Context [C05](#c05)

Archive unit 5c3b51158b86c410afc0acdf8b2ea99b6851db9941acd082079105324ce1ea44 · Exact context SHA-256 a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0

**Recorded status** · abstained

**Unresolved**

~~~
The provided evidence does not contain any information about GBRL performance on MiniGrid or a comparison of performance gaps between the Distillation Scaling Laws teacher-student recipe and GBRL at equal total compute including teacher training.
~~~

**Author fields (P11)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P12 · T2 · Context [C07](#c07)

Archive unit 1120336a2a69e64f26ca4e0d936ed03445660a8dea3f645ca5529a24b04485dc · Exact context SHA-256 9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea

**Recorded status** · abstained

**Unresolved**

~~~
No provided evidence contains information about GBRL performance on MiniGrid or a comparison with the Distillation Scaling Laws teacher-student recipe.
~~~

**Author fields (P12)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

#### P13 · T2 · Context [C07](#c07)

Archive unit 452619642d263b1eecaa10ed604b8a0c4690f3ae4b72c7751ed4755c6addca41 · Exact context SHA-256 9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea

**Recorded status** · abstained

**Unresolved**

~~~
Quantitative performance gap value
Performance comparison between Distillation Scaling Laws' teacher-student recipe and GBRL on MiniGrid
Total compute including teacher training for both methods
~~~

**Author fields (P13)** · Correctness ____ · Completeness ____ · Supported facts ____ · Claim entailment ____ · Abstention ____ · Notes ____

### Evidence assessments

#### S01 · T1 · Context [C02](#c02)

Archive unit 79e0d6d077c4e47ceb318dd44de22ee738e55ff00024fda87adcb4081b3a6d72 · Exact context SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

~~~
{
  "state": "sufficient",
  "rationale": "Evidence ev_55f4ed66e8de41cfd2f50c6c explicitly states that selecting only the top 4 experts per task underperforms compared to using all experts when the number of experts is increased to 8 or 16. This directly answers the query.",
  "missing_information": [],
  "unresolved_requirements": [],
  "supporting_ids": [
    "ev_55f4ed66e8de41cfd2f50c6c"
  ],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S01)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S02 · T2 · Context [C05](#c05)

Archive unit 4f973f2bbe26681a6420a9874c55de5f9e2ca0b6019f378e2bbd0b3588d64b24 · Exact context SHA-256 a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0

~~~
{
  "state": "insufficient",
  "rationale": "The query asks for the performance gap between the teacher-student recipe and GBRL on MiniGrid as reported by Distillation Scaling Laws. None of the supplied evidence excerpts mention GBRL, MiniGrid, or any quantitative comparison between the teacher-student recipe and GBRL. Therefore, the essential requirement of providing that performance gap is not supported by the evidence.",
  "missing_information": [
    "Quantitative performance gap between the teacher-student recipe and GBRL on MiniGrid"
  ],
  "unresolved_requirements": [],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S02)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S03 · T2 · Context [C05](#c05)

Archive unit abbbe01ad90e27bd3f4e6774a181b313b056778ac537ff211bb3792f626207f6 · Exact context SHA-256 a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0

~~~
{
  "state": "insufficient",
  "rationale": "The provided evidence discusses Distillation Scaling Laws, compute allocations, and general performance of distillation versus supervised learning, but it does not contain any information about GBRL, MiniGrid, or a specific performance gap between the teacher-student recipe and GBRL. Therefore, the essential requirement of the query cannot be satisfied with the supplied evidence.",
  "missing_information": [
    "Performance gap value between Distillation Scaling Laws teacher-student recipe and GBRL on MiniGrid",
    "Any mention of GBRL or MiniGrid in the evidence"
  ],
  "unresolved_requirements": [],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S03)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S04 · T2 · Context [C08](#c08)

Archive unit 224491a660ed5f6c06dd12c4bd75c0136bfe6a9880bec2ea6a624fd7df5de8d3 · Exact context SHA-256 199cc4de0e1b3744fc6bf08eb5102e0efc9f513dfac9f7630dfd108bbe035039

~~~
{
  "state": "insufficient",
  "rationale": "The provided evidence only discusses Distillation Scaling Laws, its scaling law, and various distillation scenarios. None of the excerpts mention GBRL, MiniGrid, or a direct performance comparison between the teacher-student recipe and GBRL at equal total compute including teacher training. Therefore, the query's essential requirement (the performance gap on MiniGrid) is not supported by any evidence.",
  "missing_information": [
    "Performance metrics for the teacher-student recipe on MiniGrid at the specified compute budget",
    "Performance metrics for GBRL on MiniGrid at the same compute budget",
    "Explicit comparison or reported gap between the two methods"
  ],
  "unresolved_requirements": [
    "Quantitative performance gap between Distillation Scaling Laws' teacher-student recipe and GBRL on MiniGrid under equal total compute"
  ],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S04)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S05 · T2 · Context [C07](#c07)

Archive unit 2a2fc83a97775502a0eb0be4a7f007860118dd616e8308fd93fac665707eeb42 · Exact context SHA-256 9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea

~~~
{
  "state": "insufficient",
  "rationale": "None of the provided evidence excerpts mention GBRL, MiniGrid, or a quantitative performance gap between the Distillation Scaling Laws teacher‑student recipe and GBRL. Therefore the query's essential requirement cannot be supported.",
  "missing_information": [
    "Quantitative performance gap between Distillation Scaling Laws teacher‑student recipe and GBRL on MiniGrid"
  ],
  "unresolved_requirements": [
    "Comparison of Distillation Scaling Laws teacher‑student recipe to GBRL on MiniGrid"
  ],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S05)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S06 · T2 · Context [C08](#c08)

Archive unit 3a6d41ff93ff2ffffa9d7f3a1413769424dca15a01d947420bcbe1a9f8e144ac · Exact context SHA-256 199cc4de0e1b3744fc6bf08eb5102e0efc9f513dfac9f7630dfd108bbe035039

~~~
{
  "state": "insufficient",
  "rationale": "The provided evidence only discusses Distillation Scaling Laws, its teacher-student recipes, and comparisons to supervised learning. There is no mention of GBRL (Goal-Conditioned Behavioral Reinforcement Learning) or MiniGrid performance results, nor any data that allows calculation of a performance gap between the Distillation Scaling Laws teacher-student recipe and GBRL under equal total compute. Therefore, the query's essential requirement cannot be supported by the supplied evidence.",
  "missing_information": [
    "Performance results for GBRL on MiniGrid",
    "Comparison of total compute including teacher training between the two methods"
  ],
  "unresolved_requirements": [
    "Calculate the performance gap between Distillation Scaling Laws teacher-student recipe and GBRL on MiniGrid at equal total compute"
  ],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S06)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

#### S07 · T2 · Context [C07](#c07)

Archive unit 7b1c9d0755676e2eac9dd63445b13fa07531dd644ff0bb75b5cd54a91828d748 · Exact context SHA-256 9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea

~~~
{
  "state": "insufficient",
  "rationale": "The provided evidence only discusses Distillation Scaling Laws, its scaling law, and general distillation vs supervised learning performance. It does not contain any information about GBRL, MiniGrid, or a specific performance gap between the teacher-student recipe and GBRL at equal total compute including teacher training. Therefore, the query's essential requirement cannot be supported by the supplied evidence.",
  "missing_information": [
    "Performance comparison between Distillation Scaling Laws' teacher-student recipe and GBRL on MiniGrid",
    "Total compute including teacher training for both methods"
  ],
  "unresolved_requirements": [
    "Quantitative performance gap value"
  ],
  "supporting_ids": [],
  "contradictory_ids": [],
  "confidence": null
}
~~~

**Author fields (S07)** · Context sufficiency ____ · Rationale support ____ · Compared context and escalation benefit ____ · Notes ____

### Exact pilot context appendix

Contexts are shown in the sealed supplied order. Passage text and identifiers are reproduced from the saved run.

#### C01

Payload SHA-256 34df0a51c53983e8e1573f36dfe2e8174414c5b68ec45949fe9a938c9cf79ad4

**ev_c608ffa5dfe35cfb833efa30** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 3 · offsets [2576, 3365)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:5859d8007af11fdb96aef279f4e301413c0446d5fef915c8e32d24a1c23ae9c5

~~~
tio G = dFFN/dexpert is termed as granularity. Reducing the
dimensions of the experts decreases the FLOPs per expert,
which in turn permits an increase in the topK (the number of
experts a token is routed to) proportional to the reduction in
expert size, all while maintaining the overall FLOPs count.
We draw inspiration from the concept of fine-grained MoE
models in the LLM literature and adapt it for multi-tasking
in diffusion models. In the following sections, we provide
the motivation for focussing on the FFN blocks of diffusion
models, followed by a detailed outline of our multi-task
upcycling approach.
3. Preliminaries
Latent Diffusion Models:
Latent Diffusion Models
(LDMs) (Rombach et al., 2022; Zhang et al., 2023) are
based on Diffusion Models (DMs) (Ho et al., 2020; Song
~~~

**ev_f2eae8dd0912b167f38cc125** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 24 · offsets [5465, 5826)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:ced1f8155ebcfcb9db466b481bc7ebe9b5a563e422c15de06722d5914b6e85db

~~~
Appendix D.2 and Section 5.2. Finally, for improving inference cost at a given model capability, the scaling behavior of
Mixture of Experts (MoE) (Shazeer et al., 2017; Jelassi et al., 2024) have been investigated in the context of scaling laws
(Clark et al., 2022; Ludziejewski et al., 2024; Abnar et al., 2025) as one alternative to knowledge distillation.
24
~~~

**ev_f769f694d81d11ca8b6509cb** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [1952, 2708)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:1551bcab4d7920b1f3c394d16a8fc68b5cbcd2338fbbc249e9553f035b461402

~~~
without any textual conditioning, necessitating the use of
different experts for these tasks.
MTU with varying the number of experts and sizes
We perform two ablation studies (i) Determine the optimal
number of experts N while constraining the total parameter
count of the MTU model as described in Section 5. (ii) Re-
move this constraint by varying N and expert size dexpert to
evaluate how the number of experts and their capacity affect
multi-task performance. We denote the ratio of an expert’s
dimension in MTU to the FFN dimension of the original
model as G = dexpert/dffn.
For (i), we set G =
1
N such that the hidden dimension of
each expert decreases as we increase the number of experts.
Table 4 (Top) presents the performance of our method with
~~~

**ev_06310a37c0c8393f22b25e6a** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 11 · offsets [0, 800)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:bc3b232cf59552d18629c72a9a6de2825819ae94365c9a0f9ea0e31451266a3e

~~~
Upcycling Text-to-Image Diffusion Models for Multi-Task Capabilities
Komatsuzaki, A., Puigcerver, J., Lee-Thorp, J., Ruiz, C. R.,
Mustafa, B., Ainslie, J., Tay, Y., Dehghani, M., and
Houlsby, N.
Sparse upcycling: Training mixture-of-
experts from dense checkpoints, 2023.
Krajewski,
J.,
Ludziejewski,
J.,
Adamczewski,
K.,
Pi’oro, M., Krutul, M., Antoniak, S., Ciebiera, K.,
Kr’ol, K., Odrzyg’o’zd’z, T., Sankowski, P., Cy-
gan, M., and Jaszczur, S.
Scaling laws for fine-
grained mixture of experts.
ArXiv, abs/2402.07871,
2024.
URL https://api.semanticscholar.
org/CorpusID:267626982.
Lewis, M., Bhosale, S., Dettmers, T., Goyal, N., and Zettle-
moyer, L. Base layers: Simplifying training of large,
sparse models. In Proceedings of the 38th International
Conference on Machine Learning. PMLR, 2021.
~~~

**ev_a19d1db99917446f48dd2b7c** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 12 · offsets [3258, 3858)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:14338df42478606ef0050d5afb6d52013e586e9f8b67795e17c659442c125de5

~~~
Zhou, Y.-Q., Lei, T., Liu, H.-C., Du, N., Huang, Y.,
Zhao, V., Dai, A. M., Chen, Z., Le, Q. V., and
Laudon, J.
Mixture-of-experts with expert choice
routing. ArXiv, abs/2202.09368, 2022. URL https:
//api.semanticscholar.org/CorpusID:
247011948.
Zhu, Y., Liu, X., and Liu, Q. Slimflow: Training smaller one-
step diffusion models with rectified flow. In European
Conference on Computer Vision, pp. 342–359. Springer,
2025.
Zhuo, L., Du, R., Han, X., Li, Y., Liu, D., Huang, R., Liu,
W., et al. Lumina-next: Making lumina-t2x stronger and
faster with next-dit. arXiv preprint arXiv:2406.18583,
2024.
12
~~~

#### C02

Payload SHA-256 d076ef679824225b7ee1cd37758aff28db1d101f5c0b3f0be9c5bbae76f6956f

**ev_55f4ed66e8de41cfd2f50c6c** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [3223, 3977)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:62400403e762d1c688e6292c0f1fcd66ae48b70c91f35da976f0d7a9178e25e2

~~~
FFNs were frozen, and only the layer norms preceding them
were fine-tuned. However, this model failed to converge,
implying that FFNs play a key role in learning I2I tasks.
An alternative is to increase experts to 8 or 16, but select
only the top 4 per task, keeping active parameters equal
to the original FFN. Table 4 (Top) shows that this strategy
underperforms compared to using all experts directly.
For (ii), we lift the parameter constraint from (i) and vary
G from 1
N to 1 in Table 4 (Bottom). Increasing the number
of experts enhances performance across most tasks, particu-
larly super-resolution (SR) and image inpainting (IP). For
instance, in the case of G = 1 (experts matching the pre-
trained FFN size), the MTU model with N = 2 or N = 4
~~~

**ev_b3a9548c0601f61d2e4dcc16** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 2 · offsets [1953, 2705)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:a7c7e979642a313f41df342f81f3a2091bb9bbfc5f621be31a15afec65c0b4c4

~~~
literature, we convert a single FFN layer in pre-trained mod-
els into a number of smaller FFN experts. These experts are
fine-tuned simultaneously on multiple tasks while keeping
the rest of the model frozen. A router mechanism dynam-
ically learns to combine the outputs of these individual
experts, guided by task-specific embeddings. We evaluate
our method on latent diffusion models, such as SDv1.5 and
SDXL, across various image-to-image tasks, including im-
age editing, super-resolution, and inpainting. Our results
demonstrate that we can develop models that are iso-FLOP,
i.e., having the same FLOPs as their pre-trained counter-
parts, while achieving performance comparable to single-
task models. Our upcycled SDXL achieves a FID of 3.9 on
~~~

**ev_e41c08266a994244eadf7f2c** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 5 · offsets [0, 791)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:801905a8f8bc07818d3ec06b4adcfdfabd9f64bf003c29982ab30d06f048a56c

~~~
Upcycling Text-to-Image Diffusion Models for Multi-Task Capabilities
E
D
Attention
Layer Norms
Experts
Task ID
Task speciﬁc 
Input Layers
E
D
Attention
Task embedding
Prompt
Task ID
Task embedding
E1
E2
LN 1
LN 2
LN 4
Router
N (0, 1)
a)
b)
Figure 3. (a) Overview: We introduce Multi-task Upcycling (MTU), a method for transforming a pre-trained text-to-image model to
support multiple tasks. (b) In MTU, we replace the FFN layer in the pre-trained model with a set of smaller experts, which are dynamically
combined using a router mechanism.
trained denoiser architecture with N experts {El
1, · · · , El
N},
each with dimension dl
expert, where l is the layer index. To
ensure that the upcycled model maintains a parameter count
similar to the pre-trained model, we constrain dl
expert =
dl
~~~

**ev_c608ffa5dfe35cfb833efa30** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 3 · offsets [2576, 3365)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:5859d8007af11fdb96aef279f4e301413c0446d5fef915c8e32d24a1c23ae9c5

~~~
tio G = dFFN/dexpert is termed as granularity. Reducing the
dimensions of the experts decreases the FLOPs per expert,
which in turn permits an increase in the topK (the number of
experts a token is routed to) proportional to the reduction in
expert size, all while maintaining the overall FLOPs count.
We draw inspiration from the concept of fine-grained MoE
models in the LLM literature and adapt it for multi-tasking
in diffusion models. In the following sections, we provide
the motivation for focussing on the FFN blocks of diffusion
models, followed by a detailed outline of our multi-task
upcycling approach.
3. Preliminaries
Latent Diffusion Models:
Latent Diffusion Models
(LDMs) (Rombach et al., 2022; Zhang et al., 2023) are
based on Diffusion Models (DMs) (Ho et al., 2020; Song
~~~

**ev_4f1f3c7154e11c9670317ceb** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 4 · offsets [3257, 4000)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:379102f74c53b854852d6b092302e26abc11f0f0e3db4e4f607d5b48e10bc464

~~~
6. As shown in Table 1, fine-tuning the FFN layers in diffu-
sion models consistently yields better results compared to
tuning other components. In other words, FFNs specialize
in solving a downstream task, while the other parameters
in the attention block learn more general features. In this
paper, we build on these findings, and propose an approach
for Multi-Task Upcycling for Diffusion Models.
5. Methodology: Multi-task Upcycling for
Diffusion Models
In MTU, we segment the FFN component into experts such
that their weighted combination solves specific tasks without
the need of extra parameters. MTU comprises four key
steps: (i) split the pre-trained model’s FFNs into smaller
FFN experts, (ii) design a router to dynamically combine
~~~

#### C03

Payload SHA-256 3071f0e2d41bfc7d2f22390c29b8075581cedb2920ff34358f4178d9f4e18bf4

**ev_c608ffa5dfe35cfb833efa30** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 3 · offsets [2576, 3365)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:5859d8007af11fdb96aef279f4e301413c0446d5fef915c8e32d24a1c23ae9c5

~~~
tio G = dFFN/dexpert is termed as granularity. Reducing the
dimensions of the experts decreases the FLOPs per expert,
which in turn permits an increase in the topK (the number of
experts a token is routed to) proportional to the reduction in
expert size, all while maintaining the overall FLOPs count.
We draw inspiration from the concept of fine-grained MoE
models in the LLM literature and adapt it for multi-tasking
in diffusion models. In the following sections, we provide
the motivation for focussing on the FFN blocks of diffusion
models, followed by a detailed outline of our multi-task
upcycling approach.
3. Preliminaries
Latent Diffusion Models:
Latent Diffusion Models
(LDMs) (Rombach et al., 2022; Zhang et al., 2023) are
based on Diffusion Models (DMs) (Ho et al., 2020; Song
~~~

**ev_f769f694d81d11ca8b6509cb** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [1952, 2708)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:1551bcab4d7920b1f3c394d16a8fc68b5cbcd2338fbbc249e9553f035b461402

~~~
without any textual conditioning, necessitating the use of
different experts for these tasks.
MTU with varying the number of experts and sizes
We perform two ablation studies (i) Determine the optimal
number of experts N while constraining the total parameter
count of the MTU model as described in Section 5. (ii) Re-
move this constraint by varying N and expert size dexpert to
evaluate how the number of experts and their capacity affect
multi-task performance. We denote the ratio of an expert’s
dimension in MTU to the FFN dimension of the original
model as G = dexpert/dffn.
For (i), we set G =
1
N such that the hidden dimension of
each expert decreases as we increase the number of experts.
Table 4 (Top) presents the performance of our method with
~~~

**ev_4f3a15c1b369d70262c14331** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [2591, 3337)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:403c99db4e2f882737ae180d1d2e7f47624b15679a534d554b90bc7cae8b0573

~~~
each expert decreases as we increase the number of experts.
Table 4 (Top) presents the performance of our method with
varying number of experts under this constraint. Our find-
ings show that for both SDv1.5 and SDXL, increasing the
experts to a higher number (smaller experts) significantly
degrades performance. For SDv1.5, the optimal number
of experts is N = 4, while for SDXL, dividing the model
into experts is suboptimal, as tuning the task-specific layer
norms and FFN blocks alone provide sufficient multi-task
support. Given that MTU for SDXL works best with a sin-
gle expert, we conducted an additional experiment where
FFNs were frozen, and only the layer norms preceding them
were fine-tuned. However, this model failed to converge,
~~~

**ev_f2eae8dd0912b167f38cc125** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 24 · offsets [5465, 5826)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:ced1f8155ebcfcb9db466b481bc7ebe9b5a563e422c15de06722d5914b6e85db

~~~
Appendix D.2 and Section 5.2. Finally, for improving inference cost at a given model capability, the scaling behavior of
Mixture of Experts (MoE) (Shazeer et al., 2017; Jelassi et al., 2024) have been investigated in the context of scaling laws
(Clark et al., 2022; Ludziejewski et al., 2024; Abnar et al., 2025) as one alternative to knowledge distillation.
24
~~~

**ev_55f4ed66e8de41cfd2f50c6c** · ml25-chavhan25a-upcycling-text-to-image-diffusion-models-for.pdf · PDF page 8 · offsets [3223, 3977)

Document ID doc-v1:b2040a0d1f721256bec64e378896c4a7aa0ac28486df7b8ce60d20fbd095c835 · Chunk ID chunk-v1:62400403e762d1c688e6292c0f1fcd66ae48b70c91f35da976f0d7a9178e25e2

~~~
FFNs were frozen, and only the layer norms preceding them
were fine-tuned. However, this model failed to converge,
implying that FFNs play a key role in learning I2I tasks.
An alternative is to increase experts to 8 or 16, but select
only the top 4 per task, keeping active parameters equal
to the original FFN. Table 4 (Top) shows that this strategy
underperforms compared to using all experts directly.
For (ii), we lift the parameter constraint from (i) and vary
G from 1
N to 1 in Table 4 (Bottom). Increasing the number
of experts enhances performance across most tasks, particu-
larly super-resolution (SR) and image inpainting (IP). For
instance, in the case of G = 1 (experts matching the pre-
trained FFN size), the MTU model with N = 2 or N = 4
~~~

#### C04

Payload SHA-256 6bd328518b330c73e6c6c552b851061d1b7e915ac2bd023bcbdc287b92b4c8fa

**ev_ca5606f68a589da6bad9dd34** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 60 · offsets [722, 1519)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:476c2976faa965b8f37c7c8f3f4babdb7563c15a81bd85d74176b8b0876c59fe

~~~
T , z(i)
S ), and direct
learning from data, (1−λ)LNTP(x(i), z(i)
S ), weighted by the mixing coefficient λ (Equation 7). Our distillation scaling law
analysis is performed in the pure distillation setting (λ = 1). Here we show this simple choice provides robust performance
across a wide range of configurations.
2.1
2.3
2.5
2.7
Teacher NT =546M
Teacher NT =975M
2.1
2.3
2.5
2.7
Teacher NT =1.82B
Teacher NT =2.72B
0.0
0.7 0.9 0.97 0.99 1.0
2.1
2.3
2.5
2.7
Teacher NT =4.82B
0.0
0.7 0.9 0.97 0.99 1.0
Teacher NT =7.75B
Loss Mixing Coefﬁcient λ
Student Cross-Entropy LS
Student Parameters NS
198M
266M
546M
975M
1.82B
2.72B
(a) Mixing Coefficient λ Sensitivity.
600M 1B
2B 3B
7B
0.00
0.25
0.50
0.75
1.00
Optimal Mixing Coef. λ∗
Teacher Parameters NT
Student Parameters NS
198M
266M
546M
975M
1.82B
~~~

**ev_f8eba0b3f778b158e3bf71f7** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 42 · offsets [0, 797)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:90cde2dd565e1f0827e81557289acd0586eb4e2f50ad6a9d7b2f57c8d26a5819

~~~
Distillation Scaling Laws
becomes higher than the optimal number of teacher tokens, there is significant penalty to increasing the teacher size. At
this point, the teacher solution starts to become the overtrained solution seen in teacher inference, the optimal teacher
tokens continue to increase polynomially, but this is not followed with an increase in the teacher size. For sufficiently high
compute, corresponding to a large number of student distillation tokens, the compute penalty for teacher size is so large
that optimal teacher size decreases with compute.
1020
1022
1024
1026
300M
500M
1B
3B
5B
10B
30B
50B
L∗
S
1.70
1.75
1.80
1.85
1.90
1.95
2.00
2.05
2.10
2.15
2.20
2.25
2.30
2.35
2.40
2.45
2.50
2.55
2.602.652.70
2.75
2.80
2.85
1020
1022
1024
1026
L∗
T
1.60
1.65
1.70
1.75
1.80
1.85
~~~

**ev_b977812f69744c5cad6e9121** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 35 · offsets [3189, 3784)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:37e027f444ddbae92f4e1783d57a32f5bb1c2ef4b4e7d79ae4c6f7637d0c9ab3

~~~
Distillation and supervised learning produce the same student at large compute.
The first thing to note in Figure 17
is that at low compute, in the best case and teacher inference scenarios, distillation outperforms supervised learning,
consistent with our expectations from distillation and the existing literature (see Appendix B.1). However, once enough the
compute is large enough6, distillation and supervised learning produce models with the same cross-entropy, i.e. in general,
6The level of compute at which this happens is larger for larger models, see Figure 17 for specific values.
35
~~~

**ev_a2acb7af8aba32a1a2c029cb** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 25 · offsets [0, 681)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:c6a7df2e9bc11c63f0183c680aad6b8bcdc61a9f23998b298e6bedd83cc7b95d

~~~
Distillation Scaling Laws
B.3. The Knowledge Distillation Capacity Gap
Despite extensive research on knowledge distillation, a persistent challenge is the curse of capacity gap, where a larger
teacher does not necessarily produce a superior student compared to a smaller teacher. This occurs because a large gap
in model capacity makes it harder for the student to effectively learn from the teacher’s outputs. As a result, there exists
an optimal teacher size along the scaling trajectory that maximizes student performance. Our distillation scaling law in
Equation 8 confirms this, revealing a u-shaped trend in the scaling law and validating the existence of an optimal teacher.
~~~

**ev_3a36505095c441a4091a0656** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 29 · offsets [3263, 3475)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:e9f199ac218c1edbc7a83280b3577115a0c0ba9d283b50558fc2d12ede833bfe

~~~
is too small, and learns to match the teacher model when the student is large enough. In the intermediate regime, where
distillation is often used, we see an optimal teacher size and a capacity gap phenomenon.
29
~~~

#### C05

Payload SHA-256 a3af8b7c9b5a7c8f188dcd935e676e006a2958bdc34af2cdec807edc0fe8d2d0

**ev_38fb42703e5c9820d325266c** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 1 · offsets [0, 799)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:0f340dd0b8ce9ef9d0608ebec20c7c37a24b99914b06b2602482c8264313717e

~~~
Distillation Scaling Laws
Dan Busbridge 1 Amitis Shidani 2 Floris Weers 1 Jason Ramapuram 1 Etai Littwin 1 Russ Webb 1
Abstract
We propose a distillation scaling law that esti-
mates distilled model performance based on a
compute budget and its allocation between the
student and teacher. Our findings mitigate the
risks associated with large-scale distillation by
enabling compute-optimal allocation for both the
teacher and student to maximize student perfor-
mance. We provide compute-optimal distillation
recipes for two key scenarios: when a teacher
already exists, and when a teacher needs train-
ing. In settings involving many students or an
existing teacher, distillation outperforms super-
vised learning up to a compute level that scales
predictably with student size. Conversely, if only
~~~

**ev_a2acb7af8aba32a1a2c029cb** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 25 · offsets [0, 681)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:c6a7df2e9bc11c63f0183c680aad6b8bcdc61a9f23998b298e6bedd83cc7b95d

~~~
Distillation Scaling Laws
B.3. The Knowledge Distillation Capacity Gap
Despite extensive research on knowledge distillation, a persistent challenge is the curse of capacity gap, where a larger
teacher does not necessarily produce a superior student compared to a smaller teacher. This occurs because a large gap
in model capacity makes it harder for the student to effectively learn from the teacher’s outputs. As a result, there exists
an optimal teacher size along the scaling trajectory that maximizes student performance. Our distillation scaling law in
Equation 8 confirms this, revealing a u-shaped trend in the scaling law and validating the existence of an optimal teacher.
~~~

**ev_efe656c4e5ee907340c3e867** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 9 · offsets [667, 1449)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:8a3bd45df83f692c018f0bea1ec3dd216f99e8f8d2fa0a47d37d827095791475

~~~
compute terms in Equation 9 as shown in Appendix D.4,
Figure 29. We summarize the trend in Table 3.
6. Conclusion
We propose a distillation scaling law that estimates distilled
model performance based on a compute budget and its al-
location between the student and teacher. We then used
our law to study practical distillation scenarios, and showed
that distillation is only more efficient than supervised learn-
ing if (i) the total compute or tokens used for distillation is
not larger than a student size-dependent threshold, and (ii)
a teacher already exists, or the teacher to be trained has ap-
plications beyond its use in a single distillation. Moreover,
we used this law to determine optimal distillation scenarios
that can outperform supervised learning, enabling practi-
~~~

**ev_1d9d4c6178d2de221f01aafc** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 61 · offsets [0, 730)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:23c28ba7b70358bdac7a93df2966626bcb878c0d9c5ef3dc363b66ee242f8ffe

~~~
Distillation Scaling Laws
We examine various λ values across different teacher-student configurations in Figure 51a and find that while the optimal
mixing coefficients λ∗vary based on the specific teacher-student combinations (Figure 51b), the student cross-entropy
LS remains mostly flat for choices of λ > 0.5, with lower values of λ only preferred in the cases where the teacher is
particularly weak and where the supervised signal is more informative. From Figure 51a it is also possible to get a sense
of when distillation λ > 0 generally outperforms supervised learning λ = 0 under the same token budget.
To guide practitioners, Figure 51b shows empirically derived optimal mixing coefficients, λ∗, though the simplicity and
~~~

**ev_6cb69e77724d81604571e728** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 43 · offsets [0, 782)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:51d543fcffe82119654673972476f2b4abd3f30e0b1e6e9ff4ed1970981ec168

~~~
Distillation Scaling Laws
optimal student distillation tokens moves the optimal solution towards an overtrained teacher scenario, and more compute
being allocated to student training and logit production.
0
25
50
75
100
Student NS =300M
Student NS =500M
Student NS =1B
Student NS =3B
1020
1022
1024
1026
0
25
50
75
100
Student NS =5B
1020
1022
1024
1026
Student NS =10B
1020
1022
1024
1026
Student NS =30B
1020
1022
1024
1026
Student NS =50B
Total Compute (FLOPs)
Optimal Compute Fraction (%)
Compute Component
Student Training
Teacher Logits
Teacher Training
Figure 29. Compute optimal allocations for distillation (teacher pretraining). For eight student sizes, the compute optimal allocations
corresponding to the terms in Equation 29 for the compute optimal values in Figure 28.
~~~

#### C06

Payload SHA-256 fdaedd1271d49b198d887f373a68480ef6d96e54573b7399fcb83ce3284c2aa5

**ev_a2acb7af8aba32a1a2c029cb** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 25 · offsets [0, 681)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:c6a7df2e9bc11c63f0183c680aad6b8bcdc61a9f23998b298e6bedd83cc7b95d

~~~
Distillation Scaling Laws
B.3. The Knowledge Distillation Capacity Gap
Despite extensive research on knowledge distillation, a persistent challenge is the curse of capacity gap, where a larger
teacher does not necessarily produce a superior student compared to a smaller teacher. This occurs because a large gap
in model capacity makes it harder for the student to effectively learn from the teacher’s outputs. As a result, there exists
an optimal teacher size along the scaling trajectory that maximizes student performance. Our distillation scaling law in
Equation 8 confirms this, revealing a u-shaped trend in the scaling law and validating the existence of an optimal teacher.
~~~

**ev_efe656c4e5ee907340c3e867** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 9 · offsets [667, 1449)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:8a3bd45df83f692c018f0bea1ec3dd216f99e8f8d2fa0a47d37d827095791475

~~~
compute terms in Equation 9 as shown in Appendix D.4,
Figure 29. We summarize the trend in Table 3.
6. Conclusion
We propose a distillation scaling law that estimates distilled
model performance based on a compute budget and its al-
location between the student and teacher. We then used
our law to study practical distillation scenarios, and showed
that distillation is only more efficient than supervised learn-
ing if (i) the total compute or tokens used for distillation is
not larger than a student size-dependent threshold, and (ii)
a teacher already exists, or the teacher to be trained has ap-
plications beyond its use in a single distillation. Moreover,
we used this law to determine optimal distillation scenarios
that can outperform supervised learning, enabling practi-
~~~

**ev_2b30eba154f3b874401bd244** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 46 · offsets [2588, 3308)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:255cb0630fb761657531735a14b44d92737d280ca24dbffe465d706fdf0a503d

~~~
distillation are potentially greater for larger students when considering compute or data.
E. Additional Results
In this section, we provide an extensive list of studies, including downstream evaluations of distillation. We cover the
models used as teachers, examine the Kullback-Leibler Divergence (KLD) between teacher and student in fixed token-to-
size ratios, and present supplementary materials to Section 4.1. Additionally, we investigate the limiting behavior of our
scaling law, weak-to-strong generalization, and conduct a model calibration study to assess fidelity. These analyses offer a
comprehensive view of the factors influencing distillation performance and the behavior of our proposed scaling laws.
46
~~~

**ev_ca5606f68a589da6bad9dd34** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 60 · offsets [722, 1519)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:476c2976faa965b8f37c7c8f3f4babdb7563c15a81bd85d74176b8b0876c59fe

~~~
T , z(i)
S ), and direct
learning from data, (1−λ)LNTP(x(i), z(i)
S ), weighted by the mixing coefficient λ (Equation 7). Our distillation scaling law
analysis is performed in the pure distillation setting (λ = 1). Here we show this simple choice provides robust performance
across a wide range of configurations.
2.1
2.3
2.5
2.7
Teacher NT =546M
Teacher NT =975M
2.1
2.3
2.5
2.7
Teacher NT =1.82B
Teacher NT =2.72B
0.0
0.7 0.9 0.97 0.99 1.0
2.1
2.3
2.5
2.7
Teacher NT =4.82B
0.0
0.7 0.9 0.97 0.99 1.0
Teacher NT =7.75B
Loss Mixing Coefﬁcient λ
Student Cross-Entropy LS
Student Parameters NS
198M
266M
546M
975M
1.82B
2.72B
(a) Mixing Coefficient λ Sensitivity.
600M 1B
2B 3B
7B
0.00
0.25
0.50
0.75
1.00
Optimal Mixing Coef. λ∗
Teacher Parameters NT
Student Parameters NS
198M
266M
546M
975M
1.82B
~~~

**ev_38fb42703e5c9820d325266c** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 1 · offsets [0, 799)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:0f340dd0b8ce9ef9d0608ebec20c7c37a24b99914b06b2602482c8264313717e

~~~
Distillation Scaling Laws
Dan Busbridge 1 Amitis Shidani 2 Floris Weers 1 Jason Ramapuram 1 Etai Littwin 1 Russ Webb 1
Abstract
We propose a distillation scaling law that esti-
mates distilled model performance based on a
compute budget and its allocation between the
student and teacher. Our findings mitigate the
risks associated with large-scale distillation by
enabling compute-optimal allocation for both the
teacher and student to maximize student perfor-
mance. We provide compute-optimal distillation
recipes for two key scenarios: when a teacher
already exists, and when a teacher needs train-
ing. In settings involving many students or an
existing teacher, distillation outperforms super-
vised learning up to a compute level that scales
predictably with student size. Conversely, if only
~~~

#### C07

Payload SHA-256 9446d59f733c5504489d0c44d3c2ab4c1769af1872529e7a347e89ddd1ca22ea

**ev_38fb42703e5c9820d325266c** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 1 · offsets [0, 799)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:0f340dd0b8ce9ef9d0608ebec20c7c37a24b99914b06b2602482c8264313717e

~~~
Distillation Scaling Laws
Dan Busbridge 1 Amitis Shidani 2 Floris Weers 1 Jason Ramapuram 1 Etai Littwin 1 Russ Webb 1
Abstract
We propose a distillation scaling law that esti-
mates distilled model performance based on a
compute budget and its allocation between the
student and teacher. Our findings mitigate the
risks associated with large-scale distillation by
enabling compute-optimal allocation for both the
teacher and student to maximize student perfor-
mance. We provide compute-optimal distillation
recipes for two key scenarios: when a teacher
already exists, and when a teacher needs train-
ing. In settings involving many students or an
existing teacher, distillation outperforms super-
vised learning up to a compute level that scales
predictably with student size. Conversely, if only
~~~

**ev_a2acb7af8aba32a1a2c029cb** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 25 · offsets [0, 681)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:c6a7df2e9bc11c63f0183c680aad6b8bcdc61a9f23998b298e6bedd83cc7b95d

~~~
Distillation Scaling Laws
B.3. The Knowledge Distillation Capacity Gap
Despite extensive research on knowledge distillation, a persistent challenge is the curse of capacity gap, where a larger
teacher does not necessarily produce a superior student compared to a smaller teacher. This occurs because a large gap
in model capacity makes it harder for the student to effectively learn from the teacher’s outputs. As a result, there exists
an optimal teacher size along the scaling trajectory that maximizes student performance. Our distillation scaling law in
Equation 8 confirms this, revealing a u-shaped trend in the scaling law and validating the existence of an optimal teacher.
~~~

**ev_efe656c4e5ee907340c3e867** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 9 · offsets [667, 1449)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:8a3bd45df83f692c018f0bea1ec3dd216f99e8f8d2fa0a47d37d827095791475

~~~
compute terms in Equation 9 as shown in Appendix D.4,
Figure 29. We summarize the trend in Table 3.
6. Conclusion
We propose a distillation scaling law that estimates distilled
model performance based on a compute budget and its al-
location between the student and teacher. We then used
our law to study practical distillation scenarios, and showed
that distillation is only more efficient than supervised learn-
ing if (i) the total compute or tokens used for distillation is
not larger than a student size-dependent threshold, and (ii)
a teacher already exists, or the teacher to be trained has ap-
plications beyond its use in a single distillation. Moreover,
we used this law to determine optimal distillation scenarios
that can outperform supervised learning, enabling practi-
~~~

**ev_1d9d4c6178d2de221f01aafc** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 61 · offsets [0, 730)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:23c28ba7b70358bdac7a93df2966626bcb878c0d9c5ef3dc363b66ee242f8ffe

~~~
Distillation Scaling Laws
We examine various λ values across different teacher-student configurations in Figure 51a and find that while the optimal
mixing coefficients λ∗vary based on the specific teacher-student combinations (Figure 51b), the student cross-entropy
LS remains mostly flat for choices of λ > 0.5, with lower values of λ only preferred in the cases where the teacher is
particularly weak and where the supervised signal is more informative. From Figure 51a it is also possible to get a sense
of when distillation λ > 0 generally outperforms supervised learning λ = 0 under the same token budget.
To guide practitioners, Figure 51b shows empirically derived optimal mixing coefficients, λ∗, though the simplicity and
~~~

**ev_ca5606f68a589da6bad9dd34** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 60 · offsets [722, 1519)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:476c2976faa965b8f37c7c8f3f4babdb7563c15a81bd85d74176b8b0876c59fe

~~~
T , z(i)
S ), and direct
learning from data, (1−λ)LNTP(x(i), z(i)
S ), weighted by the mixing coefficient λ (Equation 7). Our distillation scaling law
analysis is performed in the pure distillation setting (λ = 1). Here we show this simple choice provides robust performance
across a wide range of configurations.
2.1
2.3
2.5
2.7
Teacher NT =546M
Teacher NT =975M
2.1
2.3
2.5
2.7
Teacher NT =1.82B
Teacher NT =2.72B
0.0
0.7 0.9 0.97 0.99 1.0
2.1
2.3
2.5
2.7
Teacher NT =4.82B
0.0
0.7 0.9 0.97 0.99 1.0
Teacher NT =7.75B
Loss Mixing Coefﬁcient λ
Student Cross-Entropy LS
Student Parameters NS
198M
266M
546M
975M
1.82B
2.72B
(a) Mixing Coefficient λ Sensitivity.
600M 1B
2B 3B
7B
0.00
0.25
0.50
0.75
1.00
Optimal Mixing Coef. λ∗
Teacher Parameters NT
Student Parameters NS
198M
266M
546M
975M
1.82B
~~~

**ev_f8eba0b3f778b158e3bf71f7** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 42 · offsets [0, 797)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:90cde2dd565e1f0827e81557289acd0586eb4e2f50ad6a9d7b2f57c8d26a5819

~~~
Distillation Scaling Laws
becomes higher than the optimal number of teacher tokens, there is significant penalty to increasing the teacher size. At
this point, the teacher solution starts to become the overtrained solution seen in teacher inference, the optimal teacher
tokens continue to increase polynomially, but this is not followed with an increase in the teacher size. For sufficiently high
compute, corresponding to a large number of student distillation tokens, the compute penalty for teacher size is so large
that optimal teacher size decreases with compute.
1020
1022
1024
1026
300M
500M
1B
3B
5B
10B
30B
50B
L∗
S
1.70
1.75
1.80
1.85
1.90
1.95
2.00
2.05
2.10
2.15
2.20
2.25
2.30
2.35
2.40
2.45
2.50
2.55
2.602.652.70
2.75
2.80
2.85
1020
1022
1024
1026
L∗
T
1.60
1.65
1.70
1.75
1.80
1.85
~~~

**ev_b977812f69744c5cad6e9121** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 35 · offsets [3189, 3784)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:37e027f444ddbae92f4e1783d57a32f5bb1c2ef4b4e7d79ae4c6f7637d0c9ab3

~~~
Distillation and supervised learning produce the same student at large compute.
The first thing to note in Figure 17
is that at low compute, in the best case and teacher inference scenarios, distillation outperforms supervised learning,
consistent with our expectations from distillation and the existing literature (see Appendix B.1). However, once enough the
compute is large enough6, distillation and supervised learning produce models with the same cross-entropy, i.e. in general,
6The level of compute at which this happens is larger for larger models, see Figure 17 for specific values.
35
~~~

**ev_2b30eba154f3b874401bd244** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 46 · offsets [2588, 3308)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:255cb0630fb761657531735a14b44d92737d280ca24dbffe465d706fdf0a503d

~~~
distillation are potentially greater for larger students when considering compute or data.
E. Additional Results
In this section, we provide an extensive list of studies, including downstream evaluations of distillation. We cover the
models used as teachers, examine the Kullback-Leibler Divergence (KLD) between teacher and student in fixed token-to-
size ratios, and present supplementary materials to Section 4.1. Additionally, we investigate the limiting behavior of our
scaling law, weak-to-strong generalization, and conduct a model calibration study to assess fidelity. These analyses offer a
comprehensive view of the factors influencing distillation performance and the behavior of our proposed scaling laws.
46
~~~

**ev_6cb69e77724d81604571e728** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 43 · offsets [0, 782)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:51d543fcffe82119654673972476f2b4abd3f30e0b1e6e9ff4ed1970981ec168

~~~
Distillation Scaling Laws
optimal student distillation tokens moves the optimal solution towards an overtrained teacher scenario, and more compute
being allocated to student training and logit production.
0
25
50
75
100
Student NS =300M
Student NS =500M
Student NS =1B
Student NS =3B
1020
1022
1024
1026
0
25
50
75
100
Student NS =5B
1020
1022
1024
1026
Student NS =10B
1020
1022
1024
1026
Student NS =30B
1020
1022
1024
1026
Student NS =50B
Total Compute (FLOPs)
Optimal Compute Fraction (%)
Compute Component
Student Training
Teacher Logits
Teacher Training
Figure 29. Compute optimal allocations for distillation (teacher pretraining). For eight student sizes, the compute optimal allocations
corresponding to the terms in Equation 29 for the compute optimal values in Figure 28.
~~~

**ev_3a36505095c441a4091a0656** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 29 · offsets [3263, 3475)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:e9f199ac218c1edbc7a83280b3577115a0c0ba9d283b50558fc2d12ede833bfe

~~~
is too small, and learns to match the teacher model when the student is large enough. In the intermediate regime, where
distillation is often used, we see an optimal teacher size and a capacity gap phenomenon.
29
~~~

**ev_a7780519d1ce72992a225af8** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 48 · offsets [0, 800)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:bbb4c17d69720707d5adef287db8f7fc4becddb610964b04479577dbd1cb2aa8

~~~
Distillation Scaling Laws
E.2. Teachers used in distillation
In Figure 36 we show the cross-entropies of the models used as teachers in Section 4.2, and for fitting the supervised scaling
law: i) eleven of fixed-M ratio models following the Chinchilla rule of thumb D/N = M ∗≈20 (Hoffmann et al., 2022),
ii) six models on D = 512B tokens (Figure 36a), and iii) four IsoFLOP profiles (Figure 36b). Together this produces 74
runs corresponding to tuples of (N, D, L).
100M 300M
1B
3B
7B 14B
Parameters N
2.0
2.2
2.4
2.6
2.8
Cross Entropy L
D = 20N
D = 512B
(a) Fixed-M and 512B Teachers.
100M 300M
1B
3B
7B
Parameters N
2.2
2.3
2.4
2.5
2.6
Cross-Entropy L
FLOPs
3×1019
1020
3×1020
1021
(b) Supervised IsoFLOPs.
600M
1B
2B
3B
Optimal
Parameters N∗
3×1019
1020 3×1020
1021
Compute (FLOPs)
2.2
2.4
Optimal
~~~

**ev_2df99fb1b06b6ef0e9c2d9c3** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 4 · offsets [2562, 3316)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:249cff80db17ac7e326bad85816b73863e45b49c32b9b50ba91046727f1e2958

~~~
data. Full hyperparameters and details can be found in Ap-
pendix I. As our goal is to understand the role of the teacher
in the distillation process we distill in the pure distillation
case (λ = 1, Equation 7) to avoid confounding coming
from the data, as was done in Stanton et al. (2021). We ver-
ify the choice λ = 1 produces results statistically similar to
the optimal λ∗(see Appendix G.1). Similarly, all experi-
ments use distillation temperature (τ = 1), as we found this
produces the best performing students (see Appendix G.2).
4.2. Distillation Scaling Law Experiments
Here we discuss the experiments that produce the data for
fitting our distillation scaling law.
The distillation scal-
ing law will estimate student cross-entropy LS3, which
~~~

#### C08

Payload SHA-256 199cc4de0e1b3744fc6bf08eb5102e0efc9f513dfac9f7630dfd108bbe035039

**ev_38fb42703e5c9820d325266c** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 1 · offsets [0, 799)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:0f340dd0b8ce9ef9d0608ebec20c7c37a24b99914b06b2602482c8264313717e

~~~
Distillation Scaling Laws
Dan Busbridge 1 Amitis Shidani 2 Floris Weers 1 Jason Ramapuram 1 Etai Littwin 1 Russ Webb 1
Abstract
We propose a distillation scaling law that esti-
mates distilled model performance based on a
compute budget and its allocation between the
student and teacher. Our findings mitigate the
risks associated with large-scale distillation by
enabling compute-optimal allocation for both the
teacher and student to maximize student perfor-
mance. We provide compute-optimal distillation
recipes for two key scenarios: when a teacher
already exists, and when a teacher needs train-
ing. In settings involving many students or an
existing teacher, distillation outperforms super-
vised learning up to a compute level that scales
predictably with student size. Conversely, if only
~~~

**ev_a2acb7af8aba32a1a2c029cb** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 25 · offsets [0, 681)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:c6a7df2e9bc11c63f0183c680aad6b8bcdc61a9f23998b298e6bedd83cc7b95d

~~~
Distillation Scaling Laws
B.3. The Knowledge Distillation Capacity Gap
Despite extensive research on knowledge distillation, a persistent challenge is the curse of capacity gap, where a larger
teacher does not necessarily produce a superior student compared to a smaller teacher. This occurs because a large gap
in model capacity makes it harder for the student to effectively learn from the teacher’s outputs. As a result, there exists
an optimal teacher size along the scaling trajectory that maximizes student performance. Our distillation scaling law in
Equation 8 confirms this, revealing a u-shaped trend in the scaling law and validating the existence of an optimal teacher.
~~~

**ev_efe656c4e5ee907340c3e867** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 9 · offsets [667, 1449)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:8a3bd45df83f692c018f0bea1ec3dd216f99e8f8d2fa0a47d37d827095791475

~~~
compute terms in Equation 9 as shown in Appendix D.4,
Figure 29. We summarize the trend in Table 3.
6. Conclusion
We propose a distillation scaling law that estimates distilled
model performance based on a compute budget and its al-
location between the student and teacher. We then used
our law to study practical distillation scenarios, and showed
that distillation is only more efficient than supervised learn-
ing if (i) the total compute or tokens used for distillation is
not larger than a student size-dependent threshold, and (ii)
a teacher already exists, or the teacher to be trained has ap-
plications beyond its use in a single distillation. Moreover,
we used this law to determine optimal distillation scenarios
that can outperform supervised learning, enabling practi-
~~~

**ev_1d9d4c6178d2de221f01aafc** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 61 · offsets [0, 730)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:23c28ba7b70358bdac7a93df2966626bcb878c0d9c5ef3dc363b66ee242f8ffe

~~~
Distillation Scaling Laws
We examine various λ values across different teacher-student configurations in Figure 51a and find that while the optimal
mixing coefficients λ∗vary based on the specific teacher-student combinations (Figure 51b), the student cross-entropy
LS remains mostly flat for choices of λ > 0.5, with lower values of λ only preferred in the cases where the teacher is
particularly weak and where the supervised signal is more informative. From Figure 51a it is also possible to get a sense
of when distillation λ > 0 generally outperforms supervised learning λ = 0 under the same token budget.
To guide practitioners, Figure 51b shows empirically derived optimal mixing coefficients, λ∗, though the simplicity and
~~~

**ev_ca5606f68a589da6bad9dd34** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 60 · offsets [722, 1519)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:476c2976faa965b8f37c7c8f3f4babdb7563c15a81bd85d74176b8b0876c59fe

~~~
T , z(i)
S ), and direct
learning from data, (1−λ)LNTP(x(i), z(i)
S ), weighted by the mixing coefficient λ (Equation 7). Our distillation scaling law
analysis is performed in the pure distillation setting (λ = 1). Here we show this simple choice provides robust performance
across a wide range of configurations.
2.1
2.3
2.5
2.7
Teacher NT =546M
Teacher NT =975M
2.1
2.3
2.5
2.7
Teacher NT =1.82B
Teacher NT =2.72B
0.0
0.7 0.9 0.97 0.99 1.0
2.1
2.3
2.5
2.7
Teacher NT =4.82B
0.0
0.7 0.9 0.97 0.99 1.0
Teacher NT =7.75B
Loss Mixing Coefﬁcient λ
Student Cross-Entropy LS
Student Parameters NS
198M
266M
546M
975M
1.82B
2.72B
(a) Mixing Coefficient λ Sensitivity.
600M 1B
2B 3B
7B
0.00
0.25
0.50
0.75
1.00
Optimal Mixing Coef. λ∗
Teacher Parameters NT
Student Parameters NS
198M
266M
546M
975M
1.82B
~~~

**ev_f8eba0b3f778b158e3bf71f7** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 42 · offsets [0, 797)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:90cde2dd565e1f0827e81557289acd0586eb4e2f50ad6a9d7b2f57c8d26a5819

~~~
Distillation Scaling Laws
becomes higher than the optimal number of teacher tokens, there is significant penalty to increasing the teacher size. At
this point, the teacher solution starts to become the overtrained solution seen in teacher inference, the optimal teacher
tokens continue to increase polynomially, but this is not followed with an increase in the teacher size. For sufficiently high
compute, corresponding to a large number of student distillation tokens, the compute penalty for teacher size is so large
that optimal teacher size decreases with compute.
1020
1022
1024
1026
300M
500M
1B
3B
5B
10B
30B
50B
L∗
S
1.70
1.75
1.80
1.85
1.90
1.95
2.00
2.05
2.10
2.15
2.20
2.25
2.30
2.35
2.40
2.45
2.50
2.55
2.602.652.70
2.75
2.80
2.85
1020
1022
1024
1026
L∗
T
1.60
1.65
1.70
1.75
1.80
1.85
~~~

**ev_b977812f69744c5cad6e9121** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 35 · offsets [3189, 3784)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:37e027f444ddbae92f4e1783d57a32f5bb1c2ef4b4e7d79ae4c6f7637d0c9ab3

~~~
Distillation and supervised learning produce the same student at large compute.
The first thing to note in Figure 17
is that at low compute, in the best case and teacher inference scenarios, distillation outperforms supervised learning,
consistent with our expectations from distillation and the existing literature (see Appendix B.1). However, once enough the
compute is large enough6, distillation and supervised learning produce models with the same cross-entropy, i.e. in general,
6The level of compute at which this happens is larger for larger models, see Figure 17 for specific values.
35
~~~

**ev_6cb69e77724d81604571e728** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 43 · offsets [0, 782)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:51d543fcffe82119654673972476f2b4abd3f30e0b1e6e9ff4ed1970981ec168

~~~
Distillation Scaling Laws
optimal student distillation tokens moves the optimal solution towards an overtrained teacher scenario, and more compute
being allocated to student training and logit production.
0
25
50
75
100
Student NS =300M
Student NS =500M
Student NS =1B
Student NS =3B
1020
1022
1024
1026
0
25
50
75
100
Student NS =5B
1020
1022
1024
1026
Student NS =10B
1020
1022
1024
1026
Student NS =30B
1020
1022
1024
1026
Student NS =50B
Total Compute (FLOPs)
Optimal Compute Fraction (%)
Compute Component
Student Training
Teacher Logits
Teacher Training
Figure 29. Compute optimal allocations for distillation (teacher pretraining). For eight student sizes, the compute optimal allocations
corresponding to the terms in Equation 29 for the compute optimal values in Figure 28.
~~~

**ev_3a36505095c441a4091a0656** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 29 · offsets [3263, 3475)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:e9f199ac218c1edbc7a83280b3577115a0c0ba9d283b50558fc2d12ede833bfe

~~~
is too small, and learns to match the teacher model when the student is large enough. In the intermediate regime, where
distillation is often used, we see an optimal teacher size and a capacity gap phenomenon.
29
~~~

**ev_2b30eba154f3b874401bd244** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 46 · offsets [2588, 3308)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:255cb0630fb761657531735a14b44d92737d280ca24dbffe465d706fdf0a503d

~~~
distillation are potentially greater for larger students when considering compute or data.
E. Additional Results
In this section, we provide an extensive list of studies, including downstream evaluations of distillation. We cover the
models used as teachers, examine the Kullback-Leibler Divergence (KLD) between teacher and student in fixed token-to-
size ratios, and present supplementary materials to Section 4.1. Additionally, we investigate the limiting behavior of our
scaling law, weak-to-strong generalization, and conduct a model calibration study to assess fidelity. These analyses offer a
comprehensive view of the factors influencing distillation performance and the behavior of our proposed scaling laws.
46
~~~

**ev_a7780519d1ce72992a225af8** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 48 · offsets [0, 800)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:bbb4c17d69720707d5adef287db8f7fc4becddb610964b04479577dbd1cb2aa8

~~~
Distillation Scaling Laws
E.2. Teachers used in distillation
In Figure 36 we show the cross-entropies of the models used as teachers in Section 4.2, and for fitting the supervised scaling
law: i) eleven of fixed-M ratio models following the Chinchilla rule of thumb D/N = M ∗≈20 (Hoffmann et al., 2022),
ii) six models on D = 512B tokens (Figure 36a), and iii) four IsoFLOP profiles (Figure 36b). Together this produces 74
runs corresponding to tuples of (N, D, L).
100M 300M
1B
3B
7B 14B
Parameters N
2.0
2.2
2.4
2.6
2.8
Cross Entropy L
D = 20N
D = 512B
(a) Fixed-M and 512B Teachers.
100M 300M
1B
3B
7B
Parameters N
2.2
2.3
2.4
2.5
2.6
Cross-Entropy L
FLOPs
3×1019
1020
3×1020
1021
(b) Supervised IsoFLOPs.
600M
1B
2B
3B
Optimal
Parameters N∗
3×1019
1020 3×1020
1021
Compute (FLOPs)
2.2
2.4
Optimal
~~~

**ev_2df99fb1b06b6ef0e9c2d9c3** · ml25-busbridge25a-distillation-scaling-laws.pdf · PDF page 4 · offsets [2562, 3316)

Document ID doc-v1:1b1c4fe3a4bc767a9b754bed5fda66d94290295920f49caae3e33c3c814df255 · Chunk ID chunk-v1:249cff80db17ac7e326bad85816b73863e45b49c32b9b50ba91046727f1e2958

~~~
data. Full hyperparameters and details can be found in Ap-
pendix I. As our goal is to understand the role of the teacher
in the distillation process we distill in the pure distillation
case (λ = 1, Equation 7) to avoid confounding coming
from the data, as was done in Stanton et al. (2021). We ver-
ify the choice λ = 1 produces results statistically similar to
the optimal λ∗(see Appendix G.1). Similarly, all experi-
ments use distillation temperature (τ = 1), as we found this
produces the best performing students (see Appendix G.2).
4.2. Distillation Scaling Law Experiments
Here we discuss the experiments that produce the data for
fitting our distillation scaling law.
The distillation scal-
ing law will estimate student cross-entropy LS3, which
~~~

## Packet provenance

- data/experiments/phase4d/2026-12-06T071019962344+0000-01e26082da/exploratory-split.json
- data/benchmarks/academic-multidomain-v1/annotation/single-review-v1/inputs/catalog.json
- data/benchmarks/academic-multidomain-v1/extracted/pages.json
- data/experiments/phase4f3c/2026-12-06T131951616519+0000-bff93e4346/semantic-review-units.json
- data/experiments/phase4f3b/groq-micro-pilot-2026-12-06T124846182568+0000-87b58b0278/per-job-observations.json

Keep this packet local. The original attribution and exact sharing decisions are retained in the sealed pilot artifacts.
