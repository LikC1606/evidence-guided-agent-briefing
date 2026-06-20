#!/usr/bin/env python3
"""Summarize whether an outcome collection batch is ready for bound execution or effect claims."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_readiness.v1"
ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    try:
        payload = json.loads(path.expanduser().resolve().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path | None) -> str:
    if path is None:
        return ""
    resolved = path.expanduser().resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def int_value(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def nested_int(payload: dict[str, Any] | None, key: str, default: int = 0) -> int:
    if not isinstance(payload, dict):
        return default
    return int_value(payload.get(key))


def effect_gap(effect: dict[str, Any] | None) -> int:
    gaps = effect.get("gap_to_target") if isinstance(effect, dict) else None
    if not isinstance(gaps, dict):
        return 0
    return int_value(gaps.get("minimum_additional_outcomes_needed"))


def launch_errors(launch: dict[str, Any] | None) -> list[str]:
    if not isinstance(launch, dict) or not isinstance(launch.get("errors"), list):
        return []
    return [str(error) for error in launch["errors"]]


def launch_policy_contract_errors(launch: dict[str, Any] | None) -> list[str]:
    errors = []
    for error in launch_errors(launch):
        lowered = error.lower()
        if "policy_ir.json" in lowered and "contract error" in lowered:
            errors.append(error)
    return errors


def launch_selected_candidate_audit_errors(launch: dict[str, Any] | None) -> list[str]:
    errors = []
    markers = [
        "selected_agent_brief_candidate",
        "repair_spec",
        "egab_mount_audit.json",
    ]
    for error in launch_errors(launch):
        lowered = error.lower()
        if any(marker in lowered for marker in markers):
            errors.append(error)
    return errors


def plan_slot_count(plan: dict[str, Any] | None) -> int:
    if not isinstance(plan, dict):
        return 0
    requirements = plan.get("execution_requirements")
    if isinstance(requirements, dict):
        count = int_value(requirements.get("task_binding_slot_count"))
        if count:
            return count
    slots = plan.get("task_binding_slots")
    return len(slots) if isinstance(slots, list) else 0


def missing_candidate_profile_buckets(candidates: dict[str, Any] | None) -> list[str]:
    if not isinstance(candidates, dict):
        return []
    slots = candidates.get("slots")
    if not isinstance(slots, list):
        return []
    missing: set[str] = set()
    for slot in slots:
        if not isinstance(slot, dict):
            continue
        if slot.get("binding_status") == "candidate":
            continue
        profile = str(slot.get("profile_bucket") or "").strip()
        if profile:
            missing.add(profile)
    return sorted(missing)


def readiness_stage(
    *,
    effect: dict[str, Any] | None,
    plan: dict[str, Any] | None,
    catalog: dict[str, Any] | None,
    candidates: dict[str, Any] | None,
    validation: dict[str, Any] | None,
    launch: dict[str, Any] | None,
) -> tuple[str, list[str]]:
    missing_inputs: list[str] = []
    if effect is None:
        missing_inputs.append("effect_probability_json")
    if plan is None:
        missing_inputs.append("outcome_plan_json")
    if catalog is None:
        missing_inputs.append("task_catalog_json")
    if candidates is None:
        missing_inputs.append("binding_candidates_json")
    if missing_inputs:
        return "missing_inputs", [f"Provide {', '.join(missing_inputs)}."]

    profile_ready = nested_int(catalog, "profile_ready_count")
    repair_rows = nested_int(catalog, "repair_row_count")
    template_count = nested_int(catalog, "template_or_example_count")
    execution_blocked = nested_int(catalog, "execution_blocked_count")
    slot_count = plan_slot_count(plan)
    candidate_bindings = nested_int(candidates, "candidate_binding_count")
    if profile_ready <= 0:
        if execution_blocked > 0:
            return (
                "task_execution_blocked",
                [
                    "Restore executable benchmark code/data or choose task roots whose execution assets are ready.",
                    "Rerun task-catalog after execution blockers are resolved.",
                    f"Current profile_ready_count={profile_ready}, execution_blocked_count={execution_blocked}.",
                ],
            )
        return (
            "task_profile_repairs",
            [
                "Fill task_profile_repair_sheet.csv reviewed_value fields from benchmark documentation.",
                "Set review_status=approved, then run task-catalog-apply-repairs with --require-ready.",
                f"Current profile_ready_count={profile_ready}, repair_row_count={repair_rows}, template_or_example_count={template_count}.",
            ],
        )

    if slot_count <= 0:
        return "outcome_plan_empty", ["Regenerate outcome-plan; no task binding slots were found."]
    if candidate_bindings < slot_count:
        missing_profiles = missing_candidate_profile_buckets(candidates)
        if missing_profiles:
            return (
                "profile_coverage_gap",
                [
                    "Add executable, hygiene-clean task roots for missing profile buckets: "
                    + "; ".join(missing_profiles),
                    "Then rerun task-catalog, outcome-binding-candidates, and outcome-readiness.",
                    f"Current candidate_binding_count={candidate_bindings}, slot_count={slot_count}.",
                ],
            )
        if execution_blocked > 0:
            return (
                "task_execution_blocked",
                [
                    "Resolve execution-blocked task roots or add enough executable profile-ready task roots.",
                    f"Current candidate_binding_count={candidate_bindings}, slot_count={slot_count}, execution_blocked_count={execution_blocked}.",
                ],
            )
        if repair_rows > 0:
            return (
                "task_profile_repairs",
                [
                    "Fill or apply remaining task profile repairs, or add more profile-ready task roots.",
                    "Then rerun task-catalog, outcome-binding-candidates, and outcome-readiness.",
                    f"Current candidate_binding_count={candidate_bindings}, slot_count={slot_count}, repair_row_count={repair_rows}.",
                ],
            )
        return (
            "candidate_bindings",
            [
                "Run outcome-binding-candidates on a profile-ready catalog or add more reviewed task roots.",
                f"Current candidate_binding_count={candidate_bindings}, slot_count={slot_count}.",
            ],
        )

    if not isinstance(validation, dict) or validation.get("status") != "ok":
        validation_errors = validation.get("errors") if isinstance(validation, dict) and isinstance(validation.get("errors"), list) else []
        task_diversity_errors = [str(error) for error in validation_errors if "task_diversity_required" in str(error)]
        actions = [
            "Review candidate_task_bindings.csv, replace candidate/unbound rows with concrete bound/ready task roots, then run outcome-bindings-validate.",
        ]
        if task_diversity_errors:
            actions.append(
                "Task-diversity slots must bind to new task_root values and satisfy min_outcomes_per_task; fix rows flagged by task_diversity_required."
            )
        if validation_errors:
            actions.append("Validation errors: " + " | ".join(str(error) for error in validation_errors[:3]))
        return (
            "binding_review",
            actions,
        )

    if isinstance(launch, dict) and launch.get("status") != "ok":
        errors = launch_errors(launch)
        policy_errors = launch_policy_contract_errors(launch)
        selected_audit_errors = launch_selected_candidate_audit_errors(launch)
        if policy_errors:
            return (
                "policy_contract_mounts",
                [
                    "Regenerate VERIFIED_POLICY_BRIEF artifacts from a valid policy_ir.json before launch.",
                    "Policy routes must satisfy the audited mechanism/evidence contract; do not mount manually edited invalid policy files.",
                    "Policy contract errors: " + " | ".join(policy_errors[:3]),
                    f"Current launch policy contract error count={len(policy_errors)}.",
                ],
            )
        if selected_audit_errors:
            return (
                "selected_candidate_mount_audit",
                [
                    "Regenerate candidate briefs and arm artifacts from a selected_agent_brief_candidate.json with complete repair_spec audit.",
                    "Do not launch VERIFIED_POLICY_BRIEF workspaces whose future-only repair specs lack coverage, required fields, or validation gates.",
                    "NO_BRIEF and FREE_TEXT_BRIEF workspaces must not contain egab_mount_audit.json sidecars.",
                    "Selected-candidate audit errors: " + " | ".join(selected_audit_errors[:3]),
                    f"Current launch selected-candidate audit error count={len(selected_audit_errors)}.",
                ],
            )
        return (
            "arm_artifact_mounts",
            [
                "Generate or copy required arm artifacts into each run workspace before launch.",
                "NO_BRIEF workspaces must remain artifact-free; FREE_TEXT_BRIEF needs free_text_brief.md; VERIFIED_POLICY_BRIEF needs agent_brief.md and policy_ir.json.",
                f"Current launch preflight error count={len(errors)}.",
            ],
        )

    if not effect.get("passed"):
        return (
            "completed_outcome_evidence",
            [
                "Run the validated outcome-bound matrix, curate valid matched outcomes, rebuild the outcome memory bank, then rerun effect-probability.",
                f"Current minimum_additional_outcomes_needed={effect_gap(effect)}.",
            ],
        )

    if effect.get("global_generalization_claim") is not True or effect.get("require_unseen_task_readiness") is not True:
        return (
            "global_generalization_claim_required",
            [
                "Rerun effect-probability with --global-generalization-claim before using readiness for broad or unseen-task claims.",
                "A passed narrow historical probability gate is not sufficient for the requested generalization claim.",
            ],
        )

    cross_coverage = effect.get("profile_task_cross_coverage") if isinstance(effect.get("profile_task_cross_coverage"), dict) else {}
    if cross_coverage.get("one_to_one_profile_task_confounding_risk") is True:
        return (
            "profile_task_cross_coverage_gap",
            [
                "Collect additional leakage-safe matched outcomes that reduce profile/task confounding before claiming broad generalization.",
                "Prefer adding multiple task_roots inside at least one profile bucket, or evaluating one task_root across multiple profile buckets when valid.",
                str(cross_coverage.get("claim_risk") or "Current profile-task coverage is one-to-one confounded."),
            ],
        )

    return "ready_for_probability_claim", ["All readiness gates passed; preserve the evidence bundle for audit."]


def build_checks(
    effect: dict[str, Any] | None,
    plan: dict[str, Any] | None,
    catalog: dict[str, Any] | None,
    candidates: dict[str, Any] | None,
    validation: dict[str, Any] | None,
    launch: dict[str, Any] | None,
) -> dict[str, Any]:
    slot_count = plan_slot_count(plan)
    candidate_bindings = nested_int(candidates, "candidate_binding_count")
    validation_ok = isinstance(validation, dict) and validation.get("status") == "ok"
    validation_errors = validation.get("errors") if isinstance(validation, dict) and isinstance(validation.get("errors"), list) else []
    launch_policy_errors = launch_policy_contract_errors(launch)
    launch_selected_audit_errors = launch_selected_candidate_audit_errors(launch)
    effect_passed = isinstance(effect, dict) and effect.get("passed") is True
    effect_global_claim = isinstance(effect, dict) and effect.get("global_generalization_claim") is True
    effect_unseen_required = isinstance(effect, dict) and effect.get("require_unseen_task_readiness") is True
    cross_coverage = effect.get("profile_task_cross_coverage") if isinstance(effect, dict) and isinstance(effect.get("profile_task_cross_coverage"), dict) else {}
    missing_profiles = missing_candidate_profile_buckets(candidates)
    launch_loaded = launch is not None
    launch_ok = isinstance(launch, dict) and launch.get("status") == "ok"
    ready_for_bound_matrix = validation_ok and (not launch_loaded or launch_ok)
    return {
        "effect_probability_loaded": effect is not None,
        "effect_probability_passed": effect_passed,
        "effect_global_generalization_claim": effect_global_claim,
        "effect_require_unseen_task_readiness": effect_unseen_required,
        "effect_profile_task_confounding_risk": cross_coverage.get("one_to_one_profile_task_confounding_risk") is True,
        "effect_minimum_additional_outcomes_needed": effect_gap(effect),
        "outcome_plan_loaded": plan is not None and plan.get("status") == "ok",
        "task_binding_slot_count": slot_count,
        "task_catalog_loaded": catalog is not None and catalog.get("status") == "ok",
        "profile_ready_count": nested_int(catalog, "profile_ready_count"),
        "repair_row_count": nested_int(catalog, "repair_row_count"),
        "execution_blocked_count": nested_int(catalog, "execution_blocked_count"),
        "template_or_example_count": nested_int(catalog, "template_or_example_count"),
        "binding_candidates_loaded": candidates is not None and candidates.get("status") == "ok",
        "candidate_binding_count": candidate_bindings,
        "unbound_candidate_slot_count": nested_int(candidates, "unbound_candidate_slot_count"),
        "missing_candidate_profile_buckets": missing_profiles,
        "candidate_bindings_cover_slots": slot_count > 0 and candidate_bindings >= slot_count,
        "binding_validation_loaded": validation is not None,
        "binding_validation_ok": validation_ok,
        "binding_validation_error_count": len(validation_errors),
        "binding_validation_task_diversity_error_count": len([error for error in validation_errors if "task_diversity_required" in str(error)]),
        "binding_validation_errors": [str(error) for error in validation_errors[:5]],
        "bound_count": nested_int(validation, "bound_count"),
        "launch_plan_loaded": launch is not None,
        "launch_plan_ok": launch_ok,
        "launch_error_count": len(launch_errors(launch)),
        "launch_policy_contract_error_count": len(launch_policy_errors),
        "launch_policy_contract_errors": launch_policy_errors[:5],
        "launch_selected_candidate_audit_error_count": len(launch_selected_audit_errors),
        "launch_selected_candidate_audit_errors": launch_selected_audit_errors[:5],
        "ready_for_bound_matrix": ready_for_bound_matrix,
    }


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Outcome Readiness",
        "",
        f"- Status: `{payload['status']}`",
        f"- Blocking stage: `{payload['blocking_stage']}`",
        f"- Ready for bound matrix: `{payload['ready_for_bound_matrix']}`",
        f"- Ready for probability claim: `{payload['ready_for_probability_claim']}`",
        "",
        "## Checks",
        "",
        "| check | value |",
        "| --- | ---: |",
    ]
    for key, value in payload["checks"].items():
        lines.append(f"| {key} | {value} |")
    lines.extend(["", "## Next Actions", ""])
    for action in payload["next_actions"]:
        lines.append(f"- {action}")
    lines.extend(["", payload["claim_boundary"], ""])
    return "\n".join(lines)


def evaluate_readiness(
    *,
    effect_probability_json: Path | None,
    outcome_plan_json: Path | None,
    task_catalog_json: Path | None,
    binding_candidates_json: Path | None,
    binding_validation_json: Path | None,
    launch_plan_json: Path | None,
    output_dir: Path,
) -> dict[str, Any]:
    effect = read_json(effect_probability_json)
    plan = read_json(outcome_plan_json)
    catalog = read_json(task_catalog_json)
    candidates = read_json(binding_candidates_json)
    validation = read_json(binding_validation_json)
    launch = read_json(launch_plan_json)
    blocking_stage, next_actions = readiness_stage(
        effect=effect,
        plan=plan,
        catalog=catalog,
        candidates=candidates,
        validation=validation,
        launch=launch,
    )
    checks = build_checks(effect, plan, catalog, candidates, validation, launch)
    ready_for_bound_matrix = checks["ready_for_bound_matrix"]
    ready_for_probability_claim = blocking_stage == "ready_for_probability_claim"
    status = "ready" if ready_for_probability_claim else "not_ready"
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "outcome_readiness.json"
    md_path = output_dir / "outcome_readiness.md"
    payload = {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "blocking_stage": blocking_stage,
        "ready_for_bound_matrix": ready_for_bound_matrix,
        "ready_for_probability_claim": ready_for_probability_claim,
        "inputs": {
            "effect_probability_json": display_path(effect_probability_json),
            "outcome_plan_json": display_path(outcome_plan_json),
            "task_catalog_json": display_path(task_catalog_json),
            "binding_candidates_json": display_path(binding_candidates_json),
            "binding_validation_json": display_path(binding_validation_json),
            "launch_plan_json": display_path(launch_plan_json),
        },
        "checks": checks,
        "next_actions": next_actions,
        "claim_boundary": (
            "This readiness report is not outcome evidence. It only states whether planning artifacts, task profiles, "
            "bindings, and historical outcome evidence are sufficient for the next controlled experiment stage."
        ),
    }
    payload["outcome_readiness_json"] = str(json_path.resolve())
    payload["outcome_readiness_md"] = str(md_path.resolve())
    write_json(json_path, payload)
    md_path.write_text(render_markdown(payload), encoding="utf-8")
    return {
        "status": status,
        "blocking_stage": blocking_stage,
        "ready_for_bound_matrix": ready_for_bound_matrix,
        "ready_for_probability_claim": ready_for_probability_claim,
        "outcome_readiness_json": str(json_path.resolve()),
        "outcome_readiness_md": str(md_path.resolve()),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effect-probability-json", type=Path)
    parser.add_argument("--outcome-plan-json", type=Path)
    parser.add_argument("--task-catalog-json", type=Path)
    parser.add_argument("--binding-candidates-json", type=Path)
    parser.add_argument("--binding-validation-json", type=Path)
    parser.add_argument("--launch-plan-json", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--fail-on-not-ready", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = evaluate_readiness(
        effect_probability_json=args.effect_probability_json,
        outcome_plan_json=args.outcome_plan_json,
        task_catalog_json=args.task_catalog_json,
        binding_candidates_json=args.binding_candidates_json,
        binding_validation_json=args.binding_validation_json,
        launch_plan_json=args.launch_plan_json,
        output_dir=args.output_dir.expanduser().resolve(),
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 1 if args.fail_on_not_ready and result["status"] != "ready" else 0


if __name__ == "__main__":
    raise SystemExit(main())
