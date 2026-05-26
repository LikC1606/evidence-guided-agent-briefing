# GitHub Release Checklist

Use this checklist before sharing the EGAB repository with collaborators or before making a public release.

## 1. Required Documents

- `README.md` explains method scope, installation, and links to `docs/quickstart.md` and `docs/collaborator-handoff.md`.
- `docs/quickstart.md` gives the one-page install-to-ablation workflow.
- `docs/collaborator-handoff.md` states matched-seed, equal-budget, control/treatment, and proxy-review reporting rules.
- `docs/contribution-upgrade.md` states the paper-facing contribution ladder and the structure-vs-prose experiment plan.
- `docs/repository-map.md` reflects the current CLI, tests, examples, CI, and safety utilities.
- `SKILL.md` contains the executable agent-facing instructions.
- `LICENSE`, `CITATION.cff`, `SECURITY.md`, `CONTRIBUTING.md`, and `CHANGELOG.md` are present.

## 2. Required Local Checks

Run these from the repository root before sharing:

```bash
python -m pip install -e .
egab self-test
make check
pytest -q tests
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_release_safety.py
```

The expected result is:

- `egab self-test` reports `status: ok`;
- `pytest -q tests` passes;
- `scripts/check_doc_links.py` reports `Documentation link check passed`;
- `scripts/check_repository_manifest.py` reports `Repository manifest check passed`;
- `scripts/check_release_safety.py` reports `Release safety check passed`.

## 3. Required CI Checks

- `.github/workflows/ci.yml` runs on push, pull request, and manual dispatch.
- CI matrix covers Python 3.10 and 3.11.
- CI installs the editable CLI with `python -m pip install -e .`.
- CI runs `egab self-test`, `pytest -q tests`, `scripts/check_doc_links.py`, `scripts/check_repository_manifest.py`, and `scripts/check_release_safety.py`.
- CI uses Node 24-compatible actions: `actions/checkout@v6` and `actions/setup-python@v6`.

## 4. Required Safety Boundaries

- No local absolute paths, API keys, auth files, hidden labels, private benchmark outputs, or current ablation endpoint results are committed.
- `scripts/public_clone_mirror.sh` is documented as public-repository clone support only.
- Never use mirror helpers for private repositories, authenticated URLs, tokens, or push/write operations.
- Private repository sync must use official GitHub, `git push`, or GitHub API blob/ref updates.
- If `git push` is unavailable and GitHub API blob updates are used, verify remote blob contents against local files before reporting success.

## 5. Required Example and Contract Coverage

- `examples/minimal/` remains synthetic and contains no private data.
- `schemas/` contains versioned artifact contracts for policy IR, route trajectory, valid-run curation, failure diagnosis, and experiment protocol.
- Tests cover CLI installability, `egab self-test`, `Makefile`, quickstart, CI workflow, minimal example, contract validation, dynamic route-family scoring, and safety guardrails.

## 6. Before Public Release

- Confirm the project owner approves publication.
- Confirm repository visibility intentionally changes from private to public.
- Re-run the full local check suite after changing visibility.
- Confirm no collaborator-only notes, private routes, unpublished experiment outputs, or private URLs are present.
- Confirm `CITATION.cff` metadata matches the final project title and authors.
