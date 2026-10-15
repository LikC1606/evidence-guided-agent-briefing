# Post-hoc information-deficit robustness analysis

No additional model calls. Numerical classifications describe emitted behavior on eight hidden cases, not latent method knowledge or mediation. Inputs are pinned by SHA-256 in the JSON companion.

## Calculation versus requested convention

| Model | Material | Correct mapping | Inverse mapping | Single estimand for both labels | Other numeric | Invalid | Target-convention compatible |
|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | boundary | 10/12 | 0 | 0 | 2 | 0 | 10/12 |
| deepseek | fact | 12/12 | 0 | 0 | 0 | 0 | 12/12 |
| deepseek | none | 1/12 | 1 | 7 | 3 | 0 | 9/12 |
| deepseek | topical | 0/12 | 2 | 4 | 5 | 1 | 6/12 |
| deepseek | wrong | 0/12 | 10 | 0 | 1 | 1 | 10/12 |
| glm-flash | boundary | 12/12 | 0 | 0 | 0 | 0 | 12/12 |
| glm-flash | fact | 12/12 | 0 | 0 | 0 | 0 | 12/12 |
| glm-flash | none | 1/12 | 2 | 1 | 0 | 8 | 4/12 |
| glm-flash | topical | 2/12 | 0 | 1 | 0 | 9 | 3/12 |
| glm-flash | wrong | 0/12 | 10 | 0 | 0 | 2 | 10/12 |

A compatible candidate returns one of the two target conventions for every hidden input. A single-estimand candidate additionally returns the same value for A and B on each of the four paired datasets. All paired targets are distinct. No mixed-convention candidates were observed. Numerical compatibility is limited to these checks and does not prove the candidate generalizes.

DeepSeek without material: 9/12 compatible candidates but 1/12 correct mappings; seven ignore the code and compute a single target convention, and one implements the inverse mapping. Thus eight of eleven observed failures retain a valid target-convention calculation on this hidden set. Fact changes requested-convention success by +11/12 and target-convention compatibility by +3/12. These are separate endpoint contrasts, not a causal partition of rescued failures across independent generations.

## Conservative failure-rescue sensitivity

| Model | Reference | Observed fact gain | Gain if all reference length failures pass | Gain if all reference invalid candidates pass |
|---|---|---:|---:|---:|
| deepseek | none | 11/12 | 11/12 | 11/12 |
| deepseek | topical | 12/12 | 12/12 | 11/12 |
| glm-flash | none | 11/12 | 4/12 | 3/12 |
| glm-flash | topical | 10/12 | 1/12 | 1/12 |

These are hypothetical bounds obtained by assigning success to existing reference failures and keeping all other recorded outputs fixed. They are not larger-budget experiments, counterfactual predictions, or estimates conditional on producing code. No conditioning on treatment-dependent output availability is used. In particular, a longer generation could change other outputs; that possibility is not bounded here.

## Family sensitivity

| Model | Fact minus none, excluding any one family | Fact minus topical, excluding any one family | Wrong minus none, excluding any one family |
|---|---:|---:|---:|
| deepseek | 9 to 10 / 10 | 10 to 10 / 10 | -1 to 0 / 10 |
| glm-flash | 9 to 10 / 10 | 8 to 9 / 10 | -1 to 0 / 10 |

Removing any single family preserves the observed fact advantage. The harm count advantage is zero after removing the sole no-material success family, reinforcing that inverse-rule fingerprints support behavior alignment more strongly than an aggregate harm magnitude. Families remain authored and dependent; no significance or population inference follows.

## Unresolved identification

Correct facts bundle protocol mapping and formula definitions. The next targeted 2x2 split must cross mapping absent/present with formula definitions absent/present, using the same two codebooks and inputs. A mapping-only success would show usable convention knowledge without a supplied formula; a formula-only success cannot establish acquisition of an unavailable mapping. This split should be judged prospectively, with output-budget status kept in every denominator.
