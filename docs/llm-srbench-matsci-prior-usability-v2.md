# MatSci Prior Usability Gate v2

## Question

Can the task-start data visible to the research agent predict the hidden MatSci
property better than the marginal literature-calibrated prior alone?

## Gate

- Hidden property: affine strain-temperature interaction has official OOD NMSE
  above `0.05`.
- Visible proxy: replay the frozen `seed=1606` task-start sampling, use only the
  resulting 384 visible rows, and compare affine interaction against generic
  quadratic and cubic response surfaces on epsilon-ordered support-edge
  validation.
- Proxy-positive rule: best non-affine improvement exceeds `0.25` log10 NMSE.
- Admission rule: proxy-conditioned Beta-Bernoulli prediction must improve
  leave-one-task-out mean log loss over the marginal Beta-Bernoulli prior.

The equation and hypothesis spaces remain open. The proxy is a diagnostic, not
a candidate equation or route list.

## Result

| Quantity | Value |
|---|---:|
| Calibration tasks | 12 |
| TP / FP / TN / FN | 8 / 1 / 1 / 2 |
| Marginal LOO log loss | 0.530604 |
| Proxy-conditioned LOO log loss | 0.571694 |
| Improvement | -0.041090 |
| Decision | `abstain` |

The visible proxy worsens held-out prediction. EGAB therefore does not expose
this prior to DeepScientist or AutoResearch and does not generate a
`LITERATURE_PRIOR` arm. The nine remaining MatSci confirmatory tasks stay
sealed.

## Provenance

- Frozen split: `docs/llm-srbench-fresh-domain-split-v1.json`
- Dataset SHA256:
  `28280168829ab788ee730d6843595140388af6ef826bbccbd18bb3e8fae42f94`
- Full local audit:
  `D:/My work/egab_runs/matsci_prior_usability_gate_v2_20260806/calibration.json`
- Audit SHA256:
  `29d9ecbb062e7d18e3393d312b9d98eca989220022ca42f17937be49daeac12b`
