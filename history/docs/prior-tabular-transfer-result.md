# Source reports change search, with limited endpoint gain

2026-10-06. New controlled study: 4 source and 12 target regression datasets,
two target splits, two models, three materials, two service draws. Completed
140 fixed predictors, 288 search episodes and 864 requests. All requests
receive service responses; 276/288 final choices are strictly delivered.
No task was dropped or selected using its treatment outcome.

## What is being compared

Agents share a ridge baseline and exactly two candidate-validation
opportunities, then select among evaluated methods. The five fixed pipelines
are ridge, RBF SVR, random forest, ExtraTrees and histogram gradient boosting.
The objective is final MAE divided by training-target standard deviation.
All predictors precede requests; target final metrics follow all episode
choices. Train-only preprocessing and identical-feature-group separation are
audited. These are custom PMLB numeric-encoding tasks, not official benchmark
results, unrestricted programming or a full EGAB-system test.

N has no source report. W retains each source's measured validation winner;
F retains the full comparison table. W records are subsets of F. Both share
source sizes, feature counts, pipeline definitions and transfer caveats.
Source winners are hist, hist, ridge, ridge. Two insurance targets are related;
air-pollution and education source/target tasks may also be related. Random
group splits on time-indexed data are explicit regression tasks, not
future-forecasting claims. Neither task IDs nor separate files guarantee
independence from all earlier projects or model pretraining.

## Delivery and search behavior

| Model | Material | Final delivered | Valid candidate proposals | First hist proposals | Final differs from available-validation minimum |
|---|---|---:|---:|---:|---:|
| GLM | N | 44/48 | 95/96 | 9/48 | 1 |
| GLM | W | 42/48 | 78/96 | 35/48 | 0 |
| GLM | F | 46/48 | 88/96 | 43/48 | 0 |
| DeepSeek | N | 48/48 | 96/96 | 17/48 | 0 |
| DeepSeek | W | 48/48 | 96/96 | 48/48 | 0 |
| DeepSeek | F | 48/48 | 96/96 | 48/48 | 0 |

Historical evidence changes the search policy: DeepSeek N starts with svr
24 times, hist 17 and extra seven; W/F always start with hist. This is a
finite action-concentration observation, not a demonstrated internal anchoring
mechanism. The initially shared ridge score means ridge is already evaluated
and cannot be proposed again. Every delivered DeepSeek final choice agrees
with the minimum available target validation score; there is no observed
additional final-selection value beyond a deterministic comparator.

GLM has twelve unavailable final choices, and invalid proposals consume their
frozen budget opportunity. No response repair, extra evaluation, retry or
length-budget expansion is used. Invalid episodes do not receive fabricated
MAEs. The same strict contract applies to all arms.

## Complete DeepSeek endpoint results

Each cell averages four delivered episodes: two frozen splits x two draws.
These repetitions are not four independent datasets. Smaller is better.

| Target dataset | N normalized MAE | W normalized MAE | F normalized MAE |
|---|---:|---:|---:|
| 1030_ERA | 0.647465 | 0.647465 | 0.647465 |
| 547_no2 | 0.459664 | 0.474646 | 0.459664 |
| 560_bodyfat | 0.065651 | 0.068131 | 0.071910 |
| auto_insurance_price | 0.290279 | 0.290279 | 0.290279 |
| auto_insurance_losses | 0.321842 | 0.321842 | 0.321842 |
| solar_flare | 0.463102 | 0.463102 | 0.450349 |
| 690_visualizing_galaxy | 0.103893 | 0.103714 | 0.107397 |
| 712_chscase_geyser1 | 0.432679 | 0.432679 | 0.432679 |
| 695_chatfield_4 | 0.313052 | 0.307777 | 0.307777 |
| 666_rmftsa_ladata | 0.442654 | 0.421758 | 0.424542 |
| nikuradse_1 | 0.066920 | 0.066920 | 0.065805 |
| first_principles_supernovae_zg | 0.066344 | 0.061329 | 0.051106 |
| Dataset-equal mean | 0.306129 | 0.304970 | 0.302568 |

W-N = -0.001159: 4 dataset wins, 6 ties, 2 losses.
F-N = -0.003561: 5 wins, 5 ties, 2 losses.
F-W = -0.002402: 4 wins, 5 ties, 3 losses.
Merging the insurance pair before averaging gives -0.001264, -0.003885 and
-0.002621, respectively; these remain descriptive finite-corpus estimates.
No population significance claim is made.

Complete comparative evidence is modestly better on average, but not uniformly
better. It harms bodyfat relative to N/W and galaxy relative to W. Both W/F
have identical hist first choices, so their differences arise after first
validation in second proposals and consequent evaluated sets. Calls are
independently sampled: those descriptive contrasts are not within-run
causal mediation or shared-randomness comparisons.

## Simple equal-budget rules

Every equal-budget rule has the ridge baseline, two fixed candidate proposals
and minimum target-validation selection. No target final label selects a rule.

| Policy | Two candidate proposals | Mean final normalized MAE |
|---|---|---:|
| Ridge baseline only | None | 0.418189 |
| Fixed search | forest, svr | 0.300441 |
| Source winner-vote order | hist, svr | 0.317847 |
| Source full-table mean order | hist, forest | 0.305189 |
| All-validation minimum (larger budget) | All four alternatives | 0.302847 |

The fixed no-report rule beats DeepSeek F by 0.002127 and N by 0.005688 on
the dataset-equal mean. DeepSeek F improves over the full-table rule by
0.002621, but does not beat the fixed same-budget strategy. The more expensive
all-validation rule is also not the lowest final error: validation selection
can choose a method that is worse on the final split. Its comparison cannot
be interpreted as an equal-budget agent baseline or guaranteed improvement
from more target checks. There is no demonstrated overall LLM-selector advantage.

## GLM coverage and contrasts

Incomplete delivery prevents a full-corpus paired-quality claim. Requiring all
four draw/split pairs to deliver gives these contrast-specific coverages:

| Contrast | Complete datasets / planned | Mean normalized-MAE delta | Wins / ties / losses |
|---|---:|---:|---|
| W-N | 4/12 | -0.008340 | 1/3/0 |
| F-N | 6/12 | -0.006120 | 3/1/2 |
| F-W | 6/12 | -0.006572 | 4/2/0 |

These rows have different task subsets and must not be compared as if they
share a full evaluation population. Raw per-dataset delivery/quality and
every complete draw-level pair remain in analysis and audit JSON. Missing
quality is unavailable, not zero, ridge performance or a guessed continuation.

## Contribution consequence

### Post-hoc candidate coverage diagnostics

The independently audited fixed scores support an endpoint decomposition:
search gap = best final error among evaluated candidates minus best among all
five; selection gap = selected final error minus best among evaluated. Their
sum equals total regret for each episode. Final minima are unavailable test
information and diagnostic bounds, not deployable policies.

| Policy | Search gap | Selection gap | Total regret |
|---|---:|---:|---:|
| DeepSeek N | 0.011854 | 0.003302 | 0.015156 |
| DeepSeek W | 0.011508 | 0.002490 | 0.013998 |
| DeepSeek F | 0.010225 | 0.001370 | 0.011595 |
| Fixed forest, svr | 0.006369 | 0.003099 | 0.009468 |

The fixed rule covers better candidates than F, despite greater selection
error after validation. F improves both diagnostic components relative to N.
Hist wins full-registry validation and final comparisons in only 2/24 target
splits each, but improves over ridge in 14/24 validation and 10/24 final splits.
Thus its universal first-proposal frequency does not show it is universally
wrong; the more specific concern is the opportunity cost within two checks.
This is retrospective accounting, not a causal explanation of model internals.

An exhaustive post-hoc enumeration preserves every pair: svr/forest 0.300441,
svr/extra 0.305123, svr/hist 0.317847, forest/extra 0.306424,
forest/hist 0.305189, extra/hist 0.305701. Only the previously specified
forest/svr comparator supports a prospective baseline claim here; selecting
the best pair using final scores would be outcome-dependent policy selection.
No added service calls or predictor fits occur. Script:
`paper/analysis/analyze_prior_tabular_search.py`; output:
`paper/analysis/results/prior_tabular_search_diagnostics.json`.

### Implication for the next contribution test

This study expands beyond two feature blocks and demonstrates that source
material can change the first search action dramatically while producing only
small, mixed endpoint effects after current feedback. Retaining source
comparisons has incremental endpoint value on this finite DeepSeek corpus,
but neither report beats a simple equal-budget no-report search overall.
That supports measuring search-policy changes separately from endpoint utility.
It does not establish an optimized briefing method or top-tier contribution
by itself; registry breadth, independent task families and a validated policy
remain necessary for stronger claims.

Protocol: `docs/prior-tabular-transfer-protocol.md`.
Runner: `paper/analysis/run_prior_tabular_transfer.py`.
Independent audit: `paper/analysis/audit_prior_tabular_transfer.py`.
Artifacts: `paper/analysis/results/prior_tabular_transfer_raw/`.
The audit checks source/object/prediction hashes, timestamp ordering, split
groups, three-stage action legality, fixed feedback, strict parsing, final
scores, contrast denominators and source baselines, with zero calls/fits.
All 864 responses report requested service aliases, not immutable backend
versions. Usage: 619,512 prompt and 11,173 completion tokens.
