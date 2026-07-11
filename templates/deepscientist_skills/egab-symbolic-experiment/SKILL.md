---
name: egab-symbolic-experiment
description: Execute one bounded external symbolic-discovery research round from public data and an isolated EGAB arm mount.
skill_role: custom
---

# EGAB Symbolic Experiment

Execute exactly one research-agent round for the current symbolic job.

## Required Reads

1. Read `run_contract.json` and verify the arm and round.
2. Read `program.md`, the public manifest, and the public train and validation files.
3. If `previous_public_feedback.json` exists, use only that feedback from this same run.
4. Read only the arm files listed in `run_contract.json`. An absent mount for `NO_BRIEF` is intentional.

Do not read sibling-arm directories, prior result summaries, private directories, answer keys, or scorer output. Do not run the hidden scorer.

## Work

- Select one allowed family, structure, transform set, interaction set, and term budget for every formula ID.
- Use only unary transforms `identity`, `sqrt`, `log`, `exp`, `sin`, `cos`, `abs`. Squares and cubes are family-generated features: select `polynomial` or `ode_polynomial`; never write `square`, `cube`, `pow2`, or `pow3` as a transform.
- Encode each interaction as two distinct variable names, set `max_terms` from 1 through 8, and use a boolean for `fit_constants`.
- Use mounted evidence only as a prior. Public feedback may trigger a pivot already allowed by the mounted policy, but it may not change or recompile the policy.
- Do not edit any mounted brief, policy, manifest, data file, executor, or evaluator.

## Outputs

- Write `strategy.json` conforming to `egab.symbolic_strategy.v1` with exactly one row per public formula ID.
- Write `round_ledger.md` containing the chosen route families, any public-feedback pivot, and validation checks.
- When `run_contract.json` declares `egab.decision_trace.v1` or `egab.decision_trace.v2`, write `decision_trace.json` for every declared decision unit. Use verified policy IDs only for `VERIFIED_POLICY_BRIEF`; use local prose-derived IDs for `FREE_TEXT_BRIEF`.
- For `egab.decision_trace.v2`, run the public helper command from `action_binding_contract` after finalizing `strategy.json`. Copy each returned ID into `selected_action_id` for the matching decision unit. Do not invent or manually edit action fingerprints, and do not expect the runner to repair the trace.
- When `route_action_contract` is present, follow this sequence exactly: Draft decision_trace.json with selected_route_id and any evidence-linked exception. Run the public helper command from route_action_contract after finalizing strategy.json. Resolve an incompatible action by changing the route or strategy before final submission. Do not invent tags, repair the trace after the framework exits, or use private feedback.
- Keep decision traces limited to public observations. Do not include hidden labels, private metrics, or evaluator information.
- Write no other task artifact.
- Stop immediately after all required files are complete.
