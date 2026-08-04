# MULTIV1 Experiment Archive

This directory records the Matbench Phonons anonymous-regression ablation for
the EGAB MULTIV1 multi-prior extension.

## Scope

- Arms: `NO_PRIOR`, `EVIDENCE_ONLY`, `UNIFORM_PRIOR`, `MULTIV1`
- Seeds: `101`, `202`, `303`
- Rounds: `1` through `3`
- Endpoint: validation MAE, lower is better
- Validation rows per round: `253`
- Completed cells: `36`

## Contents

- `frozen/`: frozen task contract, evaluator, data snapshot, execution plan,
  and startup arm artifacts;
- `results/ALL_RESULTS.json`: all 36 result records;
- `results/s*/<ARM>/round-*/`: per-round method snapshots and evaluations;
- `analysis/ANALYSIS.json`: best-so-far and AUC aggregation;
- `RESULTS.md`: human-readable result summary.
- `DIAGNOSIS.md`: post-run cause analysis;
- `PROTOCOL_V2.md`: corrected matched-ablation design.

The archived analysis is exploratory and retains
`confirmatory_claim_allowed: false`. The DeepScientist API runner's Windows
MCP runtime-reference call stalled during execution, so the completed scores
were produced with the same frozen quest evaluator and DeepScientist runtime
Python environment using a controlled local executor. This limitation is
recorded in `RESULTS.md`.
