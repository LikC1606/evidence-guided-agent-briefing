# Evidence-Guided Agent Briefing

EGAB packages an evidence-guided briefing workflow for research-agent ablation experiments. It turns retrieved scholarly/non-paper evidence plus reviewed memo content into auditable downstream artifacts such as `agent_brief.md`, `policy_ir.json`, and arm-isolated mount bundles.

Use EGAB when you need to compare no-brief, prose-brief, and verified-policy-brief conditions under matched seeds and equal budgets. Do not use it as endpoint proof by itself; endpoint claims still require matched downstream metrics.

## 1. Quickstart

Install in editable mode and run the offline self-test:

```bash
python -m pip install -e .
egab --version
egab doctor
egab self-test
egab benchmarks --output-dir artifacts/research-agent-benchmarks
egab benchmark-matrix --benchmark MLAgentBench --task "<task>" --seed 1 --seed 2 --budget "100 rounds" --output-dir artifacts/mlagentbench-matrix --overwrite
egab benchmark-mounts --matrix artifacts/mlagentbench-matrix/benchmark_run_matrix.json --task-root <task_root> --output-dir artifacts/mlagentbench-mounts --overwrite
egab patch-mlagentbench --repo-root /path/to/MLAgentBench
egab benchmark-launch --matrix artifacts/mlagentbench-mounts/benchmark_run_matrix_with_mounts.json --preset mlagentbench --repo-root /path/to/MLAgentBench --output-dir artifacts/mlagentbench-launch --overwrite
egab mlagentbench-trace-audit --matrix artifacts/mlagentbench-launch/benchmark_launch_plan.json --output-dir artifacts/mlagentbench-trace-audit --overwrite
```

If `egab doctor` reports a stale `installed_project_root` or `console_root_match=false`, rerun `python -m pip install -e .` from this repository root.

## 2. Minimal Example

Validate the bundled synthetic example:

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

Regenerate the task gate and arm artifacts:

```bash
python ../../egab.py pipeline-gate task --overwrite
```

This writes `agent_brief.md`, `policy_ir.json`, `arm_artifacts/artifact_hashes.csv`, `pipeline_gate_report.json`, and `pipeline_gate_report.md`.

## 3. Paper-Facing Experiment Workflow

Recommended command chain:

```bash
egab protocol <task_root> --benchmark "<benchmark>" --metric "<primary metric>" --overwrite
egab protocol <task_root> --benchmark "<benchmark>" --metric "<primary metric>" --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY --overwrite
egab benchmarks --output-dir <analysis_dir>/research_agent_benchmarks
egab benchmark-matrix --benchmark "<benchmark>" --task "<task>" --seed 1 --seed 2 --budget "<budget>" --output-dir <analysis_dir>/run_matrix --overwrite
egab benchmark-mounts --matrix <analysis_dir>/run_matrix/benchmark_run_matrix.json --task-root <task_root> --output-dir <analysis_dir>/mounts --overwrite
egab patch-mlagentbench --repo-root /path/to/MLAgentBench
egab benchmark-launch --matrix <analysis_dir>/mounts/benchmark_run_matrix_with_mounts.json --preset mlagentbench --repo-root /path/to/MLAgentBench --output-dir <analysis_dir>/launch --overwrite
egab mlagentbench-trace-audit --matrix <analysis_dir>/launch/benchmark_launch_plan.json --output-dir <analysis_dir>/trace_audit --overwrite
egab arm-artifacts <task_root> --overwrite
egab pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab batch-gate <tasks_root> --output-dir <report_dir> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY
egab process-metrics <route_summary.json> --output-dir <analysis_dir>/process_metrics
egab endpoint-metrics <valid_runs.csv> --output-dir <analysis_dir>/endpoint_metrics
egab compare <metrics_by_arm.json> --control-arm NO_BRIEF --treatment-arm VERIFIED_POLICY_BRIEF --output-dir <analysis_dir>/comparison
egab diagnose --pipeline-gate-report <task_root>/pipeline_gate_report.json --route-summary <route_trajectory_summary.json> --policy-ir <task_root>/policy_ir.json --output <analysis_dir>/repair_plan.json
egab report --protocol <task_root>/experiment_protocol.json --valid-run-summary <valid_run_summary.json> --process-metrics <process_metrics_by_arm.json> --endpoint-metrics <endpoint_metrics_by_arm.json> --endpoint-comparison <matched_arm_comparison.json> --output-dir <analysis_dir>/report
```

Primary arms:

- `NO_BRIEF`: downstream agent receives no EGAB artifacts.
- `FREE_TEXT_BRIEF`: downstream agent receives prose evidence only.
- `VERIFIED_POLICY_BRIEF`: downstream agent receives `agent_brief.md` plus `policy_ir.json`.

Optional diagnostic arms can be recorded in the protocol and generated by `pipeline-gate` with the same `--diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY` value. Use them to test whether observed effects come from task-relevant evidence and policy compilation rather than generic verbosity or retrieval alone.

`arm_artifacts/artifact_hashes.csv` provides `expected_artifact_hash` values for valid-run curation. Copy these values into the integrated run summary and record each run's actual `mounted_artifact_hash`.

## 4. What EGAB Checks

- Retrieval quality: source diversity, implementation coverage, negative evidence, task relevance, and provider-error absence.
- Brief quality: task objective, route priority, an explicit first route item, actionable step and required primary-route supporting evidence IDs under that first route item, allowed edit surface and forbidden-edit guard under the first route item, budget/resource guard under the first route item, context fit under the first route item, metric/success guard under the first route item, scope guard that tests one reversible mechanism and forbids combining unrelated mechanisms, policy-anchored pivot rule under the first route item, failure-anchored risk control under the first route item, and policy-anchored claim boundary under the first route item, evidence traceability, and round policy.
- Policy verification: `policy_ir.json` schema, evidence references, route taxonomy, and claim-boundary constraints.
- Arm isolation: `NO_BRIEF` contamination, evidence-pool fingerprint equality, mount manifests, and artifact hashes.
- Run curation: matched arms, valid status, policy verification, artifact contract, and endpoint aggregation inputs.
- Repair planning: `egab diagnose ... --output repair_plan.json` maps failed pipeline gates, retrieval mismatch, weak route compilation, non-actionable or ignored briefs, invalid proposals, endpoint variance, post-hoc contamination, and valid-run curation risk into leak-safe repair actions for future artifacts.

## 5. Documentation Map

- Fast collaborator path: [docs/quickstart.md](./docs/quickstart.md)
- Operational handoff: [docs/collaborator-handoff.md](./docs/collaborator-handoff.md)
- Evidence-to-policy method: [docs/evidence-to-policy-compiler.md](./docs/evidence-to-policy-compiler.md)
- Research upgrade roadmap: [docs/evidence-to-policy-compiler-roadmap.md](./docs/evidence-to-policy-compiler-roadmap.md)
- Research-agent benchmark plan: [docs/research-agent-benchmark-plan.md](./docs/research-agent-benchmark-plan.md)
- Policy IR semantics: [docs/policy-ir-semantics.md](./docs/policy-ir-semantics.md)
- Mechanism metrics and ablations: [docs/mechanism-metrics-and-ablation-protocol.md](./docs/mechanism-metrics-and-ablation-protocol.md)
- CLI reference: [docs/cli-reference.md](./docs/cli-reference.md)
- Design influences: [docs/design-influences.md](./docs/design-influences.md)
- Frontend integration: [docs/frontend-integration.md](./docs/frontend-integration.md)
- Ablation workflow: [docs/ablation-workflow.md](./docs/ablation-workflow.md)
- Project notes: [docs/project-notes.md](./docs/project-notes.md)
- Change scope audit: [docs/change-scope-audit.md](./docs/change-scope-audit.md)
- Release notes: [RELEASE_NOTES.md](./RELEASE_NOTES.md)
- Staging plan: [STAGING_PLAN.md](./STAGING_PLAN.md)
- AI execution rules: [SKILL.md](./SKILL.md)
- Internal routing: [references/internal-routing.md](./references/internal-routing.md)
- Workflow reference: [references/workflow.md](./references/workflow.md)

## 6. Claim Boundary

Supported claims:

- EGAB improves experiment auditability, artifact isolation, valid-run curation, and reproducibility.
- EGAB separates workflow/process evidence from endpoint evidence.

Unsupported without downstream matched results:

- Endpoint superiority.
- Benchmark score improvement.
- Human validation when only proxy model review was used.

Use “proxy review” or “model-assisted review” unless an independent human reviewer actually edited or scored the artifacts.

## 7. CLI Reference

Common commands are shown above for quickstart and paper-facing experiments. Longer command examples for dataset planning, internal traces, retrieval/brief gates, batch gates, DeepScientist-oriented bootstrap, and manual literature bootstrap are in [docs/cli-reference.md](./docs/cli-reference.md).

Developer shortcuts:

```bash
make doctor
make self-test
make check
make release-check
python scripts/check_wheel_build.py
python scripts/check_wheel_install.py
```

Use `make release-check` as the local acceptance gate before sharing the project. It runs self-test, pytest, documentation links, repository manifest, safety checks, wheel packaging, wheel install smoke checks, and release-cleanliness review. `python scripts/check_wheel_build.py` is the focused wheel packaging check; it should return `status: ok` with `missing_required_suffixes: []`. `python scripts/check_wheel_install.py` verifies the built wheel installs into a clean virtual environment and can run `egab --version`, `egab doctor`, and `egab self-test`.

If you need collaborator-facing instructions, start with [docs/quickstart.md](./docs/quickstart.md) and [docs/collaborator-handoff.md](./docs/collaborator-handoff.md).

## 8. 设计来源和外部工具边界

EGAB 借鉴了 paper-search style 多轮检索、DeepScientist artifact-first workflow、STORM topic exploration、GeAR multi-hop retrieval、PaperVizAgent figure handoff、Beaver/Zotero local-library retrieval、academic MCP source adapters，以及 MinerU / Docling document parsing。

这些系统只作为设计来源和可选集成边界；EGAB 的核心 contract 仍然是：检索证据 → reviewed memo → `agent_brief.md` / `policy_ir.json` → arm-isolated downstream execution。详细说明见 [docs/design-influences.md](./docs/design-influences.md)。

## 9. Project Notes

Historical evolution, current value, future extensions, and repository-structure notes are kept in [docs/project-notes.md](./docs/project-notes.md). For the current authoritative path inventory, use [docs/repository-map.md](./docs/repository-map.md).

## 10. 前端集成和消融工作流

前端状态投影、静态预览、TypeScript client、HTTP bridge 和 action runner 的细节见 [docs/frontend-integration.md](./docs/frontend-integration.md)。

旧版 `no_literature` / `with_literature` A/B 脚手架和当前三臂论文实验 contract 的关系见 [docs/ablation-workflow.md](./docs/ablation-workflow.md)。当前 paper-facing 实验优先使用 `NO_BRIEF`、`FREE_TEXT_BRIEF`、`VERIFIED_POLICY_BRIEF` 三臂结构。

## License and Citation

This project is released under the Apache-2.0 license. See [LICENSE](./LICENSE).

If you use EGAB in research, cite the repository metadata in [CITATION.cff](./CITATION.cff).
