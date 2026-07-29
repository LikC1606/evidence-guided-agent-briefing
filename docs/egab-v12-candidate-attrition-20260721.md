# EGAB V12 Candidate Attrition

Date: 2026-07-21

This log preserves every V12 screen before treatment. Rejection gates are not
weakened to obtain a positive result, and failed infrastructure runs are not
counted as task outcomes.

| Candidate | Stage reached | Decision | Reason |
|---|---|---|---|
| AlgoTune standard Kalman filter | Independent admission | Rejected | All three source-robust factors had literature probabilities within 0.1 of 0.5; the main structural factor also overlapped the blind Native first hypothesis. |
| MLGym SATLIB random 3SAT | Independent admission | Rejected | The only non-neutral factors either implied the same broad action, were already stated in the task contract, or were too close to neutral. |
| AlgoTune robust Kalman filter, package v1 | Evidence compilation | Infrastructure failure | Source selection requested nonexistent sparse paths, while Git reported a successful checkout. Only the description was retained under the official source. The evidence compiler then timed out at 900 seconds. No prior or treatment was produced. |
| AlgoTune robust Kalman filter, package v2 | Source selection | Infrastructure failure | The controller requested the nonexistent provider alias `gpt-5.6`; the proxy returned repeated 503 responses and produced no source-selection output. |
| AlgoTune robust Kalman filter, package v3 | Source selection | Infrastructure failure | A clean retry reproduced the same model-alias failure. No source-selection output was produced. |
| AlgoTune robust Kalman filter, package v4 | Source acquisition | Infrastructure failure | Source selection completed under `gpt-5.6-sol`, but classified a raw source-file URL as a Git repository. Acquisition was stopped before evidence compilation. |
| AlgoTune robust Kalman filter, package v5 | Independent admission | Rejected | All three factors were decision-separating, but none met the non-neutral probability gate. The only source-robust factor had `P(true)=0.522981`; generator-level outlier injection did not establish that above-threshold residuals materially control near-optimal outputs. |
| AlgoTune minimum-weight assignment | Independent admission | Rejected | P001 was source-robust, absent from both the task contract and blind Native hypothesis, and decision-separating, but `P(true)=0.584370` remained below the frozen 0.6 gate. The compiler strengthened a source-supported rank-at-most-four invariant into exact rank four, adding avoidable degeneracy uncertainty. |
| AlgoTune PCA | Independent admission | Rejected | All four factors were source-robust and decision-separating. P001 and P002 were absent from the blind Native hypothesis, but their probabilities were `0.5` and `0.556902`. Public sources establish generator formulas, not whether owner sizes cross the relevant scale or whether realized spectra have a cutoff gap. |
| Ecological interaction, clean V12 package | Evidence compilation | Rejected before Native | Two independent public predator-prey papers passed leakage review and supported four decision-separating ecological factors, but all exact-task directional-support scores were zero. Every frozen probability remained `0.5`, yielding zero informative factors and a mandatory prior abstention. |
| C-MAPSS FD004 contextual prior | Independent admission | Rejected | All four factors were source-robust and decision-separating, and P002/P004 were absent from the blind Native hypothesis. Their probabilities were only `0.584531`, `0.542646`, `0.521982`, and `0.567796`, so no factor passed the frozen `0.6` non-neutral gate and no treatment arm was generated. |
| DREAM4 Size100 Multifactorial | Independent admission | Rejected | Three factors were source-robust and decision-separating, but only target-conditioned score scaling passed the `0.6` gate (`P(true)=0.642263`), and it partially overlapped the blind Native target-wise standardized-regression hypothesis. The other probabilities were `0.568107` and `0.547946`. Zero factors were eligible and no treatment arm was generated. |
| Tennessee Eastman trajectory anomaly ranking | Independent admission | Rejected | The frozen PCA baseline left one difficult hidden fault (`AUROC=0.594523`), but only temporal dispersion was both source-robust and non-neutral (`P(true)=0.628367`), and it partially overlapped Native one-step innovation scoring. Nonlinear normal geometry was near-neutral (`0.530562`); measurement noise was non-neutral (`0.664859`) but failed leave-one-source-out robustness (`max shift=0.155422`). Zero factors were eligible and no treatment arm was generated. |

## Corrective Actions

- Sparse repository acquisition now rejects every requested path that does not
  materialize after checkout. The regression test uses a real local Git
  repository and verifies that the source is recorded as
  `implementation_missing`, not `retained`.
- The robust Kalman candidate now names the exact implementation path inside
  the official repository at frozen AlgoTune commit
  `dff9914c10800c7a031c9e8c3d4d1c8cd1b38906`.
- Source normalization rejects raw-content URLs classified as repositories;
  source-selection must use a cloneable repository URL or acquire a raw file as
  a page.
- The timed-out CVXPY webpage was removed from the fresh candidate set as a
  redundant implementation source. The source set retains the frozen official
  implementation and two full scholarly papers.
- The successful query-generation result is frozen as replay input. The next
  clean run therefore needs only source selection and evidence compilation.
- The V12 compiler and admission control surface now uses the provider's actual
  configured GPT-5.6 deployment name, `gpt-5.6-sol`, with `xhigh` reasoning.
- Decision-separating propositions must preserve source logic exactly; bounds,
  existential statements, and generator probabilities cannot be strengthened
  into equalities, universal claims, or realized-instance certainties.
- The Native first-hypothesis runner now copies only its declared visible files
  into a hash-checked snapshot inside the local Codex workspace. This fixes the
  prior behavior in which Codex could be denied access to task files outside
  its sandbox even though their absolute paths appeared in the prompt.

## Current Gate

Robust Kalman is rejected before treatment. Its v5 package is a valid
predicted-null result: the sources identify decision-separating mechanisms, but
do not support a sufficiently non-neutral frozen task-start probability. No
treatment arm was generated.

Across standard Kalman, 3SAT, robust Kalman, minimum-weight assignment, PCA,
clean ecological interaction, C-MAPSS FD004, DREAM4 multifactorial, and
Tennessee Eastman, no task passes the frozen V12 admission gate. The latest tasks show
that conditional novelty and decision separation are achievable; the remaining
failure is activation confidence for the owner evaluation distribution. Further
benchmark search must prioritize exact benchmark families whose public generator
or domain specification has at least two independently accessible full-text
sources supporting non-obvious, decision-separating facts without exposing
hidden outcomes or weakening the frozen gate. Benchmark headroom alone is not a
sufficient selection criterion.
