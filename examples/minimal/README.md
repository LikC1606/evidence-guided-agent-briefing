# Minimal EGAB Example

This synthetic example validates the EGAB command surface without private data, hidden labels, external APIs, or a real downstream benchmark.

## Validate precomputed contracts

```bash
python ../../egab.py validate \
  --policy-ir task/policy_ir.json \
  --route-summary expected/route_trajectory_summary.json \
  --valid-run-summary expected/valid_run_summary.json \
  --valid-run-csv expected/main_valid_runs.csv \
  --failure-diagnosis expected/failure_diagnosis.json \
  --experiment-protocol expected/experiment_protocol.json
```

## Regenerate route audit

```bash
python ../../egab.py routes \
  runs/no_brief_seed1 \
  runs/free_text_seed1 \
  runs/verified_policy_seed1 \
  --output-dir analysis
```

## Regenerate valid-run curation

```bash
python ../../egab.py curate \
  --input-csv integrated_run_summary.csv \
  --output-dir curation \
  --table-name main \
  --allowed-root minimal \
  --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF \
  --policy-required-arms VERIFIED_POLICY_BRIEF
```

## Regenerate failure diagnosis

```bash
python ../../egab.py diagnose \
  --policy-ir task/policy_ir.json \
  --rejected-sources task/rejected_sources.json \
  --route-summary analysis/route_trajectory_summary.json \
  --valid-run-summary curation/valid_run_summary.json \
  > analysis/failure_diagnosis.json
```

## Check agent brief quality

```bash
python ../../egab.py retrieval-quality task
python ../../egab.py brief-quality task
python ../../egab.py pipeline-gate task --overwrite
python ../../egab.py batch-gate . --output-dir batch-gate --overwrite
python ../../egab.py batch-gate --init-repair-templates my_repair_templates.json
python ../../egab.py batch-gate --validate-repair-templates my_repair_templates.json
```

`pipeline-gate` writes `task/pipeline_gate_report.json` and `task/pipeline_gate_report.md`.
`batch-gate` writes `batch-gate/batch_pipeline_gate_report.json`, `batch-gate/batch_pipeline_gate_report.md`, `batch-gate/batch_pipeline_gate_tasks.jsonl`, `batch-gate/batch_pipeline_gate_tasks.csv`, and `batch-gate/repair_plan.md`; failed rows include priority, repair cost, failed-step score, missing checks, repair templates, and repair actions. Use `--init-repair-templates <json>` to create an editable template copy; add `--only-failed --min-priority P1` to export only actionable repair rows.

## Regenerate arm artifacts

```bash
python ../../egab.py arm-artifacts task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python ../../egab.py verify task
```

`task/arm_artifacts/artifact_hashes.csv` records the canonical mounted files and expected artifact hashes for core and diagnostic arms. The diagnostic fixtures include `IRRELEVANT_BRIEF/irrelevant_brief.md` and `SEARCH_ONLY/search_only_brief.md`; `verify` checks that they do not leak policy or reviewed-memo artifacts.

## Inspect diagnostic report fixture

```bash
python ../../egab.py validate \
  --experiment-protocol expected/diagnostic/experiment_protocol.json \
  --experiment-report expected/diagnostic/experiment_report.json
```

`expected/diagnostic/experiment_report.md` shows how `IRRELEVANT_BRIEF` and `SEARCH_ONLY` are reported as mechanism-only diagnostic comparisons, not endpoint-superiority claims.

## Claim boundary

The data are synthetic. Use this example to verify engineering behavior only; it is not endpoint evidence.
