# Frozen-program sensor holdout verification

2026-10-06. Freeze this continuation before extracting or scoring the official
UCI HAR test signals/labels. Development results have already been observed.
This is prospective verification on unused participants within the same
selected dataset, not an independent task or a preregistered generation study.

## Question and unchanged decisions

Do the observed method-material benefits and C-minus-M losses persist for the
entire saved program batch on the unused official test participants?

- Retain all 40 original request slots, including eight initial slots and ten
  non-executable outcomes. Never repair, retry, regenerate or select a program.
- Train each executable program on the identical 558 native development
  training windows and labels, with the original ExtraTrees settings/seed.
- Before accepting a holdout prediction, require exact equality with its
  saved 460-window development-query prediction. A mismatch is a verification
  failure, not permission to adjust code, training, features or parameters.
- Evaluate all 2947 official test windows, without subsampling or selection.
  Participants are disjoint from all development train/validation/query sets.
- Each agent program retains its original native/rotated regime. Rotations
  use seed 611301 and the unchanged proper-rotation generator: a matrix per
  window, constant through time and shared by the three xyz groups.
- Retain the four fixed reference representations, each fitted once and
  scored in both regimes. They are context, not textual-prior effects.
- Planned computation: zero model requests, at most 30 agent fits plus four
  reference fits, one attempt per fit, CPU/wall limits 90/120 seconds and one
  thread. Original failed programs stay unavailable without another execution.
- Worker inputs include training labels, development query signals and
  holdout signals, but no development-query or holdout labels. All predictions
  and terminal states precede holdout scoring. The original AST restriction
  and resource limits remain; this is not an OS security sandbox.

## Endpoints and disclosure

Primary endpoint: macro F1 pooled over all official test windows, with labels
1--6 and equal class weights. Compute M-N, M-B, C-M and C-N for each original
model/regime/draw, showing complete/planned pairs and arithmetic means over
complete draws only. Initial outputs receive endpoints but are not revision
controls. Never impute a failed program's F1, and never merge datasets/draws
into a population efficacy estimate.

Secondary descriptive diagnostics: per-participant F1 contrasts and their
wins/ties/losses (tolerance 1e-12), and participant-equal mean differences.
Participants share fitted programs; windows overlap in time. No window-level
significance test, task-level confidence interval or causal feature attribution
is permitted. Preserve reversals as well as improvements and delivery failures.

Freeze hashes of this protocol, the new evaluator, the original frozen sources,
archive, inputs, saved analysis, audit, all program snapshots and original
predictions before extraction. Preserve separate prediction/analysis files.
Audit scores, participant separation, rotation, unchanged-program hashes,
development prediction identity and complete-pair accounting without refitting.

Even consistent holdout gains cannot establish efficacy across scientific
families, a novel invariant representation, causal content components, a
reliable C format, cost savings, or autonomous EGAB gains.
