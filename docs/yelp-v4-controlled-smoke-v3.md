# Yelp v4 Controlled Development Smoke v3

## Scope

This CPU-only development smoke test repeats the v2 two-round design after
adding an arm-invariant controlled-proposal contract. It tests whether requiring
an explicit rival and one AST-identifiable route produces usable EGAB process
measurements. It is not a confirmatory result, an official Yelp score, or
evidence of generalization.

## Frozen Design

- Use the unchanged `yelp-review-full-hardened-v4` partition with rank offsets
  `train=52500` and `test=30000`.
- Run one incomplete arm-order block in the fixed order `NATIVE`, `FREE_TEXT`,
  `STRUCTURED_PRIOR`.
- Run two candidate rounds per arm, for six proposals total.
- Require every proposal to state a rival and select exactly one of
  `nb_log_count_ratio`, `classifier`, `character_channel`, or `word_vectorizer`.
- Reject a proposal before training unless its code maps to the declared single
  route under the frozen AST annotator.
- Use `gpt-5.6-sol` at medium reasoning effort, four CPU threads, and a
  180-second candidate timeout.
- Keep a candidate only when public calibration top-1 accuracy strictly
  improves over the active candidate.
- Do not read either confirmation sample or the sealed 5,000-row endpoint.

Only public calibration trajectories and process diagnostics may be reported.
Any arm difference is descriptive because there is one unbalanced,
non-seeded trajectory per condition.
