# Stage-4 trajectory cases

These cases were selected after observing early trajectories to explain measured
failure types. They are not representative samples or additional independent
experiments. The original records in `stage4_raw/` remain primary evidence.

## 1. Task 369: a generic axis warning does not resolve task semantics

This Numpy problem asks whether all columns of a two-dimensional array agree.
Its illustrative loop compares rows, creating a tension that the Agent must
resolve from the statement and scaffold. The DeepSeek base arm passed all five
tests with:

```python
result = np.all(a == a[:, :1], axis=0).all()
```

The matched brief advises "State which axis is reduced before writing the call."
Nevertheless, EGAB's second and third rounds compare `a` with `a[0]` and pass
only 3/5 tests. The third round changes reduction syntax without changing the
row-versus-column comparison. Feedback alone and mismatched feedback also keep
the same row-comparison semantics across rounds and finish at 3/5.

Wrong-library no-feedback sampling emits `np.all(a == a[0], axis=0)` three times,
each failing because the evaluator expects a scalar truth value. Those repeats
occur without exposure to test feedback; they cannot be called refusal to heed
contradictory evidence. The matched no-feedback arm also has XML-wrapper syntax
failures. The case separates semantics, output types and format rather than
attributing all failures to a single prior-harm mechanism.

Evidence: `stage4_raw/deepseek/runs_{base,prior,feedback,egab,mismatched_prior,mismatched_feedback}.jsonl`,
record `problem_id=369`. The generator and reference solution were validated
before treatment. No hidden test details were given to the model beyond the
frozen feedback channel.

## 2. Task 771: executable intent can be blocked by the output interface

This Scipy problem asks for vectorized interpolation along the first array
axis. DeepSeek's mismatched-feedback first response uses `interp1d(...,
axis=0)` on a flattened array, then restores its shape, but encloses the
continuation in literal `<code>...</code>` tags. The extractor accepts Markdown
fences or bare text and leaves those XML tags intact. Evaluation raises
`SyntaxError` at `<code>`.

The second response repeats the first code exactly after the syntax failure
feedback. The third response changes comments and some identifiers but retains
the wrapper and fails for the same format reason. The model did use a Scipy
interpolator despite receiving Numpy guidance; this is not a demonstrated
wrong-library API adoption. The matched no-feedback arm also produces an XML
wrapper, then changes its code and eventually passes on round three.

The accompanying `stage4_format_sensitivity.md` re-evaluates only complete XML
wrappers after removing the outer tags. This isolates a fixed-code scoring
sensitivity, while preserving original success counts and original feedback
trajectories. It must not be presented as a newly run Agent under an improved
interface. All three stripped mismatched-feedback candidates passed the task's
test, whereas all three original responses failed syntax evaluation. On this
trajectory, an apparent endpoint failure is attributable to the output wrapper;
it is not evidence that the generated interpolation method was wrong.

Evidence: `stage4_raw/deepseek/runs_mismatched_feedback.jsonl` and
`runs_prior.jsonl`, record `problem_id=771`; generated code, errors and feedback
rounds are preserved in each record.

## 3. Task 825: reasoning can exhaust the output allowance before code exists

This Sklearn-labeled problem expands a DataFrame's last list-valued column with
inverse one-hot encoding: presence is 0 and absence is 1. GLM-Flash's `prior`,
`mismatched_prior`, and `mismatched_feedback` records return no code in all
three rounds. Each response ends with `finish_reason=length` and reports 4096
completion tokens, all 4096 classified as reasoning tokens. Each record thus
consumes 12288 observed completion tokens without an executable continuation.

On the same task, the base arm passes on round one with 2470 completion tokens
(2302 reasoning), EGAB passes on round one with 2865 (2733 reasoning), and
feedback succeeds on round two. Matched `prior` and `egab` have identical first
inputs: no evaluator feedback has yet occurred. Their disagreement therefore
cannot be attributed to feedback. It demonstrates execution variability and
the coupling between a fixed completion allowance and backend reasoning.

Both matched and wrong-library material can hit this limit; the case does not
establish that wrong material uniquely causes excess reasoning. Task 825 also
shares a perturbation family with earlier tasks, reinforcing the need to
separate task-ID novelty from problem-family independence.

Evidence: `stage4_raw/glm-flash/runs_*.jsonl`, record `problem_id=825`, including
per-request `usage.completion_tokens_details.reasoning_tokens` and requested
`max_tokens`. No model-seed control or full reasoning trace is claimed.

## Interpretation boundary

The traces distinguish four observable events: unsuccessful task semantics,
repeated code after a failure, output-format noncompliance, and reasoning-only
budget exhaustion. They do not identify causal anchoring, psychological
over-reliance, or benefits of falsifiable cards. Those mechanisms need a
separate content-controlled intervention and route annotations. Aggregate
frequency, uncertainty and resource burden are reported in the full Stage-4
tables; these selected examples supply interpretation only.
