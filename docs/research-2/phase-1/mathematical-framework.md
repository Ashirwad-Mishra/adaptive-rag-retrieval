# Mathematical framework

## Observation and policy

Index accepted arrivals by \(t=1,\ldots,T\). Query \(q_t\) has candidate scope \(D_t\) and explicit limits \(\ell_t\). The matched controller obtains lexical probe \(P_t=B_5(q_t,D_t)\) and forms \(x_t=\phi(q_t,P_t,\ell_t,h_t)\in\mathbb R^d\), including an intercept. Here \(h_t\) contains prior completed timing signals and current credit headroom. The representation and scaler are frozen before replay. Probe features and older cost information are causal. The current arrival's unrealized phase costs and hidden scenario regime are unavailable.

Let \(\mathcal F_t\) be the information after the probe and before the decision: public input and resource ledger, model state and matured chosen-action receipts strictly from earlier arrivals, and the current probe. Select \(a_t\sim\pi_t(\cdot\mid\mathcal F_t)\) over feasible actions. Let \(L_t(a)\) be that action's final deduplicated ranking and \(S_t(a)\) the set of fully included canonical evidence units after deterministic capped packing. The same ranking is supplied to a common packer for every method.

## Evidence outcome and recovery

The evaluator holds \(\mathcal G_t=\{G_{t1},\ldots,G_{tm}\}\), nonempty acceptable sets of required evidence units. Alternative reference groups are never unioned. For eligible answerable cases with at least one adjudicated, mapped textual group,
$$
C_t(S)=\max_{G\in\mathcal G_t}{\bf 1}\{G\subseteq S\},\qquad
F_t(S)=\max_{G\in\mathcal G_t}\frac{|G\cap S|}{|G|}.
$$
For the supplemental Paper 1 corpus, required offsets use union coverage at the original source and page. A span is present only if the full required item is covered. Denote \(Y_t(a)=C_t(S_t(a))\) and \(S_t^0\) the separately packed top-five BM25 reference. Signed incremental recovery is \(\Delta_t(a)=Y_t(a)-C_t(S_t^0)\). A \(+1\) is recovery and a \(-1\) is damage from replacement or packing. A matched controller can produce \(S_t^0\) without another backend call, but its grade is hidden. For probe-free baselines the evaluator constructs that reference in a separate diagnostic run or trace. Exclude its cost from all executable policy timings. \(\Delta_t\) is not the learnable reward: an optional action does not receive the stop outcome.

## Costs and feasibility

For a plan \(a\), let \(J_t(a)\) count attempted expensive backend invocations, with retries disabled, and \(V_t(a)\) count all returned ranked records before cross-call deduplication. Let \(M_t(a)\) be tokens of the serialized, finally supplied evidence, including separators and metadata under a pinned tokenizer. Fusion, embedding, feature extraction, cache work, policy evaluation and packing count in end-to-end latency, but only actual backend invocations count in \(J_t\). Score operations and wall time are distinct from returned rows.

Reserve a base slot for the first invocation of any direct or two-stage baseline. Additional charge is \(u_t(a)=\max(J_t(a)-1,0)\). For block \(b(t)=1+\lfloor(t-1)/100\rfloor\), remaining credits before dispatch are \(B_b(t)=Q_b-\sum_{i<t,\ b(i)=b(t)}u_i(a_i)\). Full blocks start at \(Q_b=50\), while a final incomplete block starts at \(\lfloor 0.5\,n_b\rfloor\) using only its public planned length \(n_b\). No borrowing or carryover. Pre-dispatch admission uses **upper bounds** \(\overline J,\overline V,\overline u\), physical availability \(A_t^{\rm phys}\), and the common \(\ell_t\):
$$
A_t^{\rm adm}=\{a\in A_t^{\rm phys}:\overline J_t(a)\le3,\ \overline V_t(a)\le25,\ \overline u_t(a)\le B_{b(t)}(t)\}.
$$
A separate deterministic packer enforces \(M_t\le512\). Stop remains available, producing an empty context if the base call fails. Admission reserves the optional slots and worst-case row count before executing a plan. Debit only attempted calls, including timeouts and errors, release reservations for unstarted invocations, and never retry automatically. Candidate adapters must enforce their return bound; an over-return is a protocol failure and a measured violation, even if excess rows are discarded. Likewise a budget denial is not a violation. Predicted milliseconds affect priority and do not establish a hard wall-time guarantee on this machine.

## Delayed selected-action learning

In the simulated audit, predeclared \(I_t\in\{0,1\}\) determines whether feedback is emitted, \(d_t\ge0\) is delay in arrivals, and \(N_t\in\{0,1\}\) is an optional corruption bit. If eligible and \(I_t=1\), a receipt arrives **before** the decision at \(r_t=t+d_t+1\) with \(\widetilde Y_t=Y_t(a_t)\) if \(N_t=0\), otherwise \(1-Y_t(a_t)\). A zero delay still gives no same-request reward before action selection. Receipts only carry the original arrival ID, selected action, immutable decision-time \(x_t\), delivery round and scalar grade. Use exactly once. Pending, dropped and unlabelled events never update. Deliveries past horizon are counted as right-censored and never retroactively affect a decision.

Clean cumulative utility is \(U_T=\sum_{t=1}^T Y_t(a_t)\) over the prespecified eligible stream, even when a corresponding receipt was suppressed or corrupted. The study estimates the effect of a policy under \(P_t(q,D)\), a possibly changing workload mix, and \(P_t(\text{cost}\mid q,a)\), which may change independently. If only service costs are perturbed, label outcomes remain tied to the same recorded retrieval results. A mixture-shift experiment is not evidence of conditional label drift. A feasible oracle benchmark is defined in [evaluation metrics](evaluation-metrics.md).

The design uses bandit objectives empirically. We make no linear-reward, stationarity, realizability or regret-bound claim for retrieval contexts with binary, delayed or missing grades. [Contextual bandits with knapsacks](https://proceedings.mlr.press/v49/agrawal16.html) · [Nonstationary delayed bandits](https://proceedings.mlr.press/v119/vernade20b.html)

