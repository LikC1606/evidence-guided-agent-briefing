# Fresh GNW DeepScientist Result

Status: `public_gate_failed`

## Result

The frozen DeepScientist public gate did not pass. AutoResearch and hidden
evaluation were not run.

| Replicate | Uniform round 1 | Literature round 1 | Literature - Uniform | Outcome |
|---:|---:|---:|---:|---|
| 1 | 0.158857 | 0.167191 | +0.008334 | Literature win |
| 2 | 0.167647 | 0.167647 | +0.000000 | Tie |
| 3 | 0.167647 | invalid | invalid | Literature proposal failure |

The preregistered three-pair mean is unavailable because replicate 3 produced
no Literature candidate. No value was imputed. Across the two complete pairs,
the descriptive mean round-1 difference was `+0.004167` AUPRC and the
descriptive mean normalized three-round best-so-far area difference was
`+0.004751`. These observed-only summaries do not replace the frozen endpoint.

## Gate Audit

- Mean round-1 Literature minus Uniform AUPRC at least `0.02`: failed.
- Literature wins at least two of three replicates: failed (`1` win, `1` tie,
  `1` invalid).
- All candidates and evidence-use traces valid: failed.
- At least two valid Literature round-1 hypotheses use or modify the factor:
  passed (`2`).
- Every factor-using hypothesis passes exact source/task mapping review:
  failed.
- Frozen public execution integrity: passed.

Five evaluated candidates were invalid across the nine completed cells. The
replicate 3 Literature proposal was a sixth invalid artifact and terminated the
replicate before implementation. Evidence-only and Native cells scheduled
after that failure were not run.

## Terminal Failure

Replicate 3 Literature preserved the source numbers but recorded
`prior_decision=used` for `P_nonlinear_directed_response`. The frozen contract
requires a mechanism factor transferred from non-target Size10 references to
the Size100 task to be explicitly `modified` or `rejected`. The runner therefore
stopped with `fatal_no_automatic_retry`; the trace was not edited and the cell
was not retried.

## Interpretation

The retrieved nonlinear target-conditional evidence was strong enough that
both Uniform and Literature usually selected ExtraTrees. The literature
probability changed one replicate's estimator settings and yielded a small
positive difference, but another replicate generated the same estimator and
tied. The probability intervention therefore did not produce a robust early
search advantage under this protocol. Runtime and implementation failures also
show that agent reliability remains a binding part of the complete-system
claim.

The result is a protocol-respecting negative. It does not justify changing the
task, prior, threshold, or failed trace after observing outcomes. No hidden case
was generated, inspected, or scored.
