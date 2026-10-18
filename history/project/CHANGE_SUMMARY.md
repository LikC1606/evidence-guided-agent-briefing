# Change Summary

Date: 2026-05-29

## One-Sentence Summary

EGAB has been upgraded into an installable, auditable experiment-support package for evidence-guided agent-briefing ablations, with three-arm artifact isolation, pipeline gates, curation checks, reporting tools, and cleaned collaborator-facing documentation.

## Engineering Improvements

- Added an installable `egab` CLI with `doctor`, `self-test`, and release-check entrypoints.
- Added a three-arm experiment contract: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.
- Added `pipeline-gate` for retrieval quality, brief compilation, arm-artifact generation, policy verification, and brief quality.
- Added deterministic arm artifact hashes through `arm_artifacts/artifact_hashes.csv`.
- Added verifier audits for route taxonomy, evidence-pool equality, no-brief isolation, and arm manifest schema.
- Added valid-run curation support for artifact-contract checking.
- Added process metrics, endpoint metrics, matched-arm comparison, experiment-report generation, and failure diagnosis.
- Added batch-gate repair planning for collaborator-facing multi-task screening.
- Added optional diagnostic arm protocol recording, artifact generation, and verification for `IRRELEVANT_BRIEF` and `SEARCH_ONLY`.
- Added diagnostic-arm and diagnostic-comparison propagation into `experiment_report.json` / `.md`.
- Added a minimal diagnostic report fixture showing mechanism-only reporting for `IRRELEVANT_BRIEF` and `SEARCH_ONLY`.
- Added valid-run artifact-contract curation for diagnostic arms so `IRRELEVANT_BRIEF` and `SEARCH_ONLY` leakage is excluded before reporting.

## Documentation Improvements

- Compressed `README.md` from a long design memo into a short user-facing entrypoint.
- Added `PR_DESCRIPTION.md`, `STAGING_PLAN.md`, and `RELEASE_NOTES.md`.
- Added focused docs for CLI reference, design influences, frontend integration, ablation workflow, project notes, and change-scope audit.
- Added Evidence-to-Policy Compiler formalization, Policy IR semantics, and mechanism-metric ablation protocol.
- Updated the minimal example documentation to use the current three-arm structure.

## Minimal Example

The bundled synthetic example now validates:

- policy IR and experiment contracts
- route trajectory summaries
- valid-run curation
- process and endpoint metrics
- matched-arm comparison
- experiment report generation
- retrieval/brief/pipeline/batch gates

## Claim Boundary

Supported:

- Improved auditability, artifact isolation, reproducibility, and valid-run curation.
- Cleaner separation between workflow/process evidence and endpoint evidence.
- Safer collaborator handoff through explicit repair plans and release checks.

Not supported by this engineering package alone:

- Endpoint superiority.
- Benchmark score improvement.
- Human validation when only proxy model review is used.

## Validation Snapshot

Full local validation passed:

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

Observed result:

- `214 passed`
- Documentation link check passed
- Repository manifest check passed
- Wheel packaging passed with `status: ok` and `missing_required_suffixes: []`
- Wheel install smoke check passed with `status: ok`
- Release safety passed
- Release cleanliness passed with `finding_count=0`
- `egab self-test` passed `12/12`, including diagnostic-arm pipeline/batch checks
- `make clean` completed

## Recommended Next Action

Before sharing or submitting, review `STAGING_PLAN.md`, stage the complete reproducibility package together, and avoid broad cleanup commands that could delete required untracked package files.
