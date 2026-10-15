# Stage 4: fresh-cohort prior-material expansion

Exploratory protocol, frozen locally before any Stage-4 model outcomes. This is
not an external preregistration or a system-efficacy study.

## Cohort and environment

Select 12 tasks per available CPU library (Numpy, Pandas, Scipy, Sklearn), 48
tasks total. Exclude the previous 16-task cohort, the initial eight-task pilot,
and discarded task 118. With selection seed 20261003, shuffle sorted static
candidates per library and accept the first 12 whose reference passes every
local evaluator test. Environment/reference failures use the remaining frozen
shuffled candidate order; record every exclusion and reference check. Never
read model outcomes during selection. Save the dataset hash, dependency
versions, cohort and source hashes, and the complete schedule before running.

DS-1000 perturbation families are identified by `(library,
perturbation_origin_id)`. Tasks within a family are not treated as independent
for uncertainty. The target is this environment-compatible cohort; exclusion
does not imply that excluded tasks are intrinsically invalid.

## Intervention

Use six arms: `base`, `prior`, `mismatched_prior`, `feedback`, `egab`, and
`mismatched_feedback`. Material and feedback form a 3 x 2 design. Matched
material is library-matched practice guidance, not task-specific retrieval.
Wrong-library mapping remains Numpy -> Pandas -> Scipy -> Sklearn -> Numpy.
Both material arms use exactly the same advisory header and instruction to
ignore inapplicable guidance. Neither explicitly labels a brief as matched or
mismatched. Remove Pandas assertions about evaluator internals/deep copies.
The material body and its token length remain different, so the contrast tests
the supplied guidance bundle, not pure relevance at fixed text length.

DeepSeek and GLM-Flash use temperature 0.6, at most three code-generation
rounds, 4096 maximum output tokens per response, and early stopping after all
tests pass. **Never expand the output ceiling.** A length-truncated or empty
successful response is an observed fixed-budget outcome, evaluated normally,
and not a missing API record. Reasoning may consume the output allowance.
Maximum completion allowance is 3 x 4096 returned tokens per task/arm;
unobserved work after transport failures cannot be bounded from client usage.

Allow at most two transport attempts per round, timeout 90 seconds and one
shared API slot. Log every request's finish reason, requested ceiling, observed
usage, elapsed time and response model. Service failures terminate that cell;
do not rerun it based on outcomes. Preserve preceding observed rounds. Log
unknown token use after failed requests; do not present observed tokens as
total monetary cost. No API model seed is supplied or claimed.

Interleave libraries, rotate a seeded arm permutation across tasks, and
alternate model order within task/arm cells. Freeze the 576-cell schedule with
seed 20261004. The seed controls schedule/cohort only. Resume skips every
persisted cell, including service failures, after verifying frozen input hashes.
Feedback includes only the immediately previous code and test failure; no
feedback arms receive independent samples. Retain the best solution and stop
after first full success.

## Analysis fixed before outcomes

Report each model separately. Do not pool Stage 4 with earlier cohorts or
protocols. Primary contrasts are matched vs no material, wrong-library vs no
material, and matched vs wrong-library material without feedback at round 1
and cumulative round 3. The analogous feedback contrasts and difference in
material effect with/without feedback are exploratory secondary quantities.

1. Cumulative success at rounds 1, 2 and 3: earlier full success remains observed
   after early stopping. A transport failure before the requested round, without
   earlier success, is unknown; preceding round-1 results remain available.
2. Report success/observed/unknown counts and full-cohort lower/upper bounds.
   Paired contrasts report wins, losses, ties, paired observed sample, and
   worst-case full-cohort difference bounds; no silent complete-case deletion.
3. On observed paired tasks, report task-weighted paired mean differences and
   a 95% percentile bootstrap interval resampling perturbation families within
   library (10000 draws, seed 20261005). The small-family bootstrap is descriptive,
   not confirmatory evidence. Multiple contrasts are exploratory and unadjusted.
4. Report unconditional observed recoveries, conditional recovery denominators,
   completion-ceiling/empty-output/transport counts, all known request tokens,
   unknown-usage request counts, mean task elapsed time, and tokens per observed
   success. These are resource proxies, not billed monetary costs.
5. Compare adjacent post-failure code using exact and AST-normalized equality.
   For feedback arms this is repetition after evaluator feedback; without
   feedback it is repeated independent sampling. Both are behavior proxies,
   not route annotations, harmful obedience, anchoring or contradiction-to-pivot
   latency. Report denominators and whether repetitions retain error signatures.

## Prior evidence boundaries

Stages 2/3 used different wrapper instructions for matched and mismatched
guidance, silently enlarged output ceilings on empty `length` responses, and
excluded whole trajectories after late failures. Stage 3 is a stochastic rerun,
not a controlled model-seed replication. A GLM complete-case ceiling may reflect
selection; first-shot correctness is not measured route choice. Preserve those
raw records and qualify conclusions. Stage 4 changes these design features and
therefore cannot be pooled as a third identical replicate.
