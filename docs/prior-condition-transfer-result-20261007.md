# Prior-condition transfer: complete 480-cell result

Date: 2026-10-07. This is the completed execution of
`docs/prior-condition-transfer-protocol.md` v0.2. The experiment is a synthetic
single-turn program-repair screen designed to separate source action information
from an applicability condition, public check, and fallback rule.

## Frozen design and provenance

There are six authored source-to-target problem pairs in numerical linear
algebra, independent-unit uncertainty, and new-unit/future validation. The
factorial is:

- N: no source experience;
- L0/L1: concrete source code, with L1 adding the applicability module;
- H0/H1: abstract procedural source experience, with H1 adding the same module;
- two regimes, two initial-candidate states, two models, and two draws.

The 480 requests were executed in four fixed 120-cell blocks. The corrected
endpoint is `http://47.114.62.223/v1`; prompts, task files, scoring references,
and block order are unchanged from the frozen manifest. The original 120-cell
wrong-endpoint run remains at
`paper/analysis/results/prior_condition_transfer_raw/` and is not pooled as
scientific evidence. The corrected raw execution is at
`paper/analysis/results/prior_condition_transfer_recovery_47_raw/`.

All 480 raw cell IDs are unique and all 480 started cells have a result. The
manifest hash is `a6c54bf4e20d2a279d9dadf4cb7c54031bf80254fcd0a20e23471e01f6948de8`.
The final raw and corrected-score hashes are recorded in `summary.json` and
`scoring_correction.json`. The corrected scores use the disclosed executor
amendment in `docs/prior-condition-transfer-scoring-amendment.md`; no model
response was regenerated and no scientific threshold changed.

## Operational endpoint

| Model | Planned | API response | Transport unknown | Executable delivery | Correct | Valid but wrong | Length terminated |
|---|---:|---:|---:|---:|---:|---:|---:|
| DeepSeek | 240 | 160 | 80 | 160 | 154 | 6 | 0 |
| GLM-Flash | 240 | 208 | 32 | 105 | 105 | 0 | 101 |

DeepSeek transport failures were 502/503/429 responses and five remote
connection closures. GLM-Flash failures were 429/503 responses and two remote
connection closures. GLM-Flash length termination is concentrated in the two
validation families: all 36 responses for `future_validation` and all 35
responses for `new_unit_validation` were length terminated. These cells remain
failures in the operational denominator; they are not treated as scientific
method decisions.

## Matched condition contrasts

The table reports correctness-count difference and delivery-validity difference
for L1−L0 and H1−H0. A positive value means the condition arm has more correct
or executable outputs. “Both” is the number of the 12 matched problem/draw
pairs in which both arms returned an API response. Repeated draws are not new
independent problems.

| Model | Regime | Initial candidate | L1−L0 correct/delivery (both) | H1−H0 correct/delivery (both) |
|---|---|---:|---:|---:|
| DeepSeek | applicable | wrong | −1/−1 (7) | +1/+1 (8) |
| DeepSeek | applicable | correct | −3/−3 (9) | +2/+2 (8) |
| DeepSeek | inapplicable | wrong | +2/0 (6) | 0/0 (6) |
| DeepSeek | inapplicable | correct | 0/0 (6) | 0/0 (6) |
| GLM-Flash | applicable | wrong | 0/0 (8) | +1/+1 (9) |
| GLM-Flash | applicable | correct | −1/−1 (5) | +2/+2 (5) |
| GLM-Flash | inapplicable | wrong | −2/−2 (12) | 0/0 (12) |
| GLM-Flash | inapplicable | correct | 0/0 (11) | −2/−2 (11) |

The applicable H1−H0 contrast is positive for both models and both candidate
states (+1/+2 for DeepSeek and +1/+2 for GLM-Flash). However, every positive
H1−H0 correctness difference is exactly a delivery difference: the contrast
contains no increase in correctness among already valid delivered programs.
The concrete L1−L0 contrast is inconsistent or negative, and inapplicable
contrasts do not show a reproducible condition benefit. Thus the result does
not establish that an applicability condition improves scientific method
selection after a program is successfully delivered.

The same pattern is visible in the source-free comparisons. In applicable
initial-wrong candidates, H1−N is 0 for DeepSeek and +3 for GLM-Flash; in
initial-correct candidates it is +1 and −2, respectively. These are descriptive
endpoint differences with incomplete matched responses and cannot be read as a
universal prior gain.

## Interpretation

This completed cohort provides a stronger boundary for the paper's claim. A
condition/check/fallback module can change whether an agent returns an executable
program, especially when the source procedure is represented abstractly, but
this screen supplies no evidence that the module improves the scientific
correctness of programs that are already valid. The concrete source-code prior
does not receive a stable benefit from appending the same module. The result is
therefore evidence for a delivery-and-representation interaction, not a general
claim that “more conditional prior” improves agent reasoning.

The inference remains local. Tasks are authored, six problem pairs are repeated
across draws, backend seeds are unavailable, and GLM-Flash has substantial
length censoring. The independent held-out compiler/evaluator and real
source-experience transfer required for a general EGAB claim are still absent.
The cohort should be used as a supplement and as a falsification of a stronger
unqualified prior-value claim, not as a universal effect estimate.
