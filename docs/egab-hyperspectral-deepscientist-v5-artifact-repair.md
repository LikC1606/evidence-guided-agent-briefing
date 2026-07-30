# Hyperspectral DeepScientist V5 Artifact Repair

Status: `public_and_hidden_gates_passed`

DeepScientist V4 is an aborted block. It completed orders 1 through 15 and
stopped at order 16 when a packet-owned locator string was copied without the
JSON escapes shown in the controller example. V4 remains unchanged and is not
part of V5.

V5 adds two representation-only safeguards. The proposal agent must reread both
output files before returning and preserve nested locator escapes. If the trace
still fails JSON parsing, the controller may canonicalize only an exact locator
string already present in the frozen evidence packet. The repair is accepted
only when that single encoding change yields one JSON object. Unknown locator
values and every other syntax or contract error remain fatal. The raw trace
hash, repair kind, and replacement count are recorded.

This safeguard adds no model call and cannot add, remove, or reinterpret a
scientific field. All task, arm, seed, model, budget, estimator, and gate
variables remain identical to V1-V4. V5 starts all 24 cells from fresh
experiment and DeepScientist homes and reuses no earlier proposal, candidate,
metric, history, or home.

V5 completed all 24 public cells. All candidates and audits were valid, with no
capacity retry, late-capacity acceptance, syntax normalization, metric-blind
repair, or cell error. Its public gate passed. The subsequently frozen joint
AutoResearch and DeepScientist hidden block evaluated all 48 methods exactly
once with zero model calls and also passed.
