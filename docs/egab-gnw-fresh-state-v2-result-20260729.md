# Fresh GNW Sampled-State V2 Result

Status: `development_gate_passed_after_audit_erratum`

## Result

All `12/12` DeepScientist cells completed with no invalid candidate or terminal
failure. The preregistered natural-stratum weighted Literature-minus-Uniform
round-1 system utility difference was `+0.016667` AUPRC.

| Stratum | Pairs | Mean Literature - Uniform utility |
|---|---:|---:|
| Shared true | 3 | `+0.001707` |
| Literature-only true | 2 | `+0.037378` |
| Shared false | 1 | `0.000000` |

The two causally informative discordant pairs were individually `+0.037974`
and `+0.036782`. Shared-state pairs stayed near zero, which supports the
intended mechanism: the probability helps when it changes the sampled startup
belief, not merely because the arm is named Literature.

## Audit Erratum

The frozen analyzer initially failed only the trace-audit gate. It passed the
sampled-state card to a validator whose prior argument accepts the original
predictive-prior card. The runtime had validated every proposal with the
original card and used the sampled-state card separately for state and evidence
conditioning.

The original analyzer output was preserved as
`DEEPSCIENTIST_STATE_V2_ANALYSIS_FROZEN.json`. A narrow erratum reran the same
validator with the runtime's original prior argument. All `12/12` traces passed.
No metric, pair, stratum, endpoint, or threshold was recomputed or changed.

## Interpretation

This is the clearest current evidence that a literature-derived probability can
improve an open scientific agent through a Bayesian startup state without a
fixed candidate set. It is still development evidence: V2 was designed after
the public V1 negative result, and the audit correction was identified after V2
public outcomes. Independent replication must be frozen before new outcomes;
hidden evaluation remains blocked.

