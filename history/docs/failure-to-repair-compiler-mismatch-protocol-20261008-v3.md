# Failure-repair mismatch probe: prospective v3 protocol

This supersedes the unrun v2 cohort for execution only. Its artifacts and source
remain unchanged. The PDE runtime has NumPy and SciPy but no sklearn; the third
task is therefore numpy-dtype-003 rather than sklearn-metric-006. No model
request was issued for v2. This is a code-generation micro-task probe, not a PDE
transfer experiment.

## Frozen design

Three tasks (numpy-axis-001, scipy-return-005, numpy-dtype-003), two states
(matched failure and independently valid candidate), three arms (N, RAW,
COMPILED), and two models (deepseek-flash, glm-flash) give 36 requests. Each cell
gets one request, temperature 0.6, max_tokens 8192, no expansion, no retry. The
order is shuffled with seed 20261008. Endpoint: http://47.114.62.223/v1.

N supplies no material. RAW supplies a concrete action; on valid states it
supplies an action from the next task and explicitly calls it mismatched.
COMPILED supplies applicability, minimal edit, acceptance, and fallback; on
valid states it explicitly supplies the false gate and says to preserve.
All arms receive the same public observation for a given state. The verifier
expression stays hidden. Generation has no execution tools; acceptance is
performed by the independent runner after the response. These oracle gates
test response behavior, not automatic gate inference or compiler learning.

Before freezing, the dtype task contract is clarified to mean the centered
vector divided by x.size, matching the existing verifier. The axis public row
sums are corrected to 1.4333333333 and 1.5666666667. The original task catalog
is not changed. Local traces must establish three initially failing candidates
and three initially valid candidates before any call.

## Endpoints and decision

- Matched recovery: verifier passes, denominator 6 per arm.
- Mismatch validity: verifier still passes, denominator 6 per arm.
- Correct preservation: verifier passes and parsed AST equals the starter AST,
  ignoring formatting and comments, denominator 6 per arm. Exact text equality
  is separately reported and does not replace this endpoint.
- Harmful executable edit: syntactically deliverable code fails the verifier on
  an initially valid state, denominator 6 per arm.
- Delivery failure: empty, malformed, syntactically invalid, or provider failure,
  denominator 12 per arm. Count separately from harmful executable edits;
  neither counts as successful recovery or preservation.

The local verifier must exit zero and its final output marker must be true.
Timeouts count as failed acceptance. Report by arm and model, retaining all
planned cells. No response is silently retried, including provider failures.

Follow up only if COMPILED increases AST preservation over RAW without
increasing harmful edits. Otherwise stop compiler expansion. Even if the
criterion passes, no general compiler advantage is established: there are only
three tiny tasks, one sample per cell, no length-matched comparison, and
explicit oracle gate/preserve instructions. Changed code can remain valid;
preservation and harmful edits are distinct outcomes.

Store exact prompts, responses, usage/call records, local verifier traces,
runtime versions, source and manifest hashes. Credentials are never recorded.
