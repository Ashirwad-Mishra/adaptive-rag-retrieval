# Confidential · Minimal decisive examples

| Claim or scope | Status and witness |
|---|---|
| One-term interval can include both geometric endpoints without a tie rule | **Refuted.** For (tf,len)=(2,10) and (1,1), k₁=1.5,b=.75, scores are tied at A=24. Highest scores just on the appropriate side can yield candidate 1, but lower ID 0 takes precedence at equality. Retained public membership/order must use an open endpoint or a matching tie proof. |
| Three-bit script demonstrates unchanged ordered union | **Refuted as an inference.** We constructed explicit positive-length filler counts and recovered 1,0,1 for the supplied public reference. The designated row was not the old public winner in this tiny fixture. No private contenders were scored. The asymptotic corrected proof and the finite public predicate have different scope. |
| Individually optimum-preserving freezes compose without an incumbent guard | **Refuted.** Feasible feature sets {a}, {b}, {a,b} score 10,10,8. Either feature can individually be required with no loss, yet requiring both loses 2. B1's common incumbent and absolute loss threshold does not allow both fixes under ε=0 here. |
| C++ duplicate replacement through append | **Refuted.** Base 0, exception (row 0,300), then append (row 0,400). Current OR patch marks [300,300] as a match. A valid base zero in a distinct row is not itself ambiguous when live exception row IDs are unique and coherent. |
| C++ append on a former base row | **Refuted.** Base code 5 plus appended replacement 300 still matches [5,5]. The patch only clears exception-row bits if the range includes placeholder zero. |
| P5-B2 timed remove/insert is a correct replacement | **Refuted.** Start rows [20,10], replace row 0 with 30 then 31. Using the already-final predecoded value 31 in both timed removals yields sorted [10,20,30,31] instead of [10,31]. |
| P5-B3 endpoint arithmetic holds beyond tested ranges | **Refuted.** INT32_MIN−1 and INT32_MAX+1 do not fit signed 32 bits. Static arithmetic proof. The original C++ was not executed with overflow. |
| P5-B2 SMT obligation 1 finds a plateau in its given window | **Refuted.** Exactly represented consecutive integers multiplied by binary64(0.3) are separated by >.25 before rounding in a spacing-.25 binade. The first scenario's accumulated assertions also prevent the otherwise satisfiable isolated scenario 3. |
| A3 depends only on expected flips | **Refuted.** A common Bernoulli event flips all 100 guards with probability .01. Expected flips is one, but survival is .99. With m guards and common probability 1/m, survival tends to one. |
| Identical guard path proves output identical | **Refuted.** Both inputs x=1 and x=2 take x>0, but a returned value 3x differs. Discrete output is not automatically invariant either. |

[Minimal standard-library script](verify_small.py) · [Raw checks](verification-results.json). The seeded repair checks validated 288 finite constrained instances, including 38 with multiple freezes. The retained script also verifies the tiny public-only construction, nearest-even products, and modelled update semantics. Nothing here is a production benchmark or a solver run.
