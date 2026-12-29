# Mathematical update rules

Let \(x_i\) be the decision-time vector for the executed action \(a_i\), and let \(y_i\in[0,1]\) be its revealed scalar. At decision \(t\), use only prior executed arrivals with delivered receipts. For each action, the mutable statistics and anchored estimate are

$$
A_{a,t}=\sum_{i:a_i=a,\ r_i\le t}\gamma^{t-1-i} x_ix_i^\top,\qquad
z_{a,t}=\sum_{i:a_i=a,\ r_i\le t}\gamma^{t-1-i}x_i y_i ,
$$

$$
V_{a,t}=\lambda I + A_{a,t},\qquad
\widehat\theta_{a,t}=V_{a,t}^{-1}(\lambda\theta_a^0+z_{a,t}).
$$

Advance existing mutable statistics by a factor \(\gamma\) before delivering receipts. Weight a newly arriving receipt by the age of its original decision even when a newer receipt has already arrived. Use linear solves for the estimate and confidence term. The prior is never decayed. The cumulative policy uses \(\gamma=1\). The frozen policy returns the training prior directly.

Within the hard-admitted menu, score the clipped mean plus \(\alpha\sqrt{x_t^\top V_{a,t}^{-1}x_t}\) for online policies. If pricing is enabled, subtract optional starts times the pacing price and the lagged service price of the optional plan. The pacing price is the nonnegative part of \(\lambda_0+\rho(s-Q(p-1)/n)/\max(1,Q)\), using spent optional credits \(s\), block size \(n\), block quota \(Q\), and current in-block arrival \(p\). The score is a decision heuristic. Its confidence term is not a confidence interval for experimental results. Ties use lower optional start reservations and then S/E/C/H. A seeded epsilon mixture selects uniformly from the admitted menu with probability \(\epsilon\). The trace records the total probability of the chosen action.

For sufficient groups \(\mathcal G\), actual packed evidence \(P\), already observed probe ranking IDs \(B\), and actual optional attempts \(u\), define

$$
C=\max_{G\in\mathcal G}\mathbb 1[G\subseteq P],\quad
F=\max_{G\in\mathcal G}|G\cap P|/|G|,\quad
N=\max_{G\in\mathcal G}|G\cap(P\setminus B)|/|G|.
$$

Use \(Y=\mathrm{clip}_{[0,1]}((w_CC+w_NN-w_Uu)/(w_C+w_N))\), with \(w_C+w_N>0\). The default grades only complete coverage. New evidence measures gold members supplied by the executed action that did not appear in the actual probe ranking. For direct controls the already observed probe set is empty. Undefined evidence groups yield no grade or update. The offline signed comparison between final complete coverage and separately packing the actual probe is kept out of the learner. Clean coverage, partial coverage, RR@5, extra evidence, work and latencies remain separate outputs. None measures semantic answer correctness.
