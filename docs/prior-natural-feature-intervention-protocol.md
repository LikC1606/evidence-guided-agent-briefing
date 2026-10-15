# Constructor repair with feature-width and alignment controls

2026-10-06, v0.1. Freeze before any new feature generation or forest fits.

After five pre-registered GLM revisions all truncate, this separate zero-model-
call intervention asks whether correcting the observed B1 composition API
restores prediction information. It does not test transfer through agent text.
Selection follows previous program audits and known development scores; this
is a targeted diagnosis, not independent task validation.

Use the exact adapted fallback seed, its saved 48-column matrix/predictions,
the composition-disjoint 1,500/256/512 split, and full fixed RF200 parameters
from `prior_feature_repair_raw`. Generate one corrected program by replacing
only the ElementProperty constructor assignment with
`ElementProperty.from_preset("magpie")`. Keep its zero fallback, 33 structural
columns and other numerical processing unchanged. This supplies 132 composition
columns, for 165 total. Check the structural block is exactly equal to the
original saved block, including row order, and the composition block is finite.

Freeze four pipelines:

1. Original fallback: reuse saved predictions, without refitting.
2. Constructor repair: correctly aligned Magpie columns and original structure.
3. Width-matched zero composition: 132 zeros and original structural columns.
4. Width-matched shuffled composition: repaired composition rows independently
   permuted within training, public and final subsets with one frozen seed;
   original structural rows retain their ordering.

Fit only the last three with identical full regressor parameters, seed,
training-only imputation and one-CPU affinity. Save raw matrices, permutations
and prediction hashes before scoring final labels. Do not choose permutations,
parameters or additional interventions based on quality. No model requests,
service retries, source acquisition or changes to earlier records.

The same-width zero control addresses column-count changes as an explanation;
the shuffled control preserves composition-block marginals and width while
breaking record-specific alignment. It uses no target labels, but is an authored
negative control, not a realistic prior document. Row scrambling can alter
composition/structure dependence and label relations jointly. RF interactions
remain; the experiment does not identify a particular elemental property,
pure chemistry causality, mediation or generalization across tasks.

Artifacts: `paper/analysis/results/prior_natural_feature_intervention_raw/`.
Runner: `paper/analysis/run_prior_natural_feature_intervention.py`.
