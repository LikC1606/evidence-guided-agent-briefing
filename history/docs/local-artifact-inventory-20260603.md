# Local Artifact Inventory Before Cleanup

This inventory records EGAB-related local artifacts observed before the local workspace cleanup on 2026-06-03.

## GitHub-Preserved Project State

- Repository: `LikC1606/evidence-guided-agent-briefing`.
- Visibility: private.
- Default branch: `main`.
- Current remote commit checked during cleanup: `35115ae4def2cc5f19058e2308f4a4f424441f6b`.
- Remote tree checked during cleanup: `80cc8fc6bb91f293d8d252737580c8fb4cc81e2d`.
- The source code, package metadata, tests, examples, project initiation report, README, core method docs, and tracked experiment summaries are preserved in GitHub.

## Tracked Experiment Summaries

- T3 strict matched-ablation package: `docs/experiments/t3-gpt55-strict/README.md`.
- Three-arm pilot archive: `docs/experiments/three-arm-pilot-20260530.md`.
- Paper-facing evidence classification: `docs/experiment-evidence-audit.md`.

## Large Local Raw Artifacts Not Uploaded to GitHub

These directories are raw or exploratory run artifacts. They are too large or too noisy for the code repository. Do not delete them if raw logs, intermediate candidate repositories, or full reproduction traces are still needed.

| Local artifact | Approx. size | Role |
|---|---:|---|
| `<workspace>/literature-bootstrap-experiments` | 8.0G | Historical literature-bootstrap experiment workspace |
| `<workspace>/egab_runs` | 3.5G | DeepScientist / AISB EGAB runs and proxy pilots |
| `<workspace>/autoresearch/paper_experiments` | 462M | AutoResearch EGAB raw experiment runs |
| `<workspace>/egab-external-benchmarks` | 23M | External benchmark material |
| `<workspace>/egab_real_batch_gate_20260528T081909Z` | 448K | Batch gate smoke artifact |

## Cleanup Boundary

It is safe to recreate the EGAB package, CLI, tests, examples, and paper-facing summaries from GitHub.

It is not safe to assume all raw experiment traces are preserved in GitHub. If the raw artifacts above are needed, back them up separately as release assets, object storage, or a compressed archive outside the code repository.
