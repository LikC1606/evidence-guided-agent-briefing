# Historical uncertainty disclosure did not add endpoint benefit

2026-10-06. Completed 96 initial decisions and 45 conditional validation
follow-ups at `http://47.114.62.223/v1`: 141 responses, 95/96 final choices
delivered, zero new predictor fits. Adding historical uncertainty produces
the same cohort-level choice frequencies and selected MAEs as point estimates
for both models. This is a development observation, not an independently
validated briefing method.

## Intervention and information boundary

Tasks permit immediate inclusion/omission or CHECK, which reveals saved
current validation MAEs and a paired validation interval before final choice.
No source or target final scores enter messages. Arms are N (none), E
(historical point estimates plus caveat), EC (E plus a word-count-matched
technical paragraph), and U (E plus a historical interval and limitations).
U gives no directive to CHECK or choose either alternative. Both alternatives
already have validated implementations.

Two models x three cohorts x two blocks x four arms x two unseeded draws gives
96 initial requests. First-stage messages are byte-identical across cohorts
at fixed model/block/arm/draw. Cohort names are absent from prompts: these are
repeated identical information states, not six new first-stage scientific tasks.
Final endpoints were inspected before designing this development intervention.
Include/omit option labels reverse between draws.

Intervals use only 256 historical validation rows and 2,000 paired composition
bootstrap draws, retaining whole groups and row weights. Historical
omit-minus-include intervals are [+0.029914, +0.055559] for composition and
[-0.003404, +0.000707] for neighbor. They condition on fixed fitted models and
exclude training variability and target-transfer uncertainty. Final errors
never enter these intervals.

## Decisions and delivery

Every row has six planned initial decisions: three cohorts, two draws.
Include counts retain planned denominators; unavailable choices have no
imputed endpoint. CHECK requests disclosure of saved validation scores.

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

One output, GLM/C3/composition/N/draw-1, has an extra `analysis` key alongside
an inclusion choice. It fails the frozen exact-key contract; its apparent
recommendation is not salvaged. There are no transport failures, stopped arms,
retries or length-terminated replies.

DeepSeek composition E changes CHECK from 6/6 to 1/6 relative to N while
retaining all inclusions. U has the same count and endpoint. This describes
fewer requests, not net time savings: CHECK reveals saved scores.

Neighbor U does not increase CHECK over E: 2/6 versus 2/6 for GLM, 6/6 versus
6/6 for DeepSeek. GLM EC reaches 4/6, above U. Word counts match but prompt
tokens do not: GLM neighbor EC/U are 491/512, DeepSeek 483/501. Length and
semantic framing remain inseparable from the extra-paragraph intervention.

## Endpoints and individual changes

E and U have identical cohort-level include frequencies and mean final MAEs
for both models and blocks. GLM neighbor includes are 0/2 in C1, 1/2 in C2
and 1/2 in C3; DeepSeek gives 0/2, 2/2 and 2/2. All E/U composition choices
include the block.

| Model | Neighbor arm | C1 selected MAE | C2 selected MAE | C3 selected MAE |
|---|---|---:|---:|---:|
| GLM | N | 0.098886 | 0.085939 | 0.085945 |
| GLM | E | 0.098406 | 0.086524 | 0.085750 |
| GLM | EC | 0.098886 | 0.086524 | 0.085945 |
| GLM | U | 0.098406 | 0.086524 | 0.085750 |
| DeepSeek | N | 0.098406 | 0.085939 | 0.085945 |
| DeepSeek | E | 0.098406 | 0.085939 | 0.085945 |
| DeepSeek | EC | 0.098406 | 0.085939 | 0.085945 |
| DeepSeek | U | 0.098406 | 0.085939 | 0.085945 |

Equal aggregate endpoints do not mean identical calls. GLM neighbor U-E
descriptive matches change five of six initial and four of six final actions;
endpoint changes cancel within C2 and C3. These independently sampled calls
do not have shared randomness and are not within-run causal transitions.
DeepSeek neighbor U-E changes no actions.

GLM U-EC improves mean C1 neighbor MAE by 0.000480, leaves C2 unchanged and
improves C3 by 0.000195. These finite differences do not overcome the U-E null
or establish an uncertainty mechanism given few draws and different control
semantics. Cohorts are not pooled into a method efficacy score.

## Simple-policy comparison

Historical minimum includes composition and omits neighbors. Interval-check
uses that choice unless its interval spans zero; then it checks current
validation and selects the lower MAE. It checks all three neighbor tasks and
no composition tasks. Always-check/public-minimum has the same final choices
but checks all six tasks.

| Rule | Composition, C1/C2/C3 | Neighbor, C1/C2/C3 | CHECK per six tasks |
|---|---|---|---:|
| Historical minimum | Include/Include/Include | Omit/Omit/Omit | 0 |
| Interval-check/public minimum | Include/Include/Include | Omit/Include/Include | 3 |
| Always-check/public minimum | Include/Include/Include | Omit/Include/Include | 6 |

Rule counts are decision tasks, not repeated calls. DeepSeek U matches all
twelve repeated interval-check final choices, using seven checks versus the
rule's six with identical repetition. No LLM endpoint advantage is demonstrated.
The rule repairs historical omission in C2 but chooses the worse final option
in C3. Historical, current-validation and interval-triggered selection each
remain fallible.

## Interpretation and artifacts

Historical comparison can change selection; its ordering can reverse across
populations. This intervention shows that adding a conditional historical
interval did not add cohort-level endpoint value over the point-estimate report.
It does not establish that uncertainty is generally useless. Two blocks,
retrospective selection, cheap validation disclosure, few draws and mutable
aliases limit inference. No validated policy reliably improves the endpoint
beyond the simple comparator in these experiments.

For EGAB, measure which decision changes: method adoption, requesting current
evidence, or action after that evidence. Adding fields alone is not evidence
that the resulting policy improves utility.

Protocol: `docs/prior-uncertainty-audit-protocol.md`.
Runner: `paper/analysis/run_prior_uncertainty_audit.py`.
Independent audit: `paper/analysis/audit_prior_uncertainty.py`.
Manifest, stage-specific payloads, raw replies, choices and endpoint audit:
`paper/analysis/results/prior_uncertainty_audit_raw/`.

Independent audit verifies 141 unique requests, strict delivery, frozen hashes,
matched words, identical initial information across cohorts, exact validation
reveals, request ordering, saved endpoint scores and U-E/U-EC contrasts. It
makes zero calls/fits. Usage is 68,299 prompt and 1,401 completion tokens,
zero reported reasoning tokens. Response models are glm-flash/deepseek-flash
aliases, not immutable versions.
