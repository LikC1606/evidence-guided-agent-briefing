# Staging Audit

Date: 2026-05-29

## Result

The current workspace changes are covered by the staging groups in `STAGING_PLAN.md` after adding the root release-summary documents to the docs staging command.

No unclassified changed files were found.

## Changed File Groups

| Group | Staging coverage |
|---|---|
| Core CLI and scripts | Covered by `git add egab.py scripts/` |
| Contracts and configs | Covered by `git add schemas/ configs/` |
| Minimal example | Covered by `git add examples/minimal/` |
| Tests | Covered by `git add tests/` |
| Docs | Covered by `git add README.md docs/` |
| Root release docs | Covered by `git add CHANGE_SUMMARY.md PR_DESCRIPTION.md RELEASE_NOTES.md STAGING_AUDIT.md STAGING_PLAN.md` |
| Packaging / CI | Covered by `git add Makefile pyproject.toml .github/workflows/ci.yml` |

Exact changed-file counts are intentionally not repeated here because this audit is maintained while product-readiness tests are still being added. Use `git status --short` and `git diff --cached --stat` for the live count.

## Important Notes

- The deleted legacy fixtures under `examples/minimal/runs/control_seed1/` and `examples/minimal/runs/egab_seed1/` are intentional; the minimal example now uses `no_brief_seed1`, `free_text_seed1`, and `verified_policy_seed1`.
- The untracked directories under `scripts/`, `schemas/`, `configs/`, `tests/`, `docs/`, and `examples/minimal/` are required package files, not cleanup candidates.
- Do not use `git clean -fd` or `git reset --hard` before staging.

## Recommended Staging Command

```bash
git add egab.py scripts/ schemas/ configs/
git add examples/minimal/
git add tests/
git add README.md docs/ CHANGE_SUMMARY.md PR_DESCRIPTION.md RELEASE_NOTES.md STAGING_PLAN.md STAGING_AUDIT.md
git add Makefile pyproject.toml .github/workflows/ci.yml
git status --short
```

After staging, rerun:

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

Current expected status: pytest `214 passed`, wheel packaging `status: ok` with `missing_required_suffixes: []`, wheel install smoke check `status: ok`, and `egab self-test` `12/12`.
