# EGAB Collaborator Handoff

This file is the short operational handoff for collaborators using **Evidence-Guided Agent Briefing** on a new ablation or research-agent task.

## 1. Goal

Use EGAB as a pre-execution evidence-to-policy layer:

1. read task/project context;
2. retrieve papers, docs, GitHub sources, and local artifacts;
3. generate `memo_for_review.md`;
4. let a human or GPT proxy perform `proxy review`;
5. compile `reviewed_memo_v2.md` into `policy_ir.json` and `agent_brief.md`;
6. run the downstream agent under matched seeds and equal budget;
7. audit route behavior and valid runs before making claims.

GPT proxy review is **not independent human validation**. If no real human edits or scores the memo, report it as proxy review only.

## 2. Install the CLI

Before using EGAB in a fresh environment, install the repo in editable mode so the `egab` command is available:

```bash
cd /path/to/evidence-guided-agent-briefing
python -m pip install -e .
egab doctor
egab self-test
```

This is the expected setup for local development and collaborator handoff. `egab self-test` runs offline checks for the CLI, minimal example, and release-safety guardrails. Developers can run `make check` for the same repository-level preflight plus the pytest suite.

## 3. Inputs

Prepare these before starting:

- `<task_root>`: clean EGAB task artifact directory.
- `<project_root>`: downstream project or benchmark repository.
- `task_context.json`: benchmark, metric, budget, allowed edits, forbidden edits, baseline, resource limits, and success rule.
- Optional local public artifacts: task-visible CSV/JSON/parquet files, docs, logs, schemas, or prior non-endpoint diagnostics.

Do not include hidden labels, evaluator internals, stale endpoint results, or current ablation control/treatment outcomes in EGAB inputs.

To create the initial task directory, run:

```bash
python egab.py init <task_root> \
  --objective "<one-sentence research objective>" \
  --decision "<decision the brief should support>" \
  --benchmark "<benchmark/protocol>" \
  --metric "<metric and direction>" \
  --budget "<round/time/token/GPU budget>"
```

## 4. Generate Brief

Run the default pipeline:

```bash
cd /path/to/evidence-guided-agent-briefing
scripts/run_default_briefing_pipeline.py <task_root> \
  --project-root <project_root> \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

Expected pre-review artifacts:

- `project_context.md`
- `task_context.json`
- `storm/question_bank.md`
- `search_plan.md`
- `retrieval/raw_results.jsonl`
- `retrieval/retrieval_summary.json`
- `retrieval/nonpaper_sources/nonpaper_sources.json`
- `evidence_cards/drafts/`
- `memo_for_review.md`

Review `memo_for_review.md`. A human may edit it directly; otherwise use GPT as proxy review and clearly label it as `proxy review`.

After review:

```bash
scripts/update_literature_status.py <task_root> \
  --review-status reviewed \
  --agent-context-status pending \
  --agent-context-freshness stale

scripts/compile_reviewed_memo_to_brief.py <task_root> --overwrite
scripts/verify_policy_ir_artifacts.py <task_root>
```

Expected post-review artifacts:

- `reviewed_memo_v2.md`
- `policy_ir.json`
- `agent_brief.md`
- `literature_status.md`

`agent_brief.md` is the only document the downstream research agent needs to read before free optimization. It should guide route priors and risk controls, not force a fixed candidate list.

## 5. Mount Brief Into Downstream Agent

For treatment runs, mount or paste `agent_brief.md` before the downstream agent starts. Record:

- run id;
- seed;
- model/backend;
- budget;
- evaluator;
- allowed edit surface;
- exact `agent_brief.md` path or hash.

For control runs, do not expose `agent_brief.md`, `policy_ir.json`, searched evidence, or EGAB memo artifacts.

The treatment and control comparison must use matched seeds and equal budget. If seeds or budgets differ, mark the comparison exploratory.

## 6. Post-Run Audit

After runs finish, collect route/proposal logs and run summaries. Then run:

```bash
scripts/analyze_route_trajectory.py <run_dir_1> <run_dir_2> \
  --output-dir <analysis_dir> \
  --policy-ir <task_root>/policy_ir.json
```

Expected route audit artifacts:

- `route_trajectory_rounds.csv`
- `route_trajectory_summary.csv`
- `route_trajectory_summary.md`
- `route_trajectory_summary.json`

Curate valid runs:

```bash
scripts/curate_valid_runs.py \
  --input-csv <integrated_run_summary.csv> \
  --output-dir <curation_dir> \
  --table-name main \
  --allowed-root <run_root_name> \
  --arms CONTROL,EGAB \
  --claim-tier primary_matched \
  --policy-required-arms EGAB
```

Expected curation artifacts:

- `main_valid_runs.csv`
- `excluded_runs_audit.csv`
- `valid_run_summary.json`

Diagnose failures or instability:

```bash
scripts/diagnose_egab_failures.py \
  --policy-ir <task_root>/policy_ir.json \
  --rejected-sources <task_root>/rejected_sources.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --local-feedback <task_root>/local_feedback.json \
  > <analysis_dir>/failure_diagnosis.json
```

Validate all versioned contracts:

```bash
scripts/validate_egab_contracts.py \
  --policy-ir <task_root>/policy_ir.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <curation_dir>/valid_run_summary.json \
  --valid-run-csv <curation_dir>/main_valid_runs.csv \
  --failure-diagnosis <analysis_dir>/failure_diagnosis.json
```

## 7. Reporting Rules

Main endpoint tables may report best@k, AUC-over-rounds, final score, time-to-best, cost, and wall time only for valid matched runs.

Mechanism tables should report:

- frontier adoption rate;
- invalid proposal rate;
- repeat failure rate;
- pivot latency;
- route entropy;
- time-to-best.

Supported claims:

- EGAB produces auditable evidence-to-policy artifacts.
- EGAB can change route trajectories under matched budgets.
- EGAB can improve search efficiency when valid-run curation supports it.

Unsupported claims:

- universal endpoint superiority;
- independent human validation from GPT-only review;
- causal endpoint superiority from unmatched seeds;
- causal endpoint superiority from exploratory component ablations.

Post-run diagnostics are heuristic and **does not prove endpoint causality**. EGAB **must not use current ablation endpoint results** to regenerate or reorder the same treatment `agent_brief.md`.

## 8. Minimal Delivery Checklist

Before sending results back, run `make check` or at least `egab self-test` from the EGAB repo, then confirm task-specific artifacts:

- `project_context.md` exists and matches the task.
- `task_context.json` records metric, budget, allowed edits, forbidden edits, and success rule.
- `memo_for_review.md` exists.
- `reviewed_memo_v2.md` exists and review type is stated as human review or proxy review.
- `policy_ir.json` validates.
- `agent_brief.md` exists and is mounted only in treatment.
- control/treatment use matched seeds and equal budget.
- `route_trajectory_summary.json` exists for route-level analysis.
- `valid_run_summary.json` and `excluded_runs_audit.csv` exist before paper-facing claims.
- `failure_diagnosis.json` is generated for failed, weak, or unstable comparisons.
