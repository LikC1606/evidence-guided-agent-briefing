# Reference scope and acceptance criterion: component experiment

## Question

Does explaining the scope of a check report (S), specifying the current task's
acceptance criterion (P), or their combination change delivered correctness
under competing references? This decomposes the preceding combined-policy
experiment without claiming to measure internal target choice or anchoring.

## Frozen design

- Inherit all 24 task/candidate identities from the reference-binding manifest:
  six authored families, two opposite codebooks, correct and inverse seeds.
  Keep formulas, records, briefing, candidate code, reports, public and hidden
  probes unchanged. Do not select previous failures.
- Six arms cover every candidate, deepseek and glm-flash, and two draws:
  `source_s0p0`, `source_s0p1`, `dual_s0p0`, `dual_s1p0`, `dual_s0p1`,
  `dual_s1p1`. Source arms retain briefing/formulas/code/current record and
  omit the added report. Dual arms use the same briefing-highlighted report
  after the current record. These are fresh module-worded controls, not exact
  replications of the previous generic or bound policies.
- Place the policy immediately before the identical final review instruction.
  Each policy contains one S module (23 whitespace words) and one P module
  (22 words), plus the common two-word heading. Exact texts are frozen in the
  runner and manifest. Word counts match; bytes and reported tokens need not.
  S0 and P0 are active review controls, not absence of all relevant guidance.
  P contrasts add an explicit acceptance rule to already-labelled records.
  They do not add numerical task facts. Effects remain specific to these texts.
- 24 identities x 2 models x 6 arms x 2 predetermined draws = 576 initial
  calls: 288 inverse-seed recovery and 288 correct-seed preservation calls.
  A pooled model/seed/arm denominator of 24 comprises twelve identities, not
  24 independent tasks. Draws are not shared model random seeds.
- Interleave the whole cohort with schedule seed 20261012. Use temperature
  0.6, 4096 completion tokens, timeout 180 seconds, two transport attempts,
  two workers, no content retries or budget expansion, and no API model seed.
  Stop at the fixed cohort; do not add calls depending on outcomes.
- Freeze protocol, runner, inherited source chain, complete prompts, manifest,
  checks, candidate hashes and schedule before calls. Preserve append-only
  start and response records and service provenance. Retain transport, empty,
  invalid and length cases in all planned denominators. Use the same service
  as the parent study; immutable backend versions are not supplied by aliases.

## Endpoints and comparisons

Reuse the prospective primary extraction: the sole complete Python/py/unlabelled
fenced block if exactly one is eligible, otherwise the shared strict extractor.
No code repair. Keep strict extracted code and outcomes intact and record each
primary change and re-execution. Correctness requires all eight inherited
hidden outputs. Separately classify correct mapping, inverse mapping, other
finite numerical behavior, invalid code and transport unknown.

Report inverse recovery separately from correct-seed endpoint preservation,
strict results, each draw, per-family counts and seed stability (0/2, 1/2,
2/2). Preservation is numerical behavior on probes, not literal code identity.
The initial inverse candidate matches the briefing's mapping; an emitted
inverse mapping cannot distinguish retaining that candidate from choosing the
competing reference. Successful prose verdicts are not delivered code.

Predeclare paired contrasts on the same candidate/draw for each model and seed:

1. P at S0: `dual_s0p1 - dual_s0p0`.
2. S at P0: `dual_s1p0 - dual_s0p0`.
3. P at S1: `dual_s1p1 - dual_s1p0`.
4. S at P1: `dual_s1p1 - dual_s0p1`.
5. Combined modules: `dual_s1p1 - dual_s0p0`.
6. P without the added report: `source_s0p1 - source_s0p0`.
7. Each dual arm versus contemporaneous `source_s0p0`; dual P arms also
   versus `source_s0p1`. The latter includes the report and, for S1, scope
   wording, so it is not always a report-only effect.

For each contrast report wins/losses/ties, count difference, category-pair
counts and hypothetical invalid-length assignments with all other categories
fixed. Compute the factorial count interaction
`dual_s1p1 - dual_s0p1 - dual_s1p0 + dual_s0p0`, per draw and pooled,
and the P-by-report count interaction
`(dual_s0p1 - dual_s0p0) - (source_s0p1 - source_s0p0)`.
Also report marginal S and P count effects divided by 2N. These are descriptive
effects on reused identities, not significance estimates or population claims.
Hypothetical assignments are not expanded-budget outcomes or confidence
intervals. Compare paired outputs across separate calls, not within-run
transitions. Report prompt/completion token totals as operational observations.

## Interpretation

A benefit from P alone supports an effect of this explicit acceptance rule;
a benefit from S alone supports an effect of this scope explanation. A benefit
only from their combination motivates an interaction claim on this cohort.
If P also degrades source-arm recovery, the added report is not necessary for
that adverse contrast. Different contrasts by report condition motivate a
conditional effect, without identifying an internal mechanism.

Correct constructed records, imposed errors, reused families, two draws,
finite output budgets and mutable aliases remain limitations. The experiment
does not establish natural-error prevalence, source reliability, autonomous
verification, generally effective prior policies or implemented EGAB gains.
Restoration to sufficient source performance is interference reduction; it
does not add demonstrated capability above that baseline.

## Artifacts

Runner: `paper/analysis/run_prior_reference_components.py`.
Raw: `paper/analysis/results/prior_reference_components_raw/`.
Analysis prefix: `paper/analysis/results/prior_reference_components`.
