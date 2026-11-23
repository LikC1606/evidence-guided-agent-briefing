#!/usr/bin/env python3
"""EGAB collaboration agent and compatible research command dispatcher."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from scripts.agent import Agent, AgentConfig, AgentResult
from scripts.agent_model import ModelReply, OpenAICompatibleModel
from scripts.agent_tools import Tool
from scripts.collaboration_agent import EGAB, CollaborationConfig, CollaborationReply, CollaborationSession, ObservationRequest
from scripts.epistemic_coverage_contract import EpistemicCoverageContract, PreAnswerDecision, PreQueryDecision
from scripts.problem_prior import ProblemPrior
from scripts.problem_sources import select_problem_sources

try:
    from scripts.config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )
except ModuleNotFoundError:
    from config_validation import (
        load_missing_check_registry as load_missing_check_registry_payload,
        validate_repair_templates as validate_repair_templates_payload,
    )


VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable
DATA_ROOT = ROOT if (ROOT / "configs").is_dir() else Path(sys.prefix)

COMMANDS = {
    "collaborate": "scripts/run_collaboration.py",
    "coverage-contract": "scripts/epistemic_coverage_contract.py",
    "run": "scripts/run_agent.py",
    "brief": "scripts/run_default_briefing_pipeline.py",
    "validate": "scripts/validate_egab_contracts.py",
    "execution-artifacts": "scripts/validate_execution_artifacts.py",
    "aggregate-experiment-resolvables": "scripts/aggregate_experiment_resolvables.py",
    "build-abs-path-registry": "scripts/build_abs_path_registry.py",
    "build-agent-profile-target-matrix": "scripts/build_agent_profile_target_matrix.py",
    "build-analysis-targets": "scripts/build_analysis_targets.py",
    "build-arm-plan-matrix": "scripts/build_arm_plan_matrix.py",
    "build-brief-target": "scripts/build_brief_target.py",
    "build-expansion-sets": "scripts/build_expansion_sets.py",
    "build-outcome-arm-matrix": "scripts/build_outcome_arm_matrix.py",
    "build-policy-ir": "scripts/build_policy_ir.py",
    "build-profile-registry": "scripts/build_profile_registry.py",
    "build-resolvable-registry": "scripts/build_resolvable_registry.py",
    "build-route-lane-matrix": "scripts/build_route_lane_matrix.py",
    "build-task-decomposition": "scripts/build_task_decomposition.py",
    "build-token-budget-estimate": "scripts/build_token_budget_estimate.py",
    "check-resolvable-freshness": "scripts/check_resolvable_freshness.py",
    "compare-policy-ir-artifacts": "scripts/compare_policy_ir_artifacts.py",
    "generate-arm-profile-matrix": "scripts/generate_arm_profile_matrix.py",
    "generate-missing-arms": "scripts/generate_missing_arms.py",
    "generate-outcome-evidence-profile": "scripts/generate_outcome_evidence_profile.py",
    "generate-policy-ir-diff-report": "scripts/generate_policy_ir_diff_report.py",
    "manage-evidence-cache": "scripts/manage_evidence_cache.py",
    "policy-ir-schema": "scripts/policy_ir_schema.py",
    "query-evidence-sets": "scripts/query_evidence_sets.py",
    "resolve-target-context": "scripts/resolve_target_context.py",
    "resolve-resource-prior-sources": "scripts/resolve_resource_prior_sources.py",
    "verify-route-schema": "scripts/verify_route_schema.py",
    "verify-schema-contract": "scripts/verify_schema_contract.py",
    "verify": "scripts/verify_policy_ir_artifacts.py",
    "safety": "scripts/check_release_safety.py",
    "routes": "scripts/analyze_route_trajectory.py",
    "process-metrics": "scripts/aggregate_process_metrics.py",
    "endpoint-metrics": "scripts/aggregate_endpoint_metrics.py",
    "target-metrics": "scripts/aggregate_target_metrics.py",
    "compare": "scripts/compare_matched_arms.py",
    "report": "scripts/generate_experiment_report.py",
    "curate": "scripts/curate_valid_runs.py",
    "diagnose": "scripts/diagnose_egab_failures.py",
    "protocol": "scripts/generate_experiment_protocol.py",
    "arm-artifacts": "scripts/generate_arm_artifacts.py",
    "artifact-contract": "scripts/check_artifact_contract.py",
    "datasets": "scripts/plan_dataset_suite.py",
    "benchmarks": "scripts/plan_research_agent_benchmarks.py",
    "benchmark-database": "scripts/benchmark_database.py",
    "benchmark-matrix": "scripts/generate_benchmark_run_matrix.py",
    "benchmark-mounts": "scripts/prepare_benchmark_arm_mounts.py",
    "benchmark-launch": "scripts/generate_benchmark_launch_plan.py",
    "patch-mlagentbench": "scripts/patch_mlagentbench_for_egab.py",
    "minimal-loop": "scripts/run_minimal_controller.py",
    "experiment": "scripts/run_egab_experiment.py",
    "mlagentbench-trace-audit": "scripts/audit_mlagentbench_traces.py",
    "traces": "scripts/extract_internal_trace_dataset.py",
    "trace-quality": "scripts/evaluate_internal_trace_quality.py",
    "trace-replay": "scripts/replay_trace_brief_compiler.py",
    "brief-quality": "scripts/evaluate_agent_brief_quality.py",
    "retrieval-quality": "scripts/evaluate_retrieval_quality_gate.py",
    "pipeline-gate": "scripts/run_pipeline_gate.py",
    "batch-gate": "scripts/run_batch_pipeline_gate.py",
    "aggregate-literature-ablation": "scripts/aggregate_literature_ablation.py",
    "apply-task-catalog-repairs": "scripts/apply_task_catalog_repairs.py",
    "audit-task-root-hygiene": "scripts/audit_task_root_hygiene.py",
    "bootstrap-outcome-arm-sources": "scripts/bootstrap_outcome_arm_sources.py",
    "build-bootstrap-state": "scripts/build_bootstrap_state.py",
    "build-candidate-pools": "scripts/build_candidate_pools.py",
    "build-coverage-matrix": "scripts/build_coverage_matrix.py",
    "build-ekb": "scripts/build_ekb.py",
    "build-evidence-registry": "scripts/build_evidence_registry.py",
    "build-gap-audit": "scripts/build_gap_audit.py",
    "build-outcome-bound-run-matrix": "scripts/build_outcome_bound_run_matrix.py",
    "build-recency-delta-refresh": "scripts/build_recency_delta_refresh.py",
    "build-repair-state": "scripts/build_repair_state.py",
    "build-route-outcome-memory": "scripts/build_route_outcome_memory.py",
    "build-route-outcome-memory-bank": "scripts/build_route_outcome_memory_bank.py",
    "build-route-outcome-memory-bank-from-runs": "scripts/build_route_outcome_memory_bank_from_runs.py",
    "memory-utility": "scripts/fire_memory_utility.py",
    "operation-memory": "scripts/operation_memory.py",
    "operation-study": "scripts/operation_study.py",
    "appworld-episode": "scripts/appworld_episode.py",
    "appworld-study": "scripts/appworld_study.py",
    "resource-prior-package": "scripts/build_resource_prior_package.py",
    "build-target-lock": "scripts/build_target_lock.py",
    "target-lock": "scripts/build_target_lock.py",
    "build-task-catalog": "scripts/build_task_catalog.py",
    "build-topic-hierarchy": "scripts/build_topic_hierarchy.py",
    "build-workflow-dag": "scripts/build_workflow_dag.py",
    "check-doc-links": "scripts/check_doc_links.py",
    "check-release-cleanliness": "scripts/check_release_cleanliness.py",
    "check-repository-manifest": "scripts/check_repository_manifest.py",
    "check-wheel-build": "scripts/check_wheel_build.py",
    "check-wheel-install": "scripts/check_wheel_install.py",
    "cleanup-legacy-compat-paths": "scripts/cleanup_legacy_compat_paths.py",
    "collect-nonpaper-sources": "scripts/collect_nonpaper_sources.py",
    "collect-resource-prior-sources": "scripts/collect_resource_prior_sources.py",
    "compile-agent-context": "scripts/compile_agent_context.py",
    "compile-project-context-to-storm": "scripts/compile_project_context_to_storm.py",
    "compile-reviewed-memo-to-brief": "scripts/compile_reviewed_memo_to_brief.py",
    "compile-storm-to-search-plan": "scripts/compile_storm_to_search_plan.py",
    "create-literature-ablation": "scripts/create_literature_ablation.py",
    "draft-evidence-cards-from-retrieval": "scripts/draft_evidence_cards_from_retrieval.py",
    "ekb-cli": "scripts/ekb_cli.py",
    "evaluate-bootstrap-artifacts": "scripts/evaluate_bootstrap_artifacts.py",
    "evaluate-generalization-suite": "scripts/evaluate_generalization_suite.py",
    "evaluate-outcome-readiness": "scripts/evaluate_outcome_readiness.py",
    "evaluate-positive-effect-probability": "scripts/evaluate_positive_effect_probability.py",
    "evaluate-resource-prior-quality": "scripts/evaluate_resource_prior_quality.py",
    "evaluate-resource-source-resolution": "scripts/evaluate_resource_source_resolution.py",
    "evaluate-task-profile-quality": "scripts/evaluate_task_profile_quality.py",
    "export-deepscientist-bundle": "scripts/export_deepscientist_bundle.py",
    "extract-resource-prior-facts": "scripts/extract_resource_prior_facts.py",
    "extract-project-context": "scripts/extract_project_context.py",
    "formal-analysis": "scripts/formal_analysis.py",
    "formal-analysis-v2": "scripts/formal_analysis_v2.py",
    "generate-agent-brief-candidates": "scripts/generate_agent_brief_candidates.py",
    "generate-beaver-query-plan": "scripts/generate_beaver_query_plan.py",
    "generate-frontend-index": "scripts/generate_frontend_index.py",
    "generate-frontend-state": "scripts/generate_frontend_state.py",
    "generate-gear-retrieval-plan": "scripts/generate_gear_retrieval_plan.py",
    "generate-mcp-source-plan": "scripts/generate_mcp_source_plan.py",
    "generate-outcome-binding-candidates": "scripts/generate_outcome_binding_candidates.py",
    "generate-outcome-bound-launch-plan": "scripts/generate_outcome_bound_launch_plan.py",
    "generate-papervizagent-handoff": "scripts/generate_papervizagent_handoff.py",
    "generate-question-tree-candidates": "scripts/generate_question_tree_candidates.py",
    "init-question-tree": "scripts/init_question_tree.py",
    "literature-frontend-api": "scripts/literature_frontend_api.py",
    "literature-status-utils": "scripts/literature_status_utils.py",
    "materialize-outcome-arm-artifacts": "scripts/materialize_outcome_arm_artifacts.py",
    "materialize-downstream-package": "scripts/materialize_downstream_artifact_package.py",
    "merge-question-tree-candidates": "scripts/merge_question_tree_candidates.py",
    "plan-outcome-collection": "scripts/plan_outcome_collection.py",
    "plan-question-repairs": "scripts/plan_question_repairs.py",
    "plan-release-cleanup": "scripts/plan_release_cleanup.py",
    "promote-outcome-candidate-bindings": "scripts/promote_outcome_candidate_bindings.py",
    "rebuild-from-artifact": "scripts/rebuild_from_artifact.py",
    "recommend-execution-profile": "scripts/recommend_execution_profile.py",
    "render-frontend-preview": "scripts/render_frontend_preview.py",
    "route-downstream": "scripts/route_downstream.py",
    "run-deepscientist-outcome-run": "scripts/run_deepscientist_outcome_run.py",
    "run-frontend-action": "scripts/run_frontend_action.py",
    "run-question-repairs": "scripts/run_question_repairs.py",
    "run-search-plan": "scripts/run_search_plan.py",
    "run-self-test-with-summary": "scripts/run_self_test_with_summary.py",
    "score-and-balance-evidence": "scripts/score_and_balance_evidence.py",
    "score-question-tree-candidates": "scripts/score_question_tree_candidates.py",
    "select-agent-brief-candidate": "scripts/select_agent_brief_candidate.py",
    "select-outcome-smoke-matrix": "scripts/select_outcome_smoke_matrix.py",
    "stage-clean-task-root": "scripts/stage_clean_task_root.py",
    "start-deepscientist-literature-quest": "scripts/start_deepscientist_literature_quest.py",
    "update-literature-status": "scripts/update_literature_status.py",
    "validate-outcome-task-bindings": "scripts/validate_outcome_task_bindings.py",
    "validate-question-tree": "scripts/validate_question_tree.py",
    "write-parser-manifest": "scripts/write_parser_manifest.py",
    "effect-probability": "scripts/evaluate_positive_effect_probability.py",
    "generalization-suite": "scripts/evaluate_generalization_suite.py",
    "memory-bank": "scripts/build_route_outcome_memory_bank.py",
    "outcome-arm-artifacts": "scripts/materialize_outcome_arm_artifacts.py",
    "outcome-arm-sources": "scripts/bootstrap_outcome_arm_sources.py",
    "outcome-bank-from-runs": "scripts/build_route_outcome_memory_bank_from_runs.py",
    "outcome-binding-candidates": "scripts/generate_outcome_binding_candidates.py",
    "outcome-bindings-promote-candidates": "scripts/promote_outcome_candidate_bindings.py",
    "outcome-bindings-validate": "scripts/validate_outcome_task_bindings.py",
    "outcome-bound-launch": "scripts/generate_outcome_bound_launch_plan.py",
    "outcome-bound-matrix": "scripts/build_outcome_bound_run_matrix.py",
    "outcome-deepscientist-run": "scripts/run_deepscientist_outcome_run.py",
    "outcome-memory": "scripts/build_route_outcome_memory.py",
    "outcome-plan": "scripts/plan_outcome_collection.py",
    "outcome-readiness": "scripts/evaluate_outcome_readiness.py",
    "outcome-smoke-matrix": "scripts/select_outcome_smoke_matrix.py",
    "policy-bundle": "scripts/score_and_balance_evidence.py",
    "prior-ledger": "scripts/update_belief_ledger.py",
    "prior-runtime": "scripts/update_adaptive_prior.py",
    "prior-study": "scripts/update_prior_study.py",
    "prior-metrics": "scripts/aggregate_information_efficiency.py",
    "prior-pilot": "scripts/run_prior_protocol_pilot.py",
    "prior-power": "scripts/plan_prior_power.py",
    "prior-task-vectorization": "scripts/materialize_prior_vectorization_task.py",
    "prior-study-vectorization-smoke": "scripts/smoke_prior_vectorization_study.py",
    "prior-vectorization-autoresearch": "scripts/run_prior_vectorization_autoresearch.py",
    "prior-vectorization-autoresearch-score": "scripts/score_prior_vectorization_autoresearch.py",
    "prior-task-whoandwhen": "scripts/materialize_prior_whoandwhen_task.py",
    "prior-task-cifar10": "scripts/materialize_prior_cifar10_task.py",
    "prior-task-yelp": "scripts/materialize_prior_yelp_task.py",
    "prior-yelp-autoresearch": "scripts/run_prior_yelp_autoresearch.py",
    "prior-yelp-autoresearch-score": "scripts/score_prior_yelp_autoresearch.py",
    "prior-cohort": "scripts/curate_prior_task_cohort.py",
    "prior-freeze": "scripts/freeze_prior_confirmatory.py",
    "prior-workspace-audit": "scripts/audit_prior_workspace.py",
    "prior-gate": "scripts/evaluate_prior_go_no_go.py",
    "prior-confirmatory": "scripts/analyze_prior_confirmatory.py",
    "prior-endpoints": "scripts/analyze_prior_endpoints.py",
    "prior-free-text": "scripts/render_free_text_prior.py",
    "prior-feedback": "scripts/build_public_feedback_envelope.py",
    "prior-render": "scripts/render_prior_bundle.py",
    "prior-validate": "scripts/validate_prior_bundle.py",
    "profile-quality": "scripts/evaluate_task_profile_quality.py",
    "task-catalog": "scripts/build_task_catalog.py",
    "task-catalog-apply-repairs": "scripts/apply_task_catalog_repairs.py",
    "task-root-hygiene": "scripts/audit_task_root_hygiene.py",
    "task-root-stage-clean": "scripts/stage_clean_task_root.py",
}
CONTROL_FORBIDDEN_ARTIFACTS = [
    "agent_brief.md",
    "policy_ir.json",
    "evidence_registry.json",
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "balanced_agent_brief.md",
    "agent_context.md",
]
DIAGNOSTIC_ARMS = "IRRELEVANT_BRIEF,SEARCH_ONLY"


def command_path(name: str) -> Path:
    return ROOT / COMMANDS[name]


def run_script(name: str, args: list[str]) -> int:
    script = command_path(name)
    command = [PYTHON, str(script), *args]
    return subprocess.run(command, cwd=ROOT).returncode


def parse_preflight_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check control/treatment EGAB artifact isolation before an experiment.")
    parser.add_argument("--control", type=Path, required=True)
    parser.add_argument("--treatment", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="Write the preflight JSON report to this path.")
    return parser.parse_args(argv)


def control_artifact_errors(control_root: Path) -> list[str]:
    errors: list[str] = []
    for name in CONTROL_FORBIDDEN_ARTIFACTS:
        path = control_root / name
        if path.exists():
            errors.append(f"control arm must not contain EGAB artifact: {path}")
    return errors


def verify_task_root_payload(task_root: Path) -> tuple[int, dict[str, Any]]:
    result = subprocess.run(
        [PYTHON, str(ROOT / "scripts" / "verify_policy_ir_artifacts.py"), str(task_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {
            "status": "failed",
            "errors": [result.stderr.strip() or result.stdout.strip() or "verify_policy_ir_artifacts.py produced non-JSON output"],
        }
    return result.returncode, payload


def preflight(argv: list[str]) -> int:
    args = parse_preflight_args(argv)
    control_root = args.control.expanduser().resolve()
    treatment_root = args.treatment.expanduser().resolve()
    output_path = args.output.expanduser().resolve() if args.output else None
    errors = control_artifact_errors(control_root)
    verify_code, treatment_payload = verify_task_root_payload(treatment_root)
    if verify_code != 0:
        errors.extend(str(error) for error in treatment_payload.get("errors", []))
    payload = {
        "status": "ok" if not errors else "failed",
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "command": {
            "control": str(control_root),
            "treatment": str(treatment_root),
            "output": str(output_path) if output_path else "",
        },
        "control": {
            "root": str(control_root),
            "status": "ok" if not control_artifact_errors(control_root) else "failed",
            "forbidden_artifacts": CONTROL_FORBIDDEN_ARTIFACTS,
        },
        "treatment": treatment_payload,
        "errors": errors,
    }
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload["report_path"] = str(output_path)
        output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_init_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize an EGAB task directory.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--objective", required=True)
    parser.add_argument("--decision", required=True)
    parser.add_argument("--benchmark", default="")
    parser.add_argument("--metric", default="")
    parser.add_argument("--budget", default="")
    parser.add_argument("--task-regime", default="")
    parser.add_argument("--allowed-edit", action="append", default=[])
    parser.add_argument("--forbidden-edit", action="append", default=[])
    parser.add_argument("--success-rule", default="")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


BOOTSTRAP_DIRS = [
    "source_docs",
    "parsed_docs",
    "paper_notes",
    "evidence_cards",
    "human_figures/candidates",
    "human_figures/final",
    "multi_hop",
    "zotero_library",
    "mcp_sources",
    "deepscientist",
    "frontend",
    "storm",
]

BOOTSTRAP_FILES = {
    "project_context.md": """# Project Context

This file must be reviewed before retrieval.

## Task objective

- <what the downstream agent is trying to improve or decide>

## Benchmark and metric

- Benchmark/protocol:
- Metric and direction:

## Budget and resources

- Time/token/GPU/API budget:

## Allowed and forbidden edits

- Allowed:
- Forbidden:
""",
    "memo_for_review.md": """# Memo For Review

This is the canonical human-editable review surface.

## Task objective

<one sentence>

## Decision to support

<one sentence>

## Recommended route

- Baseline recommendation: <summary>
- Method direction: <summary>
- Avoid for now: <summary>
""",
    "storm/topic_framing.md": """# STORM Topic Framing

## Task objective

<one sentence>
""",
    "evidence_cards/README.md": """# Evidence Cards

Create one normalized card per retained paper.
""",
    "paper_notes/TEMPLATE.md": """# <paper title>

- Citation: <citation or URL>
- Role: `baseline|comparison|inspiration|negative-evidence|low-priority`
""",
}


def write_text_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def bootstrap_task_python(task_root: Path) -> None:
    for directory in BOOTSTRAP_DIRS:
        (task_root / directory).mkdir(parents=True, exist_ok=True)
    for relative_path, content in BOOTSTRAP_FILES.items():
        write_text_if_missing(task_root / relative_path, content)


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def init_task(argv: list[str]) -> int:
    args = parse_init_args(argv)
    task_root = args.task_root.expanduser().resolve()
    base_dir = task_root.parent
    slug = task_root.name
    if not slug or not all(char.islower() or char.isdigit() or char == "-" for char in slug):
        print("task_root basename must use lowercase letters, digits, and hyphens only", file=sys.stderr)
        return 2
    bash_path = shutil.which("bash")
    if bash_path:
        bootstrap = subprocess.run(
            [bash_path, str(ROOT / "scripts" / "init_task_bootstrap.sh"), slug, str(base_dir)],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if bootstrap.returncode != 0:
            if bootstrap.stdout:
                print(bootstrap.stdout, end="")
            if bootstrap.stderr:
                print(bootstrap.stderr, end="", file=sys.stderr)
            return bootstrap.returncode
    else:
        bootstrap_task_python(task_root)
    task_context_path = task_root / "task_context.json"
    if task_context_path.exists() and not args.overwrite:
        context = read_json(task_context_path)
    else:
        context = {}
    context.update(
        {
            "schema_version": 1,
            "task_objective": args.objective,
            "decision": args.decision,
            "benchmark": args.benchmark,
            "metric": args.metric,
            "budget": args.budget,
            "task_regime": args.task_regime,
            "allowed_edits": args.allowed_edit,
            "forbidden_edits": args.forbidden_edit,
            "desired_brief_style": "compact executable route policy grounded in reviewed memo",
            "success_rule": args.success_rule,
        }
    )
    write_json(task_context_path, context)
    project_context_path = task_root / "project_context.md"
    if args.objective and project_context_path.is_file():
        text = project_context_path.read_text(encoding="utf-8")
        marker = "## Task objective\n\n"
        replacement = f"## Task objective\n\n- {args.objective}\n"
        if marker in text and "<what the downstream agent is trying to improve or decide>" in text:
            text = text.replace(
                "## Task objective\n\n- <what the downstream agent is trying to improve or decide>",
                replacement.rstrip(),
            )
            project_context_path.write_text(text, encoding="utf-8")
    payload = {
        "status": "initialized",
        "task_root": str(task_root),
        "task_context": str(task_context_path),
        "project_context": str(project_context_path),
        "memo_for_review": str(task_root / "memo_for_review.md"),
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def run_check(name: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(
        command,
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    payload: dict[str, Any] = {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
    }
    if result.returncode != 0:
        payload["stdout"] = result.stdout[-4000:]
        payload["stderr"] = result.stderr[-4000:]
    return payload


def run_minimal_pipeline_gate_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_copy = Path(tmpdir) / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_copy)
        return run_check(
            "minimal_pipeline_gate",
            [PYTHON, str(ROOT / "egab.py"), "pipeline-gate", str(task_copy), "--overwrite"],
        )


def run_minimal_pipeline_gate_diagnostic_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_copy = Path(tmpdir) / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_copy)
        return run_check(
            "minimal_pipeline_gate_diagnostic_arms",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "pipeline-gate",
                str(task_copy),
                "--overwrite",
                "--diagnostic-arms",
                DIAGNOSTIC_ARMS,
            ],
        )


def run_minimal_batch_coverage_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "tasks" / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_root)
        return run_check(
            "minimal_batch_repair_template_coverage",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "batch-gate",
                str(task_root.parent),
                "--output-dir",
                str(Path(tmpdir) / "batch-gate"),
                "--overwrite",
                "--min-repair-template-coverage",
                "1.0",
            ],
        )


def run_minimal_batch_diagnostic_check() -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as tmpdir:
        task_root = Path(tmpdir) / "tasks" / "task"
        shutil.copytree(DATA_ROOT / "examples" / "minimal" / "task", task_root)
        return run_check(
            "minimal_batch_diagnostic_arms",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "batch-gate",
                str(task_root.parent),
                "--output-dir",
                str(Path(tmpdir) / "batch-gate"),
                "--overwrite",
                "--diagnostic-arms",
                DIAGNOSTIC_ARMS,
                "--min-repair-template-coverage",
                "1.0",
            ],
        )


def is_source_tree() -> bool:
    return (ROOT / "pyproject.toml").is_file() and (ROOT / ".github").is_dir()


def self_test() -> int:
    checks = [
        run_check("doctor", [PYTHON, str(ROOT / "egab.py"), "doctor"]),
        run_check(
            "minimal_example_validate",
            [
                PYTHON,
                str(ROOT / "egab.py"),
                "validate",
                "--policy-ir",
                str(DATA_ROOT / "examples" / "minimal" / "task" / "policy_ir.json"),
                "--route-summary",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "route_trajectory_summary.json"),
                "--process-metrics-by-arm",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "process_metrics_by_arm.json"),
                "--endpoint-metrics-by-arm",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "endpoint_metrics_by_arm.json"),
                "--matched-arm-comparison",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "endpoint_comparison" / "matched_arm_comparison.json"),
                "--experiment-report",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "report" / "experiment_report.json"),
                "--valid-run-summary",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "valid_run_summary.json"),
                "--valid-run-csv",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "main_valid_runs.csv"),
                "--failure-diagnosis",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "failure_diagnosis.json"),
                "--experiment-protocol",
                str(DATA_ROOT / "examples" / "minimal" / "expected" / "experiment_protocol.json"),
            ],
        ),
        run_check("minimal_retrieval_quality", [PYTHON, str(ROOT / "egab.py"), "retrieval-quality", str(DATA_ROOT / "examples" / "minimal" / "task")]),
        run_check("minimal_brief_quality", [PYTHON, str(ROOT / "egab.py"), "brief-quality", str(DATA_ROOT / "examples" / "minimal" / "task")]),
        run_minimal_pipeline_gate_check(),
        run_minimal_pipeline_gate_diagnostic_check(),
        run_minimal_batch_coverage_check(),
        run_minimal_batch_diagnostic_check(),
        run_check("batch_config_example", [PYTHON, str(ROOT / "egab.py"), "batch-gate", "--print-config-example"]),
    ]
    if is_source_tree():
        checks.extend(
            [
                run_check("doc_links", [PYTHON, str(ROOT / "scripts" / "check_doc_links.py")]),
                run_check("repository_manifest", [PYTHON, str(ROOT / "scripts" / "check_repository_manifest.py")]),
                run_check("release_safety", [PYTHON, str(ROOT / "scripts" / "check_release_safety.py")]),
            ]
        )
    failed_checks = [check["name"] for check in checks if check["status"] != "ok"]
    summary = {
        "total": len(checks),
        "passed": len(checks) - len(failed_checks),
        "failed": len(failed_checks),
        "failed_checks": failed_checks,
    }
    status = "ok" if not failed_checks else "failed"
    print(json.dumps({"status": status, "summary": summary, "checks": checks}, ensure_ascii=False, sort_keys=True))
    return 0 if status == "ok" else 1


def config_status(path: Path) -> dict[str, Any]:
    payload: dict[str, Any] = {"path": str(path), "exists": path.is_file(), "status": "ok" if path.is_file() else "missing"}
    if path.is_file():
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            payload["status"] = "invalid_json"
            payload["error"] = str(error)
    return payload


def missing_check_registry_status(path: Path) -> dict[str, Any]:
    payload = config_status(path)
    if payload["status"] != "ok":
        return payload
    registry_payload = load_missing_check_registry_payload(path)
    if registry_payload["status"] != "ok":
        payload["status"] = "invalid_schema"
        payload["recommended_key_count"] = registry_payload["recommended_key_count"]
        payload["findings"] = registry_payload["findings"]
        return payload
    payload["recommended_key_count"] = registry_payload["recommended_key_count"]
    payload["findings"] = []
    return payload


def repair_templates_status(path: Path, registry_path: Path) -> dict[str, Any]:
    payload = config_status(path)
    if payload["status"] != "ok":
        return payload
    validation = validate_default_repair_templates(path, registry_path)
    payload.update(
        {
            "status": validation["status"],
            "template_count": validation["template_count"],
            "findings": validation["findings"],
            "warnings": validation["warnings"],
        }
    )
    return payload


def validate_default_repair_templates(path: Path, registry_path: Path) -> dict[str, Any]:
    return validate_repair_templates_payload(path, registry_path)


def installed_project_root() -> str | None:
    try:
        distribution = importlib.metadata.distribution("evidence-guided-agent-briefing")
        direct_url_text = distribution.read_text("direct_url.json")
    except importlib.metadata.PackageNotFoundError:
        return None
    if not direct_url_text:
        return None
    try:
        payload = json.loads(direct_url_text)
    except json.JSONDecodeError:
        return None
    url = payload.get("url")
    if not isinstance(url, str):
        return None
    parsed = urlparse(url)
    if parsed.scheme != "file":
        return None
    return str(Path(unquote(parsed.path)).resolve())


def installed_root_matches_current_repo(installed_root: str | None) -> bool | None:
    if installed_root is None:
        return None
    installed_path = Path(installed_root)
    if installed_path.suffix == ".whl":
        return None
    return installed_root == str(ROOT)


def environment_status() -> dict[str, Any]:
    console_path = shutil.which("egab")
    installed_root = installed_project_root()
    console_probe = None
    if console_path:
        probe = subprocess.run(
            [console_path, "--version"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        console_probe = {
            "returncode": probe.returncode,
            "stdout": probe.stdout.strip(),
            "stderr": probe.stderr.strip(),
        }
    return {
        "module_path": str(Path(__file__).resolve()),
        "console_command": "available" if console_path else "not_on_path",
        "console_path": console_path,
        "console_probe": console_probe,
        "installed_project_root": installed_root,
        "console_root_match": installed_root_matches_current_repo(installed_root),
    }


def doctor() -> int:
    repair_templates_path = DATA_ROOT / "configs" / "repair_templates.json"
    missing_check_registry_path = DATA_ROOT / "configs" / "missing_check_registry.json"
    environment = environment_status()
    payload = {
        "status": "ok",
        "version": VERSION,
        "root": str(ROOT),
        "data_root": str(DATA_ROOT),
        "commands": {"init": "egab.py init", "self-test": "egab.py self-test", "preflight": "egab.py preflight", **COMMANDS},
        "environment": environment,
        "missing_scripts": [
            script for script in COMMANDS.values() if not (ROOT / script).is_file()
        ],
        "config": {
            "repair_templates": repair_templates_status(repair_templates_path, missing_check_registry_path),
            "missing_check_registry": missing_check_registry_status(missing_check_registry_path),
        },
    }
    console_failed = environment["console_probe"] is not None and environment["console_probe"]["returncode"] != 0
    root_mismatch = environment["console_root_match"] is False
    if (
        payload["missing_scripts"]
        or any(item["status"] != "ok" for item in payload["config"].values())
        or console_failed
        or root_mismatch
    ):
        payload["status"] = "failed"
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog='Start: egab collaborate --knowledge ./knowledge. '
               'Utilities: doctor, self-test. Advanced research commands: docs/cli-reference.md.')
    parser.add_argument("--version", action="store_true", help="Print EGAB CLI version.")
    parser.add_argument("command", nargs="?", metavar="COMMAND",
                        choices=["doctor", "self-test", "init", "preflight", *COMMANDS],
                        help="collaborate with a main agent, doctor, self-test, or a research command")
    parser.add_argument("args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"egab {VERSION}")
        return 0
    if args.command == "doctor":
        return doctor()
    if args.command == "init":
        return init_task(args.args)
    if args.command == "preflight":
        return preflight(args.args)
    if args.command == "self-test":
        return self_test()
    if args.command == "collaborate":
        from scripts.run_collaboration import main as collaborate
        return collaborate(args.args)
    if args.command == "coverage-contract":
        from scripts.epistemic_coverage_contract import main as coverage_contract
        return coverage_contract(args.args)
    if args.command == "run":
        # Keep paths relative to the invoking workspace, including after wheel
        # installation. Legacy research commands retain their original cwd.
        from scripts.run_agent import main as run_agent
        return run_agent(args.args)
    if args.command in COMMANDS:
        return run_script(args.command, args.args)
    print('Start with `egab collaborate --knowledge ./knowledge`, or `egab --help`.', file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
