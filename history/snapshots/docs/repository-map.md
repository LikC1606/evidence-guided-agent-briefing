# Repository Map

> 历史路径清单（2026-10-11）：以下“paper-facing”“next experiment”等描述属于旧计划，
> 不代表当前主线。当前研究状态见 [RESEARCH_STATUS.md](RESEARCH_STATUS.md)。

## Core skill

- `SKILL.md`: executable Codex skill instructions.
- `README.md`: project status and historical tool entrypoints.
- `docs/confirmatory-protocol-v1.md`: frozen three-arm estimand, metrics, power, and go/no-go boundary.
- `docs/contribution-upgrade.md`: paper-facing contribution framing and next high-impact experiment.
- `docs/venue-readiness-roadmap.md`: venue-facing claim, experiment, metric, and go/no-go roadmap.
- `docs/structure-vs-prose-theoretical-analysis.md`: pre-run causal viability and claim-boundary analysis for the three-arm structure-vs-prose experiment.
- `docs/no-gpu-paper-completion-plan.md`: GPU-ready paper package checklist for claim, protocol, artifacts, analysis, and reviewer defense.
- `docs/no-gpu-substantive-progress-package.md`: advisor-facing no-GPU progress packet with concrete outputs, next proxy-smoke work, and claim boundaries.
- `docs/no-gpu-proxy-readiness-report.md`: readiness report showing T1/T3 proxy artifact-contract pass status and placeholder brief-quality failures.
- `docs/brief-policy-quality-rubric.md`: no-GPU rubric for judging EGAB brief and policy artifact quality before endpoint runs.
- `docs/deepscientist-asset-status-and-smoke-plan.md`: local DeepScientist direct/proxy/unavailable asset status and smoke-run fill plan.
- `docs/gpu-run-budget-sheet.md`: pre-run GPU/API budget tiers, task-family launch priority, run-unit fields, and stop rules.
- `docs/failure-result-writing-templates.md`: conservative writing templates for mixed, censored, proxy-only, unavailable, or contaminated outcomes.
- `docs/reviewer-defense-and-gpu-handoff.md`: reviewer objection matrix and GPU launch/analysis handoff.
- `docs/quickstart.md`: one-page install-to-ablation collaborator workflow.
- `docs/collaborator-handoff.md`: shortest operational guide for collaborators.
- `examples/minimal/`: synthetic runnable example for CLI, schema, audit, curation, and diagnosis checks.
- `examples/activescibench-chem/`: frozen task-local card, source, structured-prior, prose-control, and manifest example.

## Executable utilities

- `egab.py`: small CLI dispatcher for common EGAB commands.
- `scripts/prior_protocol.py`: prior-card, source, manifest, prose, ledger, replay, and DRIY contracts.
- `scripts/render_prior_bundle.py`: deterministic structured `AGENTS.md` renderer.
- `scripts/render_free_text_prior.py`: evidence-equivalent prose renderer with visible-word audit.
- `scripts/audit_prior_workspace.py`: recursive pre-execution audit of the actual agent-visible arm workspace.
- `scripts/update_belief_ledger.py`: initialize, append, finalize, validate, and replay runtime belief state.
- `scripts/aggregate_information_efficiency.py`: validated first-half/full DRIY and matched-pair aggregation.
- `scripts/run_prior_protocol_pilot.py`: deterministic correct/wrong/prose/native/negative-control protocol fixture.
- `scripts/plan_prior_power.py`: paired sample-size, variance, heterogeneity, and correlation plan.
- `scripts/curate_prior_task_cohort.py`: outcome-field exclusion, independent screening, task-identity deduplication, and deterministic cohort coverage audit.
- `scripts/materialize_prior_vectorization_task.py`: safe materialization of a hardened MLAgentBench-derived NumPy task with separate agent/verifier surfaces, matched study resources, and frozen environment hashes.
- `scripts/smoke_prior_vectorization_study.py`: no-model, no-endpoint four-arm public-feedback, adaptive-runtime, hash-chain, and finalization smoke.
- `scripts/run_prior_vectorization_autoresearch.py`: frozen, order-balanced, round-major four-arm model search with isolated public checks, adaptive updates, failure accounting, resume transactions, and completion hashes.
- `docs/vectorization-autoresearch-infrastructure-pilots.md`: exclusion audit for provider-outage pilots and the resulting fail-stop contract correction.
- `assets/confirmatory_tasks/mlagentbench-vectorization/`: agent-visible baseline, standardized public feedback, verifier-only correctness/timing code, matched `prior_v1` study resources, config, and third-party notice.
- `scripts/materialize_prior_cifar10_task.py`: no-download CIFAR-10 source verification, label-independent partitioning, and label-isolated task materialization.
- `assets/confirmatory_tasks/mlagentbench-cifar10/`: editable training baseline, strict NPZ public/final parsers, frozen data contract, and third-party notice.
- `scripts/materialize_prior_yelp_task.py`: no-download, source-hashed Yelp Review Full subset materialization with label/text-independent selection and verifier-only final labels.
- `assets/confirmatory_tasks/yelp-review-full/`: CPU baseline, public calibration checker, strict JSONL endpoint parser, frozen source config, and third-party notice.
- `scripts/materialize_prior_whoandwhen_task.py`: deterministic, source-audited materialization of an A2P Who&When derivative with public calibration cases and verifier-only final labels.
- `assets/confirmatory_tasks/whoandwhen-attribution/`: field whitelist, strict public parser, verifier-only joint attribution evaluator, config, and third-party notice.
- `scripts/freeze_prior_confirmatory.py`: clean-commit binding, power/readiness checks, and deterministic confirmatory arm schedule.
- `scripts/analyze_prior_confirmatory.py`: equal-task randomization test, task-cluster bootstrap, and heterogeneity analysis.
- `scripts/analyze_prior_endpoints.py`: hash-bound three-arm task-native endpoint analysis and claim-scope decision.
- `scripts/score_prior_vectorization_autoresearch.py`: fail-closed four-arm vectorization endpoint audit, sealed evaluation, and within-task analysis.
- `scripts/evaluate_prior_go_no_go.py`: contract, development, pilot, confirmatory, and replication gates.
- `schemas/prior_card.schema.json`, `schemas/prior_bundle.schema.json`, `schemas/prior_manifest.schema.json`, `schemas/belief_ledger.schema.json`, and `schemas/ledger_annotation.schema.json`: primary method contracts.
- `schemas/free_text_prior.schema.json`, `schemas/native_manifest.schema.json`, `schemas/prior_workspace_audit.schema.json`, `schemas/prior_run_index.schema.json`, `schemas/paired_deltas.schema.json`, `schemas/information_efficiency.schema.json`, `schemas/prior_pilot_report.schema.json`, `schemas/prior_power_plan.schema.json`, `schemas/prior_task_cohort_spec.schema.json`, `schemas/prior_task_cohort.schema.json`, `schemas/prior_vectorization_materialization.schema.json`, `schemas/prior_vectorization_report.schema.json`, `schemas/prior_cifar10_materialization.schema.json`, `schemas/prior_cifar10_report.schema.json`, `schemas/prior_yelp_review_full_materialization.schema.json`, `schemas/prior_yelp_review_full_report.schema.json`, `schemas/prior_whoandwhen_materialization.schema.json`, `schemas/prior_whoandwhen_report.schema.json`, `schemas/prior_confirmatory_spec.schema.json`, `schemas/prior_confirmatory_freeze.schema.json`, `schemas/prior_confirmatory_analysis.schema.json`, `schemas/prior_endpoint_observations.schema.json`, `schemas/prior_endpoint_analysis.schema.json`, and `schemas/prior_go_no_go.schema.json`: control, visibility, outcome-blind task curation, benchmark materialization, pre-registration, evaluation, endpoint, and decision contracts.
- `python -m pip install -e .`: editable install that exposes the `egab` console command.
- `python egab.py init <task_root>`: create a new task scaffold and task-context file.
- `python egab.py self-test`: offline smoke check for CLI, minimal example, and release-safety guardrails.
- `Makefile`: standard developer entrypoints for `doctor`, `self-test`, `test`, `safety`, `cleanliness`, `cleanup-plan`, `wheel-check`, `check`, `release-check`, and `clean`.
- `scripts/public_clone_mirror.sh`: safe helper for cloning public GitHub repositories through an optional mirror.
- `scripts/run_self_test_with_summary.py`: CI-friendly wrapper for `egab self-test` with a short human-readable summary line.
- `scripts/check_doc_links.py`: offline checker for broken relative Markdown links.
- `scripts/check_repository_manifest.py`: release manifest checker for required files and entrypoints.
- `scripts/check_wheel_build.py`: release wheel builder that verifies packaged configs, schemas, minimal diagnostic fixtures, arm artifacts, references, and docs.
- `scripts/check_wheel_install.py`: release wheel install smoke test that installs the built wheel into a clean venv and runs the installed `egab` CLI.
- `scripts/check_release_safety.py`: release guardrail for obvious secrets and private workstation paths.
- `scripts/check_release_cleanliness.py`: release review scanner for generated outputs, archives, large files, and sensitive filenames.
- `scripts/plan_release_cleanup.py`: dry-run JSON/Markdown cleanup plan for release cleanliness findings.
- `scripts/run_default_briefing_pipeline.py`: default project-context -> retrieval -> memo pipeline.
- `scripts/score_and_balance_evidence.py`: task-context-aware evidence scoring with dynamic route-family taxonomy and optional LM domain pack.
- `scripts/compile_reviewed_memo_to_brief.py`: reviewed memo -> `policy_ir.json` and `agent_brief.md`.
- `scripts/verify_policy_ir_artifacts.py`: brief/policy consistency verifier, including route-taxonomy mismatch checks for explicit non-LM tasks.
- `scripts/run_pipeline_gate.py`: single-task pre-downstream gate for retrieval quality, compilation, policy verification, and brief quality.
- `scripts/run_batch_pipeline_gate.py`: multi-task gate with repair-plan generation, priority labels, CSV/JSONL outputs, and repair-template coverage checks.
- `scripts/analyze_route_trajectory.py`: post-run route trajectory analysis.
- `scripts/aggregate_process_metrics.py`: arm-level aggregation for route/process metrics.
- `scripts/aggregate_endpoint_metrics.py`: valid-run aggregation for best@k and AUC@k endpoint metrics.
- `scripts/build_target_lock.py`: freezes a baseline-derived target from control-arm calibration before treatment aggregation.
- `scripts/aggregate_target_metrics.py`: valid-run aggregation for frozen-target reach, `rounds_to_target`, `cost_to_target`, and `time_to_valid_submission`.
- `scripts/compare_matched_arms.py`: paired matched-seed deltas and bootstrap intervals between two arms.
- `scripts/generate_experiment_report.py`: compact paper-facing report from protocol, diagnostics, curation, metrics, and comparison artifacts.
- `scripts/curate_valid_runs.py`: matched-run curation for paper-facing claims.
- `scripts/diagnose_egab_failures.py`: heuristic failure diagnosis.
- `scripts/validate_egab_contracts.py`: versioned artifact contract validator.
- `scripts/generate_experiment_protocol.py`: standard three-arm structure-vs-prose protocol generator with optional diagnostic-arm recording.
- `scripts/generate_arm_artifacts.py`: isolated core-arm and optional diagnostic-arm mount artifact generator.
- `scripts/check_artifact_contract.py`: pre-run arm exposure checker for no-brief, free-text, verified-policy, search-only, and irrelevant-brief artifacts.

## Config and repair guidance

- `configs/repair_templates.json`: default missing-check repair guidance for batch gate outputs.
- `configs/missing_check_registry.json`: recommended missing-check key registry for consistent repair labels.
- `docs/repair-template-schema.md`: editable repair-template and missing-check registry schema notes.

## Contracts

- `schemas/policy_ir.schema.json`
- `schemas/route_trajectory.schema.json`
- `schemas/process_metrics_by_arm.schema.json`
- `schemas/endpoint_metrics_by_arm.schema.json`
- `schemas/matched_arm_comparison.schema.json`
- `schemas/experiment_report.schema.json`: validates `experiment_report.json`, including diagnostics, claim boundaries, and `proxy_review_not_human_validation`.
- `schemas/valid_run_curation.schema.json`
- `schemas/failure_diagnosis.schema.json`
- `schemas/experiment_protocol.schema.json`

## Templates

- `templates/deepscientist_task_skeletons/`: no-GPU task-family artifact skeletons for Agent Failure Attribution, LLM Inference Acceleration, AI Text Detection, and the AISB/NLPCC T3 process proxy.
- `templates/brief_policy_quality_review/`: CSV template for brief/policy quality reviews.

## References

- `references/egab-method-card.md`: concise method card.
- `docs/contribution-upgrade.md`: contribution ladder, related-work positioning, and structure-vs-prose experiment plan.
- `docs/structure-vs-prose-theoretical-analysis.md`: theoretical expectations, likely metrics, failure modes, and go/no-go conditions before running the structure-vs-prose experiment.
- `references/ablation-protocol.md`: ablation protocol.
- `references/ablation-metrics.md`: endpoint/workflow metric guidance.
- `references/formal-ablation-contract.md`: paper-facing validity boundaries.
- `references/structure-vs-prose-protocol-template.md`: three-arm no-brief/free-text/verified-policy experiment protocol.

## Tests and CI

- `tests/`: pytest coverage for core contracts and documents.
- `.github/workflows/ci.yml`: GitHub Actions matrix workflow for Python 3.10 and 3.11.
