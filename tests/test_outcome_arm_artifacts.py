#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def evidence_mechanism_card(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.evidence_mechanism_card.v1",
        "evidence_id": evidence_id,
        "evidence_type": "support",
        "source": "test_fixture",
        "title": "Algorithmic route evidence",
        "source_kind": "test_fixture",
        "route_families": ["algorithmic_route"],
        "mechanisms": ["algorithm_or_heuristic"],
        "mechanism_evidence": [
            {
                "mechanism": "algorithm_or_heuristic",
                "support_level": "explicit_route_family_spec",
                "evidence": ["algorithmic route changes benchmark behavior"],
            }
        ],
        "applicability_conditions": ["Metric, budget, and edit surface match the task contract."],
        "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
        "edit_surface_hint": "model.py",
        "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
        "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
    }


def route_evidence_mechanism_binding(evidence_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.route_evidence_mechanism_binding.v1",
        "route_id": "algorithmic_route_0",
        "rank": 1,
        "family": "algorithmic_route",
        "label": "Algorithmic route",
        "supporting_evidence_ids": [evidence_id],
        "route_mechanisms": ["algorithm_or_heuristic"],
        "linked_mechanisms": ["algorithm_or_heuristic"],
        "evidence_links": [
            {
                "evidence_id": evidence_id,
                "status": "linked",
                "mechanisms": ["algorithm_or_heuristic"],
                "matched_route_mechanisms": ["algorithm_or_heuristic"],
                "metric_hypothesis": "Test whether algorithm_or_heuristic changes the declared metric under the task contract.",
                "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
            }
        ],
        "status": "ok",
        "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
    }


def route_execution_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.route_execution_contract.v1",
        "required_execution_mode": "artifact_backed_experiment",
        "required_artifacts": ["implementation_trace.md", "validation_report.json", "result_summary.json"],
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
            ],
        },
        "forbidden_shortcuts": [
            "Do not claim the preferred route was executed unless the required artifacts exist.",
            "Do not change evaluator, data, metric parser, budget, or hidden-reference access rules.",
        ],
    }


def write_source_bundle(source_root: Path) -> None:
    free_text_dir = source_root / "arm_artifacts" / "FREE_TEXT_BRIEF"
    verified_dir = source_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF"
    free_text_dir.mkdir(parents=True)
    verified_dir.mkdir(parents=True)
    (free_text_dir / "free_text_brief.md").write_text("# Free text\n", encoding="utf-8")
    write_json(
        free_text_dir / "mount_manifest.json",
        {"arm": "FREE_TEXT_BRIEF", "mount_files": ["free_text_brief.md"]},
    )
    (verified_dir / "agent_brief.md").write_text("# Agent brief\n", encoding="utf-8")
    write_json(
        verified_dir / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Improve benchmark under equal budget.",
            "evidence_cards": [{"evidence_id": "E_ROUTE"}],
            "evidence_mechanism_cards": [evidence_mechanism_card("E_ROUTE")],
            "route_evidence_mechanism_bindings": [route_evidence_mechanism_binding("E_ROUTE")],
            "route_clusters": [
                {
                    "family": "algorithmic_route",
                    "supporting_evidence_ids": ["E_ROUTE"],
                    "mechanisms": ["algorithm_or_heuristic"],
                    "mechanism_evidence": [
                        {
                            "mechanism": "algorithm_or_heuristic",
                            "support_level": "explicit_route_family_spec",
                            "evidence": ["algorithmic route changes benchmark behavior"],
                        }
                    ],
                    "execution_contract": route_execution_contract(),
                }
            ],
            "review_actions": {},
            "route_taxonomy": {
                "mode": "dynamic_task_derived",
                "lm_domain_pack_used": False,
                "route_families": {"algorithmic_route": "Algorithmic route"},
            },
            "pivot_rules": ["pivot after invalid route"],
            "avoid_list": ["do not change evaluator"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
            "abstention": {"no_strong_route_available": False, "reason": ""},
            "generated_artifacts": {"agent_brief": "agent_brief.md", "evidence_mechanism_cards": "evidence_mechanism_cards.json"},
        },
    )
    write_json(
        verified_dir / "mount_manifest.json",
        {
            "arm": "VERIFIED_POLICY_BRIEF",
            "mount_files": ["agent_brief.md", "policy_ir.json"],
            "selected_agent_brief_candidate": {
                "present": True,
                "status": "ok",
                "selected_candidate_id": "balanced_execution_packet",
                "task_contract_present": True,
                "future_only_repair_spec_audit": {
                    "action_count": 1,
                    "spec_count": 1,
                    "required_fields_present": True,
                    "missing_fields": [],
                    "validation_gates": ["validate_policy_ir"],
                },
            },
        },
    )


def write_source_map(path: Path, task_root: Path, source_root: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["task_root", "artifact_source_root"])
        writer.writeheader()
        writer.writerow({"task_root": str(task_root), "artifact_source_root": str(source_root)})


def matrix_for(task_root: Path, workspaces: dict[str, Path]) -> dict[str, object]:
    return {
        "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
        "status": "ok",
        "binding_slot_count": 1,
        "run_count": 3,
        "matched_factors": {"budget": "50 rounds"},
        "runs": [
            {
                "run_id": "run_no",
                "arm": "NO_BRIEF",
                "task_root": str(task_root),
                "workspace": str(workspaces["NO_BRIEF"]),
                "must_mount": [],
                "must_not_mount": ["agent_brief.md", "policy_ir.json", "free_text_brief.md"],
            },
            {
                "run_id": "run_free",
                "arm": "FREE_TEXT_BRIEF",
                "task_root": str(task_root),
                "workspace": str(workspaces["FREE_TEXT_BRIEF"]),
                "must_mount": ["free_text_brief.md"],
                "must_not_mount": ["agent_brief.md", "policy_ir.json"],
            },
            {
                "run_id": "run_verified",
                "arm": "VERIFIED_POLICY_BRIEF",
                "task_root": str(task_root),
                "workspace": str(workspaces["VERIFIED_POLICY_BRIEF"]),
                "must_mount": ["agent_brief.md", "policy_ir.json"],
                "must_not_mount": [],
            },
        ],
    }


def test_outcome_arm_artifacts_materializes_only_allowed_workspace_files(tmp_path: Path) -> None:
    task_root = tmp_path / "clean_task"
    source_root = tmp_path / "egab_source"
    task_root.mkdir()
    write_source_bundle(source_root)
    workspaces = {
        "NO_BRIEF": tmp_path / "runs" / "no",
        "FREE_TEXT_BRIEF": tmp_path / "runs" / "free",
        "VERIFIED_POLICY_BRIEF": tmp_path / "runs" / "verified",
    }
    for workspace in workspaces.values():
        workspace.mkdir(parents=True)
    matrix_path = tmp_path / "matrix.json"
    source_map = tmp_path / "artifact_sources.csv"
    write_json(matrix_path, matrix_for(task_root, workspaces))
    write_source_map(source_map, task_root, source_root)

    completed = run_cli(
        "outcome-arm-artifacts",
        "--matrix-json",
        str(matrix_path),
        "--artifact-source-map",
        str(source_map),
        "--output-dir",
        str(tmp_path / "out"),
        "--overwrite",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["mounted_run_count"] == 2
    assert payload["no_mount_run_count"] == 1
    assert not (workspaces["NO_BRIEF"] / "agent_brief.md").exists()
    assert not (workspaces["NO_BRIEF"] / "policy_ir.json").exists()
    assert (workspaces["FREE_TEXT_BRIEF"] / "free_text_brief.md").is_file()
    assert not (workspaces["FREE_TEXT_BRIEF"] / "agent_brief.md").exists()
    assert not (workspaces["FREE_TEXT_BRIEF"] / "policy_ir.json").exists()
    assert (workspaces["VERIFIED_POLICY_BRIEF"] / "agent_brief.md").is_file()
    assert (workspaces["VERIFIED_POLICY_BRIEF"] / "policy_ir.json").is_file()
    assert (workspaces["VERIFIED_POLICY_BRIEF"] / "egab_mount_audit.json").is_file()
    assert not (workspaces["VERIFIED_POLICY_BRIEF"] / "free_text_brief.md").exists()
    mount_audit = json.loads((workspaces["VERIFIED_POLICY_BRIEF"] / "egab_mount_audit.json").read_text(encoding="utf-8"))
    assert mount_audit["selected_agent_brief_candidate"]["selected_candidate_id"] == "balanced_execution_packet"
    assert mount_audit["selected_agent_brief_candidate"]["future_only_repair_spec_audit"]["validation_gates"] == [
        "validate_policy_ir"
    ]
    report = json.loads((tmp_path / "out" / "outcome_arm_artifacts.json").read_text(encoding="utf-8"))
    assert report["status"] == "ok"
    assert report["errors"] == []
    updated = json.loads(
        (tmp_path / "out" / "outcome_bound_benchmark_run_matrix_with_arm_artifacts.json").read_text(encoding="utf-8")
    )
    assert updated["arm_artifacts_materialized"] is True
    verified_run = next(run for run in updated["runs"] if run["arm"] == "VERIFIED_POLICY_BRIEF")
    assert verified_run["mount_audit"].endswith("egab_mount_audit.json")


def test_outcome_arm_artifacts_rejects_polluted_task_root(tmp_path: Path) -> None:
    task_root = tmp_path / "clean_task"
    source_root = tmp_path / "egab_source"
    workspace = tmp_path / "runs" / "free"
    task_root.mkdir()
    workspace.mkdir(parents=True)
    (task_root / "policy_ir.json").write_text("{}\n", encoding="utf-8")
    write_source_bundle(source_root)
    matrix_path = tmp_path / "matrix.json"
    source_map = tmp_path / "artifact_sources.csv"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "runs": [
                {
                    "run_id": "run_free",
                    "arm": "FREE_TEXT_BRIEF",
                    "task_root": str(task_root),
                    "workspace": str(workspace),
                    "must_mount": ["free_text_brief.md"],
                    "must_not_mount": ["agent_brief.md", "policy_ir.json"],
                }
            ],
        },
    )
    write_source_map(source_map, task_root, source_root)

    completed = run_cli(
        "outcome-arm-artifacts",
        "--matrix-json",
        str(matrix_path),
        "--artifact-source-map",
        str(source_map),
        "--output-dir",
        str(tmp_path / "out"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    report = json.loads((tmp_path / "out" / "outcome_arm_artifacts.json").read_text(encoding="utf-8"))
    assert any("task_root contains forbidden EGAB artifact: policy_ir.json" in error for error in report["errors"])
    assert not (workspace / "free_text_brief.md").exists()


def test_outcome_arm_artifacts_rejects_malformed_no_brief_mount_contract(tmp_path: Path) -> None:
    task_root = tmp_path / "clean_task"
    source_root = tmp_path / "egab_source"
    workspace = tmp_path / "runs" / "no"
    task_root.mkdir()
    workspace.mkdir(parents=True)
    write_source_bundle(source_root)
    matrix_path = tmp_path / "matrix.json"
    source_map = tmp_path / "artifact_sources.csv"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "runs": [
                {
                    "run_id": "run_no",
                    "arm": "NO_BRIEF",
                    "task_root": str(task_root),
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md"],
                    "must_not_mount": ["policy_ir.json"],
                }
            ],
        },
    )
    write_source_map(source_map, task_root, source_root)

    completed = run_cli(
        "outcome-arm-artifacts",
        "--matrix-json",
        str(matrix_path),
        "--artifact-source-map",
        str(source_map),
        "--output-dir",
        str(tmp_path / "out"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    report = json.loads((tmp_path / "out" / "outcome_arm_artifacts.json").read_text(encoding="utf-8"))
    assert any("must_mount ['agent_brief.md'] does not match NO_BRIEF contract []" in error for error in report["errors"])


def test_outcome_arm_artifacts_rejects_invalid_verified_policy_source(tmp_path: Path) -> None:
    task_root = tmp_path / "clean_task"
    source_root = tmp_path / "egab_source"
    workspace = tmp_path / "runs" / "verified"
    task_root.mkdir()
    workspace.mkdir(parents=True)
    write_source_bundle(source_root)
    write_json(source_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "policy_ir.json", {"contract_version": "egab.policy_ir.v1"})
    matrix_path = tmp_path / "matrix.json"
    source_map = tmp_path / "artifact_sources.csv"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "runs": [
                {
                    "run_id": "run_verified",
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "task_root": str(task_root),
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                }
            ],
        },
    )
    write_source_map(source_map, task_root, source_root)

    completed = run_cli(
        "outcome-arm-artifacts",
        "--matrix-json",
        str(matrix_path),
        "--artifact-source-map",
        str(source_map),
        "--output-dir",
        str(tmp_path / "out"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    report = json.loads((tmp_path / "out" / "outcome_arm_artifacts.json").read_text(encoding="utf-8"))
    assert any("source policy_ir.json contract error" in error for error in report["errors"])
    assert not (workspace / "policy_ir.json").exists()
