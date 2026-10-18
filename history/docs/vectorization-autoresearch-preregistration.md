# Vectorization Adaptive-Prior Autoresearch Preregistration

## Claim Boundary

This study is a model-driven, four-arm test on one hardened
MLAgentBench-derived NumPy task. It estimates within-task search behavior and,
after a separately authorized sealed evaluation, endpoint differences. It is
not an official MLAgentBench result, independent-task confirmation, or evidence
of broad scientific-agent generalization. The prior is `proxy_reviewed`; human
review is waived.

## Treatments And Estimands

Use `NATIVE`, `EVIDENCE_PROSE`, `STATIC_CARDS`, and `ADAPTIVE_PRIOR`. Every arm
has the same task, proposal model, proposal schema, public checker, candidate
budget, keep rule, tools, timeout, CPU affinity, and thread environment.

The primary treatment contrast is final sealed endpoint runtime for
`ADAPTIVE_PRIOR - STATIC_CARDS`; lower endpoint runtime is better. This isolates
adaptive public-feedback updates from static structured evidence. Secondary
contrasts are `STATIC_CARDS - EVIDENCE_PROSE`, `EVIDENCE_PROSE - NATIVE`, and
`ADAPTIVE_PRIOR - NATIVE`. Public search score is correctness-gated paired
speedup, where higher is better. Report invalid proposals, public correctness
failures, accepted candidates, time-to-first-improvement, and unresolved cards
without excluding completed arms after observing results.

## Frozen Search Contract

- Use three candidate evaluations per arm for confirmation. A smaller budget is
  infrastructure-only.
- Keep a candidate only when all public correctness checks pass and its public
  score strictly exceeds the incumbent score. Ties are rejected.
- Use round-major execution. Stage all four matched workspaces before round 1.
- Use all 24 arm-order permutations once per complete 24-repeat block. Permit
  one incomplete block only for an explicitly labeled infrastructure pilot.
- Treat repeat labels as artifact-pairing labels only; the proposal interface
  exposes no auditable sampling-seed control.
- Use `diagnose` in round 1 and `explore` later. Use `compose` only when at least
  two non-baseline retained candidates actually exist and both sources are
  supplied to the proposal model.
- Give every model the task instructions, task context, current `solution.py`,
  and arm-free `public_run_state.md`. Add no prior for `NATIVE`, prose for
  `EVIDENCE_PROSE`, static cards for `STATIC_CARDS`, and static cards plus the
  current adaptive planning view for `ADAPTIVE_PRIOR`.
- Card targets and card-indexed measurements must be empty outside
  `ADAPTIVE_PRIOR`. Invalid or missing observations cannot support or
  contradict a card.
- Freeze source, prior, checker, adapter, proposal schema, runner, environment,
  CPU, schedule, model, reasoning effort, proposal attempts, and retry delay
  before the first proposal.
- Keep the complete proposal schema as the local acceptance contract. For
  provider transport, deterministically omit only `uniqueItems`, which Smile
  rejects with HTTP 502; freeze the projected-schema hash and omitted-keyword
  list. The local validator continues to reject duplicate changed dimensions
  and card IDs, so this transport projection does not relax acceptance.

## Isolation And Completion

Run proposals tool-free in the existing read-only Codex proposal sandbox. Run
candidate public checks in a network-isolated namespace with credentials
removed, host workspace hidden, one CPU, one numerical-library thread, and
immutable task files hash-checked. The search process must never accept an
endpoint evaluator path or read endpoint cases, timing configuration, results,
or another arm's artifacts.

Write raw proposals, source-audit results, public checker output, pre-observation
actions, normalized envelopes, public state, private bindings, adaptive runtime
events, and final hashes. Create `search_complete.json` only after every matched
arm is finalized and validates. Open the endpoint only in a separate command
after that marker exists and passes its hash audit.

Provider transport errors do not count as agent proposals or consume public
budget. Retry only the frozen number of times, then fail-stop without updating
any arm state or creating a completion marker. Classify that run as an
infrastructure exclusion, not as a negative treatment outcome.
