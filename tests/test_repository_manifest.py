#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_repository_manifest.py"

TASK_PRIOR_RUNTIME_FILES = [
    "configs/task_prior_defaults.json",
    "schemas/bayesian_prior.schema.json",
    "schemas/prior_use_trace.schema.json",
    "schemas/soft_prior.schema.json",
    "schemas/task_prior_evidence.schema.json",
    "schemas/task_prior_manifest.schema.json",
    "schemas/task_prior_queries.schema.json",
    "schemas/task_prior_task_contract.schema.json",
    "scripts/acquire_task_prior_sources.py",
    "scripts/audit_task_prior_evidence.py",
    "scripts/build_evidence_registry.py",
    "scripts/compile_soft_prior.py",
    "scripts/discover_task_prior_sources.py",
    "scripts/freeze_task_prior.py",
    "scripts/generate_prior_arm_artifacts.py",
    "scripts/mount_autoresearch_prior.py",
    "scripts/mount_deepscientist_prior.py",
    "scripts/parse_task_prior_sources.py",
    "scripts/prior_compiler_prompts.py",
    "scripts/run_prior_compiler_codex.py",
    "scripts/run_task_prior_pipeline.py",
    "scripts/run_latent_task_prior_pipeline.py",
    "scripts/run_decision_task_prior_pipeline.py",
    "scripts/prior_source_robustness.py",
    "scripts/fixed_prior_v9_statistics.py",
    "scripts/build_matbench_glass_fixed_prior_v9_experiment.py",
    "scripts/analyze_matbench_glass_fixed_prior_v9.py",
    "scripts/freeze_fixed_prior_hidden_endpoints.py",
    "scripts/run_frozen_fixed_prior_hidden.py",
    "scripts/select_task_prior_sources.py",
    "scripts/task_prior_adapters.py",
    "scripts/task_prior_contracts.py",
    "schemas/bayesian_prior.v2.schema.json",
    "schemas/route_probe_manifest.schema.json",
    "scripts/theory_aligned_prior.py",
    "scripts/generate_route_probe_matrix.py",
    "scripts/theory_alignment.py",
    "schemas/latent_scientific_prior.schema.json",
    "schemas/local_evidence_store.schema.json",
    "schemas/scientific_hypothesis.schema.json",
    "schemas/scientific_hypothesis.v2.schema.json",
    "schemas/source_bundle_binding.schema.json",
    "schemas/evidence_use_trace.schema.json",
    "schemas/latent_prior_arm.schema.json",
    "schemas/startup_belief.schema.json",
    "schemas/task_start_factor_prior.schema.json",
    "schemas/fixed_prior_arm.schema.json",
    "schemas/factor_decision_bridge.schema.json",
    "schemas/fixed_prior_admission.schema.json",
    "schemas/task_start_factor_prior.v2.schema.json",
    "schemas/fixed_prior_arm.v2.schema.json",
    "schemas/evidence_use_trace.v2.schema.json",
    "schemas/fixed_prior_v12_protocol.schema.json",
    "schemas/reference_class_cases.schema.json",
    "schemas/reference_class_predictive_prior.schema.json",
    "schemas/source_conditioning.schema.json",
    "schemas/predictive_prior_card.schema.json",
    "schemas/predictive_prior_headroom.schema.json",
    "schemas/predictive_prior_arm.schema.json",
    "schemas/predictive_prior_arm.v2.schema.json",
    "schemas/predictive_prior_arm.v3.schema.json",
    "schemas/predictive_prior_arm.lite.schema.json",
    "schemas/predictive_prior_card.lite.schema.json",
    "schemas/prior_calibration_report.schema.json",
    "schemas/literature_grounding.schema.json",
    "schemas/empirical_calibration_scope.schema.json",
    "schemas/literature_calibrated_prior_admission.schema.json",
    "schemas/evidence_use_trace.v5.schema.json",
    "schemas/evidence_use_trace.v6.schema.json",
    "schemas/evidence_use_trace.v7.schema.json",
    "schemas/evidence_use_trace.v3.schema.json",
    "scripts/reference_class_predictive_prior.py",
    "scripts/source_conditioned_predictive_prior.py",
    "scripts/generate_predictive_prior_arms.py",
    "scripts/generate_predictive_prior_v15_arms.py",
    "scripts/egab_lite.py",
    "scripts/literature_calibrated_prior.py",
    "scripts/finalize_egab_lite.py",
    "scripts/egab_lite_source_independence.py",
    "scripts/egab_lite_task_admission.py",
    "scripts/collect_egab_lite_results.py",
    "scripts/analyze_egab_lite_experiment.py",
    "scripts/build_egab_lite_canary.py",
    "scripts/build_llm_srbench_native_canary.py",
    "scripts/llm_srbench_owner_launcher.py",
    "scripts/run_llm_srbench_native_trial.py",
    "scripts/source_bundle_binding.py",
    "scripts/gnw_operational_causal_replication.py",
    "scripts/finalize_predictive_prior_v13.py",
    "scripts/latent_scientific_prior.py",
    "scripts/local_evidence_store.py",
    "scripts/evidence_use_contracts.py",
    "scripts/generate_latent_prior_arms.py",
    "scripts/generate_egab_lite_arms.py",
    "scripts/run_latent_prior_agent_round.py",
    "scripts/startup_belief.py",
    "scripts/fixed_task_prior.py",
    "scripts/generate_fixed_prior_arms.py",
    "scripts/run_fixed_prior_agent_round.py",
    "scripts/run_fixed_prior_campaign.py",
    "scripts/fixed_prior_decision.py",
    "scripts/fixed_prior_admission.py",
    "scripts/run_fixed_prior_admission_codex.py",
    "scripts/finalize_fixed_prior_v12.py",
    "scripts/fixed_prior_v12_protocol.py",
    "scripts/run_heldout_fixed_prior_cell.py",
    "scripts/directed_network_scorer.py",
    "scripts/build_dream4_multifactorial_benchmark.py",
    "scripts/trajectory_anomaly_scorer.py",
    "scripts/build_tep_anomaly_benchmark.py",
    "scripts/multidomain_classification_scorer.py",
    "scripts/build_gas_drift_benchmark.py",
]


def test_repository_manifest_checker_exists_and_accepts_current_repo() -> None:
    assert SCRIPT.is_file()
    script_text = SCRIPT.read_text(encoding="utf-8")
    assert "schemas/experiment_report.schema.json" in script_text
    assert "scripts/check_wheel_build.py" in script_text
    assert "scripts/check_wheel_install.py" in script_text
    assert "release-check: check wheel-check wheel-install-check cleanliness" in script_text
    for required in [
        "schemas/external_symbolic_source_catalog.schema.json",
        "configs/external_symbolic_catalog_selection.json",
        "benchmarks/external_symbolic_policy/source_catalog.json",
        "benchmarks/external_symbolic_policy/selection_audit.json",
        "benchmarks/external_symbolic_policy/source_manifest.json",
        "benchmarks/external_symbolic_policy/policy_source/evidence_registry.json",
        "benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md",
        "benchmarks/external_symbolic_policy/policy_source/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source/agent_brief.md",
        "schemas/symbolic_analysis.schema.json",
        "scripts/external_symbolic_catalog.py",
        "scripts/external_symbolic_sources.py",
        "scripts/calibrate_external_symbolic_catalog.py",
        "scripts/symbolic_feature_library.py",
        "scripts/build_external_symbolic_suite.py",
        "scripts/external_symbolic_executor.py",
        "scripts/external_symbolic_scorer.py",
        "scripts/build_symbolic_public_feedback.py",
        "scripts/run_external_symbolic_matrix.py",
        "scripts/audit_external_symbolic_run.py",
        "scripts/analyze_external_symbolic_experiment.py",
        "templates/external_symbolic_discovery/program.md",
        "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
        "schemas/policy_ir.v2.schema.json",
        "schemas/policy_ir.v3.schema.json",
        "schemas/decision_trace.schema.json",
        "schemas/decision_trace.v2.schema.json",
        "scripts/decision_protocol.py",
        "scripts/action_binding.py",
        "scripts/symbolic_action_binding.py",
        "scripts/route_action_constraints.py",
        "scripts/symbolic_route_action.py",
        "benchmarks/external_symbolic_policy/policy_source_v2/policy_ir.json",
        "benchmarks/external_symbolic_policy/policy_source_v2/agent_brief.md",
        "examples/minimal/task_v2/policy_ir.json",
        *TASK_PRIOR_RUNTIME_FILES,
    ]:
        assert required in script_text
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Repository manifest check passed" in result.stdout


def test_generic_action_binding_has_no_symbolic_task_vocabulary() -> None:
    text = (ROOT / "scripts" / "action_binding.py").read_text(encoding="utf-8").lower()

    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in text


def test_generic_route_action_checker_has_no_symbolic_task_vocabulary() -> None:
    text = (ROOT / "scripts" / "route_action_constraints.py").read_text(
        encoding="utf-8"
    ).lower()

    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in text


def test_repository_manifest_checker_reports_missing_required_file(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("# stub\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(repo)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode != 0
    assert "missing required path" in result.stdout
    assert "SKILL.md" in result.stdout
