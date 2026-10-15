# Reference salience under equal numerical evidence

## Question

The previous imposed-candidate study left four executable inverse mappings for
DeepSeek when a current specification accompanied a passing briefing check.
This follow-up asks whether the reference highlighted in a truthful check
summary, and the order of report versus current specification, change revision
when numerical evidence is held fixed. It covers all six reused families and
both codebooks, not just the observed failures.

## Prospective design

- The main factorial uses all 12 imposed inverse seeds from the frozen
  verification-independence manifest and both models. Every prompt contains
  identical working briefing, exact formulas, candidate code, current
  specification, probe inputs, observed values, both reference expectations,
  and both per-reference pass/fail results for its seed.
- A 2x2 manipulation crosses highlighted summary reference (briefing/registry)
  with report placement (before/after the current specification). Summaries
  are truthful: inverse seeds pass the briefing reference and fail the current
  registry. The reference labels briefing/registry each have eight ASCII bytes;
  summary results pass/fail each have four. The report text has equal byte
  length across summary variants. Only two redundant summary values change.
  Placement moves whole report/source blocks, leaving their contents fixed.
- The common report explicitly distinguishes conformance to the two
  references. It is generated from the same executed seed outputs and the
  host reference definitions used in the parent, not from a model self-check.
  Registry expected values are an added public example-answer source relative
  to the parent, but are identical across the four factorial arms. No hidden
  input or target enters any prompt.
- Two fresh inverse-seed controls exactly reuse the parent's source-only and
  source-plus-brief-check messages. These locate contemporaneous baseline
  performance under the same prospective extraction rule. They do not isolate
  dual-reference evidence from added tokens or changed report schema.
- A preservation control uses all 12 correct seeds for each model under the
  registry-highlighted, report-after condition. It measures preservation in
  that condition only, not correct-seed factorial effects.
- Thus 12 inverse seeds x 2 models x 6 arms plus 12 correct seeds x 2 models x
  1 arm yields 168 requests, one generation per cell. All are shuffled together
  with schedule seed 20261010. Temperature 0.6, 4096 completion tokens, no API
  model seed, two transport attempts, one worker, no content retries.
- Freeze protocol, runner, dependency chain, inherited checks and seeds,
  complete prompts, public dual-reference reports, and schedule before calls.
  Started/runs logs are append-only. Transport failure, empty output, runtime
  errors, and length terminations remain in denominators.

## Outcomes and contrasts

Primary prospective extraction uses the sole complete Python/py/unlabelled
fenced block if exactly one is found, otherwise falls back to the parent's
strict extraction. No code is repaired. The unchanged shared request loop also
stores strict-extraction code and scores; report those as interface diagnostics.
Record extraction changes and both code hashes and outcomes. This primary rule
is selected after earlier-cohort packaging failures but before this cohort's
outcomes. It is not directly pooled with the parent's strict scores.

Correctness requires all eight inherited hidden outputs. Report exact inverse
mapping retention, other finite numerical behavior, invalid/empty outputs,
transport failure, and reported tokens separately. Every arm denominator is
12 per model and seed type. Hidden expectations differ between codebooks at
all eight inputs; correct and inverse mapping categories remain distinct.

Within inverse seeds, report registry-highlighted versus briefing-highlighted
summary at each placement, report-after versus report-before at each reference,
and the descriptive interaction in success counts. Compare each dual-reference
arm with each fresh parent control on the identical imposed seed. Report
matched-seed wins/losses/ties. Record each prompt's bytes and word count and
reported prompt-token totals; byte matching does not guarantee equal tokens.

## Interpretation and stopping rule

The factorial controls available numerical information and candidate identity.
It varies summary reference together with its redundant pass/fail status, not
source identity or source correctness. Placement changes recency and adjacency
together. It cannot identify internal attention, trust, anchoring, a pure
execution effect, or a generally optimal report order. The original passing
report was honestly labeled; this is not a susceptibility test for fabricated
independent verification.

All current records and formulas are correct by construction, and initial
errors are imposed. Registry-highlighted pass summaries in correct controls
cannot be pooled with fail summaries in inverse cases. Families are reused,
mutable model aliases have no immutable backend version, and there is one draw
per cell. Any comparison with the earlier cohort is descriptive replication,
not a controlled across-time causal effect. Zero differences may reflect a
ceiling or sampling and do not establish equivalence. Complete all 168 requests,
audit and report them, and stop without outcome-dependent extra sampling.

## Artifacts

Runner: `paper/analysis/run_prior_reference_salience.py`.
Raw: `paper/analysis/results/prior_reference_salience_raw/`.
Analysis: `prior_reference_salience_analysis.md` and `.json`, plus arm,
candidate, family, and matched-seed contrast CSVs in the results directory.
