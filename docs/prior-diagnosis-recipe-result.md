# Free-position diagnosis and recipe patches

2026-10-06. This cohort completed 24 frozen GLM requests on three selected
feature-program states. It separates a saved execution diagnosis from a
supported API recipe while allowing edits anywhere in the feature program.
The result is useful for identifying repair modes, but it does not establish a
general prior mechanism.

## States and controls

The states are adapted B1 (composition constructor failure), M0 (neighbor
unpacking failure) and M1 (working Magpie composition features). They reuse the
composition-disjoint 1,500/256/512 split, one-CPU feature harness, training-only
imputation and fixed RF200 regressor. The M0 seed was newly adapted from its
saved program and has public/final MAE 0.087000/0.088721. Its three-input helper
probe confirms a `ValueError: too many values to unpack` and zero neighbor
descriptors before revision.

Four arms are N (none), D (saved diagnostics), R (supported API recipe only),
and DR (both), with two unseeded draws per state. The same code and task are
shared within each state; only optional material differs. The API recipe is the
previously frozen Matminer guidance. The output is a JSON list of exact string
edits; no edit location or constructor is named in the task. The common task
still requires a useful feature matrix and allows a shared MagpieData import.

## Delivery and feature realization

| State | N | D | R | DR |
|---|---:|---:|---:|---:|
| B1 fallback, predictor delivery | 1/2 | 0/2 | 2/2 | 2/2 |
| M0 neighbor, predictor delivery | 2/2 | 1/2 | 2/2 | 1/2 |
| M1 working, predictor delivery | 2/2 | 2/2 | 1/2 | 2/2 |

Overall, 20/24 responses satisfy the permitted patch contract and 18/24 produce
valid predictors. Six responses fail to deliver: two B1 D replies echo the
diagnostic report instead of returning edits; M0 D draw 0 and DR draw 1 fail
exact substring matching; B1 N draw 1 raises a missing `Structure` name; and
M1 R draw 0 returns nonuniform feature rows. R and DR repair B1's constructor
in both draws. D alone fails to deliver either B1 patch. These small selected
cells do not establish a stable delivery-rate advantage.

Free edits also reveal why delivery alone is insufficient. Accepted patches
can add feature columns, make unused computations or preserve a silent
fallback. The runner's isolated-`try` probe reported missing local names for
M0 D draw 1 and N draw 1, but it omitted preceding statements. Those names
are probe artifacts, not candidate runtime failures. A separate complete-helper
trace on three saved structures confirms that D draw 1 restores the neighbor
values and adds four columns (156 total), while N draw 1 retains the original
unpacking error and the seed's exact feature matrix. Primary records and
prediction scores are unchanged; the additional audit corrects interpretation.

## Final prediction quality

Lower MAE is better. These are actual generated programs; unavailable cells
have no imputed quality.

| State | Seed final MAE | Delivered revision MAEs |
|---|---:|---|
| B1 fallback | 0.167590 | N 0.167590; R 0.103548, 0.092662; DR 0.103548, 0.103548 |
| M0 neighbor | 0.088721 | N 0.088721, 0.088721; D 0.089162; R 0.090039, 0.090039; DR 0.090039 |
| M1 working | 0.092219 | N 0.092219, 0.090217; D 0.092219, 0.089553; R 0.090064; DR 0.090064, 0.090064 |

The clearest positive comparison is B1 R-N draw 0: MAE falls from 0.167590
to 0.103548, a reduction of 0.064042 (38.21%). N retains the broken seed
matrix and 2,268 composition errors. R replaces the constructor with the
supported preset, sets one CPU, removes those errors and exactly preserves
all 33 structural columns. Its absolute error is lower on 365/512 final
records and higher on 147. This is one complete quality comparison: N draw 1
is unavailable, and R draw 1 also changes structural features, so its larger
gain cannot be attributed solely to constructor repair.

M0 provides a contrasting, verified repair. R draws 0 and 1 and DR draw 0
retain 152 columns and exactly preserve the first 149 across all 2,268 rows;
only the three previously zero neighbor descriptors change. Complete-helper
traces on three saved structures show no caught exceptions and the restored
distance, coordination and electronegativity-difference values. Both N draws
preserve the seed matrix and its unpacking error. Despite this repair, R-N
MAE rises from 0.088721 to 0.090039: +0.001319, or 1.49%. R draw 0 has
229/512 record-level wins and 283 losses. Both R draws realize the same
matrix and predictor, so they are repeated code outcomes, not independent
quality replications. D draw 1 also repairs the helper, but adds four columns
and scores 0.089162; it does not isolate the three-descriptor restoration.

M1 revisions vary with added structural features. The only complete factorial
is working draw 1, where descriptive diagnosis and recipe main deltas are
-0.000332 and +0.000179 MAE, respectively. Working DR-D ranges from -0.002155
to +0.000511 across draws. Missing predictors, mixed edits and these small
selected cells do not identify a general diagnosis-versus-recipe mechanism.

## What this says about effective prior material

The observed positive case is an API recipe enabling restoration of a useful
composition representation in a selected broken program. The neighbor case
shows a separate limit: even a correctly realized API repair can worsen the
prediction endpoint in this fixed pipeline. Thus identifying a fault and
supplying a valid implementation does not establish that the restored method
benefits the current task. Saved diagnostics alone did not reliably deliver
a valid B1 patch; this does not establish that diagnostics are generally weak.

For EGAB, the testable design implication is to distinguish delivery, method
realization and endpoint utility when selecting prior material. API validity
alone cannot serve as the criterion for useful prior content. This cohort
does not validate a selector or establish general recipe benefit or harm:
it uses one property, three states selected after observing failures, one split
and one forest seed. Material length and content differ, edits can change
multiple features, and record-level wins are not independent task replications.

## Audit and artifacts

All 24 starts/results match frozen payload hashes; no calls remain unrun. The
service used `glm-flash`, the three disabled-thinking flags and JSON-object
formatting. Observed usage totals are 24,912 prompt and 8,430 completion tokens;
summed request duration is 52.985 seconds, not parallel wall time. Exact
canonical feature programs are evaluated once and reused; 16 new evaluations
were fitted beyond the four initial cached programs. No final score selected a
program, and no retry or model search occurred.

Records are in `paper/analysis/results/prior_diagnosis_recipe_raw/`, including
`manifest.json`, `preflight.json`, `started.jsonl`, `runs.jsonl`, generated
programs/features/predictions, `analysis.json`, `completion_audit.json`, the
saved neighbor probe and `realization_and_case_audit.json`. The latter adds
complete-helper traces, full-matrix preservation checks, paired record errors
and the six failure cases with zero additional model calls or forest fits.
Protocol and runner are
`docs/prior-diagnosis-recipe-protocol.md` and
`paper/analysis/run_prior_diagnosis_recipe.py`.
