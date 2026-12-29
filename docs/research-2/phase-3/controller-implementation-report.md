# Adaptive retrieval controller implementation

Phase 3 is implemented under [app/research2_controller](../../../app/research2_controller/). Paper 1 runtime and the sealed Phase 2 adapters were reused as imports. The experimental harness accepts only official QASPER training records, creates a retrieval request without annotations, runs a policy-independent dispatch gate and grades the chosen terminal output after execution. MuSiQue work in this phase was an overlap audit only.

| Module | Responsibility |
|---|---|
| [budget.py](../../../app/research2_controller/budget.py) | Mandatory and optional admission, actual starts, per-backend receipts, scoped rank fusion and packing |
| [policy.py](../../../app/research2_controller/policy.py) | Frozen feature scaling, query-only Ridge, anchored per-action estimation, confidence bonus and pacing |
| [simulation.py](../../../app/research2_controller/simulation.py) | Deterministic shifts, annotation-based evaluation and delayed receipt schedule |
| [run.py](../../../app/research2_controller/run.py) | Restricted orchestration, reveal boundary, state checkpoint and trace journal |
| [smoke.py](../../../app/research2_controller/smoke.py) | Local CPU training-only wiring check |
| [musique_audit.py](../../../app/research2_controller/musique_audit.py) | Labelled partition overlap, gold paragraph checks and connected components |

Implemented direct Fixed Dense, Fixed BM25, scheduled Fixed Hybrid, Paper 1–style query-only Ridge, Frozen contextual, cumulative LinUCB, Discounted LinUCB and the proposed delayed-feedback controller. The same hard limits apply to direct and matched-probe policies. Cumulative LinUCB defaults to the same pricing envelope as the proposed controller, isolating the discount factor in that pair. Set `cost_envelope=False` for a plain unpriced run. Discounted LinUCB defaults to no soft pricing. Frozen contextual uses the same priors and envelope with no online updates or action exploration. A gate can make fewer actions available, and a policy may never select a particular feasible strategy. No usage quota forces action selection.

The online policy receives transformed query/probe features, the admission menu, aggregate block state, lagged backend service and a seeded exploration draw. It receives no benchmark record, answer, reference support, current hidden simulated cost or alternative action output. The controlled initializer fits only on a separate official training pool. Online updates only ingest matured, at-most-once receipts bound to the corresponding actual action and decision-time vector.

The smoke was a wiring and resource check. It did not tune hyperparameters, test a final policy, or estimate adaptation effects. [Integration results](training-only-integration-results.md)
