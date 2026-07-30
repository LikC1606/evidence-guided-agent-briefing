# Hyperspectral DeepScientist V4 Infrastructure Repair

Status: `frozen_before_v4_agent_execution`

DeepScientist V3 is an infrastructure-aborted block. Orders 1 through 7
completed. In order 8, the implementation call wrote `method.py`, the frozen
implementation trace, and the round ledger, then received the exact capacity
error while producing the final response. The call had complete token usage and
was therefore correctly not retried. V3 remains unchanged and is not part of
V4.

V4 adds no retry for this late-error case. Instead, an exact non-timeout
capacity failure with complete usage and changed scientific files may proceed
through the existing file-surface, tool-call, model, hypothesis, mechanism, and
trace audits. The stage is accepted only if every audit passes. No additional
model call is made; partial or invalid outputs remain failed. Zero-output
capacity failures retain the V3 policy of at most two retries per cell with 30
seconds of backoff.

All scientific variables and gates remain identical to V1-V3. V4 starts all 24
cells from fresh experiment and DeepScientist homes and reuses no earlier
proposal, candidate, metric, history, or home.
