# Anonymous Matbench Phonons Development Protocol

## Status

This is a mechanism-development pilot, not confirmatory paper evidence. The
full Matbench Phonons dataset was already inspected during owner-side task
screening, so no split from this dataset may be described as unseen or hidden
confirmatory evidence.

## Research question

Can a frozen literature-derived probability over one scientific task property
help AutoResearch discover a better open hypothesis for anonymous
crystal-structure regression than the same property presented with a uniform
probability?

## Task and anonymity

- Data: Matbench v0.1 `matbench_phonons`, 1,265 crystal structures.
- Primary metric: mean absolute error (MAE), lower is better.
- Agent-visible task: predict an anonymous owner-held continuous response from
  species, occupancies, atomic coordinates, and lattice geometry.
- Withheld from every arm: dataset name, target name, application domain, paper
  results, owner diagnostics, and sibling-arm outcomes.
- Open proposal space: the agent may propose any scientific hypothesis and edit
  only `method.py` within the fixed runtime and dependency budget.

Anonymity is part of the experimental intervention: it prevents memorized task
identity from supplying the same domain fact that EGAB is intended to recover
from a local literature store. It is not claimed to be the original Matbench
interface.

## Frozen prior

The single property is:

> After accounting for crystal geometry, characteristic high-frequency lattice
> vibration scales remain systematically sensitive to the effective atomic-mass
> distribution.

This statement is intentionally representation-level. The agent is not given a
feature formula, exponent, model family, code, or named benchmark target.

The evidence package and prior are frozen before any treatment outcome is run.
No online prior update, candidate list, reranking, utility bridge, or owner
metric is allowed.

## Arms

The primary paired contrast is:

| Arm | Evidence excerpts | Property semantics | Probability |
|---|---|---|---:|
| `UNIFORM_PRIOR` | identical | identical | 0.50 |
| `LITERATURE_PRIOR` | identical | identical | frozen source-derived value |

Thus the only intended intervention is the probability assigned to the same
property. `NATIVE` is retained only as the already-run route-overlap reference,
not as a randomized arm in this first pilot.

## Development execution

- Framework: local AutoResearch driven by local Codex.
- Model: `gpt-5.6-terra`, reasoning effort `medium`.
- Paired replicate labels: `101`, `202`, `303`. The Codex API does not expose
  a model-sampling seed, so these are not described as common random numbers.
- Execution is round-robin with arm order alternated across replicate and round
  to reduce, but not eliminate, temporal service drift.
- Rounds: 3 per arm and seed; the workspace is cumulative within a cell.
- Public split and evaluator are identical across arms and fixed before runs.
- Two staged model calls per round: open proposal, then frozen-hypothesis
  implementation. Neither stage has sibling-arm access.
- Record MAE after every round, valid-submission rate, registered hypothesis,
  prior-use trace, implementation diff, exact prompt hash, and artifact hashes.

## Decision rule

Advance this mechanism to DeepScientist replication only if all are true:

1. Mean final-round MAE is lower for `LITERATURE_PRIOR` than
   `UNIFORM_PRIOR` across the three paired seeds.
2. Literature wins at least two of three paired seeds.
3. Literature final MAE is no worse than the previously screened anonymous
   Native geometry representation on the same development split.
4. At least one successful Literature run implements a mass-sensitive
   representation without having received an implementation recipe.
5. No leakage, evaluator drift, invalid output, or sibling-arm contamination is
   detected.

Failure of any gate closes this task as a development negative. A positive
pilot still requires a different, untouched lattice-vibration dataset for a
confirmatory claim.
