# Repository Map

## Core skill

- `SKILL.md`: executable Codex skill instructions.
- `README.md`: method overview and usage guide.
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

## Executable utilities

- `egab.py`: small CLI dispatcher for common EGAB commands.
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
- `scripts/aggregate_target_metrics.py`: valid-run aggregation for frozen-target reach, `rounds_to_target`, `cost_to_target`, and `time_to_valid_submission`.
- `scripts/compare_matched_arms.py`: paired matched-seed deltas and bootstrap intervals between two arms.
- `scripts/generate_experiment_report.py`: compact paper-facing report from protocol, diagnostics, curation, metrics, and comparison artifacts.
- `scripts/curate_valid_runs.py`: matched-run curation for paper-facing claims.
- `scripts/diagnose_egab_failures.py`: heuristic failure diagnosis.
- `scripts/validate_egab_contracts.py`: versioned artifact contract validator.
- `scripts/action_binding.py`: domain-neutral canonical action IDs and trace-to-submission binding audit.
- `scripts/symbolic_action_binding.py`: external-symbolic strategy adapter and public fingerprint helper.
- `scripts/generate_experiment_protocol.py`: standard three-arm structure-vs-prose protocol generator with optional diagnostic-arm recording.
- `scripts/generate_arm_artifacts.py`: isolated core-arm and optional diagnostic-arm mount artifact generator.
- `scripts/check_artifact_contract.py`: pre-run arm exposure checker for no-brief, free-text, verified-policy, search-only, and irrelevant-brief artifacts.
- `scripts/external_symbolic_catalog.py`: validates the production source-catalog contract, canonical expressions, and cross-split duplicate guards.
- `scripts/external_symbolic_sources.py`: reads the frozen PMLB checkout and emits source-linked Feynman and Strogatz candidates with explicit exclusions.
- `scripts/calibrate_external_symbolic_catalog.py`: calibrates bounded strategy families, selects the fixed development/evaluation split, and emits the selection audit.
- `scripts/symbolic_feature_library.py`: constructs the capped polynomial, product, ratio, rational, trigonometric, separable, exponential, and logarithmic feature families.
- `scripts/build_external_symbolic_suite.py`: materializes deterministic public samples, private labels, source metadata, and split audits from the frozen catalog.
- `scripts/external_symbolic_executor.py`: executes a validated symbolic strategy against public problem data.
- `scripts/external_symbolic_scorer.py`: scores frozen submissions against private labels outside the agent workspace.
- `scripts/build_symbolic_public_feedback.py`: emits public-only multi-round feedback without hidden metric leakage.
- `scripts/prepare_external_symbolic_task.py`: freezes disjoint public/private symbolic suites, policy arms, runtime code, and hashes.
- `scripts/run_external_symbolic_matrix.py`: plans and sequentially executes smoke, pilot, and paper symbolic cells without automatic retries.
- `scripts/audit_external_symbolic_run.py`: checks arm contamination, hidden access, model metadata, hashes, strategy completeness, and metrics completion.
- `scripts/analyze_external_symbolic_experiment.py`: computes paired best-so-far AUC4 effects, hierarchical bootstrap intervals, randomization tests, completion, failures, and cost summaries.
- `scripts/check_model_contract.py`: verifies isolated GPT-5.6/xhigh control and GPT-5.4 execution model homes without reading authentication data.
- `scripts/symbolic_runtime_metadata.py`: normalizes token usage from Codex JSONL and DeepScientist JSON runtime records.
- `scripts/route_action_constraints.py`: domain-neutral set-constraint validation and route-action auditing over opaque tags.
- `scripts/symbolic_route_action.py`: external-symbolic adapter vocabulary, action description, route compilation, and public helper CLI.

### Task-local soft-prior mainline

- `scripts/run_task_prior_pipeline.py`: first-task orchestration from task contract through frozen package and three arm projections.
- `scripts/discover_task_prior_sources.py`, `scripts/select_task_prior_sources.py`, `scripts/acquire_task_prior_sources.py`, and `scripts/parse_task_prior_sources.py`: provider search, bounded selection, local acquisition, and untrusted-content parsing.
- `scripts/run_prior_compiler_codex.py` and `scripts/prior_compiler_prompts.py`: isolated local Codex Prior Compiler boundary and replayable stage prompts.
- `scripts/audit_task_prior_evidence.py`, `scripts/compile_soft_prior.py`, and `scripts/freeze_task_prior.py`: provenance audit, advisory compilation, deterministic rendering, and package manifest.
- `scripts/generate_prior_arm_artifacts.py`: isolated `NO_PRIOR`, `EVIDENCE_ONLY`, and `SOFT_PRIOR` projections.
- `scripts/task_prior_adapters.py`, `scripts/mount_deepscientist_prior.py`, and `scripts/mount_autoresearch_prior.py`: byte-identical framework mounts and optional usage-trace validation.
- `configs/task_prior_defaults.json`: bounded retrieval and Prior Compiler defaults.
- `schemas/task_prior_manifest.schema.json` and the other `schemas/task_prior_*.schema.json`, `schemas/soft_prior.schema.json`, and `schemas/prior_use_trace.schema.json`: task-local package contracts.

## Config and repair guidance

- `configs/repair_templates.json`: default missing-check repair guidance for batch gate outputs.
- `configs/missing_check_registry.json`: recommended missing-check key registry for consistent repair labels.
- `docs/repair-template-schema.md`: editable repair-template and missing-check registry schema notes.

## Contracts

- `schemas/policy_ir.schema.json`
- `schemas/policy_ir.v2.schema.json`: explicit evidence-grounded decision protocol contract; v1 remains unchanged.
- `schemas/policy_ir.v3.schema.json`: opt-in executable-route contract; protocol controls remain non-selectable and selectable routes carry action constraints.
- `schemas/decision_trace.schema.json`: shared decision trace for all counted v2 arms.
- `schemas/decision_trace.v2.schema.json`: opt-in action-bound trace with a required submitted action ID.
- `schemas/route_trajectory.schema.json`
- `schemas/process_metrics_by_arm.schema.json`
- `schemas/endpoint_metrics_by_arm.schema.json`
- `schemas/matched_arm_comparison.schema.json`
- `schemas/experiment_report.schema.json`: validates `experiment_report.json`, including diagnostics, claim boundaries, and `proxy_review_not_human_validation`.
- `schemas/valid_run_curation.schema.json`
- `schemas/failure_diagnosis.schema.json`
- `schemas/experiment_protocol.schema.json`
- `schemas/external_symbolic_source_catalog.schema.json`
- `schemas/symbolic_strategy.schema.json`
- `schemas/symbolic_metrics.schema.json`
- `schemas/symbolic_analysis.schema.json`

## Templates

- `templates/deepscientist_task_skeletons/`: no-GPU task-family artifact skeletons for Agent Failure Attribution, LLM Inference Acceleration, AI Text Detection, and the AISB/NLPCC T3 process proxy.
- `templates/brief_policy_quality_review/`: CSV template for brief/policy quality reviews.
- `templates/external_symbolic_discovery/`: frozen public task instructions, context, and starter strategy.
- `templates/deepscientist_skills/egab-symbolic-experiment/`: versioned DeepScientist skill used by counted symbolic runs.

## External symbolic benchmark assets

- `benchmarks/external_symbolic_policy/source_catalog.json`: 42 source-linked problems with an explicit 12-development/30-evaluation split.
- `benchmarks/external_symbolic_policy/selection_audit.json`: frozen calibration outputs, exclusions, split checks, and all predeclared selection gates.
- `benchmarks/external_symbolic_policy/source_manifest.json`: source commit plus catalog, selection, configuration, and source-audit hashes.
- `benchmarks/external_symbolic_policy/policy_source/`: primary-source evidence registry, reviewed prose, policy IR, verified brief, and source-status records used to regenerate treatment arms.
- `benchmarks/external_symbolic_policy/policy_source_v2/`: new v2 compiler output from the same reviewed source; it does not replace the immutable v1 source.
- `examples/minimal/task_v2/`: compact v2 policy, brief, and three-arm artifact fixture.
- `configs/external_symbolic_catalog_selection.json`: frozen selection, balance, runtime, and calibration thresholds.

The synthetic smoke fixtures exercise package and runner plumbing only. The CLI suite value `pilot` selects the 12-problem development split, while `paper` selects the untouched 30-problem evaluation split. Development results may gate evaluation launch but may not alter evaluation tasks or thresholds.

The external-symbolic primary contrast is verified policy versus evidence-matched free text. No brief is a supporting total-effect comparison. GPT-5.6 with `reasoning_effort=xhigh` controls experiment design and analysis; GPT-5.4 executes every downstream arm. Passthrough runs are excluded from real DeepScientist evidence.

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
