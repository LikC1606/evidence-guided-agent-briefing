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
python ../../egab.py routes runs/control_seed1 runs/egab_seed1 --output-dir analysis
```

## Regenerate valid-run curation

```bash
python ../../egab.py curate \
  --input-csv integrated_run_summary.csv \
  --output-dir curation \
  --table-name main \
  --allowed-root minimal \
  --arms CONTROL,EGAB \
  --policy-required-arms EGAB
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

## Claim boundary

The data are synthetic. Use this example to verify engineering behavior only; it is not endpoint evidence.
