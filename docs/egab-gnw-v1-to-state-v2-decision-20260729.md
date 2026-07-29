# GNW V1 to V2 Decision

Verdict: `launch_development_experiment`.

V1 ended as a protocol-respecting negative. The two complete Literature minus
Uniform round-1 differences were `+0.008334` and `0`; the third Literature cell
failed its scoped-translation contract. Both probability arms saw the same
strong evidence and usually generated the same ExtraTrees family, so direct
probability exposure did not reliably change the initial search state.

V2 changes only probability delivery. It uses the repository's existing
prior-predictive state sampler with common random numbers, keeping probability
controller-private and the hypothesis space open. This directly tests whether
the literature-derived probability changes the distribution of initial
scientific beliefs and thereby the first generated hypothesis.

Rejected alternatives:

- Re-running V1: no intervention or protocol change would justify a retry.
- Changing the factor, task, or threshold: this would confound delivery repair
  with benchmark selection after seeing the result.
- Starting AutoResearch or hidden evaluation: V1's frozen gate forbids both.
- Adding more rounds: the identified failure is at task start, so one round has
  higher information per unit cost.

Evidence:

- `docs/egab-gnw-fresh-v1-deepscientist-result-20260729.md`
- `D:/My work/egab_runs/gnw_fresh_deepscientist_v1_20260729/DEEPSCIENTIST_ANALYSIS.json`

Next direction: run the six-pair public DeepScientist V2 gate. Advance only if
the frozen gate passes.
