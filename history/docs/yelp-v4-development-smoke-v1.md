# Yelp v4 Development Smoke v1

## Scope

This is a CPU-only development smoke test on the frozen
`yelp-review-full-hardened-v4` partition. It checks whether the three-arm search
path executes and whether structured EGAB shows enough directional signal to
justify a larger study. It is not a confirmatory result, an official Yelp
score, or evidence of generalization.

## Frozen Design

- Use rank offsets `train=52500` and `test=30000` from the pinned local dataset.
- Run one incomplete arm-order block in the fixed order `NATIVE`, `FREE_TEXT`,
  `STRUCTURED_PRIOR`.
- Run one candidate round per arm, for three proposals total.
- Use `gpt-5.6-sol` at medium reasoning effort, four CPU threads, and a
  180-second candidate timeout.
- Keep a candidate only when public calibration top-1 accuracy strictly
  improves over the shared baseline.
- Do not read either confirmation sample or the sealed 5,000-row endpoint.

Only public calibration trajectories and process diagnostics may be reported.
Any arm difference is descriptive because there is one unbalanced,
non-seeded trajectory per condition.
