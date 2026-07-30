# Hyperspectral DeepScientist V3 Infrastructure Repair

Status: `frozen_before_v3_agent_execution`

DeepScientist V2 is an infrastructure-aborted block. Orders 1 and 2 completed.
Order 3 returned the exact zero-usage capacity error, but the V2 retry guard
treated two DeepScientist runtime provenance files as scientific workspace
changes and therefore did not retry. No scientific proposal or candidate was
produced for order 3. V2 remains unchanged and is not part of V3.

V3 changes only the workspace comparison used by the already frozen capacity
policy. The before/after snapshot continues to hash every scientific workspace
file, while excluding only files already classified by the shared audit as
DeepScientist runtime provenance. A capacity call that changes `method.py`, a
hypothesis, a trace, or any other non-runtime file is still ineligible for
retry. The total retry budget remains two per cell with 30 seconds of backoff.

All scientific variables and gates remain identical to V1 and V2. V3 starts
all 24 cells from fresh experiment and DeepScientist homes and reuses no V1 or
V2 proposal, candidate, metric, history, or home.
