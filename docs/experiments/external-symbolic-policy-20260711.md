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
- Curated Codex plugins are disabled because this experiment uses no plugin and Windows plugin sync repeatedly failed on unrelated long paths.
- Both framework runners use UTF-8 subprocess I/O and terminate the complete child process tree on timeout.
- The DeepScientist runner treats the Codex session `task_complete` event as authoritative. It allows five seconds for normal CLI shutdown, then removes a hung process tree without changing the completed submission.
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

The compatible execution home passed direct `gpt-5.4` preflights. Canary analysis separated intermittent request stalls from a deterministic post-completion CLI hang.

| Canary | Result | Evidence |
| --- | --- | --- |
| `canary22` | `timeout_before_submission` after `124.44 s` | Session produced reasoning and one commentary message, then stalled before `bash_exec`; no strategy or ledger was written. |
| `canary23` | `timeout_before_submission` after `124.49 s` | Session stopped after initial token-count metadata, before any model response; no strategy or ledger was written. |
| `canary25` | Valid submission; process timeout after `244.69 s` | Codex wrote `task_complete` at `33.54 s`, but its CLI did not exit. The strategy exactly matched the starter and was scored by the outer runner. |
| `canary26` | `timeout_before_submission` after `124.65 s` | No model response followed initial token-count metadata. The completion-aware runner correctly did not promote this run. |
| `canary28` | `complete` after `30.66 s` | With plugin sync disabled and completion-aware shutdown, the audited run used `gpt-5.4`, exactly matched the starter, and had zero violations. |

All canaries used `gpt-5.4`, `low` reasoning, Codex `0.130.0`, and the same fixed starter. The final execution-home config hash is `1a4bb26d6797d2c4f5632c45fd6b8805c8526c3a3f450c0147a809842918fa7b`. The differing pre-submission stop points remain an infrastructure reliability risk, not an EGAB outcome; counted smoke retains such failures without reruns.

Durable local evidence:

- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary22`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary23`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary25`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary26`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\canary28`
- `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package\external_symbolic_task`

## Decision

The audited `canary28` passes the launch gate for the counted 12-cell smoke. Launch from a clean commit with the frozen task package and execution-home hash above. Apply the acceptance gate without cell-level reruns; any pre-submission timeout remains in the counted result.

Do not start the scientific pilot or paper run until the smoke passes. Independently, do not call any fixture-only result paper evidence until the source-linked 42-problem catalog is frozen.
