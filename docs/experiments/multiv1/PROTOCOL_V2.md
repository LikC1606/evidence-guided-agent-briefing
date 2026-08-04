# MULTIV1 Matched-Ablation Protocol V2

This protocol addresses the controller confounds found in the exploratory V1
run. Freeze it before any replacement experiment.

## Arms

- `NO_PRIOR`
- `EVIDENCE_ONLY`
- `UNIFORM_PRIOR`
- `MULTIV1`

The startup artifact is the only allowed difference between arms.

## Locked controls

- Use the same downstream model, system prompt, skill set, task files,
  dependencies, seed handling, timeout, and round budget in every arm.
- Let the same native agent/controller propose routes in every arm.
- Do not hard-code arm-specific feature families, model schedules, ensemble
  weights, or final routes.
- Hide sibling-arm artifacts and outcomes.
- Keep prior probabilities frozen and outcome-blind.
- Run exactly one public evaluation per round.

## MULTIV1 bridge

Before round 1, the treatment agent must create a candidate-use ledger from the
startup portfolio. Group candidates with identical feasible tests. For each
remaining class, record a unique observable implication, one discriminating
route, and a rejection condition. The first route should maximize separation
under the fixed budget, not implement all candidates at once.

Candidate probabilities must never become model, feature, prediction, or
ensemble weights. A merged implementation is eligible only after separate
rounds support complementarity.

## Incumbent rule

Archive every attempted method and raw score. Promote a method only when it
strictly improves MAE under the unchanged evaluator. A worse route remains a
valid negative result but cannot replace the active incumbent. Report both the
raw round-3 score and the final best-so-far score.

## Endpoints

- Primary: mean final best-so-far MAE across matched seeds.
- Secondary: mean best-so-far AUC MAE, time-to-best, valid submission rate,
  route diversity, candidate adoption/rejection, and incumbent regression
  count.
- Diagnostic: fraction of MULTIV1 candidates with a unique feasible test and
  fraction of merged routes supported by prior separate evidence.

Do not make a confirmatory claim from V1 or from V2 unless all matched-control,
isolation, completion, and pre-registration checks pass.
