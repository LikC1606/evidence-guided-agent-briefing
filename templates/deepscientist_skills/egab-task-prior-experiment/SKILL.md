---
name: egab-task-prior-experiment
description: Execute one bounded task-general research round using an isolated EGAB prior arm.
skill_role: custom
---

# EGAB Task-Prior Experiment

Execute exactly one research round in `current_workspace_root`.

## Boundaries

1. Read `run_contract.json` and `program.md` first.
2. Use only task files, the declared EGAB mount, and same-cell public feedback.
3. Treat a compiled prior as advisory. Evidence and public feedback may justify deviation.
4. Do not access network search, SSH, remote helpers, evaluators, scorer code, hidden data,
   sibling arms, historical runs, quest memory, or files outside the workspace.
5. Edit only paths in `allowed_edit_surface`.

## Outputs

- Preserve the required method API and keep the change small enough to audit.
- Write `round_ledger.md` with the hypothesis, exact change, expected metric effect, and
  syntax validation.
- Write `prior_usage_trace.json` when possible. Trace quality affects mechanism analysis,
  not endpoint validity.
- Stop after the allowed method, ledger, and optional trace are complete.
