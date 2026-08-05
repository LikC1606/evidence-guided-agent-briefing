# LLM-SRBench CRK Development Result

This package records development-only evidence for the EGAB-Lite reaction
kinetics prior. It is not a confirmatory result.

- CRK8 and CRK23 used the legacy builder's official ID `test` endpoint. Their
  positive Literature Prior results remain exploratory ID evidence only.
- CRK27 used an explicit owner-only official `ood_test` endpoint after a
  prelaunch split audit. All three arms completed two rounds with valid method
  bindings and equal command budgets, but the frozen OOD gate failed.
- The 15-task CRK confirmatory campaign was not started.

The machine-readable outcome is in `DEVELOPMENT_RESULT.json`. The frozen CRK27
gate is in `docs/llm-srbench-crk27-blind-development-gate-v1.json`.
