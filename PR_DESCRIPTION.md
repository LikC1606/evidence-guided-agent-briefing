# PR Description

## Summary

This change turns EGAB into a reproducible experiment-support package for evidence-guided agent briefing ablations. It adds audited pipeline gates, arm-isolated artifacts, artifact hashing, valid-run curation checks, process/endpoint aggregation, matched-arm comparison, and a fully runnable minimal example.

## Motivation

The paper-facing experiments need more than a generated brief. They need evidence that each arm receives the intended inputs, that `NO_BRIEF` is not contaminated by treatment artifacts, that free-text and verified-policy arms are matched on evidence content, and that invalid or mismatched runs are excluded before metric aggregation.

## Main Changes

- Adds a three-arm experiment contract: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.
- Adds `egab pipeline-gate --overwrite` to run retrieval quality, brief compilation, arm-artifact generation, policy verification, and brief quality checks in one audited sequence.
- Adds deterministic arm artifact hashing via `arm_artifacts/artifact_hashes.csv`.
- Adds verifier audits for route taxonomy, evidence-pool equality, no-brief isolation, and arm manifest schema.
- Adds valid-run curation support for excluding contaminated, missing-artifact, and hash-mismatched runs.
- Adds process metrics, endpoint metrics, matched-arm comparison, experiment-report generation, and failure diagnosis.
- Adds batch-gate repair planning for collaborator-facing multi-task screening.
- Updates the minimal example to the standard three-arm setup and adds expected outputs for offline reproducibility.

## Claim Boundary

Supported claims:

- EGAB improves auditability and reproducibility of agent-briefing ablation experiments.
- EGAB separates workflow/process evidence from endpoint evidence.
- EGAB makes artifact contamination and run-validity failures easier to detect before endpoint aggregation.

Unsupported claims from this engineering package alone:

- Endpoint superiority.
- Score improvement on a benchmark.
- Human validation when only proxy model review is used.

Use “proxy review” or “model-assisted review” unless a real independent human reviewer edited or scored the artifacts.

## Validation

Local validation completed:

```bash
python -m pytest -q
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
python scripts/check_release_safety.py
python scripts/check_release_cleanliness.py
python egab.py self-test
```

Observed result:

- `214 passed`
- Documentation links passed
- Repository manifest passed
- Wheel packaging passed with `status: ok` and `missing_required_suffixes: []`
- Wheel install smoke check passed with `status: ok`
- Release safety passed
- Release cleanliness passed
- `egab self-test` passed `12/12`, including diagnostic-arm pipeline/batch checks

## Review Checklist

- Confirm the three-arm naming is used in paper-facing docs and examples.
- Confirm `NO_BRIEF` receives no EGAB artifacts.
- Confirm `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` share the same evidence fingerprint.
- Confirm `artifact_hashes.csv` is copied into downstream run summaries before valid-run curation.
- Confirm endpoint claims are made only after matched-seed endpoint analysis.
