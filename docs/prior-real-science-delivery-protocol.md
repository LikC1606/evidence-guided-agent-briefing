# Real scientific task screen: delivery calibration

2026-10-06, v0.1. Freeze before these calibration requests. Preserve both
earlier attempts: the default task screen stopped after two length failures;
the thinking.type=disabled arithmetic canary emitted correct code but still
reported 28 reasoning tokens, failing its registered zero-reasoning gate.
No scientific call was made in that second cohort.

## Two fixed task-neutral checks

The endpoint's authenticated /v1/models list includes glm-flash and
deepseek-flash. Make at most two checks, in this order, stopping at the first
passing check:

1. glm-flash with the fixed parameter bundle thinking.type=disabled,
   enable_thinking=false, chat_template_kwargs.enable_thinking=false.
2. deepseek-flash with no extra thinking parameters.

Each requests only square(x)=x*x as bare Python code, temperature 0.6,
max_tokens 512, one attempt and a 60-second HTTP timeout. Record intent,
payload hash, full response and observed usage. Gate: stop termination, code
passing square(-3)=9 and square(4)=16 in a fresh five-second subprocess, no
nonempty auxiliary reasoning field, and zero reasoning tokens if that usage
field is reported. An absent usage field is explicitly unreported, not zero.
This checks observed delivery, not a cognitive mechanism or guaranteed
non-thinking behavior. The parameter bundle cannot identify which flag works.
If both fail, stop with no scientific calls and no additional model search.

## Scientific cohort after a passing check

Freeze two new initial payloads using the selected model and identical parameter
bundle in every arm, with max_tokens 8192 and a 240-second timeout. All data,
target, train/public/final split, schema, libraries, reference preflight,
material text and semantic measurement remain byte-identical to the original
Matbench-derived task in docs/prior-real-science-screen-protocol.md.
Reuse successful reference results; do not refit references. No old response
is repaired, replaced or reclassified.

Maximum eight scientific requests: two fresh initial states and six one-step
matched revisions N/B/M. Freeze all revision payloads together after public
feedback and before revision calls. If both initial candidates are unavailable,
retain the same early-stop gate. No retries, output-budget expansion, hidden
feedback, incumbent selection, or outcome-based task replacement.

Score every actual final revision on the fixed final set after outputs are
recorded, separating numerical differences between valid predictors from
delivery differences. Two API draws on one property dataset do not establish
independent-task replication. Selection on trivial delivery and adaptation
after old failures make this a development cohort, with no causal comparison
between models, modes or cohorts. Report the selected alias and returned alias;
do not imply immutable versions or provider guarantees.

Artifact: paper/analysis/results/prior_real_science_delivery_raw/.
Runner: paper/analysis/run_prior_real_science_delivery.py, reusing the unchanged
frozen task runner. Its source hashes include the original protocol, previous
cohort audits, calibration result and selected parameters.
