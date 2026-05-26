# Repository Map

## Core skill

- `SKILL.md`: executable Codex skill instructions.
- `README.md`: method overview and usage guide.
- `docs/contribution-upgrade.md`: paper-facing contribution framing and next high-impact experiment.
- `docs/quickstart.md`: one-page install-to-ablation collaborator workflow.
- `docs/collaborator-handoff.md`: shortest operational guide for collaborators.
- `examples/minimal/`: synthetic runnable example for CLI, schema, audit, curation, and diagnosis checks.

## Executable utilities

- `egab.py`: small CLI dispatcher for common EGAB commands.
- `python -m pip install -e .`: editable install that exposes the `egab` console command.
- `python egab.py init <task_root>`: create a new task scaffold and task-context file.
- `python egab.py self-test`: offline smoke check for CLI, minimal example, and release-safety guardrails.
- `Makefile`: standard developer entrypoints for `doctor`, `self-test`, `test`, `safety`, `check`, and `clean`.
- `scripts/public_clone_mirror.sh`: safe helper for cloning public GitHub repositories through an optional mirror.
- `scripts/check_doc_links.py`: offline checker for broken relative Markdown links.
- `scripts/check_repository_manifest.py`: release manifest checker for required files and entrypoints.
- `scripts/run_default_briefing_pipeline.py`: default project-context -> retrieval -> memo pipeline.
- `scripts/score_and_balance_evidence.py`: task-context-aware evidence scoring with dynamic route-family taxonomy and optional LM domain pack.
- `scripts/compile_reviewed_memo_to_brief.py`: reviewed memo -> `policy_ir.json` and `agent_brief.md`.
- `scripts/verify_policy_ir_artifacts.py`: brief/policy consistency verifier.
- `scripts/analyze_route_trajectory.py`: post-run route trajectory analysis.
- `scripts/curate_valid_runs.py`: matched-run curation for paper-facing claims.
- `scripts/diagnose_egab_failures.py`: heuristic failure diagnosis.
- `scripts/validate_egab_contracts.py`: versioned artifact contract validator.

## Contracts

- `schemas/policy_ir.schema.json`
- `schemas/route_trajectory.schema.json`
- `schemas/valid_run_curation.schema.json`
- `schemas/failure_diagnosis.schema.json`
- `schemas/experiment_protocol.schema.json`

## References

- `references/egab-method-card.md`: concise method card.
- `docs/contribution-upgrade.md`: contribution ladder, related-work positioning, and structure-vs-prose experiment plan.
- `references/ablation-protocol.md`: ablation protocol.
- `references/ablation-metrics.md`: endpoint/workflow metric guidance.
- `references/formal-ablation-contract.md`: paper-facing validity boundaries.
- `references/structure-vs-prose-protocol-template.md`: three-arm no-brief/free-text/verified-policy experiment protocol.

## Tests and CI

- `tests/`: pytest coverage for core contracts and documents.
- `.github/workflows/ci.yml`: GitHub Actions matrix workflow for Python 3.10 and 3.11.
