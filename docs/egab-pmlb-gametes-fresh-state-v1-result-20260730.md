# PMLB GAMETES Fresh Sampled-State Result

Status: `public_gate_failed_after_audit_erratum`

## Result

All `12/12` DeepScientist cells completed without an invalid candidate, terminal
failure, or automatic retry. The preregistered natural-stratum weighted
Literature-minus-Uniform public ROC-AUC utility difference was `-0.002566`.

| Stratum | Pairs | Mean Literature - Uniform utility |
|---|---:|---:|
| Shared true | 3 | `0.000000` |
| Literature-only true | 2 | `-0.011289` |
| Shared false | 1 | `0.000000` |

Both causally informative discordant pairs were `-0.011289`. The public gate
therefore failed, and the protocol forbids a selective rerun, AutoResearch
replication, or hidden evaluation for this route.

## Mechanism Diagnosis

The sampled state changed the agent's open proposal as intended. All four
false-state proposals used one-hot additive logistic regression and scored
`0.581094` ROC-AUC. The eight true-state proposals used pairwise categorical
interactions or tree ensembles; their mean candidate ROC-AUC was `0.511204`
with range `[0.463906, 0.568242]`, below the frozen baseline `0.569805`.

The owner-only source record identifies the anonymous target as
`GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1`. The prior state represented only
whether a generic joint-sensitive probe had material headroom over an additive
probe. It did not represent interaction order or another property that
distinguishes a useful first implementation. Pairwise interactions were badly
matched, while the generic tree proposals also failed to realize the relevant
structure in one round.

For this binary sampled-state design, the observed effect follows the simple
identity

`V(q_L) - V(q_U) = (q_L - q_U) [U(pi_true) - U(pi_false)]`.

Here `q_L - q_U = 8/11 - 1/2 = 0.227273`, while the discordant conditional
utility difference was `-0.011289`, giving `-0.002566`. The probability was not
misapplied: it increased the frequency of a state whose induced first action
had negative conditional value. Posterior calibration alone is therefore
insufficient; the latent state must contain decision-relevant information for
the downstream agent.

## Audit Erratum

The frozen analyzer passed the sampled-state card to a trace validator that
accepts the original predictive-prior card. A narrow erratum changed only that
validator input. Corrected trace audits and execution audits both pass for
`12/12` cells, the frozen analysis SHA-256 still matches, and no metric was
recomputed or changed. The corrected audit does not change the negative gate.

## Claim Update

Together with the positive GNW result, this experiment narrows the EGAB claim:
a resource-derived Bayesian startup distribution can help an open agent when
its sampled state is decision-sufficient, but a broad mechanism label can be
neutral or harmful even when it is evidence-backed. The next prospective task
must freeze a small state variable that distinguishes materially different
first actions, while keeping `method.py` open and avoiding candidate menus or
controller reranking.

Sources: [PMLB repository](https://github.com/EpistasisLab/pmlb),
[PMLB paper](https://doi.org/10.1186/s13040-017-0154-4).
