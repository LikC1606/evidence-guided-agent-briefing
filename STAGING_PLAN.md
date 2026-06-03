# Staging Plan

Date: 2026-05-29

Goal: stage the current EGAB reproducibility package without accidentally dropping required untracked files or mixing unclear experiment artifacts.

## Recommended Staging Strategy

Use one PR, optionally split into five logical commits:

1. Experiment contract and artifact isolation.
2. Pipeline and batch gates.
3. Metrics, curation, comparison, and reporting.
4. Minimal example and documentation.
5. Packaging, CI, and release checks.

Keep tests with the code they validate. Do not split schemas away from validators or examples away from their expected outputs.

## Stage Together

These groups are mutually dependent and should be staged together for a working package:

```bash
git add egab.py scripts/ schemas/ configs/
git add examples/minimal/
git add tests/
git add README.md docs/ CHANGE_SUMMARY.md PR_DESCRIPTION.md RELEASE_NOTES.md STAGING_AUDIT.md STAGING_PLAN.md
git add Makefile pyproject.toml .github/workflows/ci.yml
```

## Required Review Before Commit

Check these before committing:

- `examples/minimal/runs/control_seed1/` and `examples/minimal/runs/egab_seed1/` are intentionally deleted after migration to standard three-arm fixtures.
- `examples/minimal/runs/no_brief_seed1/`, `examples/minimal/runs/free_text_seed1/`, and `examples/minimal/runs/verified_policy_seed1/` are required replacement fixtures.
- `examples/minimal/task/arm_artifacts/artifact_hashes.csv` is required for the artifact-hash contract.
- `configs/` is required for repair-template coverage and missing-check registry validation.
- New scripts under `scripts/` are required by `egab.py`, `make check`, or the release manifest.

## Do Not Do

Do not run broad cleanup before staging:

```bash
git clean -fd
git reset --hard
```

The current workspace contains many required untracked files. Broad cleanup would delete package code, schemas, tests, and example artifacts.

## Final Pre-Commit Validation

Run:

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

Expected status:

- pytest: `214 passed`
- doc links: passed
- repository manifest: passed
- wheel packaging: `status: ok`, `missing_required_suffixes: []`
- wheel install smoke check: `status: ok`
- release safety: passed
- release cleanliness: passed
- self-test: `12/12`

## Commit Message Draft

```text
Add audited EGAB experiment reproducibility package

- add three-arm artifact isolation and artifact hash manifests
- add pipeline and batch gates for retrieval, brief, verification, and repair planning
- add valid-run curation, metrics aggregation, matched comparison, and reporting
- migrate minimal example to NO_BRIEF / FREE_TEXT_BRIEF / VERIFIED_POLICY_BRIEF
- add docs, tests, installable CLI, and release guardrails
```
