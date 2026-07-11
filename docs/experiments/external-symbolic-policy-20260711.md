# External Symbolic Policy Experiment: 2026-07-11

## Model contract

- Experiment design, protocol changes, run control, and result interpretation: `gpt-5.6`, `xhigh` reasoning.
- DeepScientist and AutoResearch inner execution: local Codex with `gpt-5.4`.
- Smoke execution reasoning: `low`; pilot and paper execution reasoning: `medium`.
- Counted runs permit no cell-level retries, prompt repair, or post-hoc reruns.
- Runtime session metadata must identify `gpt-5.4`; fallback or missing model evidence is a contract violation.

## Execution contract

- Codex CLI: `0.130.0`, selected because it permits direct MCP tools by disabling deferred tool search.
- DeepScientist workspace mode: official `copilot` mode with `artifact.interact` disabled.
- Codex transport: Responses API, request retries `2`, stream retries `2`, stream idle timeout `30 s`.
- Both framework runners use UTF-8 subprocess I/O and terminate the complete child process tree on timeout.
- The smoke task is an infrastructure check, not a scientific search. It retains one public formula and asks the agent to copy the prevalidated starter strategy and write a minimal ledger.

## Staged matrix

### Infrastructure smoke

- Cells: `2 frameworks x 3 arms x 2 repetitions x 1 round = 12`.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.
- Acceptance gate: at least `11/12` cells complete, zero hidden-access violations, and zero model-contract violations.
- A timed-out or malformed cell remains counted. It is not repaired or rerun.

### Scientific pilot

- Cells: `2 frameworks x 2 arms x 1 repetition x 2 rounds = 8`.
- Arms: `NO_BRIEF` and `VERIFIED_POLICY_BRIEF`.
- Purpose: estimate effect direction, multi-round learning behavior, variance, and runtime before paper-scale execution.
- Launch condition: infrastructure smoke passes and the source-linked benchmark catalog is complete.

### Paper run

- Cells: `2 frameworks x 3 arms x 3 repetitions x 4 rounds = 72`.
- Required benchmark split: 12 public development problems plus 30 private evaluation problems.
- Current task package contains only six pilot fixtures and six paper fixtures. It is executable for plumbing validation, but it is not a paper-grade 42-problem benchmark.
- Paper execution is blocked until all 42 problems have stable source links, frozen files, licenses or redistribution notes, and verified hashes.

## Canary evidence

The latest compatible execution home passed direct `gpt-5.4` preflights, but the provider is not currently reliable enough for a counted matrix.

| Canary | Result | Evidence |
| --- | --- | --- |
| `canary22` | `timeout_before_submission` after `124.44 s` | Session produced reasoning and one commentary message, then stalled before `bash_exec`; no strategy or ledger was written. |
| `canary23` | `timeout_before_submission` after `124.49 s` | Session stopped after initial token-count metadata, before any model response; no strategy or ledger was written. |

Both runs used `gpt-5.4`, `low` reasoning, Codex `0.130.0`, the same fixed starter, and the same 120-second timeout. Both process trees were fully removed after timeout. The differing stop points indicate an intermittent provider/stream failure rather than a task-schema or EGAB-policy failure.

Durable local evidence:

- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary22`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary23`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package\external_symbolic_task`

## Decision

Do not start the counted 12-cell smoke while consecutive fixed-strategy canaries time out before submission. Do not interpret these failures as EGAB outcomes. Resume with one unchanged canary only after provider health changes; if it completes, regenerate the smoke plan and apply the acceptance gate without cell-level reruns.

Do not start the scientific pilot or paper run until the smoke passes. Independently, do not call any fixture-only result paper evidence until the source-linked 42-problem catalog is frozen.
