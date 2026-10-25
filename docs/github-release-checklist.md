# GitHub Release Checklist

Use this checklist before sharing the EGAB repository with collaborators or before making a public release.

## 1. Required Documents

- `README.md` explains the current research question and links to `docs/RESEARCH_STATUS.md`, `docs/quickstart.md`, and `history/README.md`.
- `docs/quickstart.md` gives installation, offline demos, and engineering checks.
- `docs/operation-memory.md` and `docs/operation-study.md` describe source-bound experience, comparison arms, and cost accounting.
- `history/README.md`, `history/catalog.md`, and `history/manifest.json` index preserved research and document restoration of the original layout.
- `docs/repository-map.md` reflects the current CLI, tests, examples, CI, and safety utilities.
- `SKILL.md` contains the executable agent-facing instructions.
- `LICENSE`, `CITATION.cff`, `SECURITY.md`, `CONTRIBUTING.md`, and `CHANGELOG.md` are present.

## 2. Required Local Checks

Run these from the repository root before sharing:

```bash
python -m pip install -e .
python -m pip wheel --no-build-isolation --no-deps -w /tmp/egab-dist .
python scripts/run_self_test_with_summary.py
make check
make release-check
make cleanup-plan
pytest -q tests
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/history_archive.py verify
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
python scripts/check_release_safety.py
python scripts/check_release_cleanliness.py
python scripts/plan_release_cleanup.py
python scripts/plan_release_cleanup.py --format markdown
```

The expected result is:

- `scripts/run_self_test_with_summary.py` reports `status: ok` and prints an `EGAB self-test summary` line, including diagnostic-arm pipeline/batch checks and the default repair-template coverage check;
- `python -m pip wheel --no-build-isolation --no-deps` builds a wheel that includes `configs/`, `schemas/`, `examples/minimal/`, diagnostic fixtures, arm artifacts, `references/`, and `docs/`;
- `pytest -q tests` passes;
- `scripts/check_doc_links.py` reports `Documentation link check passed`;
- `scripts/check_repository_manifest.py` reports `Repository manifest check passed`;
- `scripts/history_archive.py verify` verifies every preserved file against its recorded size and SHA-256;
- `scripts/check_wheel_build.py` reports `status: ok` and an empty `missing_required_suffixes` list;
- `scripts/check_wheel_install.py` reports `status: ok` after installing the wheel into a clean virtual environment and running `egab --version`, `egab doctor`, and `egab self-test`;
- `scripts/check_release_safety.py` reports `Release safety check passed`.
- `scripts/check_release_cleanliness.py` reports either `status: ok` or manual-review `grouped_findings` plus per-file findings with `recommended_action` guidance.
- `scripts/plan_release_cleanup.py` prints a dry-run cleanup plan with removable generated outputs and separate manual-review items; use `scripts/plan_release_cleanup.py --format markdown` for collaborator review. It does not delete files.
- `make release-check` runs the normal development check plus wheel packaging, wheel install smoke checks, and release cleanliness review; it may fail on local ignored outputs until those files are removed or kept out of the release.
- `make cleanup-plan` is the safe next step after a failed cleanliness review; copy commands only after manually checking the listed targets.

The documentation checker uses [the link policy](../configs/documentation_link_policy.json)
to list exact historical local-evidence targets that are allowed to be absent.
Evidence kept in a sibling research directory outside this repository is declared
separately as `external_evidence_roots` plus `optional_external_targets`; only links
that resolve to exactly one of those declared targets may be absent, and a root name
that is also a published directory fails the check.
Its summary reports how many declared targets are missing; this is not an evidence
availability or reproducibility check. Unlisted paths, including new artifact
references and misspelled filenames, still fail. Review each new exception against
the publishing boundary in `README.md` and `docs/RESEARCH_STATUS.md`; do not add
wildcards or published files. Archived files use their original source locations
and exact relocation mappings from `history/manifest.json`, including the original
bases of older README snapshots. These checks validate retained references; restore
the original layout before following historical links or running historical scripts.
When Git metadata exists, an unreadable index also fails this check.

Selected lightweight historical evidence under `artifacts/` is intentionally tracked in Git.
The cleanliness review accepts those tracked paths while still checking their sensitive
filenames, size, and archive format. Untracked or ignored local outputs remain findings;
without Git metadata, artifact paths require review. Cleanup plans never offer deletion
commands for tracked files or their parent directories.
When Git metadata exists but its index cannot be read, both checks fail and the
cleanup plan generates no deletion commands; fix Git access before retrying.

The reviewed archive exception is limited to the tracked
`history/plan/egab-reflexion-20261013/data/HumanEval.jsonl.gz`, the public MIT-licensed
HumanEval dataset from <https://github.com/openai/human-eval> used by the historical
Reflexion reproduction. Its provenance is recorded in
`history/plan/egab-reflexion-20261013/RESULTS.md`; its approved SHA-256 is
`b796127e635a67f93fb35c04f4cb03cf06f38c8072ee7cee8833d7bee06979ef`.
Any changed bytes or other archive require review, including tracked archives.

The safety checker accepts references to environment variable names such as
`OPENAI_API_KEY` and filenames such as `auth.json`; actual tokens, hard-coded
credentials, and sensitive files still fail. Historical machine paths in Markdown,
JSON, and JSONL evidence under `history/plan/` and `artifacts/` are reported as counts for
review. Absolute local paths in executable Python or shell defaults still fail;
URL path segments such as `/home/` are not local filesystem paths. The historical
ALFWorld launcher requires explicit `ALFWORLD_DATA` and accepts `ALFWORLD_PYTHON`
to select its Python environment.

## 3. Required CI Checks

- `.github/workflows/ci.yml` runs on push, pull request, and manual dispatch.
- CI matrix covers Python 3.10 and 3.11.
- CI installs the editable CLI with `python -m pip install -e .`.
- CI runs `scripts/run_self_test_with_summary.py`, `pytest -q tests`, `scripts/check_doc_links.py`, `scripts/check_repository_manifest.py`, `scripts/check_wheel_build.py`, `scripts/check_wheel_install.py`, and `scripts/check_release_safety.py`.
- CI uses Node 24-compatible actions: `actions/checkout@v6` and `actions/setup-python@v6`.

## 4. Required Safety Boundaries

- No local absolute paths, API keys, auth files, hidden labels, private benchmark outputs, or current ablation endpoint results are committed.
- `scripts/public_clone_mirror.sh` is documented as public-repository clone support only.
- Never use mirror helpers for private repositories, authenticated URLs, tokens, or push/write operations.
- Private repository sync must use official GitHub, `git push`, or GitHub API blob/ref updates.
- If `git push` is unavailable and GitHub API blob updates are used, verify remote blob contents against local files before reporting success.

## 5. Required Example and Contract Coverage

- `examples/minimal/` remains synthetic and contains no private data.
- `schemas/` contains versioned artifact contracts for policy IR, route trajectory, valid-run curation, failure diagnosis, experiment protocol, process metrics, endpoint metrics, matched arm comparison, and experiment report.
- `policy_ir.json` examples and generated bundles include `route_taxonomy.mode`, `route_taxonomy.lm_domain_pack_used`, and `route_taxonomy.route_families`.
- `schemas/experiment_report.schema.json` is present and `experiment_report.json` validation requires explicit claim boundaries plus `proxy_review_not_human_validation: true`.
- The minimal example includes process metrics, endpoint metrics, matched arm comparison, diagnostic fixtures, arm artifacts, and experiment report outputs generated from synthetic data.
- Tests cover CLI installability, `egab self-test`, diagnostic-arm pipeline/batch checks, `Makefile`, quickstart, CI workflow, minimal example, contract validation, dynamic route-family scoring, and safety guardrails.

## 6. Before Public Release

- Confirm the project owner approves publication.
- Confirm repository visibility intentionally changes from private to public.
- Re-run the full local check suite after changing visibility.
- Confirm no collaborator-only notes, private routes, unpublished experiment outputs, or private URLs are present.
- Confirm `CITATION.cff` metadata matches the final project title and authors.
