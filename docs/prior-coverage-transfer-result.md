# Source-optimal portfolios do not identify a robust agent recommendation

2026-10-06. A separate prospective continuation finishes 120 fixed predictors,
256 search episodes and 768 model requests. Every request receives a service
response; 246/256 strict final choices deliver. No response is repaired, task
substituted, or final quality imputed. The independent audit replays action
legality and exact feedback without calls or fits.

## Main result

Eight source datasets determine conditional pairs using only source validation
scores. The median source feature count is 12. Compact tasks use svr/extra;
wide tasks use extra/hist. Every episode sees the ridge baseline and has
exactly two new candidate validation opportunities. The same source-derived
rule is a deterministic comparator. N has no optional material, W retains
source winners, F full source comparisons, and C conditional pair coverage.

| Search policy | Dataset-equal final normalized MAE |
|---|---:|
| DeepSeek N | 0.349235 |
| DeepSeek W | 0.366158 |
| DeepSeek F | 0.358274 |
| DeepSeek C | 0.348343 |
| Fixed forest, svr | 0.345639 |
| Deterministic conditional portfolio | 0.334999 |
| All-validation minimum, larger budget | 0.339007 |

DeepSeek delivers all 128 choices and all 256 proposals. Every delivered
choice equals the available target-validation minimum. C-N = -0.000892, with
two dataset wins, two ties and four losses; C-W = -0.017814 (3/5/0) and
C-F = -0.009930 (2/4/2). Family-collapsed means are -0.003010, -0.012019
and -0.006473, after collapsing both apnea and Friedman pairs. These are
descriptive finite-corpus contrasts, not population significance claims.

The deterministic conditional rule beats fixed forest/SVR by -0.010640,
with five wins, two ties and one loss; family-collapsed delta is -0.010122.
But its entire +0.013344 advantage over DeepSeek C arises on one synthetic
Friedman dataset: every other dataset mean ties. Therefore the rule result
does not establish a broad agent execution failure or robust policy benefit.

## Every target, including harms and ties

| Target | DeepSeek N | W | F | C | Conditional rule |
|---|---:|---:|---:|---:|---:|
| 229_pwLinear | 0.329490 | 0.300458 | 0.298746 | 0.298746 | 0.298746 |
| 579_fri_c0_250_5 | 0.312780 | 0.366157 | 0.328202 | 0.366157 | 0.259403 |
| 556_analcatdata_apnea2 | 0.178250 | 0.203365 | 0.178250 | 0.135897 | 0.135897 |
| 557_analcatdata_apnea1 | 0.130570 | 0.203942 | 0.207411 | 0.130605 | 0.130605 |
| 4544_GeographicalOriginalofMusic | 0.352332 | 0.352332 | 0.352332 | 0.352332 | 0.352332 |
| 665_sleuth_case2002 | 0.623164 | 0.624926 | 0.623164 | 0.624926 | 0.624926 |
| 678_visualizing_environmental | 0.626675 | 0.626675 | 0.626675 | 0.626675 | 0.626675 |
| 581_fri_c3_500_25 | 0.240620 | 0.251409 | 0.251409 | 0.251409 | 0.251409 |

Each agent cell averages two splits and two service draws, not four datasets.
Rules average two frozen splits. Synthetic Friedman tasks and the apnea pair
are related families; native numeric encodings, random group splits and the
five-method registry bound the scientific claim.

## Source tie boundary

Compact source scores have three exactly tied best pairs. The frozen registry
tie-break chooses svr/extra; source scores alone do not uniquely support it.
Keeping the wide extra/hist rule fixed, retrospective sensitivity gives:

| Compact pair | Source coverage score | Target mean final normalized MAE |
|---|---:|---:|
| svr, extra | 0.496183 | 0.334999 |
| forest, extra | 0.496183 | 0.365845 |
| extra, hist | 0.496183 | 0.348343 |

All tied alternatives are retained. The non-selected pairs are retrospective
diagnostics, not additional prospective candidate policies. The source-optimal
set spans both sides of the fixed comparator; selecting its best after seeing
target final scores would be outcome-dependent optimization. Neither source
optimum nor implementation validity proves target utility.

The C payload contains the complete serialized portfolio: stratum source
identities, selected pair, selected coverage score, all six pair-coverage
scores per stratum, threshold and caveat. The protocol describes a conditional
portfolio report; it did not enumerate each JSON field. This implemented
content is retained in the manifest and is not retroactively changed. C
differs from F in aggregation, content and length; no pure compression or
format effect can be inferred.

## Agent use and delivery

| Model | Arm | Strict final delivered | Valid proposals |
|---|---|---:|---:|
| GLM | N | 29/32 | 62/64 |
| GLM | W | 29/32 | 49/64 |
| GLM | F | 31/32 | 57/64 |
| GLM | C | 29/32 | 64/64 |
| DeepSeek | N | 32/32 | 64/64 |
| DeepSeek | W | 32/32 | 64/64 |
| DeepSeek | F | 32/32 | 64/64 |
| DeepSeek | C | 32/32 | 64/64 |

Every delivered GLM final decision also matches its available validation
minimum. C's valid proposals do not ensure reliable final delivery.
Compact pair adherence is GLM 16/24 and DeepSeek 10/24; wide adherence is
GLM 4/8 and DeepSeek 8/8. The material is optional and target feedback has
priority, so departures are not contract violations or evidence of an
internal misunderstanding. Only their evaluated sets and endpoint differences
are observed.

GLM's complete four-pair contrasts are:

| Contrast | Complete targets / planned | Mean delta | Wins / ties / losses |
|---|---:|---:|---|
| C-N | 3/8 | +0.006617 | 1/0/2 |
| C-W | 3/8 | -0.069680 | 2/1/0 |
| C-F | 4/8 | -0.010937 | 1/1/2 |

Rows have different subsets. Their means cannot be compared as a common
population or as full-corpus GLM efficacy. Full task/draw details remain in
the audit. Costs count requests/tokens, not sequential experiment compute.

## Contribution and next decision

The result refutes a simple claim that actionable source coverage is sufficient
for effective briefing. On this corpus, it is better than winner reports in
DeepSeek mean error, almost ties no report, loses to a fixed no-report search,
and fails to identify a unique robust source-derived policy. The rule-versus-
agent difference is concentrated in one synthetic task. Auto-sklearn 2.0
already studies source portfolios and metadata policy selection; portfolio
construction itself is not a new contribution.

A stronger future test must make applicability and source-policy ambiguity
observable before recommendation, with independent real tasks and a primary
comparison to a same-information deterministic policy. Repeating optional
source score reports or selecting the most favorable tied pair after outcomes
cannot satisfy that requirement. This completed study is evidence for the
paper's decision diagnostics, not proof of top-tier readiness.

Protocol: `docs/prior-coverage-transfer-protocol.md`.
Runner: `paper/analysis/run_prior_coverage_transfer.py`.
Audit: `paper/analysis/audit_prior_coverage_transfer.py`.
Artifacts: `paper/analysis/results/prior_coverage_transfer_raw/`.
