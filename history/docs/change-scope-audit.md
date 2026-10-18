# Change Scope Audit

Date: 2026-05-29

Purpose: separate paper-grade experiment-reproducibility changes from incidental workspace noise before packaging or review.

## Scope Summary

The current workspace is a coherent EGAB reproducibility package, not a small patch. The changed files fall into these groups:

| Group | Count | Role |
|---|---:|---|
| Core CLI and gates | 28 | Adds command dispatch, pipeline/batch gates, retrieval and brief quality gates, artifact generation, curation, metrics, comparison, reporting, and release checks. |
| Contracts and configs | 8 | Adds/extends schemas and repair-template registries for machine-checkable experiment artifacts. |
| Minimal example fixture | 36 | Migrates the example from legacy two-arm naming to `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`; adds precomputed process/endpoint/report artifacts. |
| Tests | 30 | Covers CLI installability, gate behavior, contract validation, metrics aggregation, release safety, and example reproducibility. |
| Docs | 10 | Documents quickstart, collaborator handoff, release checks, repair templates, theoretical framing, and venue-readiness planning. |
| Packaging / CI / release | 3 | Adds installable CLI, Makefile entrypoints, and CI/release guardrails. |

## Paper-Grade Core

These changes directly support reproducible ablation experiments:

- `egab pipeline-gate --overwrite` now runs retrieval quality, brief compilation, arm-artifact generation, policy verification, and brief quality in one audited sequence.
- `arm_artifacts/artifact_hashes.csv` records canonical `mounted_artifacts` and `expected_artifact_hash` for each arm.
- `verify` audits route taxonomy, evidence-pool equality, `NO_BRIEF` contamination, and arm manifest schema.
- `curate --require-arm-artifact-contract` can exclude core or diagnostic runs with contaminated, missing, or hash-mismatched mounted artifacts.
- `batch-gate` exports repair priorities and coverage summaries for collaborator-facing task screening.
- The minimal example now uses the standard three-arm structure and passes the full offline self-test.

## Submission Boundary

Use these claims conservatively:

- Supported: the package improves experiment auditability, artifact isolation, valid-run curation, and reproducibility.
- Supported: the package separates workflow/process evidence from endpoint evidence.
- Not supported by these engineering checks alone: endpoint superiority, score improvement, or human validation.
- If proxy model review is used, call it proxy review or model-assisted review, not human validation.

## Known Residuals

- Some unit tests still use legacy `CONTROL` / `EGAB` labels as generic fixtures. They are not used by the minimal example or current paper-facing three-arm workflow.
- The workspace has many untracked files that are required by the new package. Do not run broad cleanup commands such as `git clean` before staging intentionally.
- The old `examples/minimal/runs/control_seed1` and `examples/minimal/runs/egab_seed1` fixtures are deleted because the example now uses `no_brief_seed1`, `free_text_seed1`, and `verified_policy_seed1`.

## Recommended Commit / PR Organization

If keeping one PR, structure the description by these sections:

1. Experiment contract and artifact isolation.
2. Pipeline and batch gates.
3. Metrics, comparison, reporting, and curation.
4. Minimal example and documentation.
5. Release and CI guardrails.

If splitting commits, keep tests with the code they verify; do not split schemas away from validators or examples away from their expected outputs.

## Validation Evidence

Last full local verification:

```bash
python -m pytest -q
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
python scripts/check_release_safety.py
python scripts/check_release_cleanliness.py
python egab.py self-test
make clean
```

Observed result: `214 passed`, documentation links passed, repository manifest passed, wheel packaging passed with `status: ok` and `missing_required_suffixes: []`, wheel install smoke check passed with `status: ok`, release safety passed, release cleanliness passed, `egab self-test` passed 12/12 including diagnostic-arm gate checks, and `make clean` completed.
