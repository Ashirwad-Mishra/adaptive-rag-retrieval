# Interpretation of the retrieval-only study

## Measured local escalation

On the 45 eligible validation cases, ridge top 5 packed a complete annotated group for 23. Lexical-guided escalation reached 27, and unconditional escalation reached 32. That is four of 22 initial incomplete cases recovered by the lexical policy and nine of 22 by unconditional escalation. The paired complete-group difference against ridge without escalation was +0.0889 with an exploratory component-bootstrap interval of [0.0000, 0.1961] for lexical guidance, and +0.2000 [0.0666, 0.3530] for unconditional escalation. These are differences in provisional annotation coverage. Neither policy has an observed semantic sufficiency or answer accuracy result.

The lexical policy took the depth-10 step on all 45 scored validation cases and never took the depth-20 step. It behaved as a universal one-step fallback on this cohort, so its gains cannot be attributed to successful detection of queries that needed the first escalation. The lexical assessment-only ablation changed no coverage. Median retrieval time was 17.72 ms for ridge alone, 27.70 ms for lexical-guided escalation and 56.46 ms for unconditional escalation. Their mean backend calls were 1.222, 2.000 and 4.000. These are matched retrieval-and-policy measurements without generation. Assessment, packing and policy overhead are reported separately.

The suffix depth-20 search increased coverage relative to the first fallback but did not ensure every retrieved annotated group survived packing. At the final stage, three unconditional validation cases and one lexical-guided case had a complete group in the cumulative retrieved union that did not fit in the supplied context. Twenty-six unconditional backend calls occurred in rounds that added no new supplied chunk IDs, and 112 in rounds with no increase in annotated span fraction. These are different forms of redundancy. Unannotated passages could still be relevant.

## Dense contribution and bounded oracle

The ridge sent 35 validation queries initially to BM25 and ten to Hybrid. It initially made no Dense-only choices. Both escalating policies made 35 Dense-only depth-10 searches. In each policy, two of 11 initial BM25 evidence misses recovered annotated support from a Dense-exclusive candidate. Across training and validation it was 11 of 41. This is positive evidence for complementary retrieval after some BM25 failures. It does not support a minimum quota of initial Dense routes.

The offline oracle selected the best annotated-coverage prefix of the already measured unconditional path. On validation it reached 32 complete groups while selecting escalation on nine cases and using 1.600 simulated backend calls per query. On the pooled 183 eligible queries it reached 120 complete groups versus 119 for the final unconditional context. The oracle can stop before a later packing loss. This is a restricted coverage upper bound, with no measured oracle latency and no runtime gold access.

## Targeted Dense timing and human workload

Dense retained unique nominal-utility preference on all 21 training queries selected from prior Dense wins. Five repeated timing observations per method gave medians of per-query medians of 11.15 ms for Dense, 16.07 ms for BM25, and 27.83 ms for Hybrid. Only the cost input changed. Evidence quality and actual call requirements remained bound to the same top-5 results. Persistence on this selected set does not estimate how often Dense would win on unseen questions.

The 39 semantic contexts were exactly reconstructed and checked against the sealed workload. Forced-positive and forced-negative controls returned their forced labels and the lexical comparator returned uncertain on all 39. These are machine outputs. There are zero human judgments and no human-validated sufficiency metrics. The 39 contexts refer to 36 candidate versions. Three of the 21 Dense candidates overlap at the question level, and none share the exact ordered Dense evidence context. Reviewers can reuse question-level reading and source checks on those three versions. The benchmark candidate ledger remains separate from semantic context judgments.
