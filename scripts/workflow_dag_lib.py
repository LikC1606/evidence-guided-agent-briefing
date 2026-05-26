#!/usr/bin/env python3

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path


def artifact_specs(task_root: Path) -> dict[str, dict[str, object]]:
    return {
        "question_tree_md": {"path": task_root / "question_tree.md", "kind": "file", "producer": "upstream_input"},
        "evidence_cards_dir": {"path": task_root / "evidence_cards", "kind": "directory", "producer": "upstream_input"},
        "memo_for_review_md": {"path": task_root / "memo_for_review.md", "kind": "file", "producer": "upstream_input"},
        "reviewed_memo_v2_md": {"path": task_root / "reviewed_memo_v2.md", "kind": "file", "producer": "upstream_input"},
        "agent_brief_v2_md": {"path": task_root / "agent_brief_v2.md", "kind": "file", "producer": "upstream_input"},
        "literature_status_md": {"path": task_root / "literature_status.md", "kind": "file", "producer": "upstream_input"},
        "evidence_registry_json": {"path": task_root / "evidence_registry.json", "kind": "file", "producer": "build_evidence_registry"},
        "evidence_registry_md": {"path": task_root / "evidence_registry.md", "kind": "file", "producer": "build_evidence_registry"},
        "coverage_matrix_md": {"path": task_root / "coverage_matrix.md", "kind": "file", "producer": "build_coverage_matrix"},
        "gap_audit_md": {"path": task_root / "gap_audit.md", "kind": "file", "producer": "build_gap_audit"},
        "topic_graph_json": {"path": task_root / "topic_graph.json", "kind": "file", "producer": "build_topic_hierarchy"},
        "section_map_md": {"path": task_root / "section_map.md", "kind": "file", "producer": "build_topic_hierarchy"},
        "question_to_section_map_json": {"path": task_root / "question_to_section_map.json", "kind": "file", "producer": "build_topic_hierarchy"},
        "evidence_to_section_map_json": {"path": task_root / "evidence_to_section_map.json", "kind": "file", "producer": "build_topic_hierarchy"},
        "topic_candidate_pool_json": {"path": task_root / "topic_candidate_pool.json", "kind": "file", "producer": "build_candidate_pools"},
        "section_candidate_pool_json": {"path": task_root / "section_candidate_pool.json", "kind": "file", "producer": "build_candidate_pools"},
        "question_candidate_pool_json": {"path": task_root / "question_candidate_pool.json", "kind": "file", "producer": "build_candidate_pools"},
        "recent_delta_refresh_json": {"path": task_root / "recent_delta_refresh.json", "kind": "file", "producer": "build_recency_delta_refresh"},
        "recent_delta_report_md": {"path": task_root / "recent_delta_report.md", "kind": "file", "producer": "build_recency_delta_refresh"},
        "staleness_status_json": {"path": task_root / "staleness_status.json", "kind": "file", "producer": "build_recency_delta_refresh"},
        "repair_state_json": {"path": task_root / "repair_state.json", "kind": "file", "producer": "build_repair_state"},
        "repair_plan_json": {"path": task_root / "repair_plan.json", "kind": "file", "producer": "plan_question_repairs"},
        "repair_logs_dir": {"path": task_root / "repair_logs", "kind": "directory", "producer": "run_question_repairs"},
        "bootstrap_artifact_evaluation_json": {"path": task_root / "bootstrap_artifact_evaluation.json", "kind": "file", "producer": "evaluate_bootstrap_artifacts"},
        "agent_brief_candidate_manifest_json": {"path": task_root / "agent_brief_candidates" / "candidate_manifest.json", "kind": "file", "producer": "generate_agent_brief_candidates"},
        "agent_brief_candidates_dir": {"path": task_root / "agent_brief_candidates", "kind": "directory", "producer": "generate_agent_brief_candidates"},
        "selected_agent_brief_candidate_json": {"path": task_root / "selected_agent_brief_candidate.json", "kind": "file", "producer": "select_agent_brief_candidate"},
        "selected_agent_brief_md": {"path": task_root / "selected_agent_brief.md", "kind": "file", "producer": "select_agent_brief_candidate"},
        "agent_context_md": {"path": task_root / "agent_context.md", "kind": "file", "producer": "compile_agent_context"},
        "compile_manifest_json": {"path": task_root / "agent_context.compile_manifest.json", "kind": "file", "producer": "compile_agent_context"},
        "bootstrap_state_json": {"path": task_root / "bootstrap_state.json", "kind": "file", "producer": "build_bootstrap_state"},
        "workflow_dag_json": {"path": task_root / "workflow_dag.json", "kind": "file", "producer": "build_workflow_dag"},
        "artifact_lineage_json": {"path": task_root / "artifact_lineage.json", "kind": "file", "producer": "build_workflow_dag"},
    }


def step_specs(skill_scripts: Path) -> list[dict[str, object]]:
    return [
        {"step_id": "validate_question_tree", "script": skill_scripts / "validate_question_tree.py", "consumes": ["question_tree_md"], "produces": [], "optional": False, "stage": 0},
        {"step_id": "build_evidence_registry", "script": skill_scripts / "build_evidence_registry.py", "consumes": ["evidence_cards_dir"], "produces": ["evidence_registry_json", "evidence_registry_md"], "optional": False, "stage": 1},
        {"step_id": "build_coverage_matrix", "script": skill_scripts / "build_coverage_matrix.py", "consumes": ["question_tree_md", "evidence_registry_json"], "produces": ["coverage_matrix_md"], "optional": False, "stage": 2},
        {"step_id": "build_gap_audit", "script": skill_scripts / "build_gap_audit.py", "consumes": ["coverage_matrix_md"], "produces": ["gap_audit_md"], "optional": False, "stage": 3},
        {"step_id": "build_topic_hierarchy", "script": skill_scripts / "build_topic_hierarchy.py", "consumes": ["question_tree_md", "evidence_registry_json"], "produces": ["topic_graph_json", "section_map_md", "question_to_section_map_json", "evidence_to_section_map_json"], "optional": False, "stage": 4},
        {"step_id": "build_candidate_pools", "script": skill_scripts / "build_candidate_pools.py", "consumes": ["question_tree_md", "evidence_registry_json", "coverage_matrix_md", "topic_graph_json", "question_to_section_map_json", "evidence_to_section_map_json"], "produces": ["topic_candidate_pool_json", "section_candidate_pool_json", "question_candidate_pool_json"], "optional": False, "stage": 5},
        {"step_id": "build_recency_delta_refresh", "script": skill_scripts / "build_recency_delta_refresh.py", "consumes": ["question_tree_md", "evidence_registry_json", "coverage_matrix_md"], "produces": ["recent_delta_refresh_json", "recent_delta_report_md", "staleness_status_json"], "optional": False, "stage": 6},
        {"step_id": "build_repair_state", "script": skill_scripts / "build_repair_state.py", "consumes": ["question_tree_md", "coverage_matrix_md", "gap_audit_md", "evidence_registry_json"], "produces": ["repair_state_json"], "optional": True, "stage": 7},
        {"step_id": "plan_question_repairs", "script": skill_scripts / "plan_question_repairs.py", "consumes": ["repair_state_json"], "produces": ["repair_plan_json"], "optional": True, "stage": 8},
        {"step_id": "run_question_repairs", "script": skill_scripts / "run_question_repairs.py", "consumes": ["repair_state_json", "repair_plan_json"], "produces": ["repair_state_json", "repair_logs_dir"], "optional": True, "stage": 9},
        {"step_id": "evaluate_bootstrap_artifacts", "script": skill_scripts / "evaluate_bootstrap_artifacts.py", "consumes": ["question_tree_md", "coverage_matrix_md", "gap_audit_md", "reviewed_memo_v2_md", "agent_brief_v2_md", "repair_state_json"], "produces": ["bootstrap_artifact_evaluation_json"], "optional": True, "stage": 10},
        {"step_id": "generate_agent_brief_candidates", "script": skill_scripts / "generate_agent_brief_candidates.py", "consumes": ["reviewed_memo_v2_md", "coverage_matrix_md", "gap_audit_md"], "produces": ["agent_brief_candidate_manifest_json", "agent_brief_candidates_dir"], "optional": True, "stage": 11},
        {"step_id": "select_agent_brief_candidate", "script": skill_scripts / "select_agent_brief_candidate.py", "consumes": ["agent_brief_candidate_manifest_json", "bootstrap_artifact_evaluation_json", "repair_state_json"], "produces": ["selected_agent_brief_candidate_json", "selected_agent_brief_md"], "optional": True, "stage": 12},
        {"step_id": "compile_agent_context", "script": skill_scripts / "compile_agent_context.py", "consumes": ["memo_for_review_md", "reviewed_memo_v2_md", "agent_brief_v2_md", "coverage_matrix_md", "gap_audit_md", "literature_status_md"], "produces": ["agent_context_md", "compile_manifest_json", "literature_status_md"], "optional": False, "stage": 13},
        {"step_id": "build_bootstrap_state", "script": skill_scripts / "build_bootstrap_state.py", "consumes": ["question_tree_md", "coverage_matrix_md", "gap_audit_md", "compile_manifest_json", "repair_state_json", "topic_candidate_pool_json", "section_candidate_pool_json", "question_candidate_pool_json"], "produces": ["bootstrap_state_json"], "optional": True, "stage": 14},
        {"step_id": "build_workflow_dag", "script": skill_scripts / "build_workflow_dag.py", "consumes": [], "produces": ["workflow_dag_json", "artifact_lineage_json"], "optional": False, "stage": 15},
    ]


def topological_step_order(steps: list[dict[str, object]], artifacts: dict[str, dict[str, object]]) -> list[str]:
    stage_by_step = {str(step["step_id"]): int(step.get("stage", 999)) for step in steps}
    producer_for = {artifact_id: spec["producer"] for artifact_id, spec in artifacts.items() if spec["producer"] != "upstream_input"}
    deps: dict[str, set[str]] = {}
    reverse: dict[str, set[str]] = defaultdict(set)
    for step in steps:
        step_id = str(step["step_id"])
        step_deps = set()
        for artifact_id in step.get("consumes", []):
            producer = producer_for.get(str(artifact_id))
            if producer and producer != step_id:
                step_deps.add(producer)
        deps[step_id] = step_deps
        for dep in step_deps:
            reverse[dep].add(step_id)
    queue = deque(sorted((step["step_id"] for step in steps if not deps[str(step["step_id"])]), key=lambda item: (stage_by_step[item], str(item))))
    order: list[str] = []
    while queue:
        current = queue.popleft()
        order.append(current)
        newly_ready = []
        for child in sorted(reverse.get(current, set()), key=lambda item: (stage_by_step[item], str(item))):
            deps[child].discard(current)
            if not deps[child]:
                newly_ready.append(child)
        if newly_ready:
            merged = sorted(list(queue) + newly_ready, key=lambda item: (stage_by_step[item], str(item)))
            queue = deque(merged)
    if len(order) != len(steps):
        raise SystemExit("workflow DAG contains a cycle")
    return order


def consumer_map(steps: list[dict[str, object]]) -> dict[str, list[str]]:
    mapping: dict[str, list[str]] = defaultdict(list)
    for step in steps:
        step_id = str(step["step_id"])
        for artifact_id in step.get("consumes", []):
            mapping[str(artifact_id)].append(step_id)
    return {artifact_id: sorted(step_ids) for artifact_id, step_ids in mapping.items()}
