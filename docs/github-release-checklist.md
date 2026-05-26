# GitHub Release Checklist

Use this checklist before publishing the repository.

## Required

- `README.md` explains method scope and links to `docs/collaborator-handoff.md`.
- `SKILL.md` has the executable agent-facing instructions.
- `scripts/` contains only generic EGAB utilities, not local benchmark hacks.
- `schemas/` contains all versioned artifact contracts.
- `tests/` passes with `pytest -q tests`.
- No local absolute paths, API keys, hidden labels, or experiment outputs are committed.

## Optional before public release

- Choose an open-source license with the project owner.
- Add a citation file after the paper title/authors are fixed.
- Add examples using synthetic or public non-sensitive artifacts.
