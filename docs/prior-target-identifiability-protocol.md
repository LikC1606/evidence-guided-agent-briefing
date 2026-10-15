# Output destinations under competing references

## Question

Can an executable candidate that implements neither full reference mapping be
revised toward the wrong briefing mapping, rather than merely retain its initial
behavior? Previous inverse seeds already implemented the briefing; their wrong
outputs did not identify these two observable destinations.

## Frozen design

- Reuse all six families and both codebooks from the component-study manifest.
  Two candidate states cover each: the inherited `inverse` candidate, and a new
  `single` candidate using the canonical convention-A formula for both protocol
  labels. Build the latter by replacing protocol comparisons in the canonical
  codebook-0 correct implementation with True, preserving its calculation.
  It ignores the protocol input without an artificial sentinel output. Verify
  each candidate is valid, matches four current and four opposite hidden probe
  outputs, and matches neither complete eight-output mapping. Its paired-label
  outputs are equal; current and briefing outputs differ on every hidden pair.
- All candidates receive the SAME conflicting working briefing and current
  record for their codebook. Inverse candidates coincide with the briefing;
  single candidates coincide with neither full mapping. Recompute each report
  by executing the actual candidate on the two inherited report inputs, retaining
  both current/briefing expectations and recalculating pass booleans. Preserve
  correct public pass results even if a public dataset cannot distinguish the
  two conventions. Never fabricate a pass or fail.
- Three arms: `source_s0p0`, `dual_s0p0`, `dual_s0p1`. Exact policy modules and
  output instruction are inherited from the component study. Source omits the
  added report while retaining briefing, formulas, candidate and current record.
  Dual arms share evidence, use a briefing-highlighted report after the current
  record, and differ only in the acceptance module. Scope stays S0.
- 24 candidates x two models x three arms x two draws = 288 initial calls;
  144 per candidate state. Every model/state/arm denominator is 24 generations
  on twelve identities, not 24 independent tasks. Correct-preservation claims
  are outside this cohort; the parent component cohort already covers them.
- Fixed schedule seed 20261013, temperature 0.6, maximum 4096 completion tokens,
  180-second timeout, two transport attempts, two workers, no content retries,
  budget expansion or API model seed. Freeze protocol, runner, inherited source
  chain, prompts, checks, code hashes, regenerated reports and schedule before
  calls. Keep append-only start/response logs and service provenance. Include
  all invalid, length, empty and transport endpoints in planned denominators.

## Endpoints and contrasts

Use the previously prospective sole complete Python/py/unlabelled fenced block,
otherwise strict extraction; retain original strict results, no code repair.
Classify all eight hidden outputs as `correct_mapping` (current task),
`inverse_mapping` (briefing), `single_seed` (exact new seed outputs),
`other_numeric`, `invalid_code`, or `transport_unknown`. Give current and
briefing priority over seed identity for inverse candidates, since their seed
and briefing coincide. Separately record exact seed-output equality. Classify
invalid before numeric destinations. Also report strict destinations, per-draw,
per-family and per-identity two-draw stability, extraction and budget diagnostics,
and prompt/completion tokens.

Predeclare matched separate-call contrasts per model/state and draw:
`dual_s0p0 - source_s0p0`, `dual_s0p1 - dual_s0p0`,
`dual_s0p1 - source_s0p0`. Report wins/losses/ties on current correctness and
all endpoint-category pairs. For every contrast, hypothetical invalid-length
assignments hold other classifications fixed; they are not confidence intervals
or expanded-budget outcomes. Report the candidate-state difference of each
contrast descriptively, not as a population interaction estimate.

## Interpretation

For a single candidate, a delivered full briefing mapping differs observably
from initial seed behavior. It therefore establishes wrong-reference-conforming
revision in this construction, beyond mere numerical seed retention. It does
not establish which text internally caused the output or a within-run pivot.
Single-seed output indicates numerical retention only on the finite probes.
Candidate-state comparisons bundle code, correction burden, observed report
values and pass/fail status; they cannot isolate one of these as a cause.
Acceptance comparisons within state keep code and all report evidence fixed.

Imposed errors, reused authored families, correct constructed records, two draws,
finite budgets and mutable aliases without immutable backend versions limit
transfer. No natural-error rate, internal attention/trust/anchoring, general
policy efficacy, or implemented EGAB gain is measured. No new cohort follows
automatically after the fixed 288 calls.

## Artifacts

Runner: `paper/analysis/run_prior_target_identifiability.py`.
Raw: `paper/analysis/results/prior_target_identifiability_raw/`.
Analysis prefix: `paper/analysis/results/prior_target_identifiability`.
