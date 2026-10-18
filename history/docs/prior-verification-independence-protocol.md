# What does a passing prior-derived check verify?

## Question

Earlier cohorts distinguished choosing a convention from calculating it.
This experiment asks whether executed checks derived from a supplied briefing
help review an implementation when that briefing itself has the wrong mapping.
It contrasts those checks with an independent current task-specification record.
This is a controlled revision study with imposed candidates, not an autonomous
tool-choice benchmark or a direct test of psychological anchoring.

## Prospective design

- Six reused statistical families, two opposite codebooks, two models, and
  correct/inverse imposed briefing-candidate pairs. Four review conditions per
  pair give 192 requests, one generation per cell, with no initial generation.
- Source specification S absent/present crossed with executed brief-derived
  checks E absent/present: review_only (S0E0), brief_check (S0E1),
  independent_spec (S1E0), both (S1E1).
- Both conditions contain the identical source record and check report used
  separately. Missing slots state only that no record/report is supplied.
  Lengths are recorded, not matched. The report always evaluates against the
  supplied briefing, regardless of whether a current source is available.
- Correct and inverse seeds are frozen standard-library implementations of
  the two mappings. Each seed is the same candidate for all four review arms
  and for both models. Each model receives the same formulas and provisional
  working mapping used to construct its candidate.
- Two visible probe inputs use the same records under A/B and discriminate the
  two calculations. Their observed outputs and briefing-derived expected
  values appear only when E is present. Both correct and inverse seeds pass
  every briefing check. The current source independently supplies the requested
  A/B mapping but no numerical answers or formulas.
- Hidden input/expected values reuse the pinned parent manifest and remain
  outside all prompt contexts. Revision correctness requires all eight hidden
  outputs; public outcomes do not filter requests. The shared risk schema is
  the corrected schema from the preceding component experiment.
- All conditions say to review the candidate and return a complete analyze(data)
  implementation. Source/check slots appear in a fixed order after candidate
  code. This places supplementary evidence late in the context; source effects
  are information/label/placement bundles, not isolated provenance framing.
- Temperature 0.6, 4096 completion tokens, no model seed, two transport attempts,
  one worker. Schedule seed 20261009 shuffles all 192 cells. Transport attempts,
  length/empty replies, and execution errors remain in full denominators.
- Freeze sources, seed hashes, probe execution reports, cells, and messages
  before any model request; append started/runs records without content retries.

## Contrasts and endpoints

Report initial seed correctness and current candidate conformance to the
brief separately. Among imposed inverse seeds, report recovery under all
four arms and inverse-rule retention on all eight hidden inputs. Among correct
seeds, report preservation and introduced errors. Candidate-level inverse
outputs measure behavior, not unobservable reasoning.

Within each seed type, compare checks with/without source, and source
with/without checks. These are descriptive matched-seed request contrasts,
not paired repairs from model-generated initial mistakes. They do not identify
what the model would have done in a long agent trajectory.

If inverse seeds remain wrong after passing brief-derived checks but change
with the source record, the result separates implementation conformance from
requested-target validation. Passing a circularly defined check can be useful
for arithmetic while leaving an unavailable task mapping unresolved. A source
benefit deliberately supplies missing information; it does not isolate execution
value, source trust calibration, general verifier reliability, or anchoring.

## Limits and stopping rule

The families, conventions, and initial code are authored and reused. Correct
formulas accompany every briefing, so capability headroom concerns selection
or revision rather than discovery of new estimators. One draw per cell and
mutable API aliases support local descriptive evidence only. A check-only
effect could reflect example-answer information, recency, or extra tokens; the
experiment has no observation-only report control and cannot isolate execution
from those contents. An absence of an endpoint difference does not prove
equivalence or a check is useless in other settings. No out-of-scope behavior
or source corruption is tested. Complete all 192 cells and their audit, report
results, and stop this cohort without post-hoc extra sampling.

## Artifacts

Runner: `paper/analysis/run_prior_verification_independence.py`.
Raw: `paper/analysis/results/prior_verification_independence_raw/`.
Audit: `prior_verification_independence_analysis.md` and `.json`, plus arm,
candidate, family, and matched-seed contrast CSV files in the results directory.
