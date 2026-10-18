# Per-condition coverage diagnostic

## Decision

Do not promote this policy. The explicit checklist exposes evidence gaps but
does not improve the final binary judgment. It loses two correct responses and
costs 37.70% more logical pipeline tokens than the fresh matched control.

## Experiment

Retain all 38 original responses from the 19-question confusion sample. This is
exposed development data, with original labels and the previously noted wording
ambiguities. Both arms reuse exactly the candidate-conditioned search records,
including identical source titles, URLs, snippets and attributes.

`source_control` uses the original final prompt. `egab_condition_coverage` adds
one flat string field that lists every explicit identifying condition, its
supported/contradicted/unresolved status, evidence source and a short reason.
The original decision instructions remain. No program converts an unresolved
condition into True or False. No additional searches, successful-output rerolls,
label changes or selective task exclusions are used.

Both arms produce a fresh verdict for each response, alternating arm order with
three concurrent task blocks. Model: DeepSeek on the configured
`47.114.62.223` endpoint, temperature 0.5, maximum 2048 tokens.

## Results

| Metric | Source control | Condition checklist |
| --- | ---: | ---: |
| Correct responses | 35/38 | 33/38 |
| Accuracy | 92.11% | 86.84% |
| Correct answers accepted | 16/19 | 14/19 |
| Incorrect answers rejected | 19/19 | 19/19 |
| Both answers correct, by question | 16/19 | 14/19 |
| Final-stage tokens | 29,721 | 44,580 |
| Pipeline tokens including frozen planner | 39,415 | 54,274 |

The checklist helps one response and harms three; all four are originally
correct candidates. The exact question-level sign-flip diagnostic is p=0.625.
The frozen engineering screen fails. This small, single-run development result
does not establish a general ranking of methods.

Both arms reject all incorrect candidates in this run. That result must not be
attributed to the checklist: the fresh control also achieves it. Prior source
record controls scored 33/38; they are preserved, and the present comparison
uses the concurrent 35/38 control rather than selecting a historical score.

There are 76 new model calls, 74,301 actual tokens, and zero new searches. All
76 final verdicts are valid. Slurm job `127605` completed on `nv-h100-022`, CPU
only, in 1 minute 25 seconds, exit `0:0`. Initial job `127599` failed before any
model call because the relay address file was not ready. Recovery retained the
same frozen inputs and prompts.

## Failure mechanism

- **Raphael:** the checklist correctly marks the New York master's degree as
  unresolved, then rejects the answer because it cannot be fully verified.
- **Huntington Hooker:** naming is supported, while the Rockefeller connection
  and political interest are unresolved. Again the final rejection rests on
  missing support.
- **Tusk:** ancestry and political/time qualifications are unresolved, yet the
  model treats that as reason for False. Wording ambiguity is retained.
- **Lindenstrauss:** the Stanford condition is also unresolved, but this time
  the checklist explicitly says missing evidence is not contradiction and
  accepts the answer. This is the one gain.

The policy produces inconsistent binary treatment of the same epistemic state.
Its intermediate judgments also remain fallible: one checklist treats Polish
nationality as support for ancestry, another omits the math-person role, and the
theorem example assigns facts about a rival theorem to the candidate check.

Among 15 syntactically valid checklists ending in False with unresolved
conditions and no self-reported contradiction, four are originally correct
answers and eleven are incorrect. This is descriptive, not an intervention:
flipping all of them to True would trade four recovered answers for eleven newly
accepted wrong answers. The ledger alone is insufficient to choose a fallback.

## Audit boundary

Recorded prompts, predictions, usage and input hashes pass the run audit.
However, the frozen checklist parser was too permissive: it split each line at
most three times and accepted a multi-condition line as one row. A stricter
supplemental audit finds 37/38 properly separated checklists, with 175 rows in
those 37 outputs. `tqa-0556-correct` is malformed. The original summary's
38/38 well-formed count and 176-row count should be read with this correction.

The supplemental audit preserves all model outputs and predictions. It does not
repair the malformed ledger or regenerate the answer. Checklist syntax is not
a check of semantic completeness, truth, or entailment.

## Next hypothesis

Use an unresolved defining condition to choose a targeted additional search,
then assess whether the new evidence changes that condition. Compare against a
fresh control with the same search budget. This would test evidence acquisition
driven by the ledger; no performance benefit from it is claimed here.

Runner: `scripts/run_fire_condition_coverage.py`.
Artifacts: `artifacts/fire-condition-coverage-20261016/` contains the frozen
manifest, summary, run audit, `supplemental-ledger-audit.json`, mechanism review
and all model records. This experiment is a fixed-evidence component diagnostic,
not original adaptive FIRE reproduction or the complete EGAB system.
