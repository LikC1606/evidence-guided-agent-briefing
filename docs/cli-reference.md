# EGAB CLI Reference

This document collects the longer command examples that are intentionally kept out of the README.

## Main Entry Points

Use either the console script or the repository dispatcher:

```bash
egab doctor
python egab.py doctor
```

Common commands:

```bash
python egab.py doctor
python egab.py init literature/task-bootstrap/demo-task \
  --objective "Improve a benchmark under a fixed budget." \
  --decision "Choose evidence-grounded route priors."
python egab.py validate --policy-ir <task_root>/policy_ir.json
python egab.py benchmarks --output-dir artifacts/research-agent-benchmarks
python egab.py benchmark-matrix --benchmark MLAgentBench --task "<task>" --seed 1 --seed 2 --budget "100 rounds" --output-dir artifacts/mlagentbench-matrix --overwrite
python egab.py benchmark-mounts --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json --task-root <task_root> --output-dir artifacts/mlagentbench-mounts --overwrite
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench
python egab.py benchmark-launch --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json --preset mlagentbench --repo-root /path/to/MLAgentBench --output-dir artifacts/mlagentbench-launch --overwrite
python egab.py mlagentbench-trace-audit --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json --output-dir artifacts/mlagentbench-trace-audit --overwrite
python egab.py datasets --output-dir artifacts/dataset-suite
python egab.py traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
python egab.py trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
python egab.py trace-replay --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-replay
python egab.py retrieval-quality <task_root>
python egab.py brief-quality <task_root>
python egab.py pipeline-gate <task_root> --overwrite
python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py protocol <task_root> --benchmark "<benchmark/protocol>" --seeds 1,2,3 --budget "100 rounds"
python egab.py protocol <task_root> --benchmark "<benchmark/protocol>" --seeds 1,2,3 --budget "100 rounds" --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py arm-artifacts <task_root> --overwrite
python egab.py arm-artifacts <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py artifact-contract <task_root>
python egab.py process-metrics <route_summary.json> --output-dir <analysis_dir>/process_metrics
python egab.py endpoint-metrics <valid_runs.csv> --output-dir <analysis_dir>/endpoint_metrics
python egab.py target-metrics --valid-run-csv <valid_runs.csv> --output-dir <analysis_dir>/target_metrics --target-threshold <threshold> --score-direction <min|max>
python egab.py compare <metrics_by_arm.json> --control-arm NO_BRIEF --treatment-arm VERIFIED_POLICY_BRIEF --output-dir <analysis_dir>/comparison
python egab.py diagnose --route-summary <route_trajectory_summary.json> --policy-ir <task_root>/policy_ir.json --output <analysis_dir>/repair_plan.json
python egab.py report --protocol <task_root>/experiment_protocol.json --valid-run-summary <valid_run_summary.json> --process-metrics <process_metrics_by_arm.json> --endpoint-metrics <endpoint_metrics_by_arm.json> --endpoint-comparison <matched_arm_comparison.json> --output-dir <analysis_dir>/report
python egab.py safety
python egab.py self-test
```

Developer shortcuts:

```bash
make doctor
make self-test
make check
make release-check
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
```

Use `make release-check` as the local acceptance gate before sharing or publishing the project. It runs the normal development checks, `wheel-check`, `wheel-install-check`, and release cleanliness review. The focused wheel build check should report `status: ok` and `missing_required_suffixes: []`; the focused wheel install check should report `status: ok` after installing the wheel into a clean virtual environment and running the installed `egab` CLI.

`scripts/public_clone_mirror.sh` is available for public GitHub clone failures only; do not use it for private repositories.

## Task-Local EGAB-Lite Predictive Prior

Inspect the current paper entrypoint and historical compatibility commands:

```bash
python egab.py task-prior --help
python egab.py task-prior-v9 --help
python egab.py task-prior-v12 --help
python egab.py prior-admission-v12 --help
python egab.py prior-finalize-v12 --help
python egab.py predictive-prior-v13 --help
python egab.py predictive-prior-lite --help
python egab.py egab-lite-cohort --help
python egab.py egab-lite-source-audit --help
python egab.py egab-lite-admit --help
python egab.py egab-lite-collect --help
python egab.py egab-lite-analyze --help
python egab.py egab-lite-canary --help
python egab.py task-prior-freeze --help
python egab.py task-prior-arms --help
python egab.py egab-lite-arms --help
python egab.py task-prior-mount-deepscientist --help
python egab.py task-prior-mount-autoresearch --help
```

First freeze a source package containing `evidence.json`, `evidence_store.json`,
and hashed source artifacts. For a confirmatory prior, run `task-prior` with
`--require-complete-retrieval`; this rejects provider/query gaps and source
selection without one explicit retain/reject reason per screened candidate.
Then compile a reviewed exhaustive curation table:

```bash
python egab.py egab-lite-cohort \
  --package artifacts/frozen-evidence \
  --curation artifacts/reference_curation.json \
  --output artifacts/reference-cohort
```

The bridge binds every included case to evidence, exact public context, a source
cluster, and a source family. It emits the matched cases, conditioned prior,
task-conditioning audit, and source-independence audit. Unknown support is never
counted as false. Then run:

```bash
python egab.py predictive-prior-lite \
  --package artifacts/frozen-evidence \
  --cohort artifacts/reference-cohort \
  --output artifacts/egab-lite-task
```

EGAB-Lite validates the task-conditioning audit and its hash bindings instead of
recompiling an unconditioned prior. It counts one Bernoulli observation per
matched independent source cluster, computes `Beta(1,1)` posterior summaries,
and writes leave-one-cluster-out calibration metrics. Finalization generates the
three direct-probability main arms only when task conditioning is admitted and
aggregate LOO Brier score and log loss both improve on the uniform prior. A
separate source-independence audit must still establish at least five genuinely
independent external source families; sibling tasks produced by one benchmark
generator do not satisfy that requirement.

Before a positive-efficacy campaign, compile the source-independence audit:

```bash
python egab.py egab-lite-source-audit \
  --reference-cases artifacts/reference_class_cases.json \
  --source-family-manifest artifacts/source_family_manifest.json \
  --output artifacts/source_independence_audit.json
```

The source-family manifest assigns each counted `source_id` and
`source_cluster_id` to a higher-level `source_family_id`, marks whether it is
external and task-relevant, and lists target source IDs. Positive efficacy
requires at least five families and a one-to-one mapping from statistical
clusters to families. This prevents papers, modules, or tasks from one generator
from being counted as independent evidence.

Then combine the treatment-blind frozen audits:

```bash
python egab.py egab-lite-admit \
  --finalization artifacts/finalized/FINALIZATION_DECISION.json \
  --source-audit artifacts/source_independence_audit.json \
  --native-screen artifacts/native_screen.json \
  --output artifacts/TASK_ADMISSION.json
```

The gate requires a valid round-1 Native startup window and never supplies a
candidate set. A post-registration `--open-action-audit` is accepted only as a
mechanism diagnostic; it cannot admit or reject the task because selecting on a
Literature-versus-Uniform action change would select on treatment response.
V13, V12, V9, `PERMUTED_PRIOR`, and the generic modes remain historical
reproduction surfaces.
The source audit's `reference_cases_sha256` must exactly match the hash recorded
by finalization; matching only `task_id` is insufficient.

Future prior-arm proposals use `egab.evidence_use_trace.v7`. The executor independently approximates the posterior-best action in the same open hypothesis space under the supplied prior and under the matched all-`p = 0.5` counterfactual. The neutral optimum may use the same property or be identical to the selected action; `changed_argmax` requires a strict ordering reversal. Legacy v5 and v6 traces remain readable for frozen-run audits.

The downstream runner library accepts EGAB-Lite manifests directly. It is an
imported execution API rather than a generic protocol CLI:

```bash
python -c "from scripts.run_fixed_prior_campaign import run_fixed_cell; help(run_fixed_cell)"
```

Use `3 arms x 3 replicates x 1 round` for the plumbing canary. For experiment results, run:

```bash
python egab.py egab-lite-canary \
  --arms artifacts/egab-lite-task/arms \
  --task-admission artifacts/TASK_ADMISSION.json \
  --framework deepscientist \
  --randomization-seed 20260731 \
  --output artifacts/egab-lite-task/CANARY_PROTOCOL.json
```

The canary audits treatment separation, requires a hash-bound admitted task,
and creates independent-call development cells with two calls and no conditional
repair. It records task and startup-seed identity, but still requires workspace,
metric, evaluator, and runtime bindings and does not execute cells. It cannot
support an efficacy claim. Analyze completed counted experiment rows with:

```bash
python egab.py egab-lite-collect \
  --campaign-root artifacts/campaign \
  --metric-key score \
  --output artifacts/results.json

python egab.py egab-lite-analyze \
  --input artifacts/results.json \
  --metric-field score \
  --metric-direction increase \
  --round-field round \
  --output artifacts/analysis.json
```

The analyzer treats calls as independent, adjusts for randomized replicate
blocks, bootstraps blocks, and reports an independent-arm sensitivity contrast.
By default it rejects missing or unequal realized call counts and any cell that
used a conditional repair call. `--diagnostic-allow-budget-variation` is for
non-confirmatory diagnosis only.

## Historical Policy Experiment Chain

Use three arms: `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`.

1. Run `egab protocol` to freeze matched factors, claim boundaries, and `evidence_pool_control`.
2. Run `egab pipeline-gate --overwrite` to compile the brief, refresh arm artifacts, verify manifests, and score brief quality.
3. If only isolated inputs need refreshing, run `egab arm-artifacts`.
4. For stronger diagnostics, pass the same `--diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY` value to `egab protocol`, `egab pipeline-gate`, and `egab batch-gate`.
5. Run `egab artifact-contract <task_root>` before downstream execution to catch arm exposure errors.
6. Use `arm_artifacts/artifact_hashes.csv` to copy `expected_artifact_hash` values into downstream run summaries.
7. Run `egab process-metrics`, `egab endpoint-metrics`, and `egab target-metrics` separately after valid-run curation.
8. Run `egab compare` for matched-seed comparison.
9. Run `egab diagnose ... --output repair_plan.json` when the verified-policy arm underperforms or route behavior looks weak; use its leak-safe `repair_actions` only for future artifacts or pre-registered reruns.
10. Run `egab report` to generate `experiment_report.json` and `experiment_report.md`, including any protocol-recorded diagnostic arms and diagnostic comparisons.

Full collaborator path: `docs/quickstart.md`.

## Dataset Suite

Plan public datasets and transfer tasks:

```bash
python egab.py datasets --output-dir artifacts/dataset-suite
```

This writes `dataset_suite.json` and `dataset_suite.md` for planning internal EGAB traces, QASPER, SciTLDR, LitQA2, AutoResearchBench, AutoSDT-5K, and AutoSOTA transfer tasks. It supports project enhancement, regression testing, and downstream evaluation; it is not the paper-writing entry point.

## Research-Agent Benchmark Suite

Plan external research-agent benchmarks and paper-facing arms:

```bash
python egab.py benchmarks --output-dir artifacts/research-agent-benchmarks
```

This writes `research_agent_benchmarks.json` and `research_agent_benchmarks.md` with recommended external benchmark order, minimum arms (`NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`), diagnostic arms (`SEARCH_ONLY`, `IRRELEVANT_BRIEF`), endpoint surfaces, EGAB mechanism metrics, and validity controls. Use it before launching MLAgentBench, MLE-bench, or ScienceAgentBench runs.

## Benchmark Run Matrix

Create matched arm/seed workspaces before launching an external benchmark:

```bash
python egab.py benchmark-matrix \
  --benchmark MLAgentBench \
  --task "<task>" \
  --seed 11 \
  --seed 13 \
  --budget "100 rounds" \
  --model-backend "gpt-5.4" \
  --output-dir artifacts/mlagentbench-matrix \
  --overwrite
```

This writes `benchmark_run_matrix.json`, `benchmark_run_matrix.csv`, `benchmark_run_matrix.md`, and one `run_manifest.json` per arm/seed workspace. The generated matrix records matched factors and arm-specific `must_mount` / `must_not_mount` contracts for clean downstream execution.

## Benchmark Arm Mounts

Copy generated EGAB arm artifacts into per-run mount directories:

```bash
python egab.py benchmark-mounts \
  --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json \
  --task-root <task_root> \
  --output-dir artifacts/mlagentbench-mounts \
  --overwrite
```

This writes `benchmark_run_matrix_with_mounts.json`, `benchmark_arm_mounts.json`, and `benchmark_arm_mounts.md`. `NO_BRIEF` gets an empty mount contract; `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF`, `SEARCH_ONLY`, and `IRRELEVANT_BRIEF` receive only the files declared by their `mount_manifest.json`.

## MLAgentBench Patch

Patch or verify a local MLAgentBench checkout before running the launch plan:

```bash
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench
python egab.py patch-mlagentbench --repo-root /path/to/MLAgentBench --check-only
```

This command makes the MLAgentBench runner reproducibly compatible with EGAB by adding `--egab-mount-dir`, copying mounted arm artifacts into the agent workspace, forcing the first non-empty-arm action to read the primary brief file, making `LangChainAgent` optional, and adapting OpenAI calls to the Codex-compatible `responses` or chat API configuration. It writes only JSON status to stdout and does not print API keys.

## Benchmark Launch Plan

Convert a run matrix into a JSON and shell launch plan:

```bash
python egab.py benchmark-launch \
  --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json \
  --preset mlagentbench \
  --repo-root /path/to/MLAgentBench \
  --python "$(which python)" \
  --device 0 \
  --agent-type ResearchAgent \
  --agent-max-steps 50 \
  --llm-name gpt-4-0125-preview \
  --fast-llm-name gpt-3.5-turbo \
  --output-dir artifacts/mlagentbench-launch \
  --overwrite
```

The `mlagentbench` preset writes commands of the form `python -u -m MLAgentBench.runner ...` with per-run `--log-dir`, `--work-dir`, optional `--egab-mount-dir`, and `mlagentbench_runner.log` paths rooted in each EGAB workspace. The MLAgentBench runner must support the EGAB mount patch: copy files from `--egab-mount-dir` into the task workspace and append a brief-read hint to the research problem for non-empty mounted arms. For custom benchmarks, provide `--command-template`; it may use `{benchmark}`, `{task}`, `{seed}`, `{arm}`, `{workspace}`, `{budget}`, `{model_backend}`, `{agent}`, `{run_id}`, `{egab_mount_arg}`, and shell-quoted variants such as `{workspace_sh}` and `{task_sh}`. This writes `benchmark_launch_plan.json`, `benchmark_launch_plan.sh`, and `benchmark_launch_plan.md`; inspect the shell file before execution.

## MLAgentBench Trace Audit

After MLAgentBench runs finish, extract process metrics from the saved traces:

```bash
python egab.py mlagentbench-trace-audit \
  --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json \
  --output-dir artifacts/mlagentbench-trace-audit \
  --overwrite
```

This writes `mlagentbench_trace_audit.json`, `.csv`, and `.md`. It checks whether non-empty EGAB arms read their primary mounted brief as the first action, whether `policy_ir.json` was read, whether `NO_BRIEF` traces reference EGAB artifacts, and how many error-like observations appear. These are process metrics, not endpoint metrics.

## Internal Traces

Extract internal traces:

```bash
python egab.py traces --source-root /path/to/egab-runs --output-dir artifacts/internal-traces
```

The command scans task directories containing reviewed memo, agent brief, and evidence registry artifacts. It writes `internal_traces.jsonl` and `internal_traces_manifest.json`.

Run the trace quality gate:

```bash
python egab.py trace-quality --traces-jsonl artifacts/internal-traces/internal_traces.jsonl --output-dir artifacts/trace-quality
```

The quality gate checks reviewed memo presence, agent brief presence, evidence ID retention, and claim-boundary transfer. Outputs include `trace_quality_report.json`, `trace_quality_report.md`, `trace_failure_report.json`, and `trace_failure_report.md`.

Replay the current compiler on extracted traces:

```bash
python egab.py trace-replay \
  --traces-jsonl artifacts/internal-traces/internal_traces.jsonl \
  --output-dir artifacts/trace-replay
```

This writes `replayed_internal_traces.jsonl`, `compiler_replay_report.json`, and `compiler_replay_report.md` without mutating the original trace directories.

## Retrieval, Brief, Pipeline, and Batch Gates

Run retrieval and brief gates:

```bash
python egab.py retrieval-quality <task_root>
python egab.py brief-quality <task_root>
```

`retrieval-quality` checks good rounds, multi-source coverage, implementation coverage, negative/failure evidence, task relevance, and provider-error absence.

`brief-quality` checks policy reference, task objective, route priority, explicit first route item presence, an actionable step plus required primary-route supporting evidence IDs under the first route item, allowed edit surface and forbidden-edit guard under the first route item, budget/resource guard under the first route item, context fit under the first route item, metric/success guard under the first route item, scope guard that tests one reversible mechanism and forbids combining unrelated mechanisms, policy-anchored pivot rule under the first route item, failure-anchored risk control under the first route item, and policy-anchored claim boundary under the first route item, evidence traceability, and round policy. Mandatory checks include policy reference, evidence traceability, global claim boundary, first route item presence, actionable route step under the first route item, route evidence link, route claim boundary, route scope guard, route context fit when benchmark or task regime are declared, route edit-surface link when allowed edits are declared, route forbidden-surface guard when forbidden edits are declared, route budget guard when budget/resource limits are declared, route metric guard when metric/success rules are declared, route pivot rule when policy pivot rules are declared, and route risk control when known failure modes are declared. The output includes `first_route_contract_complete` and `first_route_contract` with first-route-local checks, required evidence IDs, required pivot rules, required claim boundaries, cited evidence IDs, and missing checks for reviewer-facing auditability.

## Post-Run Diagnosis and Repair Actions

Build a leak-safe repair plan after downstream runs complete:

```bash
python egab.py diagnose \
  --policy-ir <task_root>/policy_ir.json \
  --rejected-sources <task_root>/rejected_sources.json \
  --pipeline-gate-report <task_root>/pipeline_gate_report.json \
  --route-summary <analysis_dir>/route_trajectory_summary.json \
  --valid-run-summary <analysis_dir>/valid_run_summary.json \
  --local-feedback <analysis_dir>/local_feedback.json \
  --output <analysis_dir>/repair_plan.json
```

The output includes `failures` and deterministic `repair_actions`. Passing `--pipeline-gate-report` lets the repair loop consume pre-run gate failures such as missing `first_route_item_present`, `actionable_route_step`, `route_evidence_link`, `route_claim_boundary`, `route_context_fit`, `route_scope_guard`, `route_edit_surface_link`, `route_forbidden_surface_guard`, `route_budget_guard`, `route_metric_guard`, `route_pivot_rule`, or `route_risk_control`. Repair actions are explicitly bounded to future EGAB artifacts or pre-registered reruns; they must not be used to recompile treatment artifacts for runs that already contributed to the current ablation.

Run the full single-task gate:

```bash
python egab.py pipeline-gate <task_root> --overwrite
python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
```

This runs retrieval quality, `compile_reviewed_memo_to_brief.py`, arm-artifact generation, policy verification, and brief quality. With `--diagnostic-arms`, it also generates and verifies diagnostic-only arm artifacts and adds a Diagnostic Arm Audit section. It writes `pipeline_gate_report.json` and `pipeline_gate_report.md`; the Markdown report includes a First Route Contract Audit section with contract completion status, first-route source, required evidence IDs, required pivot rules, required claim boundaries, cited evidence IDs, and missing first-route-local checks.

Run a batch gate:

```bash
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite
python egab.py batch-gate <tasks_root> --output-dir <report_dir> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
python egab.py batch-gate --print-config-example
python egab.py batch-gate --init-repair-templates configs/my_repair_templates.json
python egab.py batch-gate --validate-repair-templates configs/my_repair_templates.json
python egab.py batch-gate <tasks_root> --min-repair-template-coverage 1.0
```

`batch-gate` discovers task roots, runs `pipeline-gate`, writes JSON/Markdown/JSONL/CSV reports, and creates `repair_plan.md`. With `--diagnostic-arms`, it forwards the same diagnostic-arm request to every task and summarizes diagnostic-arm verification in JSON, CSV, and Markdown. Rows include priority, repair cost, failed-step score, missing checks, repair action, and first-route contract summary fields (`first_route_contract_source`, `first_route_contract_complete`, required evidence IDs, and missing first-route checks). Repair template schema details are in `docs/repair-template-schema.md`.

## Minimal Example

Run the bundled synthetic example:

```bash
cd examples/minimal
python ../../egab.py validate \
  --policy-ir task/policy_ir.json \
  --route-summary expected/route_trajectory_summary.json \
  --valid-run-summary expected/valid_run_summary.json \
  --valid-run-csv expected/main_valid_runs.csv \
  --failure-diagnosis expected/failure_diagnosis.json
```

Full example details: `examples/minimal/README.md`.

## DeepScientist-Oriented Literature Bootstrap

Start a new literature quest:

```bash
scripts/start_deepscientist_literature_quest.py \
  --quest-root <quest_root> \
  --objective "<one-sentence task objective>" \
  --decision "<decision this literature build should support>" \
  --profile auto \
  --register
```

Run the default briefing pipeline:

```bash
scripts/run_default_briefing_pipeline.py <task_root> \
  --project-root <project_root> \
  --provider full \
  --rounds 6 \
  --per-query 8 \
  --overwrite
```

The default pipeline reads project context, generates retrieval questions, runs multi-source retrieval, repairs low-quality queries, collects non-paper sources, drafts evidence cards, and records `pipeline_status.json`. It generates final `agent_brief.md` only when `literature_status.md` is marked reviewed or when `--allow-unreviewed-brief` is explicit.

## Manual Literature Bootstrap

Typical manual sequence:

1. Define the one-sentence task objective and research decision.
2. Run `scripts/init_task_bootstrap.sh <task_slug>`.
3. Run `scripts/extract_project_context.py <task_root> --project-root <project_root> --overwrite`.
4. Run `scripts/compile_project_context_to_storm.py <task_root> --overwrite`.
5. Run `scripts/compile_storm_to_search_plan.py <task_root> --overwrite`.
6. If MCP sources are configured, run `scripts/generate_mcp_source_plan.py <task_root> --overwrite`.
7. If a Zotero/Beaver local library is available, run `scripts/generate_beaver_query_plan.py <task_root> --overwrite`.
8. Run `scripts/run_search_plan.py <task_root> --provider full --repair-low-quality --overwrite-log`.
9. Run `scripts/collect_nonpaper_sources.py <task_root> --overwrite`.
10. Run `scripts/draft_evidence_cards_from_retrieval.py <task_root> --overwrite`.
11. If retained papers have local full text, run `scripts/bootstrap_retained_paper.sh` or `scripts/run_mineru_parse.sh`.
12. Have a human or proxy model revise `memo_for_review.md` into `reviewed_memo_v2.md`.
13. Run `scripts/compile_reviewed_memo_to_brief.py <task_root> --overwrite`.
14. If legacy DeepScientist routing is required, run `scripts/compile_agent_context.py <task_root> --allow-unreviewed --overwrite` only with explicit approval.
15. Run `scripts/update_literature_status.py <task_root> --review-status reviewed --agent-context-status ready --agent-context-freshness fresh`.
16. If multi-hop evidence is needed, run `scripts/generate_gear_retrieval_plan.py <task_root> --overwrite`.
17. If figure handoff is needed, run `scripts/generate_papervizagent_handoff.py <task_root> --figure-id fig1 --task-type diagram --overwrite`.
18. If DeepScientist quest handoff is needed, run `scripts/export_deepscientist_bundle.py <task_root> --quest-root <quest_root> --register --overwrite`.

## Reading Order

If you are only reading the repository, start with:

- `README.md`
- `INSTALL.md`
- `SKILL.md`
- `docs/quickstart.md`
- `docs/collaborator-handoff.md`
- `references/internal-routing.md`
- `references/workflow.md`
