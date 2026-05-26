# Structure-vs-Prose Experiment Protocol Template

Use this protocol to test whether EGAB's value comes from verified policy control rather than simply giving a downstream agent more evidence text.

## Arms

1. `NO_BRIEF`
   - No EGAB memo, brief, policy IR, or evidence artifact is mounted.
2. `FREE_TEXT_BRIEF`
   - The downstream agent receives an unverified prose summary with comparable evidence content.
   - No `policy_ir.json` is mounted.
   - No verifier pass is required.
3. `VERIFIED_POLICY_BRIEF`
   - The downstream agent receives `agent_brief.md`.
   - `policy_ir.json` must exist and pass verification before mounting.
   - Route clusters, evidence IDs, pivot rules, avoid list, abstention state, and claim boundaries are auditable.

## Matched Factors

All arms must share:

- downstream agent;
- model/backend;
- task and benchmark split;
- seed set;
- round, token, time, or GPU budget;
- evaluator and metric parser;
- allowed edit surface;
- run launcher and data access.

## Required Artifacts

Before execution:

- `experiment_protocol.json`
- arm-specific mount manifest;
- `policy_ir.json` and `agent_brief.md` for `VERIFIED_POLICY_BRIEF`;
- free-text summary for `FREE_TEXT_BRIEF`;
- explicit empty-artifact declaration for `NO_BRIEF`.

After execution:

- route trajectory summary;
- valid-run curation;
- excluded-run audit;
- endpoint table;
- claim-boundary summary.

## Primary Process Metrics

- verifier pass rate;
- frontier adoption rate;
- invalid proposal rate;
- repeat failure rate;
- pivot latency;
- route entropy;
- time-to-best.

## Endpoint Metrics

Use benchmark-specific metrics, reported separately from process metrics:

- best score;
- AUC-over-rounds;
- best@k horizons such as best@10/20/50/100 when available.

## Claim Rules

- If `VERIFIED_POLICY_BRIEF` improves process metrics over `FREE_TEXT_BRIEF`, claim structured policy control benefit.
- If `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` are tied, claim evidence context may be sufficient and policy structure was not isolated on that task.
- If endpoint scores improve but process metrics do not, report endpoint improvement as task-specific and do not claim mechanism support.
- If seeds, budgets, or evaluator differ, label the comparison exploratory.
- If proxy review is used, say proxy review.

## Validation

Validate the protocol before execution:

```bash
scripts/validate_egab_contracts.py --experiment-protocol <task_root>/experiment_protocol.json
```

Validate the full result package after execution:

```bash
scripts/validate_egab_contracts.py \
  --experiment-protocol <task_root>/experiment_protocol.json \
  --policy-ir <task_root>/policy_ir.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --valid-run-csv <curation_dir>/main_valid_runs.csv \
  --failure-diagnosis <analysis_dir>/failure_diagnosis.json
```
