# Observed scientific feature repair: development result

2026-10-06. This follow-up freezes two previously generated feature programs
and tests whether material can repair their observed implementation states.
The result is a registered delivery stop: no revised program is available for
a material-effect comparison. The two frozen seeds and their local quality
remain useful as a boundary on what this experiment established.

## Seeds and controls

The task uses the composition-disjoint 1,500/256/512 split and fixed
RandomForestRegressor harness from the preceding feature-realization cohort.
The worker pins one CPU, enforces Matminer `n_jobs=1`, records feature matrices
and descriptor errors, applies training-only median imputation, and uses 200
trees, `max_features=0.5`, `min_samples_leaf=2`, `random_state=42` and `n_jobs=1`.
Query labels are absent from the worker input.

Two actual DeepSeek-generated programs are mechanically adapted into
`featurize(structures)` by AST extraction and removal of query/regression code.
Their feature logic and fallback behavior are preserved. The fallback seed is
the saved B1 program, which constructs `ElementProperty(features="all")` and
catches errors as zero rows. The working seed is the saved M1 program, which
uses `ElementProperty.from_preset("magpie")` and catches unexpected feature
errors as zero rows.

| Seed | Public MAE | Final MAE | Columns | ElementProperty errors | All-zero columns |
|---|---:|---:|---:|---:|---:|
| B1 fallback | 0.139503 | 0.167590 | 48 | 2,268/2,268 | 16 |
| M1 working | 0.087135 | 0.092219 | 164 | 0/2,268 | 1 |

These are seed diagnostics, not material effects. The final labels were read
only for post-hoc seed scoring.

## Delivery stop

For each seed, frozen revision arms were N (none), C (conceptual advice), A (C
plus supported API examples), V (C plus feature checks), and AV (both additions).
Every arm shared its adapted code, public feedback and feature diagnostics
within a state and draw. Two draws per seed were planned, for 20 requests. All
payloads were frozen together; the first five fallback-state draw-0 cells formed
the registered delivery gate.

The service used `glm-flash`, temperature 0.6, 8,192 maximum tokens,
`thinking: {"type":"disabled"}`, one attempt and a 240-second timeout. All
five gate calls ended with `finish_reason="length"` and returned no complete
code. Each used 8,192 completion tokens and reported 8,192 reasoning tokens
despite the flag. The five calls used 5,603 prompt and 40,960 completion tokens;
summed request duration was 398.606 seconds, not parallel wall time.

The stop leaves 15 calls unrun, including every working-seed state and every
quality contrast. No retry, canary, budget extension, parameter search or model
search was made. This is a delivery result, not evidence that API/check
material is useless or that the scientific task is impossible.

## Constructor intervention

Because no textual revision was delivered, a separate zero-model-call
intervention corrected only B1's constructor from `ElementProperty(...)` to
`ElementProperty.from_preset("magpie")`. The 33 structural columns are exactly
preserved. Two controls retain the same 165-column width: 132 zero composition
columns, and a fixed within-split permutation of the repaired composition rows.
The latter breaks structure/composition alignment while preserving block
marginals. The regressor, seed, imputation, rows and labels are identical.

| Pipeline | Public MAE | Final MAE | Final RMSE |
|---|---:|---:|---:|
| Original B1 fallback, 48 columns | 0.139503 | 0.167590 | 0.245251 |
| Constructor repair | 0.097624 | **0.103548** | **0.172132** |
| Width-matched zero composition | 0.140353 | 0.168225 | 0.246244 |
| Width-matched shuffled composition | 0.146418 | 0.176724 | 0.253151 |

The repair reduces final MAE by 38.21% relative to the original and 38.45%
relative to the width-matched zero control. It wins on 365/512 final records
against both original and zero-composition pipelines. The shuffled control is
worse than repair by 0.073176 MAE and loses on 382/512 records.

This establishes that correct, row-aligned composition features matter in this
selected pipeline. It is an authored program intervention, not a text-prior
effect. Row scrambling changes composition/structure dependence, and the
repair changes width relative to the original; the width control addresses
one but not all implementation differences. It does not identify a particular
elemental property or a general chemistry causal effect.

## Boundary and artifacts

The repair cohort cannot show that API examples or checking instructions cause
an agent to perform this constructor correction. Content, length and service
budget are inseparable, and the seeds were selected after observing failures.
One task and one service limit generalization; exact composition separation
does not establish unseen prototypes or domains. The result does not upgrade
the previous one-state 13.46% agent comparison.

Protocol and runner: `docs/prior-feature-repair-protocol.md` and
`paper/analysis/run_prior_feature_repair.py`.

Records: `paper/analysis/results/prior_feature_repair_raw/`, including
`manifest.json`, `preflight.json`, adapted seeds, `started.jsonl`, `runs.jsonl`,
`screen_stop.json`, `analysis.json` and `completion_audit.json`.

The constructor intervention is separately recorded by
`docs/prior-natural-feature-intervention-protocol.md` and
`paper/analysis/run_prior_natural_feature_intervention.py`, with outputs in
`paper/analysis/results/prior_natural_feature_intervention_raw/`.
