# Task-exclusive information deficit protocol

## Question

Does a prior containing a task-exclusive rule improve an implemented scientific
calculation when the task names the estimand and input schema but omits the
mapping from an opaque protocol code to the required convention? Which form is
useful: a declarative rule, a rule with applicability boundaries, or neither?
Can an equally plausible but wrong rule harm performance relative to no prior?

This is an information-value experiment. It is not a benchmark of general
scientific ability and does not claim that the synthetic protocol codes model
real institutional knowledge.

## Frozen design

- Six authored task families: weighted spread, importance expectation, grouped
  standard error, competing-risk summary, missing-value mean, and grouped
  average.
- Each task has two opaque protocol codes (`A` and `B`) and one correct mapping
  from each code to an estimand convention. The task gives the data schema and
  scientific target but omits this mapping. Every family is instantiated under
  two counterbalanced codebooks: the same input records are scored once with
  the original mapping and once with A/B exchanged. This blocks fixed data
  features from predicting the label and makes the mapping a task fact.
- Five first-candidate arms: `none`, `fact` (the correct mapping), `boundary`
  (the correct mapping plus applicability and fallback language), `topical`
  (true same-domain implementation advice that does not resolve the mapping),
  and `wrong` (a plausible inverse mapping).
- Two models, one request for each of two codebooks per task-arm cell, and eight
  hidden inputs per family-codebook instance (four paired datasets, each shown
  with both labels). The frozen runner includes 24 no-material calibration calls
  and 120 main material calls, 144 calls total. Material character, byte, and
  whitespace-word counts are recorded; lengths are not matched.
- Temperature 0.6, maximum 4096 completion tokens, two transport attempts, no
  content-based resampling, no API model seed, one worker, and a fixed schedule
  seed. Every returned function is executed in a standard-library-only child.

## Identification logic

The opaque code prevents the model from deriving the convention from the
label. Paired hidden inputs reuse the same records under both labels, so a
generic formula or a data-to-label shortcut cannot pass by matching one public
example. The primary contrast is
`fact - topical`, with `fact - none` and `boundary - fact` as secondary
contrasts. The `wrong - none` contrast is a harm check.

The evaluator stores reference values only in the frozen manifest and never
places them in the initial prompt. Public inputs are also supplied without
expected outputs. All hidden expected values remain in the host evaluator.
Passing requires a finite scalar on every hidden input; malformed code,
missing dependencies, and partial correctness remain failures in the full
denominator.

## Limits and falsifiers

- A fact arm winning against topical material would support a local information
  supplementation result, not a general EGAB capability claim.
- A fact arm tied with topical or no material leaves this information deficit
  unrescued, even if the material is semantically correct.
- A wrong arm below no material supports a harmful-prior risk in this task
  construction; it does not estimate a general anchoring effect.
- A boundary arm exceeding fact would be compatible with operational
  conditionalization, but the two arms differ in more than one sentence and
  cannot isolate a single field. All scored inputs are in-scope A/B values, so
  this run does not measure out-of-scope rejection.
- One request per model-family-material-codebook cell and six authored families
  are descriptive. No significance, population effect, or model-general claim
  is planned.
- The prior directly states the missing rule. This intentionally tests whether
  explicit task knowledge can be used; it does not test retrieval quality,
  provenance, or long-horizon autonomous research.

## Artifacts

`paper/analysis/hidden_prior_tasks.json` freezes task rules and materials.
`hidden_prior_evaluator.py` contains the host-only reference and execution
evaluator. `run_hidden_prior.py` freezes, runs, and aggregates the cohort.
Raw calls are written to a new `paper/analysis/results/hidden_prior_raw/`
directory and are never pooled with earlier experiments.
