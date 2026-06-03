# Changelog

## 0.1.0 - 2026-05-29

First release candidate for the GitHub-ready EGAB reproducibility package.

Included:

- editable install support with `python -m pip install -e .` and the `egab` console command;
- offline `egab self-test` command for collaborator preflight checks;
- standard `Makefile` commands for local development checks;
- wheel build and isolated wheel install acceptance checks;
- three-arm artifact isolation for `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`;
- optional diagnostic arms for `IRRELEVANT_BRIEF` and `SEARCH_ONLY`;
- pipeline and batch gates for retrieval quality, brief compilation, arm-artifact generation, policy verification, and repair planning;
- process metrics, endpoint metrics, matched-arm comparison, and experiment-report generation;
- executable Codex skill instructions in `SKILL.md`;
- collaborator handoff in `docs/collaborator-handoff.md`;
- versioned schemas for policy IR, route trajectory, valid-run curation, failure diagnosis, experiment protocol, process metrics, endpoint metrics, matched-arm comparison, and experiment reports;
- post-run audit, valid-run curation, and failure diagnosis scripts;
- pytest test suite and GitHub Actions CI;
- GitHub issue templates, PR template, security policy, and contribution guide.
