# EGAB Held-Out Confirmatory Protocol

## Research Question

Does a frozen, source-grounded probability distribution over latent scientific
properties improve the early trajectory of a persistent research agent without
restricting its open hypothesis space?

## Preconditions

No confirmatory run may start until all of the following pass on uncounted
smoke cells:

- one DeepScientist home and quest are reused across every round of a cell;
- evidence and prior files are mounted only in round 1;
- DeepScientist and AutoResearch receive the same declared public task data;
- public-validation labels are wrapper-owned and absent from model prompts;
- every round prompt is frozen and its hash matches the round manifest;
- the tool audit counts and enforces the public-validation wrapper budget;
- Uniform, Literature, and Permuted agent contexts differ only in probability
  values;
- hidden labels, hidden metrics, sibling arms, and historical trajectories are
  absent from agent context;
- timeout and retry handling are frozen before execution.

## Arms

- `NATIVE`: no external evidence or factor prior.
- `EVIDENCE_ONLY`: exact frozen excerpts without factor probabilities.
- `UNIFORM_PRIOR`: matched factor text with every probability set to 0.5.
- `LITERATURE_PRIOR`: generalized-Bayes probabilities compiled from frozen
  public sources.
- `PERMUTED_PRIOR`: the same factor text and probability multiset with values
  reassigned across factors.

`CORRECT_PRIOR` and `INVERTED_PRIOR` are historical replay names and are not
valid arms for new counted experiments.

## Agent Protocol

Each cell starts from an independent copy of the same baseline and uses one
persistent research quest. Round 1 receives public task observations, frozen
evidence, and the applicable factor probability vector. Later rounds receive
the incumbent and public history but no repeated EGAB context.

Agent context may include training labels and validation inputs, but not
public-validation labels. The labels are accessible only through the bounded
validation wrapper, and every wrapper invocation is audited.

The agent generates hypotheses freely. It is instructed that factor
probabilities describe latent task states rather than experiment value. It must
consider public diagnostics, expected utility, falsifiability, and cost. The
controller never creates a candidate set or selects a route for the agent.

## Fixed Budget

- Downstream model: `gpt-5.4`, reasoning effort `medium`.
- Prior compiler and experiment controller: `gpt-5.6`, reasoning effort
  `xhigh`.
- Three rounds per cell.
- One downstream research invocation per round.
- At most two audited public-validation wrapper calls per round.
- Hidden evaluation once after public promotion or incumbent restoration.
- No automatic retry is allowed inside a counted cell. A timeout remains a
  visible infrastructure failure, while matrix orchestration continues the
  other frozen cells instead of stopping the whole experiment.

Model tokens and wall time are reported outcomes, because equal invocation
counts do not imply equal realized compute.

## Metrics

For a lower-is-better endpoint metric `M`, define:

`I_r = (M_baseline - M_r) / M_baseline`.

Primary outcomes:

1. Endpoint improvement `I_3`.
2. Area under the best-so-far improvement curve over rounds 0-3.

Secondary outcomes:

- win rate and rounds to first improvement;
- public-hidden rank agreement and hidden-worse promotions;
- invalid-run and infrastructure-failure rates;
- token use and wall time;
- evidence use, factor use, and prior rejection;
- route-family diversity.

## Confirmatory Contrasts

The system contrast is `LITERATURE_PRIOR - EVIDENCE_ONLY`. The probability
contrasts are `LITERATURE_PRIOR - UNIFORM_PRIOR` and
`LITERATURE_PRIOR - PERMUTED_PRIOR`. `EVIDENCE_ONLY - NATIVE` measures the
evidence layer.

Do not treat arbitrary replicate labels as paired random seeds unless the
downstream model actually supports and receives common random numbers. Without
that support, analyze trajectories as independent replicates and stratify by
task and framework.

## Claim Gate

The paper may claim a useful literature prior only if:

- Literature improves both endpoint and best-so-far AUC over Evidence Only;
- Literature is positive on at least two held-out tasks;
- the result is not explained by invalid runs, compute imbalance, or public-
  hidden selection failures;
- traces show that evidence or state beliefs changed generated hypotheses.

The paper may claim probability specificity only if Literature also exceeds
both Uniform and Permuted. The word calibrated requires a separate property-
level Brier score or log-loss evaluation against known latent truth.

## Stopping Rule

Run every frozen counted cell unless an infrastructure failure makes the
protocol impossible. Do not replace tasks or probabilities after observing arm
outcomes. Failed, partial, null, and negative cells remain visible.
