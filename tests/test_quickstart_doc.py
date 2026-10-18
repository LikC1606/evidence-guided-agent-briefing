#!/usr/bin/env python3

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_archived_quickstart_preserves_collaborator_flow() -> None:
    path = ROOT / "history/snapshots/docs/quickstart.md"
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    required = [
        "# Evidence-Guided Experiment Planning Quickstart",
        "python -m pip install -e .",
        "egab self-test",
        "console_root_match",
        "installed_project_root",
        "egab init",
        "egab protocol",
        "egab arm-artifacts",
        "scripts/run_default_briefing_pipeline.py",
        "memo_for_review.md",
        "reviewed_memo_v2.md",
        "agent_brief.md",
        "scripts/verify_policy_ir_artifacts.py",
        "scripts/analyze_route_trajectory.py",
        "scripts/aggregate_process_metrics.py",
        "scripts/aggregate_endpoint_metrics.py",
        "scripts/compare_matched_arms.py",
        "scripts/generate_experiment_report.py",
        "scripts/curate_valid_runs.py",
        "control",
        "treatment",
        "matched seeds",
        "equal budget",
        "--arms NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
        "--control-arm FREE_TEXT_BRIEF",
        "--treatment-arm VERIFIED_POLICY_BRIEF",
        "primary comparison",
        "route_taxonomy",
        "dynamic_task_derived",
        "Route Taxonomy Audit",
        "Route Taxonomy Summary",
        "Diagnostic Arm Summary",
        "Diagnostic Arm Audit",
        "route_taxonomy_mismatch",
        "pipeline-gate literature/task-bootstrap/demo-task --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY",
        "batch-gate literature/task-bootstrap --output-dir artifacts/batch-gate --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY",
    ]
    for needle in required:
        assert needle in text
    forbidden = [
        "TODO",
        "TBD",
        "<fill",
        "your-token",
        "OPENAI" + "_API_KEY",
        "--arms CONTROL,EGAB",
        "--control-arm CONTROL",
        "--treatment-arm EGAB",
    ]
    for needle in forbidden:
        assert needle not in text


def test_current_quickstart_covers_offline_operation_flow_and_history() -> None:
    text = (ROOT / "docs/quickstart.md").read_text(encoding="utf-8")
    required = [
        "RESEARCH_STATUS.md",
        "python -m pip install -e .",
        "egab doctor",
        "egab self-test",
        "egab operation-memory demo --out",
        "egab operation-study demo --out",
        "operation-memory.md",
        "operation-study.md",
        "appworld-episode.md",
        "appworld-study.md",
        "os-interaction-episode.md",
        "make check",
        "make release-check",
        "cli-reference.md",
        "../history/README.md",
        "演示不调用模型",
        "合成结果仅用于检查",
    ]
    for needle in required:
        assert needle in text


def test_readme_links_to_quickstart() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/quickstart.md" in readme


def test_readme_points_to_current_research_and_history() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    required = [
        "docs/RESEARCH_STATUS.md",
        "docs/operation-memory.md",
        "docs/operation-study.md",
        "docs/egab-action-knowledge-research-20261016.md",
        "docs/cli-reference.md",
        "history/README.md",
        "当前尚未验证可推广的任务表现提升",
        "make release-check",
    ]
    for needle in required:
        assert needle in readme


def test_cli_reference_covers_paper_experiment_command_chain() -> None:
    cli_reference = (ROOT / "docs" / "cli-reference.md").read_text(encoding="utf-8")
    required = [
        "egab protocol",
        "egab arm-artifacts",
        "python egab.py pipeline-gate <task_root> --overwrite --diagnostic-arms IRRELEVANT_BRIEF,SEARCH_ONLY",
        "python egab.py batch-gate <tasks_root>",
        "egab process-metrics",
        "egab endpoint-metrics",
        "egab compare",
        "egab report",
        "experiment_report.json",
        "python scripts/check_wheel_build.py",
        "python scripts/check_wheel_install.py",
        "missing_required_suffixes",
    ]
    for needle in required:
        assert needle in cli_reference


def test_repository_map_links_to_quickstart() -> None:
    repo_map = (ROOT / "docs" / "repository-map.md").read_text(encoding="utf-8")
    assert "(quickstart.md)" in repo_map


def test_repository_map_covers_operation_runtime_and_history() -> None:
    repo_map = (ROOT / "docs" / "repository-map.md").read_text(encoding="utf-8")

    required = [
        "RESEARCH_STATUS.md",
        "scripts/operation_memory.py",
        "scripts/operation_study.py",
        "scripts/fire_operation_adapter.py",
        "scripts/appworld_episode.py",
        "scripts/appworld_study.py",
        "scripts/os_interaction_episode.py",
        "cli-reference.md",
        "examples/operation-memory/",
        "../history/README.md",
        "../history/snapshots/docs/repository-map.md",
    ]
    for needle in required:
        assert needle in repo_map


def test_archived_repository_map_preserves_release_and_batch_tool_index() -> None:
    repo_map = (ROOT / "history/snapshots/docs/repository-map.md").read_text(encoding="utf-8")
    required = [
        "scripts/run_self_test_with_summary.py",
        "scripts/check_release_safety.py",
        "scripts/check_release_cleanliness.py",
        "scripts/plan_release_cleanup.py",
        "scripts/run_pipeline_gate.py",
        "scripts/run_batch_pipeline_gate.py",
        "scripts/generate_experiment_protocol.py",
        "scripts/generate_arm_artifacts.py",
        "scripts/aggregate_process_metrics.py",
        "scripts/aggregate_endpoint_metrics.py",
        "scripts/compare_matched_arms.py",
        "scripts/generate_experiment_report.py",
        "schemas/process_metrics_by_arm.schema.json",
        "schemas/endpoint_metrics_by_arm.schema.json",
        "schemas/matched_arm_comparison.schema.json",
        "schemas/experiment_report.schema.json",
        "experiment_report.json",
        "proxy_review_not_human_validation",
        "configs/repair_templates.json",
        "configs/missing_check_registry.json",
        "docs/repair-template-schema.md",
        "docs/venue-readiness-roadmap.md",
    ]
    for needle in required:
        assert needle in repo_map
