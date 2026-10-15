# Supplement to When Does Prior Material Help an Agent?

## Protocols, Delivery, and Development Evidence

This supplement accompanies the compact manuscript dated 2026-10-07. The main
paper now retains six core tables (multi-target transfer, target information,
closed-menu boundary, open-prior fit, competing reports, and one continuous
scientific replication).
This appendix indexes the broader
development sequence and adds numerical detail without pooling cohorts. The
table labels below are historical appendix labels, not additional main-paper
claims. Earlier section numbers and claim IDs are preserved in the historical
manuscript and claim ledger.

## S1. Main-study provenance

All paths below are relative to the repository root. Each raw directory contains
its frozen manifest and request records. Requests are not independent tasks.

| Main result | Protocol | Saved analysis |
|---|---|---|
| Table 1: multi-target transfer, 864 requests | `docs/prior-tabular-transfer-protocol.md` | `paper/analysis/results/prior_tabular_transfer_raw/analysis.json` |
| Table 2: mapping/definitions, 96 requests | `docs/prior-information-factorial-protocol.md` | `paper/analysis/results/prior_information_factorial_analysis.json` |
| Table 3: closed-menu field ablation, 320 requests | `docs/prior-field-ablation-protocol.md` | `paper/analysis/results/prior_field_ablation_arm_summary.csv` |
| Table 4: open-prior fit, 352 calls | `docs/open-prior-fit-protocol.md` | `paper/analysis/results/open_prior_fit_inference.json` |
| Table 5: revision destinations, 288 requests | `docs/prior-target-identifiability-protocol.md` | `paper/analysis/results/prior_target_identifiability_analysis.json` |
| Table 6: continuous scientific replication, 16 calls | `docs/prior-real-science-replication-protocol.md` | `paper/analysis/results/prior_real_science_replication_raw/analysis.json` |
| Supplement: utility transfer, 32 requests | `docs/prior-utility-transfer-protocol.md` | `paper/analysis/results/prior_utility_transfer_raw/analysis.json` |
| Supplement: cross-dataset search, 288 episodes/864 requests | `docs/prior-tabular-transfer-protocol.md` | `paper/analysis/results/prior_tabular_transfer_raw/analysis.json` |
| Supplement: sensor programs, 40 requests | `docs/prior-sensor-invariance-protocol.md` | `paper/analysis/results/prior_sensor_invariance_raw/agent/analysis.json` |
| Supplement: frozen-program test verification, zero new requests | `docs/prior-sensor-invariance-holdout-protocol.md` | `paper/analysis/results/prior_sensor_invariance_raw/holdout/analysis.json` |
| Supplement: independent-dataset components, 48 requests | `docs/prior-sensor-component-transfer-protocol.md` | `paper/analysis/results/prior_sensor_component_transfer_raw/agent/analysis.json` |
| Supplement: source-only coverage, 256 episodes/768 requests | `docs/prior-coverage-transfer-protocol.md` | `paper/analysis/results/prior_coverage_transfer_raw/analysis.json` |
| Supplement: streamed EEG transfer, 12 requests | `docs/prior-eeg-stream-transfer-protocol.md` | `paper/analysis/results/prior_eeg_stream_transfer_raw/analysis.json` |

The scalar factorial has one generation per identity/model/arm. The revision
study has two per identity/model/state/arm. The sufficiency study has four
operations, two target conventions, two task surfaces, three briefs, and two
draws. Scientific repair has three states, four arms, and two draws. Selection
has two blocks, four arms, and four draws. These distinct structures must not
be converted into a common number of independent tasks.

## S1.1 Prospective independent-task validation contract

The current paper does not count its authored diagnostic cohorts as independent
scientific replications. The next validation should therefore be admitted only
when at least two task families have independently frozen inputs, target
populations, splits, evaluators, and resource budgets. The minimum matched
design is three arms: no additional material (N), source-grounded domain
background (B), and an action-specific method brief with applicability and
fallback (M). All arms receive identical task text, tools, public feedback,
model alias, context/output budget, and stopping rule. The prior is frozen
before target labels or hidden evaluation outputs are exposed and cannot contain
the answer, evaluator implementation, or test labels.

For each task family, the primary analysis records the complete planned
denominator and the four validity partitions. It reports, in order,
target agreement, first legal action, realization validity, interface delivery,
executed checks and pivots, endpoint value, and context/output cost. The
registered primary contrast is M minus N in planned-request policy loss under
a prospectively declared operational failure cost, with common-valid quality
as a secondary descriptive contrast; B is a content
control that distinguishes domain background from an actionable route. A task
with an insufficient common-valid denominator is reported as
`utility-unresolved`, not discarded or replaced by an unpaired best artifact.

SAB instances 3 and 71 were selected as candidates by the admission audit, but
their official data and evaluators are unavailable in the current workspace.
They therefore remain a frozen execution plan, not results. A recovered
benchmark must pass a zero-model-call asset audit, execute a reference program,
and reproduce the public scorer before any agent calls are started. This
section is registration-ready and does not add an endpoint estimate to the
present manuscript.

### S1.2 Outcome-blind sizing and stopping contract

The unit for cross-task uncertainty is an independently frozen task pair, not a
model call, retry, direction, or hidden test row. Before seeing agent outputs,
the study should freeze a minimum of 24 task pairs per held-out domain (72
pairs for three domains), balanced across applicability-present and
applicability-absent targets and across initially valid and intentionally
invalid candidate states. Each pair receives the five material cells needed
for the abstraction-by-condition comparison, with model and generation draws
treated as repeated observations nested within the pair. This is a design
minimum for estimating task-level heterogeneity, not a claim of universal
power; a formal power calculation must use the variance observed in an
outcome-blind pilot and must be frozen before the confirmatory calls.

The confirmatory primary endpoint is the task-pair-level interaction
`(H1-H0)-(L1-L0)` in planned-request policy loss with prospectively fixed
operational failure costs. M-N common-valid quality is a secondary descriptive
diagnostic; harmful-following is the safety endpoint. The
analysis must report the pair-level planned-request estimate, a pre-specified confidence or
credible interval, and the fraction of pairs reaching the common-valid
denominator. No endpoint labels, candidate failures, or model-specific wins
may be used to add, remove, or reweight pairs after freezing.

The run stops for a family if its asset audit, reference scorer, or public
feedback contract fails; those pairs remain in the planned denominator and are
reported as admission failures. It stops for scientific-quality inference, while retaining
gate-level diagnostics, when fewer than 12 independently frozen pairs in a
contrast reach the common-valid denominator. This is the explicit
`utility-unresolved` rule for quality; planned-request operational accounting
remains reportable. It is not a license to replace missing pairs with the best
artifact. A complete run may still yield a null or negative interaction; the
protocol does not require a positive result to be publishable.

### S1.3 Treatment-dependent validity and planned-request loss

Pre-specifying a validity rule does not pre-specify survivor membership. The
conditional comparison `E[Y|P=1,V=1] - E[Y|P=0,V=1]` can compare different
outputs because the prior may change validity. A causal always-valid contrast
would concern `V(1)=V(0)=1`, as distinguished in Frangakis and Rubin (2002),
*Principal Stratification in Causal Inference*, Sections 2--3:
https://pmc.ncbi.nlm.nih.gov/articles/PMC4137767/. A common-valid intersection of
saved stochastic generations is observable but is not that causal stratum
merely because both calls have the same draw index. Passing G1 or G2 also
cannot be used to select the primary endpoint sample after treatment.

Let `n11`, `n10`, `n01`, and `n00` be the counts for both-valid, prior-only
valid, baseline-only valid, and neither-valid matched outputs. For valid
scientific losses `yP`, `yN` and a shared operational failure cost `c`, the
complete planned-request policy-loss difference is

```text
Delta_all(c) = [sum_11(yP-yN) + sum_10(yP-c) + sum_01(c-yN)] / n
             = (S_P-S_N)/n + (n01-n10)c/n.
```

Neither-valid outputs contribute zero to this contrast under a shared cost,
but remain in its denominator and each arm's loss. Arm-specific failure costs
would also contribute from that partition. The operational endpoint is defined
by the cost convention; it does not invent scientific scores for failed
predictors. If the scientific loss were prospectively bounded by `[a,b]`, its
formal completion bounds would be `[(S_P+m_P*a-S_N-m_N*b)/n,
(S_P+m_P*b-S_N-m_N*a)/n]`. Such bounds describe possible completions, not
observed scientific effects. Raw MAE has no finite upper bound, and some invalid
programs have no defined predictor, so the current study claims no finite
assumption-free scientific-quality bound.

**Constructed witness, not a model result.** Consider four matched requests,
with one in each validity partition. The both-valid losses are prior `0.3`
and baseline `0.4`, giving common-valid improvement `-0.1`. If the prior-only
loss is `0.9` and the baseline-only loss is `0.1`, planned-request loss is
`+0.175`; exchanging those discordant losses gives `-0.225`. Delivery stays
`2/4` in both arms, the common-valid contrast remains `-0.1`, and shared
failure costs cancel in both cases. Thus even equal delivery and a survivor
quality gain cannot determine the sign of policy value. This is an elementary
application of selection accounting, not a new principal-stratification theorem.

**Frozen-cohort audit.** The zero-call script
`paper/analysis/analyze_prior_validity_selection.py` checks the initial and
revision manifests, all 16 started/recorded request IDs and payload hashes,
the completion audit, and all nine valid prediction hashes. It reads saved
scientific MAEs without executing or refitting a candidate. The initial four N
calls are state construction; the policy contrasts use all twelve revision
calls. Each revision arm has two evaluable outputs. One B draw is
transport-unknown, classified as no recorded evaluable output rather than a
known model decision.

| Revision contrast | Both / prior-only / N-only / neither valid | Common-valid final-MAE difference | Planned-request policy-loss difference | Shared failure-cost slope |
|---|---|---:|---:|---:|
| B−N | 1 / 1 / 1 / 1 | −0.000301 | −0.000478 | 0 |
| M−N | 1 / 1 / 1 / 1 | 0.000000 | −0.000072 | 0 |

B−N decomposes into common-valid `-0.000075222`, prior-only `+0.021336800`,
and N-only `-0.021739458`, totaling `-0.000477880`. M−N has zero common-valid
contribution, prior-only `+0.021667534`, and N-only `-0.021739458`, totaling
`-0.000071924`. Shared failure-cost terms cancel because `n10=n01=1`.
Sensitivity values `c=0`, `c=0.0979814101` (the already public reference MAE),
and `c=1` give the same contrasts; these are retrospective accounting choices,
not newly registered endpoints. Output and exact source hashes are retained in
`paper/analysis/results/prior_validity_selection.json`.

These small descriptive differences do not supply independent-task replication,
stable stochastic evidence, or causal scientific-method selection. They
strengthen PUA by showing that operational utility and survivor quality require
separate accounting. Similarly, the condition-transfer cohort's delivery-driven
correctness improvement can be operationally useful without establishing a
method-quality effect; conditioning on valid programs is not a mediation proof.

## S2. Reference and delivery audits

The earlier verification study has 24 task records whose report contains no
current-reference expectations; all 48 briefing checks pass. The later component
and target studies have 36 inverse/mixed records containing 72 public cases,
all distinguishing current and competing expectations. Thus missing target
information and misapplication of visible evidence are different constructions.
Correct-candidate preservation in the earlier study uses agreeing references
and does not establish protection of a correct candidate under conflict.
Details and hashes: `paper/analysis/results/reference_discriminability_audit.json`.

In the main GLM revision cohort, strict extraction gives current counts
11/0/8 for inverse no-report/report/acceptance and 10/0/8 for mixed candidates,
each out of 24. Prospective primary extraction gives 24/0/18 and 15/1/15.
There are 43 length-terminated outputs and 56 extraction changes. These
endpoints remain separate; no extra budget or code repair was used.

The GLM acceptance gain over report review decomposes as follows:

| Candidate | Current-count gain | Numerical net | Invalid-to-current net | Gain over sufficient no-report |
|---|---:|---:|---:|---:|
| Inverse | +18 | +15 | +3 | −6 |
| Mixed | +14 | +3 | +11 | 0 |

These are separate-call descriptive matches, not within-run transitions.
The saved decomposition has 168 contrast rows spanning the component and
target cohorts: `paper/analysis/results/prior_delivery_decomposition.json`.

Byte-identical inverse templates are shared across two cohorts: 36 templates,
144 matched cells per cohort, and 288 outputs total. Four-current-output
identities out of twelve are:

| Model | No-report | Report | Report + acceptance |
|---|---:|---:|---:|
| DeepSeek | 9 | 7 | 9 |
| GLM | 10 | 0 | 2 |

GLM acceptance gains over generic report review in both cohorts coexist with
limited four-draw consistency. Draw labels do not supply shared randomness;
execution time, schedule mixtures, and service aliases can differ. See
`paper/analysis/results/prior_reference_repeatability.json`.

## S3. Scientific realization and selection

The repair cohort delivers 20 permitted patches and 18 predictors from
24 requests. Delivery by state and arm is:

| State | N | D | R | DR |
|---|---:|---:|---:|---:|
| Composition fallback | 1/2 | 0/2 | 2/2 | 2/2 |
| Neighbor fallback | 2/2 | 1/2 | 2/2 | 1/2 |
| Working composition program | 2/2 | 2/2 | 1/2 | 2/2 |

The complete composition R-N draw-0 comparison reduces MAE 38.21%, with
365/512 record wins and 147 losses. The neighbor R-N draw-0 comparison
raises MAE 1.49%, with 229 wins and 283 losses. The same neighbor matrix
appears in both R draws and one DR draw. Counting their shared predictions
as independent quality evidence would overstate replication.

Two primary isolated-try probes omitted preceding local variables. A later
complete-helper trace shows that neighbor D draw 1 repairs the helper and
adds four columns, while N draw 1 retains the unpacking exception and original
matrix. Those isolated NameErrors are probe artifacts. Primary scores remain
unchanged. The full audit, matrix checks, and failure replies are preserved in
`paper/analysis/results/prior_diagnosis_recipe_raw/realization_and_case_audit.json`.

The transfer study excludes 2,023 source composition groups and all 2,268 source
indices. Assigned new group counts are 1,351/221/457 for train/validation/final,
with 1,500/256/512 rows. No group crosses these splits. This is same-dataset
composition separation, not prototype, external-domain, or all-history separation.

**Table S1. Source-validation measurements supplied to E and RE.**

| Block | Include MAE | Same-width omit MAE |
|---|---:|---:|
| Composition | 0.097624 | 0.140353 |
| Neighbor | 0.088388 | 0.087000 |

**Table S2. New-cohort final MAEs.** Twelve fixed forests are reused across
all 32 choice replies. Seed 42 is primary; the others are sensitivity checks.

| Block | Seed | Include | Omit | Omit minus include |
|---|---:|---:|---:|---:|
| Composition | 42 | 0.111647 | 0.154107 | +0.042460 |
| Composition | 73 | 0.110605 | 0.155077 | +0.044471 |
| Composition | 101 | 0.112052 | 0.155289 | +0.043236 |
| Neighbor | 42 | 0.099366 | 0.098406 | −0.000959 |
| Neighbor | 73 | 0.100475 | 0.099419 | −0.001056 |
| Neighbor | 101 | 0.098710 | 0.097985 | −0.000725 |

All sixteen E/RE choices match the source-validation minimum rule. New-cohort
validation also prefers the same options post hoc, but those scores were not
available to the agent. They are not an equal-information baseline. Seed-wise
neighbor omission wins/losses over 512 records are 262/250, 278/234, and 268/244.
The registered endpoint is MAE; other metrics need not agree. The complete
neighbor helper runs on all 2,268 new structures without a caught exception,
with exact matrix agreement. See
`paper/analysis/results/prior_utility_transfer_raw/selection_and_transfer_audit.json`.

### S3.1 Historical utility across additional composition populations

The follow-up protocol `docs/prior-utility-replication-protocol.md` freezes two
more 1,500/256/512 cohorts before extraction or fitting. Both exclude all
composition groups and indices assigned in the original and first-transfer
cohorts and share no groups with each other. Group counts are 1,301/236/450
for C2 and 1,303/230/453 for C3. The same programs, masks and three seeds
produce 24 new fixed fits; no model calls or searches occur. All predictions
precede new validation and final scoring. C1 is inspected retrospectively.

**Table S3. Primary-seed transfer and uncertainty.** Positive differences
favor inclusion. Intervals use 2,000 paired final-composition bootstrap draws,
retaining whole groups, conditional on fixed models; they exclude training
variability and are not adjusted for multiple comparisons.

| Cohort | Block | Include MAE | Omit MAE | Omit minus include | Conditional 95% interval |
|---|---|---:|---:|---:|---|
| C1 | Composition | 0.111647 | 0.154107 | +0.042460 | [+0.029789, +0.055741] |
| C1 | Neighbor | 0.099366 | 0.098406 | −0.000959 | [−0.002980, +0.000759] |
| C2 | Composition | 0.098400 | 0.145255 | +0.046855 | [+0.036316, +0.057897] |
| C2 | Neighbor | 0.085939 | 0.087108 | +0.001169 | [−0.000262, +0.002624] |
| C3 | Composition | 0.097518 | 0.145946 | +0.048427 | [+0.038229, +0.058430] |
| C3 | Neighbor | 0.085945 | 0.085556 | −0.000389 | [−0.001792, +0.000986] |

Composition inclusion has positive differences and intervals on all nine
cohort/seed comparisons, but preceding agents already choose it without
evidence. Neighbor ordering changes across seeds within both added cohorts;
eight of nine intervals span zero. The C2/73 interval is narrowly positive
[+0.000047, +0.003460]. Seeds share populations and are not independent tasks.
Historical omission increases primary C2 MAE 1.36% but reduces C3 MAE 0.45%.

Current-validation selection chooses inclusion for all added-cohort seeds.
It selects the better final option in C2/42, C2/73 and C3/73, and the worse
option in C2/101, C3/42 and C3/101. It has additional target information and
is not an information-matched historical-evidence baseline. This population
follow-up includes no new agent-choice experiment.

All seed comparisons and the interpretation are in
`docs/prior-utility-replication-result.md`; frozen assets, predictors and
conditional intervals are in
`paper/analysis/results/prior_utility_replication_raw/analysis.json`.

### S3.2 Uncertainty disclosure and validation requests

A later development intervention uses two models, three already inspected
cohorts, two blocks, four arms and two draws: 96 initial requests, followed by
45 conditional validation disclosures. All 141 receive service responses;
95/96 final choices satisfy the strict contract. CHECK reveals saved current
validation MAEs and a paired interval before the final action. No source or
current final score enters messages; no new fit is made. Initial messages are
byte-identical across cohorts at fixed model/block/arm/draw, so first-stage
repetitions do not constitute six different scientific information states.

E supplies historical validation point estimates and a single-population
caveat; U appends a paired historical interval without a decision directive.
EC appends a technical paragraph matched in whitespace words, not tokens.
The historical 256-row validation intervals, from 2,000 composition bootstrap
draws, are [+0.029914, +0.055559] for composition and
[−0.003404, +0.000707] for neighbor. They condition on fixed fitted models
and do not quantify target-transfer uncertainty.

**Table S4. Validation requests and strict final choices.** Every row has six
planned initial decisions across three cohorts and two draws. Include counts
use that planned denominator. N supplies no optional material.

| Model | Block | Arm | CHECK | Final delivered | Include |
|---|---|---|---:|---:|---:|
| GLM | Composition | N | 2/6 | 5/6 | 5/6 |
| GLM | Composition | E | 0/6 | 6/6 | 6/6 |
| GLM | Composition | EC | 1/6 | 6/6 | 6/6 |
| GLM | Composition | U | 0/6 | 6/6 | 6/6 |
| GLM | Neighbor | N | 1/6 | 6/6 | 5/6 |
| GLM | Neighbor | E | 2/6 | 6/6 | 2/6 |
| GLM | Neighbor | EC | 4/6 | 6/6 | 4/6 |
| GLM | Neighbor | U | 2/6 | 6/6 | 2/6 |
| DeepSeek | Composition | N | 6/6 | 6/6 | 6/6 |
| DeepSeek | Composition | E | 1/6 | 6/6 | 6/6 |
| DeepSeek | Composition | EC | 2/6 | 6/6 | 6/6 |
| DeepSeek | Composition | U | 1/6 | 6/6 | 6/6 |
| DeepSeek | Neighbor | N | 5/6 | 6/6 | 4/6 |
| DeepSeek | Neighbor | E | 6/6 | 6/6 | 4/6 |
| DeepSeek | Neighbor | EC | 6/6 | 6/6 | 4/6 |
| DeepSeek | Neighbor | U | 6/6 | 6/6 | 4/6 |

E and U give identical cohort-level include frequencies and mean selected
MAEs for both models and blocks. GLM neighbor U-E changes five initial and
four final actions across six descriptive call matches, but endpoint changes
cancel within cohorts. Calls do not share randomness. GLM EC's higher CHECK
count prevents attributing more checking to interval content. Neighbor EC/U
prompt tokens are 491/512 for GLM and 483/501 for DeepSeek.

DeepSeek U matches the simple interval-triggered/public-minimum rule's final
choices in all twelve repeated decisions: composition included everywhere,
neighbor omitted in C1 and included in C2/C3. It requests seven checks versus
the rule's six under the same repetition. That rule checks only when the
historical interval spans zero; always-check has the same endpoints with twelve
checks. The current-validation choice still selects the worse final neighbor
alternative in C3. No LLM endpoint advantage or measured experiment-cost
saving is established; CHECK discloses existing measurements.

One GLM no-material composition reply includes an extra `analysis` key and is
rejected without repairing it. Full cohort endpoints, all contrasts and service
usage are in `docs/prior-uncertainty-audit-result.md`. Protocol:
`docs/prior-uncertainty-audit-protocol.md`. Independent strict-delivery,
stage-payload, hash and endpoint audit:
`paper/analysis/results/prior_uncertainty_audit_raw/decision_and_endpoint_audit.json`.

## S4. Cross-dataset search and delivery

PMLB commit `7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68` fixes dataset bytes.
Git LFS pointers are retained and checked against downloaded object sizes and
SHA-256 hashes. Sources are `230_machine_cpu`, `522_pm10`, `1027_ESL`, and
`529_pollen`, using split seed 611055; targets use 611055 and 611056. Native
numeric encodings are used. Feature NaNs use train-only median imputation;
infinite features and nonfinite targets are rejected. All candidate predictions
precede requests, and target final scoring follows all choices.

Pipelines are fixed before fitting: standardized ridge (alpha 1); standardized
RBF SVR (C 10, epsilon .1); random forest and ExtraTrees (100 trees,
max_features .8, min_samples_leaf 2); histogram gradient boosting (100
iterations, learning_rate .1, max_leaf_nodes 15, l2_regularization 1).
Stochastic estimators use seed 42 and one CPU. Ridge/SVR also standardize the
training target. Exact-feature-row grouping prevents duplicate-feature groups
from crossing the 60/20/20 group split; row counts may differ. Related insurance
targets and possible education/air-pollution relationships limit independence.
Random-group regression on temporal datasets is not a forecasting evaluation.

**Table S5. Complete DeepSeek endpoints by target.** Each cell averages two
splits and two draws; these repetitions are not new datasets. Lower is better.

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

W-N is -0.001159 (4 wins/6 ties/2 losses), F-N -0.003561 (5/5/2), and
F-W -0.002402 (4/5/3). Collapsing the insurance pair gives -0.001264,
-0.003885 and -0.002621. These are finite-corpus descriptions, without
population significance claims. W/F always start with hist for DeepSeek;
second proposals differ after target feedback. Separate draws do not share
randomness and cannot identify within-run mediation.

**Table S6. Delivery and search actions.** Invalid proposals consume a
validation opportunity; no output repair, retry or replacement score is used.

| Model | Material | Final delivered | Valid proposals | First hist | Final differs from validation minimum |
|---|---|---:|---:|---:|---:|
| GLM | N | 44/48 | 95/96 | 9/48 | 1 |
| GLM | W | 42/48 | 78/96 | 35/48 | 0 |
| GLM | F | 46/48 | 88/96 | 43/48 | 0 |
| DeepSeek | N | 48/48 | 96/96 | 17/48 | 0 |
| DeepSeek | W | 48/48 | 96/96 | 48/48 | 0 |
| DeepSeek | F | 48/48 | 96/96 | 48/48 | 0 |

**Table S7. GLM complete-pair coverage.** Each dataset must deliver all four
split/draw pairs for that contrast. The rows cover different task subsets.
Unavailable quality is neither zero nor an imputed baseline.

| Contrast | Complete datasets / planned | Mean normalized-MAE delta | Wins / ties / losses |
|---|---:|---:|---|
| W-N | 4/12 | -0.008340 | 1/3/0 |
| F-N | 6/12 | -0.006120 | 3/1/2 |
| F-W | 6/12 | -0.006572 | 4/2/0 |

The prespecified same-budget rules propose forest/svr, source-vote hist/svr,
or source-mean hist/forest, then select minimum target validation error with
the shared ridge baseline. Their mean final normalized MAEs are 0.300441,
0.317847 and 0.305189. Ridge alone gives 0.418189; searching all alternatives
gives 0.302847 with a larger budget. Final labels never select these policies.
This does not demonstrate an overall LLM advantage or actual compute savings.

All 864 responses report the requested mutable model aliases; usage is 619,512
prompt and 11,173 completion tokens. Full results and boundaries:
`docs/prior-tabular-transfer-result.md`. Runner:
`paper/analysis/run_prior_tabular_transfer.py`. Independent zero-call/zero-fit
audit of actions, feedback, hashes, splits, timing and endpoints:
`paper/analysis/results/prior_tabular_transfer_raw/episode_and_endpoint_audit.json`.

### S4.1 Retrospective candidate coverage and selection diagnostics

The post-hoc analyzer uses the audited fixed scores, with zero requests or
fits. Let E be an episode's evaluated set, f its selected final error, and
m(E) the minimum final error within E. Search gap is m(E)-m(all five);
selection gap is f-m(E). Their sum equals f-m(all five) for every episode and
dataset. These final-label minima are diagnostic bounds, not attainable
validation rules or agent-visible information. All DeepSeek episodes deliver,
so this decomposition covers the same twelve datasets in all arms.

**Table S8. Dataset-equal diagnostic error gaps.** Smaller is better. Values
are rounded independently; algebraic identities use unrounded values.

| Policy | Untested-candidate gap | Tested-candidate selection gap | Total gap |
|---|---:|---:|---:|
| DeepSeek N | 0.011854 | 0.003302 | 0.015156 |
| DeepSeek W | 0.011508 | 0.002490 | 0.013998 |
| DeepSeek F | 0.010225 | 0.001370 | 0.011595 |
| Fixed forest, svr | 0.006369 | 0.003099 | 0.009468 |

The common all-five final minimum is 0.290973. F has smaller search and
selection gaps than N; the fixed rule has still better coverage, despite a
larger selection gap than F. This is endpoint accounting, not causal mediation
or identification of internal attention. Hist is the minimum-validation method
in 2/24 target splits and the minimum-final method in 2/24, while beating ridge
in 14/24 validation and 10/24 final comparisons. It is therefore sometimes
useful, even though it does not justify a universal first choice. Splits remain
repetitions within twelve deliberately selected datasets.

**Table S9. Exhaustive fixed-pair sensitivity.** Every row shares the ridge
baseline and selects the minimum target-validation score after two checks.
The six-pair enumeration is post hoc; forest/svr was separately prespecified.
Selecting the best row after inspecting final scores is not prospective policy
evidence.

| Two checked candidates | Mean final normalized MAE |
|---|---:|
| svr, forest | 0.300441 |
| svr, extra | 0.305123 |
| svr, hist | 0.317847 |
| forest, extra | 0.306424 |
| forest, hist | 0.305189 |
| extra, hist | 0.305701 |

Analyzer: `paper/analysis/analyze_prior_tabular_search.py`. Full per-dataset
decompositions, candidate sets, all pairs and input attestations:
`paper/analysis/results/prior_tabular_search_diagnostics.json`.

### S4.2 Source-only conditional portfolios on additional targets

The frozen continuation uses eight sources: `1028_SWD`, `1029_LEV`,
`197_cpu_act`, `225_puma8NH`, `294_satellite_image`, `503_wind`, `505_tecator`,
and `519_vinnie`. Sources use seed 611061, targets 611061/611062, with the
same fixed registry, train-only preprocessing, grouped split and two-check
budget. All 120 predictions precede 768 requests; target final scoring follows
256 recorded episodes. C supplies the threshold (12 source features), source
identities by stratum, selected pair and every one of six pair-coverage scores
within each stratum, plus the transfer caveat. This exact JSON content is
preserved; content, aggregation and length differ from F. No pure format
intervention or new portfolio algorithm is claimed.

**Table S10. Complete DeepSeek coverage-study endpoints.** Agent cells average
two splits and two draws; deterministic rules average two splits. All rows
retain the planned targets. Values are final normalized MAE.

| Target | N | W | F | C | Conditional rule |
|---|---:|---:|---:|---:|---:|
| 229_pwLinear | 0.329490 | 0.300458 | 0.298746 | 0.298746 | 0.298746 |
| 579_fri_c0_250_5 | 0.312780 | 0.366157 | 0.328202 | 0.366157 | 0.259403 |
| 556_analcatdata_apnea2 | 0.178250 | 0.203365 | 0.178250 | 0.135897 | 0.135897 |
| 557_analcatdata_apnea1 | 0.130570 | 0.203942 | 0.207411 | 0.130605 | 0.130605 |
| 4544_GeographicalOriginalofMusic | 0.352332 | 0.352332 | 0.352332 | 0.352332 | 0.352332 |
| 665_sleuth_case2002 | 0.623164 | 0.624926 | 0.623164 | 0.624926 | 0.624926 |
| 678_visualizing_environmental | 0.626675 | 0.626675 | 0.626675 | 0.626675 | 0.626675 |
| 581_fri_c3_500_25 | 0.240620 | 0.251409 | 0.251409 | 0.251409 | 0.251409 |
| Dataset-equal mean | 0.349235 | 0.366158 | 0.358274 | 0.348343 | 0.334999 |

The deterministic conditional rule beats fixed forest/SVR (0.345639) by
-0.010640 with five wins, two ties and one loss. Collapsing apnea and Friedman
pairs gives -0.010122. The all-five validation rule gives 0.339007 with a larger
budget; ridge alone gives 0.505430. The entire rule-versus-DeepSeek-C difference
arises on the first Friedman target; the other seven task means tie. Rules
never use final labels to select candidates or methods.

**Table S11. Coverage-study delivery.** Strict parsing applies throughout;
invalid proposals consume the opportunity. All delivered final choices equal
the available target-validation minimum, for both models and every arm.

| Model | Arm | Final delivered | Valid proposals |
|---|---|---:|---:|
| GLM | N | 29/32 | 62/64 |
| GLM | W | 29/32 | 49/64 |
| GLM | F | 31/32 | 57/64 |
| GLM | C | 29/32 | 64/64 |
| DeepSeek | N | 32/32 | 64/64 |
| DeepSeek | W | 32/32 | 64/64 |
| DeepSeek | F | 32/32 | 64/64 |
| DeepSeek | C | 32/32 | 64/64 |

Compact C pair adherence is GLM 16/24 and DeepSeek 10/24; wide adherence is
4/8 and 8/8. Use of the material is optional and target feedback has priority.
Departures are not protocol violations or observations of internal reasoning.
GLM proposal validity improves with C, without higher final delivery than N.

**Table S12. Coverage-study complete-pair contrasts.** Each target needs all
four split/draw pairs. GLM rows cover different subsets; missing quality is
unavailable and not imputed.

| Model | Contrast | Complete targets / planned | Mean delta | Wins / ties / losses |
|---|---|---:|---:|---|
| GLM | C-N | 3/8 | +0.006617 | 1/0/2 |
| GLM | C-W | 3/8 | -0.069680 | 2/1/0 |
| GLM | C-F | 4/8 | -0.010937 | 1/1/2 |
| DeepSeek | C-N | 8/8 | -0.000892 | 2/2/4 |
| DeepSeek | C-W | 8/8 | -0.017814 | 3/5/0 |
| DeepSeek | C-F | 8/8 | -0.009930 | 2/4/2 |

DeepSeek family-collapsed C-N/C-W/C-F are -0.003010/-0.012019/-0.006473.
These remain descriptions of deliberately selected tasks, not population
significance tests. Apnea and Friedman pairs are related, and seeds/draws
are repetitions. C scarcely improves over N despite improving over reports.

**Table S13. Source-tied portfolio sensitivity.** Compact source scores have
three exactly tied optimal pairs. The wide extra/hist pair remains fixed.
Registry order prospectively selects only the first row; other rows are
retrospective diagnostics, not target-tuned recommendations.

| Compact pair | Source coverage score | Target mean final normalized MAE |
|---|---:|---:|
| svr, extra | 0.496183 | 0.334999 |
| forest, extra | 0.496183 | 0.365845 |
| extra, hist | 0.496183 | 0.348343 |

Source-optimal policies span both sides of fixed search. Source ties and the
single-synthetic-target rule/agent difference preclude a robust briefing claim.
Full interpretation and protocol-content boundary:
`docs/prior-coverage-transfer-result.md`. Independent stage, material, source
portfolio, prediction, timing, endpoint and sensitivity audit:
`paper/analysis/audit_prior_coverage_transfer.py`; output:
`paper/analysis/results/prior_coverage_transfer_raw/episode_and_endpoint_audit.json`.

### S4.5 Task-level uncertainty for the primary transfer

The primary DeepSeek transfer contrast is also summarized at the target-dataset
level rather than only by the dataset-equal mean. A zero-call bootstrap resamples
the 12 target datasets, preserving each target's paired F and N values. The
descriptive 95% interval for F−N is [−0.000272, +0.008070] normalized MAE;
the corresponding interval for fixed forest/SVR−F is [−0.014878, +0.015288].
These intervals are sensitivity summaries over this authored finite corpus, not
confidence intervals for a task population or significance tests. The exact
per-target contrasts, seeds, and leave-one-target-out ranges are generated by
`paper/analysis/analyze_tabular_task_sensitivity.py` and stored in
`paper/analysis/results/prior_tabular_task_sensitivity.json`.

### S4.3 External PMLBmini matched-endpoint stress test

Two historical PMLBmini campaigns provide a bounded external-domain stress
test. Each uses `parity5`, `clean1`, and `analcatdata_lawsuit`, three outer
folds, three agent seeds, and the same three arms (`NO_BRIEF`,
`FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`), giving 27 matched blocks per
campaign. The endpoint is the saved sealed outer-test ROC-AUC. The 27 block
keys and split hashes are identical across campaigns, so the runs are kept as
separate protocol runs rather than pooled as independent data.

The zero-call block audit finds 81 numeric endpoint arms in each campaign.
V3 passes all endpoint, candidate, budget, model, and immutable-file checks.
V2 has eight arm-level model-audit mismatches (`gpt-5.6-sol` in the post-run
record versus registered `gpt-5.6-luna`) and a stale execution status that says
16 blocks completed and one failed despite 27 saved summaries. V2 is therefore
descriptive artifact-complete evidence with incomplete protocol qualification;
v3 is the complete run.

**Table S13A. External endpoint means and paired contrasts.** Means use all
numeric sealed endpoints in each saved campaign. W/T/L compares the same block
key and is descriptive; no significance test or pooled effect is reported.

| Campaign | Dataset | Blocks | NO | Free text | Verified policy | Verified−NO (W/T/L) | Verified−Free (W/T/L) |
|---|---|---:|---:|---:|---:|---:|---:|
| v2 | analcatdata_lawsuit | 9 | 0.980494 | 0.993341 | 0.992467 | +0.011973 (8/1/0) | −0.000873 (2/3/4) |
| v2 | clean1 | 9 | 0.997889 | 0.998926 | 0.998926 | +0.001038 (4/4/1) | 0.000000 (3/3/3) |
| v2 | parity5 | 9 | 0.197778 | 0.206667 | 0.206667 | +0.008889 (2/7/0) | 0.000000 (0/9/0) |
| v2 | ALL | 27 | 0.725387 | 0.732978 | 0.732687 | +0.007300 (14/12/1) | −0.000291 (5/15/7) |
| v3 | analcatdata_lawsuit | 9 | 0.980005 | 0.989199 | 0.992118 | +0.012114 (8/1/0) | +0.002919 (6/1/2) |
| v3 | clean1 | 9 | 0.998551 | 0.998900 | 0.998980 | +0.000429 (2/4/3) | +0.000081 (2/6/1) |
| v3 | parity5 | 9 | 0.197778 | 0.197778 | 0.206667 | +0.008889 (2/7/0) | +0.008889 (2/7/0) |
| v3 | ALL | 27 | 0.725444 | 0.728626 | 0.732588 | +0.007144 (12/12/3) | +0.003963 (10/14/3) |

The verified arm is above `NO_BRIEF` by about 0.007 ROC-AUC in both runs, but
the advantage over free text is absent in v2 and modest in v3. The difference
is concentrated in `analcatdata_lawsuit` and `parity5`; `clean1` is near a
ceiling. This is an external consistency check, not evidence for a universal
EGAB gain, a validated prior selector, or a full-PMLB claim. Full audit details
and the zero-call reconstruction are in
`docs/prior-pmlb-external-endpoint-stress-test-20261007.md` and
`paper/analysis/results/top_tier_existing_pmlb_audit/`.


### S4.4 Source-to-target condition transfer

The completed source-to-target transfer cohort tests whether an applicability
condition, public check, and fallback rule add value to the same source action
information. Six authored problem pairs span numerical linear algebra,
independent-unit uncertainty, and new-unit/future validation. The frozen design
has 480 cells: six pairs × two regimes × two candidate states × five arms × two
models × two draws. N has no source; L0/L1 provide concrete source code; H0/H1
provide abstract procedures. The corresponding 1 arms append the same
condition/check/fallback module to their 0 arms. Full protocol and provenance are in
`docs/prior-condition-transfer-protocol.md` and
`docs/prior-condition-transfer-result-20261007.md`.

**Table S13B. Complete condition-transfer endpoint.** Corrected scoring restores
pure builtins omitted by the original executor; no model response was regenerated.

| Model | Planned | Responses | Transport unknown | Executable valid | Correct | Valid but wrong | Length |
|---|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek | 240 | 160 | 80 | 160 | 154 | 6 | 0 |
| GLM-Flash | 240 | 208 | 32 | 105 | 105 | 0 | 101 |

The applicable H1−H0 correctness contrast is +1/+2 for DeepSeek's initial-wrong
and initial-correct candidates and +1/+2 for GLM-Flash. In every case, the
correctness gain equals the delivery-validity gain; no matched increase appears
among already valid programs. L1−L0 is inconsistent or negative, while the
inapplicable contrasts show no reproducible benefit. GLM-Flash length termination
removes all usable responses in the two validation families, and DeepSeek has
80 transport-unknown cells. The result supports a narrower interpretation:
conditional abstract priors can alter delivery under some regimes, but this
authored screen does not establish improved scientific method selection. It is
supplementary evidence and a falsification of an unqualified “more conditional
prior is better” claim, not a universal effect estimate.

### S4.6 Continuous scientific endpoint replication

The registration-ready replication protocol in
`docs/prior-real-science-replication-protocol.md`
repeats the natural continuous-endpoint comparison on one frozen
Matbench-derived bulk-modulus task. Four initial no-material generations are
branched into N, background-only B, and background-plus-feature M revisions
after identical public feedback. All 16 planned calls completed as records;
9 produced executable predictors. The provenance, payload hashes, raw
responses, generated programs, predictions, and zero-call analysis are in
`paper/analysis/results/prior_real_science_replication_raw/`; the result report
is `docs/prior-real-science-replication-result-20261007.md`.

The fixed same-information reference has public MAE 0.097981 and final MAE
0.087197. Only one of four draws is common-valid for either paired contrast.
On that draw, B−N final-MAE delta is −0.000301 and M−N is 0.000000; total
delivery deltas across all four draws are zero because branch failures occur in
different draws. The best M output (final MAE 0.086670) has an invalid N
counterpart and is not a paired gain.

**Table S13C. Replication delivery and paired endpoint.**

| Contrast | Cohort predictors valid / planned | Paired-valid draws / 4 | Paired final-MAE delta | Total delivery delta |
|---|---:|---:|---:|---:|
| B−N | 9/16 overall cohort | 1/4 | −0.000301 | 0 |
| M−N | 9/16 overall cohort | 1/4 | 0.000000 | 0 |

This cohort does not reproduce the earlier development draw's M−N reduction
of 0.013672 MAE. The correct interpretation is a replication boundary: the
scientific endpoint exposes delivery and implementation as prerequisites for
estimating prior utility. It is not evidence for a positive general EGAB
effect, and it is not pooled with the authored diagnostic cohorts or the
earlier development cohort.

## S5. Earlier, null, and stopped studies

### S5.0 Multi-library code-agent stress test: interface sensitivity

An exploratory fresh-cohort DS-1000 expansion provides a stress test of the
audit protocol, but not an independent scientific endpoint. Its protocol was
frozen before outcomes and crossed 48 tasks from four Python libraries with six
arms and two model aliases (576 planned cells). Tasks were selected by local
evaluator compatibility, and the uncertainty procedure resampled 44
perturbation families within library. The endpoint was pass@three under a
code-continuation interface; first-round route choices were not annotated.

| Model | Contrast | Round-1 paired difference | 95% family bootstrap | Round-3 paired difference | 95% family bootstrap |
|---|---|---:|---:|---:|---:|
| DeepSeek | Matched library prior - base | -0.083 | [-0.245, 0.087] | -0.042 | [-0.184, 0.106] |
| DeepSeek | Matched prior - mismatched prior | 0.042 | [-0.083, 0.174] | 0.063 | [-0.063, 0.192] |
| GLM-Flash | Matched library prior - base | -0.063 | [-0.188, 0.064] | -0.021 | [-0.109, 0.065] |
| GLM-Flash | Matched prior - mismatched prior | 0.021 | [-0.085, 0.128] | 0.021 | [0.000, 0.063] |

The observability audit is more informative than these point estimates.
Replaying saved DeepSeek candidates after removing an outer XML wrapper rescued
60 of 340 failed rounds and reversed the matched-prior versus base sign at
round one (from -4 to +2 net tasks) and round three (from -2 to +2). GLM-Flash
had 126 empty length-terminated rounds among 212 failed rounds, consuming
63.7% of known completion tokens. These are not counterfactual agent runs:
wrapper removal was applied to fixed responses, while length censoring cannot
be recovered by replay.

The result is a measurement warning. Under a continuation interface, nominal
knowledge-match contrasts can be dominated by parser compatibility and output
budget. This cohort motivates the interface-equivalence and parser-replay gate
in Section 2.1, but it does not identify a causal prior-content effect or
validate EGAB. Exact manifests, raw responses, family bootstrap, and parser
audits are retained in `paper/analysis/results/stage4_*`; the frozen protocol
is `docs/stage4-preregistered-expansion.md`.

### S5.1 EEG applicability and calibrated use

The EEG development sequence uses distributed preprocessed THINGS-EEG2 arrays.
Upstream MVNN includes training and test partitions; downstream train-only
statistics therefore do not establish inductive raw-data evaluation. Prefix
stimuli, shared training/calibration images across subjects and unverified full
archive SHA/CRC limit each cohort. The numeric recipe is ordinary affine ridge
with template blending, not a new learning algorithm.

**Table S14. EEG numerical policies and agent-contrast availability.** Aggregate
is the mean of normalized RMSE at source repetitions4/12/80, with target fixed
at its observed80-repeat mean. Sub05/Sub06 blending is exploratory, designed
after its outcomes; Sub07/Sub08 blending is fixed before its new subject/query
cohort. Directions share subjects/stimuli and are not independent tasks.

| Cohort | Direction | Template | Source hard rule | Matched convex blend |
| --- | --- | ---: | ---: | ---: |
| Exploratory | 05 to06 | 0.247040 | 0.245289 | 0.243889 |
| Exploratory | 06 to05 | 0.255098 | 0.250805 | 0.249911 |
| Prospective | 07 to08 | 0.313993 | 0.306426 | 0.305427 |
| Prospective | 08 to07 | 0.306998 | 0.296708 | 0.294656 |

The new cohort's source11-repeat rule gives2.41%/3.35% lower aggregate error
than template; blending gives a further0.33%/0.69%. An unconditional map is
slightly better than template even at4 repeats in the second direction, so
the source threshold is not a universal applicability boundary. Calibration
chooses partial use at4 repeats; a complete map losing to template does not
exclude useful partial signal. Stimulus blend-minus-rule aggregate intervals
are[-.001350,-.000669]/[-.003524,-.000625], conditionally on fitted maps/weights
and this cohort, excluding calibration and subject uncertainty.

Agent evidence in those cohorts remains missing. The closed Sub05/Sub06 campaign has20 calls,
16 length terminations, one unknown transport, one rejected import and only
two valid C revisions in one direction. Every planned material-quality contrast
has zero complete pairs. Those programs flatten training repetitions and use
native-unit alpha10000, unlike the standardized stimulus-mean source estimator;
they score0.252014 versus source-rule0.250805. An exploratory2x2 implementation
diagnostic reconstructs both actual maps and finds mixed interactions, not a
uniform fidelity effect. On Sub07/Sub08, both initial scientific calls disconnect
at about120seconds despite a480-second client timeout; the registered gate
leaves all ten material revisions unrun. Token usage is unreported, not zero.
No numerical reference gain is relabeled as an agent material effect.

Reports: `docs/prior-eeg-task-admission-result.md`,
`docs/prior-eeg-condition-transfer-result.md`,
`docs/prior-eeg-agent-calibration-result.md`,
`docs/prior-eeg-operational-transfer-result.md`.
New cohort protocol: `docs/prior-eeg-operational-transfer-protocol.md`.
Artifacts: `paper/analysis/results/prior_eeg_implementation_diagnostic_raw/` and
`paper/analysis/results/prior_eeg_operational_transfer_raw/`.
Independent new-cohort reconstruction:
`paper/analysis/audit_prior_eeg_operational_transfer.py`. Its36 numerical
prediction sets and both recorded requests pass; it performs no refits or
candidate executions. The standalone operational-record literature update,
`docs/prior-operational-record-related-work.md`, notes existing comparisons of
executable/description workflows and procedural/API memory. Those ideas alone
do not supply novelty for this development hypothesis.

### S5.2 Streamed EEG prior intervention

A subsequent fixed Sub09/Sub10 subject pair uses the same five-arm information
factorial, new subjects and final test indices72:96, with streaming transport.
Twelve requests complete and eight programs execute. One initial program is
valid; the other's stream exceeds the registered2-MiB bound. Each state then
branches to N/B/I/D/ID with frozen shared feedback. B supplies source condition
evidence; I adds estimator conventions, D adds degree-of-use calibration, and
ID supplies both. Neither current target scores nor final labels enter material.
One draw per direction and one empty initial state qualify the contrasts.

**Table S15. Delivered EEG revisions and same-information reference.** Values
are aggregate normalized RMSE over r=4/12/80; lower is better. Unavailable
programs have no imputed numerical score. The reference's model families and
fit counts differ from free generated code, so it is not an equal-fit baseline.

| Direction | N | B | I | D | ID | Source-map blend |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 09 to10 | 0.280703 | 0.286320 | unavailable | 0.286322 | unavailable | 0.283210 |
| 10 to09 | 0.272886 | 0.273959 | unavailable | 0.274328 | 0.276072 | 0.276238 |

B-N worsens aggregate by2.00%/.39%. Conditional stimulus intervals for its
error deltas are[.003479,.007781]/[.000389,.001770]. The only complete ID-N
contrast worsens1.17%, delta.003186, interval[.001538,.004943]. D-B has two
complete contrasts, near-zero/slightly positive deltas with intervals crossing
zero. I-B and ID-I-D+B have zero complete numerical states, not zero effects.
Both I requests fail delivery/execution (one length ceiling, one invalid
no-replacement sampling); ID's other reply ends normally without content.

N independently uses calibrated mixtures and richer channel/spatial/temporal
predictors. The delivered ID program instead follows the source's standardized
stimulus-mean full map and calibrated scalar blend, yet loses to N in each
regime. Multiple code changes preclude mediation or internal-anchoring claims.
Fidelity to a reproducible source method is not target optimality; calibration
knowledge is not necessarily missing from a no-material control. Content and
length differ, directions share subjects/stimuli, and intervals omit
calibration/subject uncertainty. This is bounded negative evidence, not a
general prior-harm law or validated material-selection policy.

Reported usage across11 replies is18,556 prompt and195,995 completion tokens;
the capped stream's usage is absent. A no-material scientific stream completes
at124.02seconds; transport adaptation does not establish model/budget causality.
Report: `docs/prior-eeg-stream-transfer-result.md`.
Protocol: `docs/prior-eeg-stream-transfer-protocol.md`.
Artifacts: `paper/analysis/results/prior_eeg_stream_transfer_raw/`.
Independent SSE/input/public-choice/endpoint audit:
`paper/analysis/audit_prior_eeg_stream_transfer.py`,84 prediction sets,12
request records, zero model calls or refits. Every generated/rejected outcome
is retained; no subjects or favorable draws are appended after scoring.

### S5.3 Other development studies

The following evidence remains available and qualifies the main interpretation.
It is not pooled with the latest cohorts or silently discarded as failed data.

| Development evidence | Retained report or analysis | Reason for supplementary placement |
|---|---|---|
| Initial information deficit: correct/topical/conditional/inverse material, 144 requests including calibration | `paper/analysis/results/hidden_prior_analysis.md` | Reused authored families; later factorial supplies the component contrast |
| Verification reference, 192 requests | `paper/analysis/results/prior_verification_interface_analysis.md` | Earlier reports omit current expectations; later reference audit separates constructions |
| Reference presentation, 168 requests | `paper/analysis/results/prior_reference_salience_analysis.md` | Summary, highlighting, and order bundle presentation changes |
| Policy components, 576 requests | `paper/analysis/results/prior_reference_components_analysis.md` | Reused families; main mixed candidate better distinguishes destination from retention |
| Real-task documentation follow-up | `docs/real-prior-transfer-development-result.md` | No net gain between extracted continuations; no general retrieval benefit established |
| Visible-constraint reminders, 120 requests | `docs/constraint-coverage-transfer-development-result.md` | The sole complete-code score difference is explained by a 1.11e-16 comparison sensitivity |
| Controlled API-boundary repair, 80 requests | `docs/api-boundary-repair-development-result.md` | Nine of ten failures lack a compliant delivery; no broad method-transfer result |
| Computational kernels, scope and local-neutral follow-ups | `docs/prior-cost-kernels-development-result.md`, `docs/prior-granularity-intervention-development-result.md`, `docs/prior-local-neutral-development-result.md` | Limited authored tasks, API-trace coverage, mixed implementations, failed timing gates |
| Initial scientific screens and delivery attempts | `docs/prior-real-science-development-result.md` | Selected states, mutable-service delivery problems and unmatched representation changes |
| Fixed representation ablation and natural-feature intervention | `docs/prior-feature-realization-and-ablation-result.md` | Pipeline effects are not textual-prior effects |
| Scientific repair gate stop | `docs/prior-feature-repair-result.md` | Five length-terminated gate replies; unrun arms have no utility result |
| Constructor-restricted patches | `docs/prior-constructor-patch-result.md` | Restricted action site; free-position successor is used in the main text |

The historical manuscript snapshot is
`paper/prior_material_analysis_history_20261006.md`. The detailed claim ledger is
`docs/prior-material-analysis-paper-claim-ledger.md`. These retain development
history and older numbering. The canonical compact paper makes neither a broad
EGAB efficacy claim nor a complete prior-quality theory.

### S5.4 Sensor physical-relation material and delivery

The official UCI HAR training split supplies 558/251/460 windows from
10/4/7 disjoint participants. The official test participants are reserved in
this development batch. Sampling is every sixth participant-class window.
Rotations use one proper matrix per window, common to the three xyz sensor
groups and constant in time (validation/query seeds 611201/611202).
Native training and the fixed ExtraTrees classifier are identical across arms.

Reference native/rotated query macro F1 is axis .823728/.206067, magnitude
.684090/.684090, Gram .683284/.683284 and union .897989/.293910.
The frozen Gram-minus-axis rotated admission threshold .05 is exceeded by
.477216; this selects a development task before agent calls, not an unscreened
confirmatory sample. Archive SHA and both nested ZIP CRC checks pass.

N adds nothing; B supplies generic temporal/frequency signal background; M
supplies physical vector-length, inner-product, temporal-angle and difference
relations; C is the identical M block plus applicability, diagnostics and
fallback. No reference score or query label enters prompts. Each initial
program and public validation feedback is shared by its four revisions.
Eight initial calls plus 32 revisions complete under the unchanged single
attempt, normal streaming mode and 32,768-token ceiling.

**Table S16. Every sensor development draw.** Macro F1, larger is better.
Unavailable means length termination or execution failure, never zero.

| Model | Regime | Draw | Initial | N | B | M | C |
|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek | Native | 0 | 0.822214 | 0.882000 | 0.867274 | 0.921706 | 0.883200 |
| DeepSeek | Native | 1 | 0.863810 | 0.873374 | 0.881747 | 0.936974 | 0.891455 |
| DeepSeek | Rotated | 0 | 0.697457 | 0.714361 | 0.698648 | 0.748170 | 0.707148 |
| DeepSeek | Rotated | 1 | 0.693782 | unavailable | 0.706961 | 0.726558 | 0.697883 |
| GLM | Native | 0 | unavailable | 0.881536 | 0.914641 | 0.914654 | 0.881234 |
| GLM | Native | 1 | 0.898899 | unavailable | unavailable | 0.892991 | unavailable |
| GLM | Rotated | 0 | 0.696046 | unavailable | unavailable | unavailable | unavailable |
| GLM | Rotated | 1 | unavailable | 0.722318 | 0.722318 | 0.722866 | 0.718571 |

**Table S17. Complete sensor contrasts.** Means over available draws only;
planned draws remain two. These are absolute F1 differences, not relative gains.

| Model | Regime | Contrast | Complete/planned | Mean F1 difference |
|---|---|---|---:|---:|
| DeepSeek | Native | M-N | 2/2 | +0.051653 |
| DeepSeek | Native | M-B | 2/2 | +0.054830 |
| DeepSeek | Native | C-M | 2/2 | -0.042013 |
| DeepSeek | Rotated | M-N | 1/2 | +0.033809 |
| DeepSeek | Rotated | M-B | 2/2 | +0.034560 |
| DeepSeek | Rotated | C-M | 2/2 | -0.034849 |
| GLM | Native | M-N | 1/2 | +0.033118 |
| GLM | Native | M-B | 1/2 | +0.000013 |
| GLM | Native | C-M | 1/2 | -0.033420 |
| GLM | Rotated | M-N | 1/2 | +0.000548 |
| GLM | Rotated | M-B | 1/2 | +0.000548 |
| GLM | Rotated | C-M | 1/2 | -0.004295 |

DeepSeek delivers 19/20 programs (one length); GLM 11/20 (eight lengths,
one complete-code 128/127 broadcast mismatch). All 40 replies have complete
terminal SSE and usage. Prompt/completion tokens are 39,086/225,177 and
38,504/477,593; reasoning tokens 190,611/450,186. No net cost benefit is shown.
Participant diagnostics reuse predictors: each native DeepSeek M-N draw has
five wins/two ties/no losses, the one complete rotated draw six/one/zero.

N already uses invariant quantities; M gains are not first acquisition of
invariance. Programs change several feature groups; C-M also bundles content
and length. There is no identified feature mediation, internal attention effect,
generation-time tool use or cross-task efficacy. Native and rotated regimes
share real recordings and artificial perturbations, not independent families.

Report: `docs/prior-sensor-invariance-agent-result.md`.
Protocol: `docs/prior-sensor-invariance-protocol.md`.
Audit: `paper/analysis/results/prior_sensor_invariance_raw/independent_agent_audit.json`.
It reconstructs 40 streams, shared revision states, input restrictions,
score timing and 60 agent prediction sets without calls, fits or executions.
Admission separately checks 16 reference prediction sets. Full-text method
source: `paper/analysis/results/prior_sensor_invariance_raw/orientation_paper.xml`.

### S5.5 Unused-participant sensor verification

A separate protocol and source/program/prediction hashes are frozen after
development scoring, before extracting the official test signals/labels.
All 2947 windows from participants 2/4/9/10/12/13/18/20/24 are used.
Training remains the 558 native development windows; rotations use seed 611301.
No model calls, retries, program changes or winner selection occur. The 30
executable programs each exactly reproduce saved development-query predictions;
the ten original failures stay unavailable. Thirty agent plus four reference
fits finish before test scoring. Workers have no query/test labels.

**Table S18. Every frozen-program official-test endpoint.** Macro F1,
larger is better. Same slot structure and unavailable states as Table S16.

| Model | Regime | Draw | Initial | N | B | M | C |
|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek | Native | 0 | 0.834922 | 0.855578 | 0.858030 | 0.891213 | 0.856554 |
| DeepSeek | Native | 1 | 0.856392 | 0.877436 | 0.871065 | 0.900655 | 0.855306 |
| DeepSeek | Rotated | 0 | 0.795692 | 0.795039 | 0.794629 | 0.841393 | 0.820690 |
| DeepSeek | Rotated | 1 | 0.825244 | unavailable | 0.825331 | 0.823845 | 0.821686 |
| GLM | Native | 0 | unavailable | 0.842671 | 0.879213 | 0.896030 | 0.884782 |
| GLM | Native | 1 | 0.866129 | unavailable | unavailable | 0.858208 | unavailable |
| GLM | Rotated | 0 | 0.810981 | unavailable | unavailable | unavailable | unavailable |
| GLM | Rotated | 1 | unavailable | 0.806583 | 0.806001 | 0.819625 | 0.800475 |

**Table S19. Every official-test material comparison.** Complete-pair
means; no score imputation. Counts describe draws sharing fixed training.

| Model | Regime | Contrast | Complete/planned | Mean F1 difference |
|---|---|---|---:|---:|
| DeepSeek | Native | M-N | 2/2 | +0.029427 |
| DeepSeek | Native | M-B | 2/2 | +0.031387 |
| DeepSeek | Native | C-M | 2/2 | -0.040004 |
| DeepSeek | Native | C-N | 2/2 | -0.010577 |
| DeepSeek | Rotated | M-N | 1/2 | +0.046354 |
| DeepSeek | Rotated | M-B | 2/2 | +0.022639 |
| DeepSeek | Rotated | C-M | 2/2 | -0.011431 |
| DeepSeek | Rotated | C-N | 1/2 | +0.025651 |
| GLM | Native | M-N | 1/2 | +0.053359 |
| GLM | Native | M-B | 1/2 | +0.016817 |
| GLM | Native | C-M | 1/2 | -0.011248 |
| GLM | Native | C-N | 1/2 | +0.042111 |
| GLM | Rotated | M-N | 1/2 | +0.013042 |
| GLM | Rotated | M-B | 1/2 | +0.013624 |
| GLM | Rotated | C-M | 1/2 | -0.019150 |
| GLM | Rotated | C-N | 1/2 | -0.006108 |

Native DeepSeek M-N differences are +.035635/+.023219, each eight participant
wins/one loss; rotated complete M-N is eight/one. The corresponding participant-
equal mean differences are +.039273/+.025736/+.053086. Participants reuse
training/programs, and overlapping windows are not independent trials.
Rotated DeepSeek draw 1 M-B loses .001486 (four participant wins/five losses).
Native C-N mean changes sign from development +.009640 to test -.010577.
All six complete C-M pairs lose; no causal component or internal mechanism
is isolated. Sparse GLM coverage and population changes remain visible.

Fixed reference native/rotated F1: axis .819411/.211755, magnitude
.781808/.781808, Gram .785707/.785707, union .892853/.307891. These are
representation baselines, not textual-material effects. The audit verifies
76 prediction sets: 60 agent and 16 reference development/test sets, with
zero additional calls, fits or candidate executions.

Report: `docs/prior-sensor-invariance-holdout-result.md`.
Protocol: `docs/prior-sensor-invariance-holdout-protocol.md`.
Artifacts: `paper/analysis/results/prior_sensor_invariance_raw/holdout/`.
Audit: `paper/analysis/audit_prior_sensor_holdout.py`.
This is unused-participant verification of fixed programs in one selected
dataset, not replication of generation or independent scientific families.

### S5.6 MotionSense independent-dataset components

Author commit 261cb0d60611a049ab38127738e42cc510ed50f4 provides 24 participants
and 360 DeviceMotion trial files at 50 Hz. All files remain in 12/4/8-person
train/validation/query groups (IDs 1--12/13--16/17--24). Channels are
userAcceleration xyz, rotationRate xyz and userAcceleration+gravity xyz.
Attitude angles and participant metadata are excluded. Upstream iOS processing
remains; authors' README inconsistently calls the device iPhone 6/6s.

The original preparation stops before fitting at a short downstairs file
after trimming 250 samples per side. A pre-fit amendment uses
min(250, floor(file length/10)) per side for every file; four original
ineligible files become eligible without exclusions or score inspection.
Nonoverlapping 128-sample starts, stride 128, provide up to eight evenly
spaced windows per participant/trial: 1382/449/921 windows overall.
No performance-admission gate is applied. Native training, rotations per
window with validation/query seeds 612101/612102, and ExtraTrees settings
remain the preceding sensor conventions.

Six valid no-material initial programs each branch into seven revisions.
N/B/M/C keep their exact UCI contents; V recommends magnitudes and R temporal/
cross-vector relationships. They are component-restricted text packages,
not a literal content factorial or feature mediation test. P is exact M plus
exact B. C/P expansions have 98 words each, 710/761 characters; full C/P
202 words, 1520/1571 characters. B/V/R/M are 98/110/109/104 words.
Token counts need not match. Initial state, public feedback, legal features,
classifier and one-attempt 32,768-token normal-streaming contract are shared.

**Table S20. All MotionSense draw endpoints.** Query macro F1. Failure
remains unavailable, not zero. Native V draw 0 and rotated M/C draw 1 fail
execution. The two panels share the same regime/draw identifiers.

| Regime | Draw | Initial | N | B | V |
|---|---:|---:|---:|---:|---:|
| Native | 0 | 0.904271 | 0.913554 | 0.920248 | unavailable |
| Native | 1 | 0.927520 | 0.935069 | 0.919328 | 0.926502 |
| Native | 2 | 0.926654 | 0.926250 | 0.934753 | 0.934212 |
| Rotated | 0 | 0.914248 | 0.920240 | 0.928837 | 0.925332 |
| Rotated | 1 | 0.887835 | 0.884991 | 0.904372 | 0.887518 |
| Rotated | 2 | 0.914308 | 0.931196 | 0.909318 | 0.941627 |

| Regime | Draw | R | M | C | P |
|---|---:|---:|---:|---:|---:|
| Native | 0 | 0.936880 | 0.948127 | 0.930167 | 0.935585 |
| Native | 1 | 0.937072 | 0.925672 | 0.925074 | 0.932085 |
| Native | 2 | 0.939318 | 0.936112 | 0.932774 | 0.947821 |
| Rotated | 0 | 0.932681 | 0.937080 | 0.913772 | 0.927135 |
| Rotated | 1 | 0.898880 | unavailable | unavailable | 0.901049 |
| Rotated | 2 | 0.926867 | 0.933478 | 0.930376 | 0.923431 |

**Table S21. Every prespecified MotionSense comparison.** Means only
over complete matched draws; unmatched arm means must not be subtracted.

| Regime | Contrast | Complete/planned | Mean F1 difference |
|---|---|---:|---:|
| Native | M-N | 3/3 | +0.011679 |
| Native | M-B | 3/3 | +0.011861 |
| Native | M-V | 2/3 | +0.000535 |
| Native | M-R | 3/3 | -0.001120 |
| Native | C-M | 3/3 | -0.007299 |
| Native | P-M | 3/3 | +0.001860 |
| Native | C-P | 3/3 | -0.009158 |
| Rotated | M-N | 2/3 | +0.009561 |
| Rotated | M-B | 2/3 | +0.016201 |
| Rotated | M-V | 2/3 | +0.001800 |
| Rotated | M-R | 2/3 | +0.005505 |
| Rotated | C-M | 2/3 | -0.013205 |
| Rotated | P-M | 2/3 | -0.009996 |
| Rotated | C-P | 2/3 | -0.003209 |

All five complete M-B pairs improve; native M-N draw 1 loses .009397.
All five complete C-M pairs lose. Native C-P loses in all draws;
rotated C-P is -.013363/+.006945. Both rotated P-M pairs lose.
M-V is near zero, native M-R splits one win/two losses, rotated complete
M-R both improve. Neither a single effective component nor a universal
harmful extension is identified. Participant diagnostics and all draw
contrasts remain in the saved analysis; they share fitted programs.

**Table S22. MotionSense delivery and reported usage.** Every slot
receives a complete SSE response ending normally; none is retried or truncated.
Initial slots and revisions are separate. No net cost advantage is established.

| Stage/arm | Planned | Executable | Prompt tokens | Completion tokens | Reasoning tokens |
|---|---:|---:|---:|---:|---:|
| Initial/N | 6 | 6 | 2250 | 41694 | 33242 |
| Revision/N | 6 | 6 | 11913 | 47097 | 35916 |
| Revision/B | 6 | 6 | 12693 | 50973 | 38505 |
| Revision/V | 6 | 5 | 12831 | 40646 | 30178 |
| Revision/R | 6 | 6 | 12825 | 43615 | 32249 |
| Revision/M | 6 | 5 | 12825 | 61550 | 49378 |
| Revision/C | 6 | 5 | 13497 | 60138 | 47854 |
| Revision/P | 6 | 6 | 13581 | 53489 | 41553 |

**Table S23. MotionSense fixed reference query policies.** Four fits,
same training/classifier, both coordinate regimes. Not textual-prior effects.

| Reference | Native F1 | Rotated F1 |
|---|---:|---:|
| Axis | 0.929162 | 0.512197 |
| Magnitude | 0.806569 | 0.806569 |
| Gram | 0.884961 | 0.884961 |
| Union | 0.934921 | 0.619066 |

Archive CRC/hash, all 360 source files and sampled windows, participant
separation, rotations, source stability, 48 payloads/streams, six shared
branch states, exact material contents, no query labels, post-call scoring
and 106 prediction sets pass an audit with no requests/fits/candidate runs.
Independent acquisition and new generation strengthen within-domain evidence;
one model, three draws, code errors, approximate length matching and prior
selection of this research direction limit broader interpretation.

Report: `docs/prior-sensor-component-transfer-result.md`.
Protocol: `docs/prior-sensor-component-transfer-protocol.md`.
Amendment: `docs/prior-sensor-component-transfer-extraction-amendment.md`.
Full endpoints/usage: `paper/analysis/results/prior_sensor_component_transfer_raw/agent/complete_result.md`.
Audit: `paper/analysis/results/prior_sensor_component_transfer_raw/independent_audit.json`.
Sources: `docs/prior-sensor-component-transfer-literature.md`.

### S5.8 Frozen-program rotation-column diagnosis

The post hoc protocol includes all twenty saved DeepSeek N/M revision slots
from HAR and MotionSense, retaining two original unavailable programs.
For each executable program, 96 evenly spaced unlabeled training windows
undergo two fixed rotations (seeds 614101/614102). A column is empirically
invariant only if both probes pass rtol=1e-7 and atol=1e-8. This finite test
includes constant/numerically stable columns and proves no all-input property.

Full, invariant-only and sensitive-only representations retain dimension and
column order, zeroing inactive columns. The same classifier is refitted once
per representation: 54 fits, no requests, repairs or program selection.
All eighteen full programs exactly reproduce saved development predictions.
HAR endpoints use the existing official test; MotionSense uses its existing
query. Labels remain outside workers and all fits precede scoring.

**Table S24. Every numerical mask endpoint.** Macro F1. Inv. denotes
empirically invariant columns; Inv.-only/Sens.-only zero the other columns.
Unavailable programs retain their original failure status.

| Dataset | Regime | Draw | Arm | Inv./total | Full | Inv.-only | Sens.-only |
|---|---|---:|---|---:|---:|---:|---:|
| HAR | Native | 0 | M | 141/238 | 0.891213 | 0.792414 | 0.861575 |
| HAR | Native | 0 | N | 111/252 | 0.855578 | 0.753236 | 0.822793 |
| HAR | Native | 1 | M | 101/244 | 0.900655 | 0.810304 | 0.866853 |
| HAR | Native | 1 | N | 117/247 | 0.877436 | 0.787860 | 0.818128 |
| HAR | Rotated | 0 | M | 253/256 | 0.841393 | 0.840635 | 0.359363 |
| HAR | Rotated | 0 | N | 255/255 | 0.795039 | 0.795039 | 0.048020 |
| HAR | Rotated | 1 | M | 256/256 | 0.823845 | 0.823845 | 0.048020 |
| HAR | Rotated | 1 | N | unavailable | unavailable | unavailable | unavailable |
| Motion | Native | 0 | M | 162/225 | 0.948127 | 0.931526 | 0.906014 |
| Motion | Native | 0 | N | 75/215 | 0.913554 | 0.867415 | 0.904061 |
| Motion | Native | 1 | M | 140/254 | 0.925672 | 0.909246 | 0.906880 |
| Motion | Native | 1 | N | 62/253 | 0.935069 | 0.879895 | 0.921879 |
| Motion | Native | 2 | M | 155/236 | 0.936112 | 0.925138 | 0.912356 |
| Motion | Native | 2 | N | 33/252 | 0.926250 | 0.800687 | 0.901998 |
| Motion | Rotated | 0 | M | 243/243 | 0.937080 | 0.937080 | 0.057502 |
| Motion | Rotated | 0 | N | 255/255 | 0.920240 | 0.920240 | 0.057502 |
| Motion | Rotated | 1 | M | unavailable | unavailable | unavailable | unavailable |
| Motion | Rotated | 1 | N | 253/253 | 0.884991 | 0.884991 | 0.057502 |
| Motion | Rotated | 2 | M | 255/255 | 0.933478 | 0.933478 | 0.057502 |
| Motion | Rotated | 2 | N | 248/248 | 0.931196 | 0.931196 | 0.057502 |

**Table S25. All paired mask differences.** M-N macro F1; complete pairs
only. Masked fits are computational diagnostics, not new material effects.

| Dataset | Regime | Draw | Full | Inv.-only | Sens.-only |
|---|---|---:|---:|---:|---:|
| HAR | Native | 0 | +0.035635 | +0.039178 | +0.038782 |
| HAR | Native | 1 | +0.023219 | +0.022443 | +0.048725 |
| HAR | Rotated | 0 | +0.046354 | +0.045596 | +0.311343 |
| HAR | Rotated | 1 | unavailable | unavailable | unavailable |
| Motion | Native | 0 | +0.034573 | +0.064111 | +0.001953 |
| Motion | Native | 1 | -0.009397 | +0.029351 | -0.014999 |
| Motion | Native | 2 | +0.009863 | +0.124451 | +0.010359 |
| Motion | Rotated | 0 | +0.016840 | +0.016840 | +0.000000 |
| Motion | Rotated | 1 | unavailable | unavailable | unavailable |
| Motion | Rotated | 2 | +0.002282 | +0.002282 | +0.000000 |

HAR native draw 1 M improves despite fewer invariant columns than N.
Every native M program loses F1 when only invariant columns remain. All five
executable rotated MotionSense programs are empirically invariant, and their
full/invariant-only predictions are identical despite unequal N/M quality.
Thus a simple count or binary invariance explanation is insufficient.
The HAR rotated sensitive-only gap .311343 compares M's three active columns
with N's zero active columns, not two useful sensitive representations.
Classifier refits and arm-specific masks preclude feature mediation or a
decomposition of the original textual-treatment effect.

Protocol: `docs/prior-sensor-rotation-ablation-protocol.md`.
Report: `docs/prior-sensor-rotation-ablation-result.md`.
Endpoints: `paper/analysis/results/prior_sensor_rotation_ablation_raw/result.md`.
Audit: `paper/analysis/results/prior_sensor_rotation_ablation_raw/independent_audit.json`.
The audit checks eighteen masks, eighteen development identity checks and
72 prediction sets with zero additional calls, fits or candidate executions.
Closest data-science prior work: `docs/prior-science-agent-closest-work.md`.

### S5.9 Service-stopped facts/construction factorial

This exploratory factorial was frozen before the service failure: G supplied
general physical context, F supplied rotation identities, O supplied concrete
vector constructions, and FO supplied both. It planned 80 one-shot requests
across ten reused parent states, with no retry, repair, or imputation. The
service was stopped after 41 requests had started. Thirty-nine terminal
records were saved, two started requests were interrupted with remote outcome
unknown, and 39 slots were never started. **Unrun is not zero.** No complete
four-arm block was observed, so the fact main effect, construction main
effect, and interaction are all unidentified. Sparse pair contrasts are
reported for auditability and are not pooled into factorial effects.

**Table S26. Endpoint/status for all 80 planned slots.** Numbers are query
macro F1 for executable programs; status words identify missing endpoints.

| Dataset/model | Regime | Draw | G | F | O | FO |
|---|---|---:|---|---|---|---|
| HAR/DeepSeek | Native | 0 | network | HTTP | unrun | 0.897626 |
| HAR/DeepSeek | Native | 1 | unrun | unrun | HTTP | unrun |
| HAR/DeepSeek | Rotated | 0 | length | 0.805946 | unknown | unrun |
| HAR/DeepSeek | Rotated | 1 | unrun | unknown | unrun | unrun |
| HAR/GLM | Native | 0 | 0.863614 | unrun | 0.892976 | length |
| HAR/GLM | Native | 1 | unrun | 0.882919 | unrun | unrun |
| HAR/GLM | Rotated | 0 | length | length | length | length |
| HAR/GLM | Rotated | 1 | unrun | unrun | length | unrun |
| Motion/DeepSeek | Native | 0 | unrun | unrun | unrun | unrun |
| Motion/DeepSeek | Native | 1 | 0.935732 | unrun | unrun | 0.931759 |
| Motion/DeepSeek | Native | 2 | 0.934251 | 0.931873 | 0.928672 | HTTP |
| Motion/DeepSeek | Rotated | 0 | stream | 0.917730 | unrun | 0.923165 |
| Motion/DeepSeek | Rotated | 1 | 0.885357 | unrun | 0.902280 | 0.887742 |
| Motion/DeepSeek | Rotated | 2 | unrun | network | unrun | unrun |
| Motion/GLM | Native | 0 | unrun | code | code | code |
| Motion/GLM | Native | 1 | unrun | unrun | 0.925995 | 0.954996 |
| Motion/GLM | Native | 2 | unrun | unrun | length | unrun |
| Motion/GLM | Rotated | 0 | unrun | length | unrun | unrun |
| Motion/GLM | Rotated | 1 | length | unrun | unrun | unrun |
| Motion/GLM | Rotated | 2 | 0.931079 | length | unrun | length |

**Table S27. Available contrasts summarized by dataset/model/regime.** Each
entry is the mean difference among complete prespecified pairs followed by
the number of complete pairs over the planned draw count. “Unavailable” means
that no complete pair existed; it is not a zero estimate.

| Dataset/model | Regime | F-G | O-G | FO-G | Complete quadruples |
|---|---|---|---|---|---:|
| HAR/DeepSeek | Native | unavailable (0/2) | unavailable (0/2) | unavailable (0/2) | 0/2 |
| HAR/DeepSeek | Rotated | unavailable (0/2) | unavailable (0/2) | unavailable (0/2) | 0/2 |
| HAR/GLM | Native | unavailable (0/2) | +0.029362 (1/2) | unavailable (0/2) | 0/2 |
| HAR/GLM | Rotated | unavailable (0/2) | unavailable (0/2) | unavailable (0/2) | 0/2 |
| Motion/DeepSeek | Native | -0.002378 (1/3) | -0.005580 (1/3) | -0.003973 (1/3) | 0/3 |
| Motion/DeepSeek | Rotated | unavailable (0/3) | +0.016923 (1/3) | +0.002385 (1/3) | 0/3 |
| Motion/GLM | Native | unavailable (0/3) | unavailable (0/3) | unavailable (0/3) | 0/3 |
| Motion/GLM | Rotated | unavailable (0/3) | unavailable (0/3) | unavailable (0/3) | 0/3 |

**Table S28. Delivery and reported usage.** Usage totals include only service
records that reported token counts; unknown usage is absent, not zero. The
reasoning field is a reported service field and is not treated as inference
compute.

| Dataset/model | Arm | Valid/planned | Usage/planned | Prompt/completion | Reasoning/planned | Reasoning tokens |
|---|---|---:|---:|---:|---:|---:|
| HAR/DeepSeek | G | 0/4 | 1/4 | 2126/32768 | 1/4 | 32768 |
| HAR/DeepSeek | F | 1/4 | 1/4 | 2140/19017 | 1/4 | 17259 |
| HAR/DeepSeek | O | 0/4 | 0/4 | 0/0 | 0/4 | 0 |
| HAR/DeepSeek | FO | 1/4 | 1/4 | 2488/10985 | 1/4 | 9072 |
| HAR/GLM | G | 1/4 | 2/4 | 4375/62754 | 2/4 | 58278 |
| HAR/GLM | F | 1/4 | 2/4 | 4047/60204 | 2/4 | 57925 |
| HAR/GLM | O | 1/4 | 3/4 | 7072/90805 | 3/4 | 87931 |
| HAR/GLM | FO | 0/4 | 2/4 | 4403/65536 | 2/4 | 65499 |
| Motion/DeepSeek | G | 3/6 | 3/6 | 6460/22093 | 3/6 | 16719 |
| Motion/DeepSeek | F | 2/6 | 2/6 | 4284/16288 | 2/6 | 12665 |
| Motion/DeepSeek | O | 2/6 | 2/6 | 4679/18851 | 2/6 | 15020 |
| Motion/DeepSeek | FO | 3/6 | 3/6 | 6235/43879 | 3/6 | 39180 |
| Motion/GLM | G | 1/6 | 2/6 | 4951/64870 | 2/6 | 61047 |
| Motion/GLM | F | 0/6 | 3/6 | 6237/94845 | 3/6 | 90858 |
| Motion/GLM | O | 1/6 | 3/6 | 5501/75304 | 3/6 | 70527 |
| Motion/GLM | FO | 1/6 | 3/6 | 6078/77610 | 3/6 | 74414 |

**Table S29. Prespecified pair contrasts for draws with at least one
available pair.** Differences are query macro-F1 of the first arm minus the
second; other contrasts in the same draw remain unavailable.

| Dataset/model | Regime | Draw | F-G | O-G | FO-F | FO-O | FO-G |
|---|---|---:|---:|---:|---:|---:|---:|
| HAR/GLM | Native | 0 | unavailable | +0.029362 | unavailable | unavailable | unavailable |
| Motion/DeepSeek | Native | 1 | unavailable | unavailable | unavailable | unavailable | -0.003973 |
| Motion/DeepSeek | Native | 2 | -0.002378 | -0.005580 | unavailable | unavailable | unavailable |
| Motion/DeepSeek | Rotated | 0 | unavailable | unavailable | +0.005435 | unavailable | unavailable |
| Motion/DeepSeek | Rotated | 1 | unavailable | +0.016923 | unavailable | -0.014538 | +0.002385 |
| Motion/GLM | Native | 1 | unavailable | unavailable | unavailable | +0.029000 | unavailable |

The stopped service therefore leaves the factorial question open. The sparse
directions mix across dataset, model, regime, and contrast, and cannot support
a claim that construction advice generally dominates factual statements.
The two interrupted requests have unknown remote completion and usage; they
are retained as unknown rather than treated as failures or successes.

### S5.7 Independent-task execution gate: vectorization provider pilot

The bundled hardened vectorization task passed a mechanical freeze with one
complete 24-repeat permutation block, four arms, three adaptive rounds, and
288 planned proposal slots. A subsequent resume opened the public evaluator,
completed all 24 shared baselines, and produced eleven arm-round records with
real model proposals before the Codex provider stalled during plugin
synchronization. Because the frozen cohort did not complete, these records are
an execution-feasibility artifact rather than an endpoint contrast. The pilot
result and freeze hash are recorded in
`docs/prior-vectorization-provider-pilot-result-20261007.md`; no partial score
is pooled with the primary or supplementary estimands.

### S5.10 Cross-family PDE revision screen and local backend diagnosis

The PDEAgent-Bench-derived screen completed 56 planned requests: fourteen
initial N solvers and 42 N/B/M revisions across seven cases in four families.
All revisions in a block share the initial code and public execution feedback;
no numerical-reference score is fed back. Every arm receives the same full
DOLFINx API guide. M adds researcher-authored method summaries to B's general
background. Fixed-reference support scoring opens after completion. Low-
viscosity Stokes was excluded by a pre-agent zero-control admission rule.

| Case | N valid / 2 | M valid / 2 | M-N planned loss |
| --- | ---: | ---: | ---: |
| Convection-diffusion, high Pe | 2 | 2 | +9.91e-13 |
| Convection-diffusion, low Pe | 2 | 1 | +0.500000439 |
| Heat, basic | 1 | 2 | -0.500117427 |
| Heat, high frequency | 1 | 1 | -9.34e-8 |
| Poisson, high contrast, no exact solution | 2 | 2 | +1.88e-7 |
| Poisson, variable coefficient | 2 | 2 | 0 |
| Stokes, basic | 0 | 1 | -0.499999354 |

Valid revisions are N 10/14, B 10/14, and M 11/14. Case-equal M-N planned
loss is -0.071445178; family-equal loss is -0.125014450. M/N partitions are
nine both-valid, two M-only, one N-only, and two neither-valid blocks. Their
loss contributions are -0.000017459, -0.142856245, +0.071428526, and 0.
Six cases have a common-valid pair; their case-equal raw relative-L2 difference
is -0.000040769. Exploratory M-B loss is -0.071391454, but its both-valid
contribution is +0.000036884. Related cases and two draws do not support
population inference. The protocol inconsistently names common-valid quality
and all-request loss as primary; both were specified and are disclosed.

In two unchanged-source Stokes replays, N fails PETSc setup (reason -11) while
M's MUMPS solve converges (reason 4). All 10000 evaluation points are located;
the original M output is reproduced exactly without a zero fallback. Two
additional single-field AST interventions show that adding MUMPS to N returns
exactly M's field, whereas removing MUMPS from M produces solver NaN followed
by an all-zero, apparently valid field. These operator probes establish local
implementation dependence, not a prior-content causal mechanism or an agent
baseline. The original M numerical error is 1.292116586e-6. No probe replaces
original code, scores, or failures.

Static inspection finds only one explicit KSP-reason call in eleven delivered
M programs; planned refinement comparisons are not implemented in the reviewed
paths. N/B also have length-censored outputs, while M's invalid replies violate
the JSON envelope. No fenced reply is repaired or executed. The strongest
shortcut-resistant case supplies no M-N gain. The result supports a local
recovery observation and a testable executable-check hypothesis, not general
EGAB efficacy. Full case rows, costs, provenance, and limitations are in
`docs/prior-pde-cross-family-screen-result-20261007.md`; machine-readable
records are in `artifacts/pde-prior-cross-family-audit-20261007/` and the
two separate `artifacts/pde-prior-stokes-*20261007/` diagnostic roots.

### S5.11 Failure-repair mismatch probe: preservation without functional gain

The frozen v3 cohort uses row normalization, iterative-solver return contracts,
and floating-point centering. Each task has a faulty starter and an
independently valid starter; N, RAW, and COMPILED are crossed with two models,
giving 36 requests. RAW supplies an explicitly labelled cross-task action on
valid states; COMPILED supplies an oracle false gate and a preserve instruction.
The design evaluates supplied instructions, not learned applicability gates.
Generation has no execution tools, and acceptance uses one local fixture per
task. The unrun v2 cohort was retained; v3 replaced an unavailable sklearn task
and clarified the centering contract before requests.

Initial provider failure consumed ten HTTP-error cells and one interrupted,
transport-unknown cell. After readiness recovered, only the remaining 25 cells
were issued, and all returned responses. No consumed cell was replayed.

| Arm | Strict correct / planned | Provider-censored | Format failures among responses | Matched correct after extraction / responses | Valid-state correct after extraction / responses |
|---|---:|---:|---:|---:|---:|
| N | 7/12 | 2 | 3 | 5/5 | 5/5 |
| RAW | 9/12 | 3 | 0 | 4/4 | 5/5 |
| COMPILED | 4/12 | 6 | 2 | 2/2 | 4/4 |

The primary extractor accepts only a complete program or one code fence with
no surrounding explanation. All five format failures are GLM replies with one
complete code block plus commentary; none is length-terminated. A separately
labelled post-hoc replay extracted those blocks without editing programs. All
five passed the original verifier, giving 25/25 correct among returned
programs. This does not impute outcomes for the eleven provider-censored cells.

Among the three RAW/COMPILED valid-state pairs with both responses, post-hoc
extraction gives 3/3 validity in both arms, zero harmful edits in either, and
AST preservation 1/3 versus 3/3. The single both-response matched pair is
correct in both arms. Strict mismatch AST counts are 1/6 versus 2/6, so the
frozen mechanical continuation rule reports eligible_for_followup_only. This
is not evidence of functional benefit: strict COMPILED also loses a paired
valid delivery to commentary, and no observed no-prior matched program fails
numerical acceptance after extraction. The two additional preserved programs
avoid edits that were numerically harmless in the RAW replies.

These small, selected comparisons establish neither a causal preservation
effect nor a general repair advantage. Supplied gates, explicit mismatch labels,
one sample per cell, unequal provider censoring, and single-fixture acceptance
limit the conclusion to observed delivery and editing behavior. Expansion of
these micro-tasks is stopped. Original scores and the frozen rule are retained.
The manifest, responses, acceptance traces, and separate provider/format
accounting are in `artifacts/failure-repair-mismatch-probe-20261008-v3/`;
`scripts/analyze_failure_repair_mismatch_accounting.py` reconstructs the latter.

## S6. Reproduction and interpretation boundary

`paper/REPRODUCING.md` gives the zero-call reconstruction commands. The generated
`paper/analysis/results/paper_evidence_manifest.json` records exact main-table
selectors, rounded values, source hashes, denominator checks, delivery
decomposition, follow-up comparison rows, cross-cohort separation, sequential
decision accounting, cross-dataset search and coverage, and figure data.
Figure files are standalone SVG/PDF/PNG.
No candidate is rerun or predictor fitted by that reconstruction.

The literature update in `docs/prior-material-final-literature-check.md`
positions ExpeL and Agent Workflow Memory as prior experience-transfer work.
Consequently, experience transfer itself is not our novelty claim. The paper
contributes a bounded measurement distinction and empirical failure cases.
Broader scientific tasks, an independently validated selector, and autonomous
agent evaluation would be needed to support stronger system claims.
