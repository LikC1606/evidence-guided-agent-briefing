# EGAB Quickstart

This is the shortest safe path for a collaborator to use Evidence-Guided Agent Briefing on a new research-agent task.

## 0. Optional Public Mirror Clone

If GitHub public downloads are unstable, use the mirror helper only for public repositories:

```bash
scripts/public_clone_mirror.sh --dry-run https://github.com/openai/codex.git /tmp/codex
scripts/public_clone_mirror.sh https://github.com/openai/codex.git /tmp/codex
```

Do not use mirrors for private repositories, authenticated URLs, tokens, or push/write operations. Private EGAB repository sync should use official GitHub or `gh api`.

## 1. Install and Check

Run from the EGAB repository root:

```bash
python -m pip install -e .
egab doctor
egab self-test
```

If `egab doctor` fails after moving or recloning the repository, reinstall with `python -m pip install -e .` from the current repo root. The `environment` block reports `installed_project_root` and `console_root_match` so stale editable installs are visible before downstream runs.

For development checks, use:

```bash
make check
```

## Current Paper Mainline: EGAB-Lite

For a new paper experiment, build a frozen evidence package, independently
curate source-clustered reference cases, condition them on public task context,
and finalize the three EGAB-Lite main arms:

```bash
egab task-prior \
  --task-contract path/to/task_contract.json \
  --output artifacts/frozen-evidence \
  --provider full \
  --require-complete-retrieval \
  --prior-mode latent-scientific-prior

egab egab-lite-cohort \
  --package artifacts/frozen-evidence \
  --curation artifacts/reference_curation.json \
  --output artifacts/reference-cohort

egab predictive-prior-lite \
  --package artifacts/frozen-evidence \
  --cohort artifacts/reference-cohort \
  --output artifacts/egab-lite-task

egab egab-lite-admit \
  --finalization artifacts/egab-lite-task/FINALIZATION_DECISION.json \
  --source-audit artifacts/reference-cohort/source_independence_audit.json \
  --native-screen artifacts/native_screen.json \
  --output artifacts/TASK_ADMISSION.json

egab egab-lite-canary \
  --arms artifacts/egab-lite-task/arms \
  --task-admission artifacts/TASK_ADMISSION.json \
  --framework deepscientist \
  --output artifacts/egab-lite-task/CANARY_PROTOCOL.json
```

The canary audits `NATIVE`, `EVIDENCE_ONLY`, and `LITERATURE_PRIOR`; it does not
run models or establish efficacy. See
[`egab-lite-paper-mainline.md`](egab-lite-paper-mainline.md) for the experiment
contract. The first command automates source search and freezing, but the
task-conditioned reference-case construction between acquisition and
finalization is still an explicit curation step; this is not yet a one-command
first-task EGAB-Lite pipeline. The route-policy briefing workflow below is retained for historical
reproduction and is not the EGAB-Lite treatment.

## Historical Policy-Briefing Workflow

If the goal is to improve the project with datasets before running expensive downstream ablations, generate the offline dataset suite plan:

```bash
egab datasets --output-dir artifacts/dataset-suite
```

Use `dataset_suite.json` and `dataset_suite.md` to decide which cheap retrieval, synthesis, and trace-regression gates should pass before using expensive AutoSOTA-style transfer tasks.

To turn existing EGAB run artifacts into a local regression dataset, run:

```bash
egab traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
```

This writes `internal_traces.jsonl` plus `internal_traces_manifest.json` for memo-to-brief and evidence-grounding regression tests.

Then run the first trace-quality gate:

```bash
egab trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
```

The gate checks reviewed-memo presence, brief presence, evidence-ID preservation, and claim-boundary preservation.
It also writes `trace_failure_report.json` and `trace_failure_report.md`, grouped by missing check, so weak traces can be used to improve the memo-to-brief compiler.

After changing the memo-to-brief compiler, replay the compiler on trace copies instead of mutating old runs:

```bash
egab trace-replay --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-replay
```

Use `compiler_replay_report.json` to check whether the current compiler improves strict trace-quality pass counts without rewriting the original experiment artifacts.

For a compiled task root, score whether the downstream-facing brief is executable enough:

```bash
egab retrieval-quality literature/task-bootstrap/demo-task
egab brief-quality literature/task-bootstrap/demo-task
```

`retrieval-quality` checks good rounds, multi-source coverage, implementation/non-paper coverage, negative/failure evidence, relevance, and provider errors. It also reports `repair_template_missing_checks`, using `configs/missing_check_registry.json`, so failed retrieval checks can be matched to repair guidance.
`brief-quality` checks policy linkage, task objective, route priority, explicit first route item presence, actionable route step and required primary-route supporting evidence IDs under the first route item, allowed edit surface and forbidden-edit guard under the first route item, budget/resource guard under the first route item, context fit under the first route item, metric/success guard under the first route item, scope guard that tests one reversible mechanism and forbids combining unrelated mechanisms, policy-anchored pivot rule under the first route item, failure-anchored risk control under the first route item, and policy-anchored claim boundary under the first route item, evidence traceability, and round policy. The JSON output includes `first_route_contract` plus `first_route_contract_complete` so reviewers and scripts can audit the first-route-local checks without reading the full brief. These are cheap pre-downstream gates, not endpoint evidence.

To run the full pre-downstream gate in one command:

```bash
egab protocol literature/task-bootstrap/demo-task \
  --experiment-name structure_vs_prose_demo \
  --objective "Test verified policy structure against prose evidence." \
  --seed 1 --seed 2 --seed 3 \
  --budget "100 rounds" \
  --task "Benchmark and split" \
  --metric "Primary score" \
  --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY \
  --overwrite
egab arm-artifacts literature/task-bootstrap/demo-task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab pipeline-gate literature/task-bootstrap/demo-task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab batch-gate literature/task-bootstrap --output-dir artifacts/batch-gate --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab batch-gate --print-config-example
egab batch-gate --init-repair-templates configs/my_repair_templates.json
egab batch-gate --validate-repair-templates configs/my_repair_templates.json
egab batch-gate literature/task-bootstrap --min-repair-template-coverage 1.0 --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

`egab protocol` freezes the matched three-arm `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` protocol before expensive runs, including an `evidence_pool_control` declaration that the prose and verified-policy arms use the same retained evidence pool. Passing `--diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY` to `egab protocol` records diagnostic-only arms and comparisons in `experiment_protocol.json`. `egab arm-artifacts` writes isolated mount artifacts for those arms under `arm_artifacts/`, including an empty-artifact declaration, a free-text evidence brief, verified-policy mount manifests with matching `evidence_fingerprint` values, per-arm `artifact_bundle_hash` values, and `artifact_hashes.csv` for downstream run logging. Passing the same diagnostic-arm flag additionally creates a task-irrelevant negative-control brief and a search-only evidence brief without memo review or policy compilation; both are verifier-checked to avoid policy leakage. `pipeline-gate --overwrite --diagnostic-arms ...` regenerates core and diagnostic arm artifacts after compiling `agent_brief.md` and `policy_ir.json`, then verifies the policy bundle and scores brief quality. It writes `pipeline_gate_report.json` and `pipeline_gate_report.md`, including Route Taxonomy Audit, Evidence Pool Audit, No-Brief Isolation Audit, Arm Manifest Schema Audit, and Diagnostic Arm Audit sections, and stops before compilation if retrieval quality fails.
`policy_ir.json` must include `route_taxonomy`. Use `mode=lm_static_pack` only when the task context or local artifacts explicitly match an LM/nanoGPT-style task; otherwise use `mode=dynamic_task_derived` so non-LM tasks are not evaluated with benchmark-specific route families.
`batch-gate` discovers multiple task roots and writes `batch_pipeline_gate_report.json`, `batch_pipeline_gate_report.md`, `batch_pipeline_gate_tasks.jsonl`, `batch_pipeline_gate_tasks.csv`, and `repair_plan.md` for collaborator-facing screening. With `--diagnostic-arms`, it forwards the diagnostic-arm request to every `pipeline-gate` run and reports diagnostic-arm status in JSON, CSV, and Markdown. Failed rows include priority, repair cost, failed-step score, missing checks, repair actions, route-taxonomy audit fields, evidence-pool audit fields, no-brief isolation fields, arm-manifest schema fields, first-route contract fields, and diagnostic-arm fields; the Markdown report includes Route Taxonomy Summary, Evidence Pool Summary, No-Brief Isolation Summary, Arm Manifest Schema Summary, First Route Contract Summary, and Diagnostic Arm Summary sections for multi-task screening. Route taxonomy mismatches are exported as `route_taxonomy_mismatch`; arm evidence fingerprint mismatches are exported as `evidence_pool_mismatch`; contaminated `NO_BRIEF` arms are exported as `no_brief_contamination`; malformed arm declarations or mount manifests are exported as `arm_manifest_schema`; all receive repair templates. `repair_plan.md` groups failed tasks by missing check, includes repair templates, and summarizes repair-template coverage over the failed checks in the current batch. The JSON report stores the same summary as `repair_template_coverage` for scripts and CI; `--min-repair-template-coverage <ratio>` fails the batch with `failed_step=repair_template_coverage` when coverage is too low. Run `--print-config-example` to inspect editable repair-template and registry examples. Edit `configs/repair_templates.json`, run `--init-repair-templates <json>`, or pass `--repair-templates <json>` to customize these templates; edit `configs/missing_check_registry.json` or pass `--missing-check-registry <json>` to customize the recommended-key registry. Schema details are in `docs/repair-template-schema.md`. Use `--validate-repair-templates <json>` before batch runs. Normal batch runs also precheck templates and stop before task execution with `failed_step=validate_repair_templates` if the file is invalid. Priorities are `P0` retrieval blocker, `P1` compile/policy blocker, `P2` brief-quality blocker, and `P3` passed. Use `--only-failed --min-priority P1` when exporting only actionable repair rows.
Single-task `pipeline-gate` Markdown also includes a First Route Contract Audit section with contract completion status, first-route source, required evidence IDs, required pivot rules, required claim boundaries, cited evidence IDs, and missing first-route-local checks.

## 2. Create a Clean Task Root

Use one clean EGAB artifact directory per task, seed group, or ablation condition:

```bash
egab init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors." \
  --benchmark "Benchmark and protocol name" \
  --metric "Primary metric and direction" \
  --budget "Round, token, time, or GPU budget"
```

Do not place hidden labels, evaluator internals, current control/treatment endpoint results, or stale winning routes into the task root.

## 3. Generate Evidence and Memo

Run the default briefing pipeline against the downstream project repository:

```bash
scripts/run_default_briefing_pipeline.py literature/task-bootstrap/demo-task \
  --project-root /path/to/downstream/project \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

Expected pre-review artifacts:

- `project_context.md`
- `task_context.json`
- `search_plan.md`
- `retrieval/raw_results.jsonl`
- `retrieval/retrieval_summary.json`
- `retrieval/nonpaper_sources/nonpaper_sources.json`
- `memo_for_review.md`

## 4. Review the Memo

Open `memo_for_review.md` and revise it before downstream use.

Allowed review modes:

- human review: a collaborator edits the memo directly;
- proxy review: a model proposes edits and the run is reported as GPT proxy review, not independent human validation.

The reviewed file should be saved as `reviewed_memo_v2.md`. Remove weak claims, irrelevant sources, unsupported route priorities, and any information that would leak current ablation results.

## 5. Compile the Agent Brief

After review, compile and verify the downstream-facing artifacts:

```bash
scripts/update_literature_status.py literature/task-bootstrap/demo-task \
  --review-status reviewed \
  --agent-context-status pending \
  --agent-context-freshness stale

scripts/compile_reviewed_memo_to_brief.py literature/task-bootstrap/demo-task --overwrite
egab verify literature/task-bootstrap/demo-task
egab retrieval-quality literature/task-bootstrap/demo-task
egab brief-quality literature/task-bootstrap/demo-task
egab pipeline-gate literature/task-bootstrap/demo-task --overwrite
```

`egab verify` is the CLI wrapper for `scripts/verify_policy_ir_artifacts.py`.

Expected post-review artifacts:

- `reviewed_memo_v2.md`
- `policy_ir.json`
- `agent_brief.md`
- `literature_status.md`

The downstream agent should read `agent_brief.md`. It should guide route priors and risk controls while leaving the agent free to optimize.

## 6. Run Matched Ablations

For treatment runs, mount or paste `agent_brief.md` before the downstream agent starts.

For control runs, do not expose `agent_brief.md`, `policy_ir.json`, searched evidence, memo files, or EGAB internal artifacts.

Before starting the downstream experiment, run a preflight isolation check:

```bash
egab preflight \
  --control /path/to/control-run-root \
  --treatment literature/task-bootstrap/demo-task \
  --output literature/task-bootstrap/demo-task/preflight_report.json
```

The preflight check fails if the control arm contains EGAB artifacts or if the treatment brief is not backed by a verified `policy_ir.json`. Keep `preflight_report.json` with the experiment logs so later valid-run curation can audit that the comparison was isolated before execution.

For paper-facing comparisons, use matched seeds and equal budget across control and treatment. If seeds, budget, model, evaluator, or edit surface differ, mark the result as exploratory.

Record for each run:

- run id;
- seed;
- arm: `NO_BRIEF`, `FREE_TEXT_BRIEF`, or `VERIFIED_POLICY_BRIEF`;
- model and backend;
- benchmark and metric;
- budget;
- allowed edit surface;
- mounted artifact path or hash; `agent_brief.md` / `policy_ir.json` are allowed only for `VERIFIED_POLICY_BRIEF`.

## 7. Audit Results Before Claims

After runs finish, audit route behavior and valid-run inclusion. The primary comparison is `FREE_TEXT_BRIEF` versus `VERIFIED_POLICY_BRIEF`; `NO_BRIEF` is retained for secondary context-only and total-intervention comparisons.

```bash
scripts/analyze_route_trajectory.py /path/to/control_run /path/to/treatment_run \
  --output-dir /path/to/analysis

scripts/aggregate_process_metrics.py \
  /path/to/analysis/route_trajectory_summary.json \
  --output-dir /path/to/analysis/process_metrics

scripts/curate_valid_runs.py \
  --input-csv /path/to/integrated_run_summary.csv \
  --output-dir /path/to/curation \
  --table-name main \
  --allowed-root run_root_name \
  --arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF \
  --claim-tier primary_matched \
  --policy-required-arms VERIFIED_POLICY_BRIEF \
  --preflight-report literature/task-bootstrap/demo-task/preflight_report.json \
  --require-arm-artifact-contract

scripts/aggregate_endpoint_metrics.py \
  --valid-run-csv /path/to/curation/main_valid_runs.csv \
  --output-dir /path/to/analysis/endpoint_metrics \
  --horizons 10,20,50,100 \
  --score-direction min

scripts/compare_matched_arms.py \
  /path/to/analysis/endpoint_metrics/endpoint_metrics_by_arm.json \
  --control-arm FREE_TEXT_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics best_at_10,auc_at_10,best_at_20,auc_at_20,best_at_50,auc_at_50,best_at_100,auc_at_100 \
  --output-dir /path/to/analysis/endpoint_comparison

scripts/compare_matched_arms.py \
  /path/to/analysis/route_trajectory_summary.json \
  --control-arm FREE_TEXT_BRIEF \
  --treatment-arm VERIFIED_POLICY_BRIEF \
  --metrics invalid_proposal_rate,repeat_failure_rate,route_entropy,time_to_best_round \
  --output-dir /path/to/analysis/process_comparison

scripts/generate_experiment_report.py \
  --protocol /path/to/experiment_protocol.json \
  --valid-run-summary /path/to/curation/valid_run_summary.json \
  --process-metrics /path/to/analysis/process_metrics/process_metrics_by_arm.json \
  --endpoint-metrics /path/to/analysis/endpoint_metrics/endpoint_metrics_by_arm.json \
  --endpoint-comparison /path/to/analysis/endpoint_comparison/matched_arm_comparison.json \
  --process-comparison /path/to/analysis/process_comparison/matched_arm_comparison.json \
  --output-dir /path/to/analysis/report
```

When `--require-arm-artifact-contract` is enabled, `curate_valid_runs.py` expects core and diagnostic arm rows to include `mounted_artifacts`, `expected_artifact_hash`, and `mounted_artifact_hash`; copy `expected_artifact_hash` and canonical `mounted_artifacts` from `arm_artifacts/artifact_hashes.csv`, then record the actual mounted hash in `mounted_artifact_hash` for each run. The curation step excludes rows where `NO_BRIEF` exposes EGAB artifacts, `FREE_TEXT_BRIEF` exposes policy artifacts, `VERIFIED_POLICY_BRIEF` lacks `agent_brief.md` or `policy_ir.json`, `IRRELEVANT_BRIEF` exposes task evidence/policy artifacts, `SEARCH_ONLY` exposes memo/policy artifacts, or the recorded artifact hash differs from the expected hash.

`aggregate_process_metrics.py` writes `process_metrics_by_arm.json`, `.csv`, and `.md`; use this arm-level table for process-control claims such as frontier adoption, invalid proposal rate, repeated failed routes, pivot latency, route entropy, and time-to-best. `aggregate_endpoint_metrics.py` writes `endpoint_metrics_by_arm.json`, `.csv`, and `.md` from curated valid runs only; use it for best@k and AUC@k endpoint tables. `compare_matched_arms.py` writes paired treatment-control deltas and bootstrap intervals for matched seeds; run it once for endpoint metrics and once for process metrics. `generate_experiment_report.py` writes a compact `experiment_report.json` and `experiment_report.md` that ties artifacts, claim boundaries, diagnostic arms, diagnostic comparisons, endpoint comparisons, process comparisons, and reproducibility checks together. Diagnostic comparisons are marked mechanism-only and must not be reported as endpoint-superiority claims. Paper-facing endpoint claims should be based on valid matched runs only. Report exclusions, failed runs, proxy review status, and whether the endpoint evidence supports the claim.
