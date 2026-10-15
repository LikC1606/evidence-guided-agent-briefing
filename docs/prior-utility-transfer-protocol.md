# Descriptor utility evidence on unseen compositions

2026-10-06, v0.1. Freeze the design before new feature extraction or fits,
and all 32 payloads before requests. Keep previous cohorts unchanged.

## Question and scope

Does prior source-validation evidence improve an agent's choice to include a
scientific descriptor block, compared with a valid API recipe alone? This
separates method selection from implementation: the harness, not the agent,
executes both prevalidated alternatives. It tests a bounded decision component,
not autonomous code repair or EGAB efficacy.

The two pipelines and their blocks are selected from the preceding inspected
development results. Their source outcomes are known. The new composition
cohort tests transfer of that selected evidence, not discovery of a universal
descriptor rule or a new independent dataset.

## Source materials and alternatives

Reuse the exact fallback R draw 0 and neighbor R draw 0 programs from
`prior_diagnosis_recipe_raw`. These implement 165 columns (132 composition,
33 structural) and 152 columns (149 other, three neighbor), respectively.

The choices are include or omit the designated block. Include uses the saved
supported implementation. Omit explicitly sets only that block to zero at
matched width; it executes no broken API and changes no other columns. This
is a block-mask intervention, not literally removing columns or repairing a
hidden failure. Feature-subsampling interactions remain part of the pipeline.

Source validation comes from the original 1,500/256 composition-disjoint
RF200 task, with seed 42, max_features 0.5 and min_samples_leaf 2:

- Composition: include MAE 0.09762444063044891; matched-width omit
  0.14035295583828064, from the frozen constructor/alignment intervention.
- Neighbor: include MAE 0.08838842531343799; matched-width omit
  0.08700019892214728, from the frozen free-position experiment.

These are accurate measurements on a different source population, not
established recommendations for the target. The evidence report explicitly
states one source split, 256 validation records and no transfer guarantee.
No source final-test metric enters any payload. The API material is the exact
previously frozen supported-example block, shared verbatim across pipelines.
It states valid operations, not an empirical benefit guarantee.

## New cohort and fixed fits

Read the same Matbench log K_VRH archive. Exclude every reduced-composition
group assigned to train, public or final in the prior 2,268-row cohort.
Deduplicate cleaned structures and sort eligible groups by SHA256 of
`prior-utility-transfer-20261006:<composition key>`. Assign whole groups to
train/public/final up to exact capacities 1,500/256/512, skipping a group
when it cannot fit the remaining capacity. Freeze source indices and groups
before extraction. Assert no group or source-index overlap with the old cohort
and no group overlap within the new split. Prototype overlap is not excluded.

Generate the two complete matrices once using the saved programs and the
existing one-CPU feature worker. It also fits the include predictor at seed
42, without scoring query labels. Then fit matched-width omit at seed 42
and both alternatives at seeds 73 and 101: twelve total fixed RF200 fits.
Keep all learned-regressor parameters equal except the declared random seed.
Imputation is fitted only on the 1,500 new training rows. All query predictions
are saved, but neither new public nor new final metrics are calculated until
the 32 decisions have been recorded. No fit or pipeline is selected by a new
score. No further fit or hyperparameter search is authorized by this protocol.

Seed 42 is the primary endpoint. Seeds 73 and 101 are preregistered model-seed
sensitivity checks on the same split, not independent datasets, tasks or agent
generations. All agent choices are evaluated on all three fixed seeds.

## Arms and requests

Two pipeline decisions x four arms x four unseeded draws = 32 calls:

- N: no optional material.
- R: the exact supported API recipe.
- E: the source-validation report for this block.
- RE: the exact R and E materials together.

All arms share the task, descriptor descriptions, fixed pipeline and the
include/omit action space. No current cohort feedback is supplied. Both
options are explicitly available and implemented, so R does not unlock an
action. Draws 0/2 label include A and omit B; draws 1/3 reverse these labels,
shared across arms. Return exactly `{"choice":"A"}` or `{"choice":"B"}`.
Strict parse failures are unavailable decisions, not implicit omissions.

Freeze all payloads together and shuffle once with seed 611051. Reuse
http://47.114.62.223/v1, glm-flash, temperature 0.6, max_tokens 8192, the three
disabled-thinking flags, JSON-object formatting, one attempt, 240s timeout and
two request workers. Do not retry unresolved starts or failed cells. If the
first two requests both return service-level failures, stop with thirty unrun;
output-schema failures alone do not trigger this delivery gate.

## Outcomes and comparators

After requests, score all twelve fixed predictors on new public and final
labels. Report every decision, include frequency, strict delivery, primary
chosen MAE and paired E-N, R-N, RE-R and RE-E deltas by block and draw.
Report all three model seeds, including any direction reversal. The repeated
choices often reuse the same predictor and are not independent quality fits.

Compare with always include, always omit and a deterministic rule that picks
the smaller source-validation MAE. This rule has the same source evidence as
E and makes no model call. E cannot establish value of an LLM selector merely
by matching that rule. A current-public minimum comparator may be calculated
after requests; it has target feedback absent from every agent arm and must
remain a separate comparator, not an agent baseline with matched information.

No significance tests, pooled task-performance claims, mediation or universal
material-benefit claims. Check source/payload/prediction hashes, exact masks,
split provenance and completion accounting in the result audit.

Artifacts: `paper/analysis/results/prior_utility_transfer_raw/`.
Runner: `paper/analysis/run_prior_utility_transfer.py`.
