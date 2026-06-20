#!/usr/bin/env python3

from __future__ import annotations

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


def write_readiness_inputs(tmp_path: Path, *, ready: bool) -> dict[str, Path]:
    effect = tmp_path / "effect_probability.json"
    plan = tmp_path / "outcome_collection_plan.json"
    catalog = tmp_path / "task_catalog.json"
    candidates = tmp_path / "outcome_binding_candidates.json"
    validation = tmp_path / "bindings_validation.json"
    write_json(
        effect,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "passed" if ready else "insufficient",
            "passed": ready,
            "global_generalization_claim": ready,
            "require_unseen_task_readiness": ready,
            "profile_task_cross_coverage": {
                "one_to_one_profile_task_confounding_risk": False,
                "qualified_profile_task_pairs": 4 if ready else 0,
                "claim_risk": "",
            },
            "gap_to_target": {"minimum_additional_outcomes_needed": 0 if ready else 21},
        },
    )
    write_json(
        plan,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "execution_requirements": {"task_binding_slot_count": 1},
            "task_binding_slots": [{"profile_bucket": "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower"}],
        },
    )
    write_json(
        catalog,
        {
            "contract_version": "egab.task_catalog.v1",
            "status": "ok",
            "task_count": 1,
            "profile_ready_count": 1 if ready else 0,
            "repair_row_count": 0 if ready else 3,
            "template_or_example_count": 0 if ready else 1,
            "tasks": [],
        },
    )
    write_json(
        candidates,
        {
            "contract_version": "egab.outcome_binding_candidates.v1",
            "status": "ok",
            "slot_count": 1,
            "candidate_binding_count": 1 if ready else 0,
            "unbound_candidate_slot_count": 0 if ready else 1,
        },
    )
    write_json(
        validation,
        {
            "contract_version": "egab.outcome_task_bindings_validation.v1",
            "status": "ok" if ready else "failed",
            "expected_slot_count": 1,
            "bound_count": 1 if ready else 0,
            "unbound_count": 0 if ready else 1,
        },
    )
    return {
        "effect": effect,
        "plan": plan,
        "catalog": catalog,
        "candidates": candidates,
        "validation": validation,
    }


def test_outcome_readiness_reports_task_profile_blocker(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=False)
    output_dir = tmp_path / "readiness"

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(output_dir),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "task_profile_repairs"
    report = json.loads((output_dir / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["repair_row_count"] == 3
    assert report["checks"]["candidate_binding_count"] == 0
    assert report["ready_for_probability_claim"] is False
    assert (output_dir / "outcome_readiness.md").is_file()

    strict = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "strict_readiness"),
        "--fail-on-not-ready",
    )
    assert strict.returncode == 1


def test_outcome_readiness_reports_execution_blocker(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=False)
    catalog = json.loads(paths["catalog"].read_text(encoding="utf-8"))
    catalog["profile_ready_count"] = 0
    catalog["repair_row_count"] = 0
    catalog["template_or_example_count"] = 0
    catalog["execution_blocked_count"] = 1
    write_json(paths["catalog"], catalog)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "task_execution_blocked"


def test_outcome_readiness_reports_profile_coverage_gap(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=False)
    plan = json.loads(paths["plan"].read_text(encoding="utf-8"))
    plan["execution_requirements"]["task_binding_slot_count"] = 2
    plan["task_binding_slots"].append(
        {"profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher"}
    )
    write_json(paths["plan"], plan)
    catalog = json.loads(paths["catalog"].read_text(encoding="utf-8"))
    catalog["profile_ready_count"] = 1
    catalog["repair_row_count"] = 0
    catalog["execution_blocked_count"] = 2
    write_json(paths["catalog"], catalog)
    candidates = json.loads(paths["candidates"].read_text(encoding="utf-8"))
    candidates["candidate_binding_count"] = 1
    candidates["unbound_candidate_slot_count"] = 1
    candidates["slots"] = [
        {
            "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
            "binding_status": "candidate",
        },
        {
            "profile_bucket": "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
            "binding_status": "unbound",
        },
    ]
    write_json(paths["candidates"], candidates)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "profile_coverage_gap"
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["missing_candidate_profile_buckets"] == [
        "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower"
    ]


def test_outcome_readiness_reports_ready_probability_claim(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    catalog = json.loads(paths["catalog"].read_text(encoding="utf-8"))
    catalog["repair_row_count"] = 2
    catalog["template_or_example_count"] = 1
    write_json(paths["catalog"], catalog)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
        "--fail-on-not-ready",
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ready"
    assert payload["blocking_stage"] == "ready_for_probability_claim"
    assert payload["ready_for_bound_matrix"] is True
    assert payload["ready_for_probability_claim"] is True


def test_outcome_readiness_rejects_narrow_passed_effect_for_global_claim(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    effect = json.loads(paths["effect"].read_text(encoding="utf-8"))
    effect["global_generalization_claim"] = False
    effect["require_unseen_task_readiness"] = False
    write_json(paths["effect"], effect)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "global_generalization_claim_required"
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["effect_probability_passed"] is True
    assert report["checks"]["effect_global_generalization_claim"] is False
    assert report["checks"]["effect_require_unseen_task_readiness"] is False
    assert report["ready_for_probability_claim"] is False


def test_outcome_readiness_rejects_profile_task_confounding_for_global_claim(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    effect = json.loads(paths["effect"].read_text(encoding="utf-8"))
    effect["profile_task_cross_coverage"] = {
        "one_to_one_profile_task_confounding_risk": True,
        "qualified_profile_task_pairs": 3,
        "claim_risk": "Profile and task evidence are one-to-one confounded.",
    }
    write_json(paths["effect"], effect)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "profile_task_cross_coverage_gap"
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["effect_probability_passed"] is True
    assert report["checks"]["effect_profile_task_confounding_risk"] is True
    assert report["ready_for_probability_claim"] is False
    assert any("profile/task confounding" in action for action in report["next_actions"])


def test_outcome_readiness_surfaces_task_diversity_binding_errors(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    validation = json.loads(paths["validation"].read_text(encoding="utf-8"))
    validation["status"] = "failed"
    validation["errors"] = [
        "row 2 task_diversity_required slot reuses existing task_root: /tmp/existing",
        "task_diversity_required task_root `/tmp/new` has 1 bound outcome(s), requires at least 3",
    ]
    write_json(paths["validation"], validation)

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "binding_review"
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert any("task_diversity_required" in action for action in report["next_actions"])
    assert report["checks"]["binding_validation_task_diversity_error_count"] == 2
    assert report["checks"]["binding_validation_error_count"] == 2


def test_outcome_readiness_reports_arm_artifact_mount_blocker(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    launch = tmp_path / "outcome_bound_launch_plan.json"
    write_json(
        launch,
        {
            "contract_version": "egab.outcome_bound_launch_plan.v1",
            "status": "failed",
            "errors": [
                "run_a: missing required mounted artifact: agent_brief.md",
                "run_a: missing required mounted artifact: policy_ir.json",
            ],
        },
    )

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--launch-plan-json",
        str(launch),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "arm_artifact_mounts"
    assert payload["ready_for_bound_matrix"] is False
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["launch_error_count"] == 2
    assert report["checks"]["ready_for_bound_matrix"] is False


def test_outcome_readiness_reports_policy_contract_mount_blocker(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    launch = tmp_path / "outcome_bound_launch_plan.json"
    write_json(
        launch,
        {
            "contract_version": "egab.outcome_bound_launch_plan.v1",
            "status": "failed",
            "errors": [
                "run_a: source policy_ir.json contract error: policy_ir.route_clusters[0] lacks transferable mechanism evidence",
                "run_b: workspace policy_ir.json contract error: policy_ir.route_clusters[0].mechanisms is required",
            ],
        },
    )

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--launch-plan-json",
        str(launch),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "policy_contract_mounts"
    assert payload["ready_for_bound_matrix"] is False
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["launch_error_count"] == 2
    assert report["checks"]["launch_policy_contract_error_count"] == 2
    assert any("Policy routes" in action for action in report["next_actions"])
    assert "transferable mechanism evidence" in report["checks"]["launch_policy_contract_errors"][0]


def test_outcome_readiness_reports_selected_candidate_mount_audit_blocker(tmp_path: Path) -> None:
    paths = write_readiness_inputs(tmp_path, ready=True)
    launch = tmp_path / "outcome_bound_launch_plan.json"
    write_json(
        launch,
        {
            "contract_version": "egab.outcome_bound_launch_plan.v1",
            "status": "failed",
            "errors": [
                "run_verified: workspace selected_agent_brief_candidate repair specs incomplete: artifact_targets",
                "run_no: forbidden artifact present: egab_mount_audit.json",
            ],
        },
    )

    result = run_cli(
        "outcome-readiness",
        "--effect-probability-json",
        str(paths["effect"]),
        "--outcome-plan-json",
        str(paths["plan"]),
        "--task-catalog-json",
        str(paths["catalog"]),
        "--binding-candidates-json",
        str(paths["candidates"]),
        "--binding-validation-json",
        str(paths["validation"]),
        "--launch-plan-json",
        str(launch),
        "--output-dir",
        str(tmp_path / "readiness"),
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "not_ready"
    assert payload["blocking_stage"] == "selected_candidate_mount_audit"
    assert payload["ready_for_bound_matrix"] is False
    report = json.loads((tmp_path / "readiness" / "outcome_readiness.json").read_text(encoding="utf-8"))
    assert report["checks"]["launch_error_count"] == 2
    assert report["checks"]["launch_selected_candidate_audit_error_count"] == 2
    assert "artifact_targets" in report["checks"]["launch_selected_candidate_audit_errors"][0]
    assert any("repair_spec audit" in action for action in report["next_actions"])
