#!/usr/bin/env python3
"""Build the EGAB wheel and verify release-critical data files are included."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SUFFIXES = [
    "configs/repair_templates.json",
    "configs/missing_check_registry.json",
    "configs/task_prior_defaults.json",
    "schemas/experiment_report.schema.json",
    "schemas/symbolic_analysis.schema.json",
    "schemas/symbolic_metrics.schema.json",
    "schemas/symbolic_strategy.schema.json",
    "schemas/external_symbolic_source_catalog.schema.json",
    "schemas/policy_ir.v2.schema.json",
    "schemas/policy_ir.v3.schema.json",
    "schemas/decision_trace.schema.json",
    "schemas/decision_trace.v2.schema.json",
    "schemas/bayesian_prior.schema.json",
    "schemas/bayesian_prior.v2.schema.json",
    "schemas/route_probe_manifest.schema.json",
    "schemas/prior_use_trace.schema.json",
    "schemas/soft_prior.schema.json",
    "schemas/task_prior_evidence.schema.json",
    "schemas/task_prior_manifest.schema.json",
    "schemas/task_prior_queries.schema.json",
    "schemas/task_prior_task_contract.schema.json",
    "schemas/latent_scientific_prior.schema.json",
    "schemas/local_evidence_store.schema.json",
    "schemas/scientific_hypothesis.schema.json",
    "schemas/scientific_hypothesis.v2.schema.json",
    "schemas/source_bundle_binding.schema.json",
    "schemas/predictive_prior_arm.schema.json",
    "schemas/predictive_prior_arm.v2.schema.json",
    "schemas/predictive_prior_arm.v3.schema.json",
    "schemas/predictive_prior_arm.lite.schema.json",
    "schemas/predictive_prior_card.lite.schema.json",
    "schemas/prior_calibration_report.schema.json",
    "schemas/evidence_use_trace.v5.schema.json",
    "schemas/evidence_use_trace.v6.schema.json",
    "schemas/evidence_use_trace.v7.schema.json",
    "schemas/evidence_use_trace.schema.json",
    "schemas/latent_prior_arm.schema.json",
    "schemas/startup_belief.schema.json",
    "schemas/task_start_factor_prior.schema.json",
    "schemas/fixed_prior_arm.schema.json",
    "schemas/prior_reranking.schema.json",
    "schemas/open_prior_policy_trace.schema.json",
    "scripts/action_binding.py",
    "scripts/symbolic_action_binding.py",
    "scripts/route_action_constraints.py",
    "scripts/symbolic_route_action.py",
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
    "scripts/select_task_prior_sources.py",
    "scripts/task_prior_adapters.py",
    "scripts/task_prior_contracts.py",
    "scripts/theory_aligned_prior.py",
    "scripts/generate_route_probe_matrix.py",
    "scripts/theory_alignment.py",
    "scripts/latent_scientific_prior.py",
    "scripts/local_evidence_store.py",
    "scripts/evidence_use_contracts.py",
    "scripts/source_bundle_binding.py",
    "scripts/generate_predictive_prior_arms.py",
    "scripts/generate_predictive_prior_v15_arms.py",
    "scripts/egab_lite.py",
    "scripts/finalize_egab_lite.py",
    "scripts/egab_lite_source_independence.py",
    "scripts/egab_lite_task_admission.py",
    "scripts/collect_egab_lite_results.py",
    "scripts/analyze_egab_lite_experiment.py",
    "scripts/build_egab_lite_canary.py",
    "scripts/build_llm_srbench_native_canary.py",
    "scripts/llm_srbench_owner_launcher.py",
    "scripts/run_llm_srbench_native_trial.py",
    "scripts/gnw_operational_causal_replication.py",
    "scripts/generate_latent_prior_arms.py",
    "scripts/generate_egab_lite_arms.py",
    "scripts/generate_fixed_prior_arms.py",
    "scripts/prior_source_robustness.py",
    "scripts/run_fixed_prior_agent_round.py",
    "scripts/run_fixed_prior_campaign.py",
    "scripts/fixed_prior_v9_statistics.py",
    "scripts/build_matbench_glass_fixed_prior_v9_experiment.py",
    "scripts/analyze_matbench_glass_fixed_prior_v9.py",
    "scripts/freeze_fixed_prior_hidden_endpoints.py",
    "scripts/run_frozen_fixed_prior_hidden.py",
    "scripts/run_latent_prior_agent_round.py",
    "scripts/startup_belief.py",
    "scripts/fixed_task_prior.py",
    "scripts/generate_fixed_prior_arms.py",
    "scripts/run_fixed_prior_agent_round.py",
    "scripts/run_fixed_prior_campaign.py",
    "scripts/run_heldout_fixed_prior_cell.py",
    "scripts/prior_reranking.py",
    "scripts/open_prior_policy.py",
    "scripts/run_open_prior_agent_round.py",
    "scripts/analyze_open_prior_experiment.py",
    "scripts/directed_network_scorer.py",
    "scripts/build_dream4_multifactorial_benchmark.py",
    "scripts/trajectory_anomaly_scorer.py",
    "scripts/build_tep_anomaly_benchmark.py",
    "scripts/multidomain_classification_scorer.py",
    "scripts/build_gas_drift_benchmark.py",
    "configs/external_symbolic_catalog_selection.json",
    "benchmarks/external_symbolic_policy/source_catalog.json",
    "benchmarks/external_symbolic_policy/selection_audit.json",
    "benchmarks/external_symbolic_policy/source_manifest.json",
    "benchmarks/external_symbolic_policy/policy_source/evidence_registry.json",
    "benchmarks/external_symbolic_policy/policy_source/reviewed_memo_v2.md",
    "benchmarks/external_symbolic_policy/policy_source/policy_ir.json",
    "benchmarks/external_symbolic_policy/policy_source/agent_brief.md",
    "benchmarks/external_symbolic_policy/policy_source/literature_status.md",
    "benchmarks/external_symbolic_policy/policy_source/rejected_sources.json",
    "benchmarks/external_symbolic_policy/policy_source/task_context.json",
    "benchmarks/external_symbolic_policy/policy_source_v2/policy_ir.json",
    "benchmarks/external_symbolic_policy/policy_source_v2/agent_brief.md",
    "templates/external_symbolic_discovery/program.md",
    "templates/external_symbolic_discovery/starter_strategy.json",
    "templates/external_symbolic_discovery/task_context.json",
    "templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md",
    "examples/minimal/expected/diagnostic/experiment_protocol.json",
    "examples/minimal/expected/diagnostic/experiment_report.json",
    "examples/minimal/task/arm_artifacts/artifact_hashes.csv",
    "examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF/irrelevant_brief.md",
    "examples/minimal/task/arm_artifacts/SEARCH_ONLY/search_only_brief.md",
    "examples/minimal/task_v2/policy_ir.json",
    "examples/minimal/task_v2/arm_artifacts/VERIFIED_POLICY_BRIEF/policy_ir.json",
    "references/structure-vs-prose-protocol-template.md",
    "docs/quickstart.md",
    "scripts/check_wheel_install.py",
]


def build_wheel(dist_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "-w", str(dist_dir), str(ROOT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def inspect_wheel(wheel_path: Path) -> dict[str, object]:
    with ZipFile(wheel_path) as wheel:
        names = set(wheel.namelist())
    missing = [suffix for suffix in REQUIRED_SUFFIXES if not any(name.endswith(suffix) for name in names)]
    return {
        "wheel": str(wheel_path),
        "file_count": len(names),
        "required_suffix_count": len(REQUIRED_SUFFIXES),
        "missing_required_suffixes": missing,
    }


def check_wheel_build() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmpdir:
        dist_dir = Path(tmpdir) / "dist"
        dist_dir.mkdir(parents=True, exist_ok=True)
        build = build_wheel(dist_dir)
        wheels = sorted(dist_dir.glob("*.whl"))
        if build.returncode != 0 or len(wheels) != 1:
            return {
                "status": "failed",
                "build_returncode": build.returncode,
                "wheel_count": len(wheels),
                "stdout": build.stdout[-4000:],
                "stderr": build.stderr[-4000:],
                "missing_required_suffixes": REQUIRED_SUFFIXES,
            }
        payload = inspect_wheel(wheels[0])
        payload["status"] = "ok" if not payload["missing_required_suffixes"] else "failed"
        payload["build_returncode"] = build.returncode
        return payload


def main() -> int:
    payload = check_wheel_build()
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
