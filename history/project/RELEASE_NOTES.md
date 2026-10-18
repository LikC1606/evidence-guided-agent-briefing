# Release Notes

## Evidence-Guided Agent Briefing 0.1.0

This release packages EGAB as an installable, auditable experiment-support tool for evidence-guided agent briefing ablations.

## What Is Included

- Installable `egab` CLI.
- Three-arm ablation structure: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.
- End-to-end `pipeline-gate` for retrieval quality, brief compilation, arm-artifact generation, policy verification, and brief quality.
- Deterministic arm artifact hashes in `arm_artifacts/artifact_hashes.csv`.
- Optional diagnostic arms: `IRRELEVANT_BRIEF` and `SEARCH_ONLY`.
- Batch-gate repair planning for collaborator-facing task screening.
- Valid-run curation with optional artifact-contract enforcement.
- Process metrics, endpoint metrics, matched-arm comparison, and experiment report generation.
- Release wheel acceptance check for packaged configs, schemas, docs, references, minimal fixtures, and arm artifacts.
- Release wheel install smoke check for installed `egab --version`, `egab doctor`, and `egab self-test`.
- Offline minimal example with expected outputs.

## Install

From the repository root:

```bash
python -m pip install -e .
egab doctor
egab self-test
```

Expected `egab self-test` status: `ok`.

## Minimal Example

Run the precomputed offline example:

```bash
cd examples/minimal
python ../../egab.py validate \
  --policy-ir task/policy_ir.json \
  --route-summary expected/route_trajectory_summary.json \
  --process-metrics-by-arm expected/process_metrics_by_arm.json \
  --endpoint-metrics-by-arm expected/endpoint_metrics_by_arm.json \
  --matched-arm-comparison expected/endpoint_comparison/matched_arm_comparison.json \
  --experiment-report expected/report/experiment_report.json \
  --valid-run-summary expected/valid_run_summary.json \
  --valid-run-csv expected/main_valid_runs.csv \
  --failure-diagnosis expected/failure_diagnosis.json \
  --experiment-protocol expected/experiment_protocol.json
```

Regenerate the minimal task gate with diagnostic arms:

```bash
python ../../egab.py pipeline-gate task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

This writes:

- `task/agent_brief.md`
- `task/policy_ir.json`
- `task/arm_artifacts/artifact_hashes.csv`
- `task/pipeline_gate_report.json`
- `task/pipeline_gate_report.md`

## Recommended Experiment Workflow

1. Create a clean task root with retrieval artifacts, `reviewed_memo_v2.md`, and task context.
2. Run `egab protocol` to freeze matched factors, claim boundaries, and evidence-pool control.
3. Run `egab pipeline-gate <task_root> --overwrite`.
4. Mount only the intended arm artifacts into each downstream run.
5. Record `mounted_artifacts`, `expected_artifact_hash`, and `mounted_artifact_hash` in the integrated run summary.
6. Run `egab curate --require-arm-artifact-contract` before endpoint aggregation.
7. Aggregate process and endpoint metrics separately.
8. Use matched-arm comparison before making endpoint claims.
9. Generate the final experiment report with `egab report`.

## Claim Boundary

This release supports claims about reproducibility, artifact isolation, valid-run curation, and workflow auditability. It does not by itself establish benchmark score improvement or endpoint superiority.

If proxy model review is used, describe it as proxy review or model-assisted review, not human validation.

## Validation Snapshot

Local validation for this release:

```bash
python -m pytest -q
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
python scripts/check_release_safety.py
python scripts/check_release_cleanliness.py
python egab.py self-test
make clean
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
- `make clean` completed
