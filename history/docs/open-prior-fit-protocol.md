# Open-code prior fit and executed feedback: exploratory protocol

## Question and scope

Does a true, decision-relevant note improve an implemented scientific
calculation over equally true same-domain advice? Does the difference depend
on whether the key formula is already in the task? Does actually executing a
public check improve a subsequent revision from the same starting candidate?

This study removes the previous A/B action menu. Models write Python
`analyze(data)` functions, which the host executes. It is a small authored
code-generation and repair study, not a general autonomous research-Agent
benchmark. Four new families cover weighted variance, importance sampling,
clustered uncertainty, and competing risks. None reuses the prior diagnostic's
eight families or historical failed candidates. Related statistical concepts
remain, and four authored families cannot establish population generality.

## Frozen factors

- Four families, two scientific regimes each, and formula-absent/present
  task variants give 16 task conditions per model.
- Three materials: `none`, `topical` (true same-domain guidance on a different
  issue), and `boundary` (true guidance discriminating the requested estimator).
  Materials use identical placement and formatting. Topical and boundary
  lengths are audited before calls; exact tokenizer matching is not claimed.
- Independent native calibration: two no-material requests per condition,
  64 calls across DeepSeek and GLM-Flash. Calibration labels describe headroom
  only; no condition is excluded, rewritten, or selected from these outcomes.
- Main first candidates: one request per condition/material/model, 96 calls.
- Each first candidate generates **both** a `public` and a `masked` revision
  context. The candidate, original prompt, revision instruction, and budget
  are identical across these branches. One branch receives actual public
  execution observations; the other withholds observations. Every candidate,
  including an initially passing, invalid, or empty one, receives both branches.
  This yields 192 revision calls and 352 planned calls overall.
- Fixed maximum completion budget 8,192 tokens, temperature 0.6, two
  transport attempts, no expansion or content-driven resampling, two workers,
  and no API model seed. Schedule seeds and all initial prompts are frozen.

## Visibility and execution

All arms receive the same function interface and visible input/output check
examples. Formula-absent means the explicit formula is absent, not that the
scientific assumptions or all useful information are absent. Formula-present
adds the same task-specific formula to all materials in that condition.
This manipulates the availability of an operational formula rather than
measuring latent model knowledge.

Public expected values are common task examples specified before generation.
Feedback reports execution on those examples only. Hidden evaluation uses
separately frozen inputs; no hidden scores, failures, expected values, or test
inputs enter a revision prompt. References and candidate code are executed
separately. Numeric agreement with a rival estimator is recorded as a behavior
fingerprint, not a complete route or prior-obedience annotation.

Raw replies, common code extraction, candidate hashes, public observations,
dynamic revision-context hashes, hidden scores, request usage, transport errors,
and length termination are retained. Generated code runs in a temporary
directory with a minimal environment and CPU/memory/output limits; credentials
are not passed to that subprocess. Syntax/interface errors are outcomes and
are not repaired differently by material. Source, task, evaluator, protocol,
and client hashes are frozen before any model calls. Endpoint availability is
checked before the run; endpoint errors abort rather than completing a cohort
of authentication failures.

## Estimands and falsifiers

Primary: first-candidate `boundary - topical` correctness, reported separately
for formula absence and presence, then averaged within family. `boundary -
none` distinguishes native improvement from a comparison against another
material. First-candidate material comparisons are descriptive stochastic
task blocks; an individual causal rescue rate is not identified.

Secondary: `public - masked` revision correctness within an identical initial
candidate, first-to-revision transitions, public-to-hidden discordance,
candidate changes, behavior fingerprints, and total request/token cost. All
planned cells remain in denominators, including operational failures. Recovery
among common first failures is reported only for feedback branches of the same
initial candidate, not compared across material-specific failure subsets.

Predictions: boundary-relevant material should beat topical material when an
unresolved estimator choice remains; a larger advantage with the formula
absent is compatible with formula supplementation. Gains with the formula
present are compatible with reminders or translation. Executed observations
should help repair public failures more than masked revisions. These are
separate hypotheses, not a required chain.

Falsifiers: a ceiling in calibration and first candidates prevents identifying
material value; no boundary-over-topical difference leaves bottleneck fit
unsupported; public-only repairs without hidden generalization expose probe
overfitting; no public-over-masked improvement leaves executed feedback value
unsupported in this regime. Small differences, four families, and single main
draws do not justify significance, generality, or stable effect-size claims.

## Artifacts

`paper/analysis/open_prior_tasks.json`, `open_prior_evaluator.py`, and
`run_open_prior_fit.py`; results live in a new `open_prior_fit_raw/` directory.
Historical experiments and frozen sources are not changed or pooled.
