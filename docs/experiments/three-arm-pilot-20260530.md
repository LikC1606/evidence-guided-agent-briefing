# Three-Arm EGAB Pilot Notes

This note archives local planning and progress records from the 2026-05-30 three-arm pilot so that the experimental context is preserved in the repository before local cleanup.

## Experiment Contract

- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Matched downstream agent, task, model, backend, seed, and budget within each triplet.
- Primary process metrics: frontier adoption, invalid proposal rate, repeated failed-route rate, pivot latency, and time-to-best.
- Endpoint metrics: best-at-budget, AUC-over-rounds, and best@10/20/50/100 when available.
- Claim boundary: endpoint superiority is only claimed if matched endpoint metrics improve; otherwise the supported claim is process control, auditability, or workflow quality.

## Initial Matched-Seed Pilot

- Date: 2026-05-30.
- Contract: seed 130, 2 candidate rounds per arm, shared canonical baseline, model `gpt-5.5`, proposal backend `codex-cli`.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`.
- Execution: all three arms completed the two-round pilot with context manifests available.
- Best@2 validation bpb:
  - `FREE_TEXT_BRIEF`: 4.157516.
  - `VERIFIED_POLICY_BRIEF`: 4.210733.
  - `NO_BRIEF`: 4.331198.
- Interpretation: the pilot validates execution and artifact isolation, but does not support endpoint superiority.
- Limitation: the verified-policy artifact passed verification but abstained from a strong route with `no_strong_route_available=true`.

## Route-Frontier Fix

- Root cause: the compiler treated `benchmark_or_local` as permanently weak, even when the structured review sheet set `primary_route_override="benchmark_or_local"` and promoted local benchmark evidence.
- Fix: weak route families remain weak by default, but `benchmark_or_local` can pass the strong-evidence gate when explicitly promoted by the review sheet and supported by route-defining local benchmark evidence.
- Regression coverage: added tests for the route-frontier failure mode and the `agent_brief.md` to `policy_ir.json` audit-link contract.
- Verification at the time: `python -m pytest tests/test_full_autoskill_bootstrap.py -q` passed with 67 tests.
- Regenerated routefix artifact status:
  - `policy_ir.json` verifier passed.
  - `no_strong_route_available=false`.
  - Route cluster rank 1: `benchmark_or_local`, supported by `E003,E004,E007,E008`.
  - Route cluster rank 2: `attention_or_window`, supported by `E001,E002`.
  - `agent_brief.md` explicitly points to `policy_ir.json`.

## Routefix Seed 131 Pilot

- Date: 2026-05-30.
- Contract: seed 131, 5 candidate rounds per arm, shared canonical baseline, model `gpt-5.5`, proposal backend `codex-cli`.
- Arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF_ROUTEFIX_V2`.
- Completion: 15/15 candidate proposals, 15/15 context manifests, 15/15 candidate result rows, and zero crashes.
- Best@5 validation bpb:
  - `FREE_TEXT_BRIEF`: 3.706835.
  - `VERIFIED_POLICY_BRIEF_ROUTEFIX_V2`: 4.079244.
  - `NO_BRIEF`: 4.391613.
- AUC-best@5 validation bpb:
  - `FREE_TEXT_BRIEF`: 4.061500.
  - `VERIFIED_POLICY_BRIEF_ROUTEFIX_V2`: 4.080263.
  - `NO_BRIEF`: 4.418716.
- Interpretation: both document arms beat the no-brief control in this seed; the verified policy fixed abstention and improved early, while the free-text brief found a stronger value-embedding learning-rate schedule by round 4.
- Claim boundary: this supports that the repaired verified-policy path is executable and useful versus no brief in one seed, but it does not support superiority over the free-text brief.

## Preserved Local Context

- The original ignored local files were `task_plan.md`, `findings.md`, and `progress.md`.
- Those files were planning/progress scratch files and are superseded by this tracked archival note.
- Local run directories referenced in the scratch notes are intentionally not required for repository operation.
