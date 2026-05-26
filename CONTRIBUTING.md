# Contributing

This repository is an executable Codex skill plus reproducibility utilities for Evidence-Guided Agent Briefing.

## Development loop

```bash
python -m pip install -r requirements-dev.txt
pytest -q tests
```

## Contribution rules

- Keep benchmark-specific assumptions out of `SKILL.md` and generic scripts.
- Add or update tests when changing artifact contracts, command behavior, or collaborator-facing docs.
- Do not commit generated task outputs under `literature/task-bootstrap/`, `artifacts/`, or `handoffs/`.
- Label GPT-only review as `proxy review`; do not call it independent human validation.
- Do not use current ablation endpoint results to regenerate the same treatment brief.
