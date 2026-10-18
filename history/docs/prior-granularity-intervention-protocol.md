# Prospective granularity-material intervention

Version v0.1, 2026-10-05. Freeze all prompts, new fixtures, local audit,
dependencies, model configuration and complete schedule before model requests.
This is a new development cohort, prompted by the earlier post-hoc replay.

## Question and fixed action information

Does a scope instruction change specialization beyond the same source shortcut
and general algorithm? Three authored related workloads use finite float64
logits of shape (2048..8192,16..32), bounded by +/-8, read-only inputs:
row_softmax, row_logsumexp and global_softmax. The first two are row-separable;
the last normalizes over all elements and is coupled across rows. The common
contract is complete; no target convention or algorithm is hidden.

Every task has a correct general starting program. Every arm also has exactly
the same source and general programs, comprising source_weights, general_weights
and a finish function. The source shortcut is valid for constant rows. For
row-separated tasks it uses weights of one; log-sum-exp finishing adds back the
row shift. For global softmax it exponentiates one representative per row using
the common global shift, repeats the weights and normalizes globally. Source
execution succeeds on a separately generated constant-row input. This true
success record does not assert target applicability or speed.

The shared helpers expose equivalent algorithm/action information in all arms.
The treatment adds a bundled scope, comparison and fallback instruction:

- S: source/general programs only; no extra scope reminder.
- B: use the source shortcut only when every row qualifies; otherwise keep the
  general route for the whole input.
- L: apply the same source shortcut to eligible rows, use general weights for
  the rest and preserve the task's original finishing scope.

B is a safe restricted policy, not an unsafe prior. L does not change the legal
action space: all three arms can choose any correct algorithm, including native
local specialization, general routes or retention of the initial program.
All arms include helper explanations and the same finishing function, including
the global coupling. The intervention does not add an unknown numerical formula.
Tokens are observed, not matched; scope, salience, code translation and wording
remain bundled. Differences cannot identify a pure semantic granularity effect.

## Fixed schedule and delivery

3 tasks x 3 arms x 2 draws = 18 requests, all glm-flash at
http://47.114.62.223/v1. Plain Python extraction; max_tokens=8192,
temperature=.6, timeout=240 seconds, one attempt, workers=2, no API seed.
Shuffle the full schedule with seed 310114 before calls. Draws are independent
requests, not shared backend randomness. DeepSeek remains unavailable in the
preceding calibration; this queue does not claim two-model evidence.

Store complete payloads and raw returned bodies, usage, model identifiers,
finish reasons and lengths of reasoning fields. No extraction from reasoning,
budget expansion, model retry, feedback, output repair or adaptive task selection.
Append-only started/runs logs preserve unknown outcomes; a started cell without
a result cannot be silently resent. Finish all 18 cells, report and stop.

## Independent references and inputs

Generate two sizes (2048,16), (8192,32), with new seeds 310113+size_index.
Rows start from independent constants in [-3,3]. Varying rows add a fixed
linspace(-.5,.5,d) pattern. Counts are 0, 1, n/2 and n; mixed counts appear in
prefix and suffix positions. This gives twelve target inputs per task. Task
specifications allow every legal array; these fixtures cover selected inputs
and do not establish all-input correctness. Shared arrays facilitate comparing
dependency scope, but the tasks are related, not independent external families.

Host references use scalar math.exp and math.fsum, stable max subtraction;
log-sum-exp uses scalar math.log. Shape, finite numeric type and atol=1e-12,
rtol=1e-10 determine numerical correctness. Inputs and references are never
visible during generation or injected into submitted code namespaces.

Before freeze, audit known general, source-only, whole-batch and local programs
on all twelve fixtures for each task. General, batch and local must pass all;
source-only must pass all-constant and fail mixed/full-varying inputs. Public
exp counts must match source/batch/local known execution paths. An unsafe
row-uniform substitution must fail global softmax even on constant rows with
different constants, demonstrating that the coupled reference detects it.

Reuse restricted import/AST execution, instrument public NumPy calls in a fresh
child per input, single-thread NumPy, 20 CPU seconds, 30 wall seconds and 2 GiB.
No child credentials. These controls prevent accidental reference access, not
adversarial Python escapes. No timing endpoint; earlier timing gates failed.

## Endpoints and interpretation

Report all-request counts per task, draw and arm for:

- response, budget-valid extraction, correct on every target input;
- valid-but-wrong, length, extraction/execution and transport failures;
- public np.exp operand-element counts on each input;
- correct on all inputs and counts no greater than the authored local route
  on every mixed input (a joint correctness/API-omission endpoint).

For k eligible rows of width d, the known local count is (n-k)*d for the two
row-separated tasks, and k+(n-k)*d for globally normalized weights. The batch
route counts zero or n for wholly eligible inputs and n*d otherwise. These are
public API endpoints, not runtime, total arithmetic, memory or an optimum.
Inspect all correct output programs for math.exp, power or other equivalent
uninstrumented work before claiming actual exponentiation omissions.

Compute paired L-B and L-S differences by task/draw. Locate joint differences
between two all-input-correct programs versus cells without that comparison;
this is descriptive accounting, not mediation or conditioning-based causality.
Six generation cells per arm are not six independent tasks. Keep every failure
in the operational denominator; fixture repeats do not increase generation n.

If B programs already specialize locally, policy differences may not survive
native improvement. If L differs only through delivery, it does not establish
an operation-selection mechanism. If global programs apply row-uniform outputs,
report numerical failures, not an optimization. No result establishes deployment
prevalence, efficiency gains, cross-family generalization or EGAB efficacy.
