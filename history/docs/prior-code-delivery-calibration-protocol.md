# Task-independent code-delivery calibration

Version v0.1, 2026-10-05. Freeze this protocol and all 12 payloads before calls.
The calibration does not use scientific task prompts, prior material or answers
from the existing experiments. It does not replace or retry earlier responses.

The question is operational: which of the previously authorized gateway/model
configurations can deliver executable programs on three small non-scientific
utilities? Calibration success is not evidence of scientific-task reliability,
model capability, agent performance or a prior effect.

## Fixed comparisons

All requests use http://47.114.62.223/v1, temperature .6, max_tokens 4096,
timeout 120 s, one HTTP attempt, two workers and schedule seed 280108.

1. glm_default: glm-flash, plain code channel.
2. glm_disabled: glm-flash, thinking.type=disabled, plain code channel.
3. glm_json: glm-flash, response_format.type=json_object, a single code string.
4. deepseek_default: deepseek, plain code channel.

The gateway may reject or ignore optional fields. Preserve exact requests and
returned bodies, usage, model IDs, reasoning field length, finish reason and
HTTP status. A reasoning field does not prove an internal mechanism, and a
requested mode is not treated as effective merely because HTTP returned 200.
Do not silently substitute another alias or field after a failure.

Each configuration gets one run of each task: encode adjacent ASCII character
runs, recursively flatten nested lists of integers, and count ASCII word tokens
case-insensitively. Target contracts, output types and independent execution
fixtures are identical across configurations. JSON changes the common output
envelope only. Hidden fixtures are never sent to the service.

The evaluator executes analyze(data) in the existing restricted child namespace,
with no target references passed to submitted code. All fixtures must produce
exact expected values and types. Truncated replies remain failures even if a
code fragment is extractable. JSON extraction accepts exactly one object whose
only key is code and whose value is a string. Plain extraction uses the existing
single-fence/bare-code rule. No fallback extraction from reasoning is allowed.

## Selection rule

A configuration is eligible only with three responses, no length termination,
and all three utility tasks correct on every execution fixture. Among eligible
configurations select the lowest observed total completion-token count; break
ties by summed request latency, then config ID. Unknown usage is ineligible.
This optimizes observed calibration cost, not expected scientific performance.

If none is eligible, report the failures and stop new scientific calls in this
turn. If a configuration is selected, freeze a separate development follow-up
with its exact model, envelope and optional fields applied identically to all
material arms. The follow-up remains a separate cohort, not repaired old data.
Its full failures must remain in the denominator, even if calibration passes.

Append-only started/results records prohibit silently resampling started calls
with missing results. Store credentials only in process memory; never include
them in artifacts or tool output. The complete fixed budget is 12 attempts.
