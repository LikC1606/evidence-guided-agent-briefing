# EGAB Open-Proposal Smoke Audit

## Decision

- Exclude the complete `experiment_deepscientist_v4` block. It stopped on an
  agent process failure and the frozen no-retry rule forbids resumption.
- Do not use any v4 partial metric as paper evidence.
- Treat `experiment_deepscientist_v5_twostage_smoke` as uncounted engineering
  evidence only. Hidden batches were not evaluated.

## Revised Round

1. `open-proposal` receives the task, public context, public round history, and
   the arm-specific task-start evidence/prior. It writes one hypothesis directly
   from an unenumerated action space and cannot edit `method.py`.
2. The controller validates the proposal and freezes its SHA-256.
3. The controller removes proposal-only evidence and prior files.
4. `frozen-hypothesis-execution` receives the frozen hypothesis and task context.
   It may implement the hypothesis but cannot replace or rewrite it.
5. The controller alone validates and promotes the implementation.

Both stages use `gpt-5.6-terra`, medium reasoning, the same timeout, and the same
two-call budget in every arm. DeepScientist uses the local Codex runner. The
proposal stage uses the small `egab-open-proposal` skill instead of the stock
`idea` skill because stock `idea` explicitly constructs and ranks a finite slate.

## Paired Smoke

Task: Gas Sensor Array Drift, public future domain only. Replicate: `9101`.
Round count: `1`. Counted: `false`.

| Arm | Freely generated hypothesis | Public balanced accuracy | Audit |
|---|---|---:|---|
| Native | Per-domain empirical quantile transport | 0.6277729 | proposal and execution both clean |
| Literature Prior | Regularized per-domain CORAL covariance alignment | 0.6947967 | proposal and execution both clean |

The task-start prior changed hypothesis generation rather than ranking a shared
candidate list. The paired public delta is `+0.0670238` for Literature Prior, but
one uncounted replicate is not a paper result.

## Remaining Limit

The proposal support is now formally unenumerated, but this benchmark naturally
concentrates useful hypotheses around domain-adaptation mechanisms. A formal
claim that EGAB broadens or improves search still requires randomized paired
replicates and mechanism-family diversity analysis across more than one task.
