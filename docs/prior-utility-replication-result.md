# Historical utility is a measurement, not a stable recommendation

2026-10-06. Two additional frozen composition populations, 24 new RF200 fits,
zero model calls. All predictors completed. The previously observed roughly
1% neighbor-omission benefit does not remain directionally stable. Composition
inclusion remains useful, but the preceding no-evidence agents already chose
it. This qualifies the selection claim rather than demonstrates new EGAB efficacy.

## Information and population boundaries

Existing evidence-equipped agent choices exactly equal the lower-historical-MAE
rule: include 132 composition columns and omit three neighbor columns. We test
that rule before making more calls. Both alternatives use validated programs,
matched width, unchanged other columns, train-only imputation, and fixed RF200.

C2 and C3 each contain 1,500/256/512 train/public/final rows. All composition
groups and indices are disjoint from each other, the original repair cohort,
and first transfer cohort C1. Exclusions leave 6,451 eligible structures.
Train/public/final group counts are 1,301/236/450 for C2 and 1,303/230/453
for C3. Protocol and both assignments precede fitting; all 24 predictions
precede scoring new validation or final labels. C1 is reused retrospectively.
This remains one property dataset and two previously selected programs.

## Primary comparison

Seed 42 is primary. Positive omit-minus-include favors inclusion. Intervals
resample final composition groups 2,000 times, retaining all rows within a
sampled group and conditioning on these fixed fitted models.

| Cohort | Block | Include MAE | Omit MAE | Omit minus include | Conditional 95% interval |
|---|---|---:|---:|---:|---|
| C1 | Composition | 0.111647 | 0.154107 | +0.042460 | [+0.029789, +0.055741] |
| C1 | Neighbor | 0.099366 | 0.098406 | -0.000959 | [-0.002980, +0.000759] |
| C2 | Composition | 0.098400 | 0.145255 | +0.046855 | [+0.036316, +0.057897] |
| C2 | Neighbor | 0.085939 | 0.087108 | +0.001169 | [-0.000262, +0.002624] |
| C3 | Composition | 0.097518 | 0.145946 | +0.048427 | [+0.038229, +0.058430] |
| C3 | Neighbor | 0.085945 | 0.085556 | -0.000389 | [-0.001792, +0.000986] |

Following historical neighbor omission increases C2 primary final MAE 1.36%
relative to inclusion, while reducing C3 MAE 0.45%. Even C1's 0.97% reduction
has an interval spanning zero. This does not prove zero effect; the available
evidence cannot support a stable directional recommendation for this block.
Composition's useful pipeline is not an incremental prior gain: every
preceding N/R/E/RE agent already includes that block.

## All seeds and validation choices

Public choice uses the lower current validation MAE, with target feedback
unavailable to the original historical-evidence arms. It is not an
equal-information agent baseline. Every comparison is retained below.

| Cohort | Block | Seed | Final omit minus include | Conditional 95% interval | Public choice |
|---|---|---:|---:|---|---|
| C1 | Composition | 42 | +0.042460 | [+0.029789, +0.055741] | Include |
| C1 | Composition | 73 | +0.044471 | [+0.032106, +0.057403] | Include |
| C1 | Composition | 101 | +0.043236 | [+0.030995, +0.056887] | Include |
| C1 | Neighbor | 42 | -0.000959 | [-0.002980, +0.000759] | Omit |
| C1 | Neighbor | 73 | -0.001056 | [-0.002525, +0.000506] | Omit |
| C1 | Neighbor | 101 | -0.000725 | [-0.002418, +0.000818] | Omit |
| C2 | Composition | 42 | +0.046855 | [+0.036316, +0.057897] | Include |
| C2 | Composition | 73 | +0.045686 | [+0.035265, +0.056182] | Include |
| C2 | Composition | 101 | +0.046007 | [+0.035162, +0.056926] | Include |
| C2 | Neighbor | 42 | +0.001169 | [-0.000262, +0.002624] | Include |
| C2 | Neighbor | 73 | +0.001740 | [+0.000047, +0.003460] | Include |
| C2 | Neighbor | 101 | -0.000401 | [-0.001798, +0.000942] | Include |
| C3 | Composition | 42 | +0.048427 | [+0.038229, +0.058430] | Include |
| C3 | Composition | 73 | +0.048957 | [+0.039044, +0.059207] | Include |
| C3 | Composition | 101 | +0.049066 | [+0.038555, +0.059449] | Include |
| C3 | Neighbor | 42 | -0.000389 | [-0.001792, +0.000986] | Include |
| C3 | Neighbor | 73 | +0.000932 | [-0.000488, +0.002401] | Include |
| C3 | Neighbor | 101 | -0.000304 | [-0.001680, +0.001129] | Include |

Both added cohorts change neighbor ordering across forest seeds. Eight of nine
neighbor intervals span zero; C2/73's unadjusted interval is narrowly positive.
All nine composition intervals are positive. These are correlated sensitivity
comparisons, not independent tasks or a multiple-testing-adjusted significance
analysis. Intervals exclude training-set variability.

Public validation favors neighbor inclusion for every C2 and C3 seed.
It correctly overturns history in C2/42, C2/73 and C3/73, but selects the worse
final option in C2/101, C3/42 and C3/101. At the primary seed it fixes the C2
mistake and makes a C3 mistake. Replacing a historical point estimate with
a target point estimate does not eliminate selection uncertainty.

## Implication for effective priors

A prior must change an otherwise deficient decision to provide incremental
benefit; composition evidence does not do so here. Its recommended ordering
must also survive the target conditions; neighbor omission does not survive
all added populations/seeds. Neither is established by a valid API or an
accurate historical score alone.

For EGAB, this supports retaining comparative measurements, population,
sample size, objective and uncertainty with source material. Turning a small
single-split difference into categorical reusable advice discards transfer
uncertainty. An uncertainty-aware briefing policy remains untested. A method
claim would need that tested policy, independent tasks and an
information-matched simple baseline; these results do not supply it.

## Artifacts

Protocol: `docs/prior-utility-replication-protocol.md`.
Runner: `paper/analysis/run_prior_utility_replication.py`.
Frozen assets, extraction records, predictions, fit accounting and scores:
`paper/analysis/results/prior_utility_replication_raw/`.

All four feature-worker runs produce valid matrices with zero ElementProperty
errors; both neighbor programs have zero DensityFeatures errors. The preceding
complete-helper audit remains the direct frozen-neighbor realization evidence;
this follow-up adds no new full-helper trace.

`python paper/analysis/reconstruct_paper_evidence.py` checks paper rows,
source/prediction hashes and cross-cohort composition/index separation without
fitting or model calls. Do not repeat fits to reconstruct the paper.
