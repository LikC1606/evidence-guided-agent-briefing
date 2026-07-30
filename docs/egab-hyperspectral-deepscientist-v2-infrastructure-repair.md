# Hyperspectral DeepScientist V2 Infrastructure Repair

Status: `frozen_before_v2_agent_execution`

DeepScientist V1 is an infrastructure-aborted block. Its fourth ordered cell
completed proposal generation, then the frozen implementation call returned
`Selected model is at capacity. Please try a different model.` without token
usage or a scientific workspace change. V1 remains unchanged and is not part
of V2.

V2 changes only the infrastructure policy:

- Start all 24 cells from fresh experiment and DeepScientist homes.
- Permit at most two retries across a cell, with 30 seconds of backoff.
- Retry only a non-timeout, nonzero process exit containing the complete
  capacity message above, with no token usage and an identical scientific
  workspace snapshot before and after the failed call.
- Do not retry generic failures, timeouts, failures with token usage, or calls
  that changed the scientific workspace.
- Keep scientific automatic retry disabled. Exhausting the infrastructure
  budget is a counted cell failure and aborts the V2 block.

The scientific contract is unchanged: same source lock, tasks, data and
splits, prior, CRN rows and ordering, model, reasoning effort, one-round budget,
open proposal space, metric, estimator, audits, and public gate. V2 must run all
24 cells from scratch; no V1 proposal, method, metric, history, or home may be
reused.
