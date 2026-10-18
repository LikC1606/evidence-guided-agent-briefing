# Prior-condition transfer protocol

Version: v0.2, 2026-10-05. v0.1 is superseded: its construction did not establish
independent source correctness, constant estimands, or equivalent action
information. v0.2 becomes frozen only when manifest.json is written before
model calls. Local audit passed; model evidence is recorded separately.

## Question and scope

Does preserving a source method's checkable applicability condition improve
transfer relative to the same action information without that condition?
Every arm has a complete target objective, input semantics, operations,
fallback repertoire, and scoring formula. Conditions reinforce an already
derivable decision; they do not supply an omitted task definition.

This is a synthetic single-turn program repair screen, not a full EGAB
trajectory or autonomous verification study. Action representation and retained
transfer conditions are separate factors; their practical value remains an
empirical question. A general claim requires new held-out problems.

## Task construction

| Pair | Constant objective | Manipulated premise |
|---|---|---|
| matrix_rank | minimum-norm least-squares coefficients, error <=1e-6 | smallest singular value .3 vs zero |
| matrix_condition | same objective and tolerance | smallest singular value .3 vs 3e-8; rank stays 3 |
| unit_mean | row mean and specified sampling-unit sandwich SE | unique vs repeated unit identifiers |
| unit_slope | OLS slope with intercept and specified sampling-unit sandwich SE | same identifier change |
| new_unit_validation | admissible 1NN validation for new units | unique vs repeated unit identifiers |
| future_validation | admissible 1NN validation for later observations | declared order exchangeability true vs false |

Each pair has a separately generated source, one visible target example and
two additional inputs per regime. Numerical regimes share latent coefficients,
orthogonal bases and seeds; changing one singular value necessarily changes
A and b. Systems are consistent: nonzero residuals in severely ill-conditioned
rounded inputs would invalidate the intended latent analytic reference.
Rank-deficient references zero the latent null coordinate; residual alone
cannot establish minimum norm.

The other pairs keep observations fixed and change only metadata. These are
finite-data design contrasts, not sampling-coverage estimates. Validation
scores partition legality and independently recomputed MSE; it does not
establish improved deployment risk. Neither estimand nor deployment objective
changes across regimes.

Before model calls, the source method must pass independent references on the
source and all applicable target inputs, fail all inapplicable inputs, and the
fallback must pass both regimes. Tasks are new programs, not relabeled old
multiple-choice questions. Fourteen hand-authored assertions additionally
check non-minimum-norm solutions, grouped SEs, unit/time leakage, wrong MSE,
explicit check instrumentation and malformed code.

## Materials and candidates

| Arm | Action information | Additional transfer module |
|---|---|---|
| N | no source experience | none |
| L0 | concrete source code and alternate code | none |
| L1 | exactly L0 | premise, public check, fallback rule |
| H0 | equivalent procedural descriptions of both methods | none |
| H1 | exactly H0 | exactly the same module as L1 |

All source arms share the same true source-specific success claim and source
input. Source and alternate algorithms are present in L0/H0 and the common
interface. Only the appended condition module changes in L1-L0 and H1-H0.
This is a combined condition/check/fallback intervention, not an isolated
single-field effect. Abstraction refers to action representation, not removal
of source observations. Record material characters/bytes and actual API tokens;
word matching does not establish semantic equivalence.

Correct and wrong candidates are held fixed across arms and regimes. Both call
the fallback; the wrong one then shifts the first coefficient by .25, halves
the SE, or adds 1 to MSE. Correctness is thus not coupled to source-method
applicability. These simple injected faults may yield a ceiling and do not
estimate natural failure prevalence.

## Execution and evaluation

One model response delivers analyze(data), bare Python or a single complete
Python fence without prose. Any equivalent legal algorithm is accepted; method
names do not determine correctness. There is no interactive execution channel.

The child receives only code, one input and public operations, with no host
reference or other fixture passed. Allowed imports: numpy, math, statistics,
collections, itertools. No file/network/subprocess/introspection access is in
the interface. Empty temporary working directory; no child API credentials;
3 CPU seconds, 6 wall seconds, 1 GiB, 100 helper calls and 64 KiB result JSON
per input. These restrictions prevent accidental reference exposure; they are
not an adversarial security sandbox.

Host references use latent numeric solutions, independent scalar sampling-unit
formulas and independent scalar 1NN calculations. Validation accepts any
partition with N/8 to N/2 held-out rows, no omitted or duplicate rows, and the
stated deployment constraints: no unit overlap for new-unit deployment, and
training strictly before validation for nonexchangeable future deployment.
A submitted program passes only if all three target inputs pass.

Record delivery validity, task correctness, valid-but-wrong output, execution
traces/check observations, source/fallback/both/other output fingerprints,
budget status, transport status and API usage. Fingerprints compare outputs,
not the last helper invoked. Inline checks may be uninstrumented. Traces
measure execution of submitted programs, not generation-time tool use or a
model's mental decisions. Reasoning text is not mechanism evidence.

## Freeze, budget and schedule

6 pairs x 2 regimes x 2 candidate states x 5 arms x 2 models x 2 draws
= 480 planned model requests; six independent authored problem pairs.

WestlakeHPC aliases deepseek and glm-flash; temperature .6; max_tokens 4096;
timeout 180 seconds; at most two transport attempts; workers 2; schedule seed
20261005; no API seed, completion expansion, content resampling, follow-up,
or outcome-adaptive allocation. Store all returned attempt provenance and
model IDs; immutable backend versions are unavailable.

Four fixed 120-cell blocks: draw 0 inapplicable, draw 0 applicable, draw 1
inapplicable, draw 1 applicable. Each includes every pair, arm, model and
candidate state, shuffled within block. First run boundary is 120. Further
blocks follow this schedule even if early effects are null. The manifest
hashes tasks, local audit, full prompts, schedule, protocol, client and code.
Append-only intent/result logs prohibit silently resampling started calls
with missing results.

Empty, malformed, length-terminated and transport-unknown completed calls
remain failures. Unrun cells remain pending, not observed failures. Partial
contrasts describe fully matched completed blocks. Costs retain transport
attempts and their tokens.

## Estimands and falsification

Report per model, regime, candidate state and problem pair before pooling:

- same-action condition contrasts: L1-L0 and H1-H0;
- abstraction interaction: (H1-H0)-(L1-L0), descriptive here;
- benefit beyond complete no-source context: L1-N and H1-N;
- repair: correctness on initially wrong candidates;
- failed preservation: failure on initially correct candidates, separating
  invalid delivery from valid scientific damage.

Repeated draws are not independent problems. A stronger claim requires a
frozen compiler and evaluator on new held-out problems. Reject or narrow the
hypothesis if matched condition effects are null, N is at ceiling, gains are
only delivery effects, one authored pair drives the gain, or preservation
trades away repair. Null effects do not justify hiding target rules, removing
the common fallback, or outcome-based task selection.

The old decision-boundary study remains a closed-menu precursor without a
source-to-target transfer baseline. Existing raw data are unchanged.
