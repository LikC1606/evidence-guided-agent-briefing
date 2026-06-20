#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def read_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def section(text: str, heading: str) -> str:
    lines: list[str] = []
    in_section = False
    target = heading.lower().strip()
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            current = stripped.lstrip("#").strip().lower()
            if in_section and current != target:
                break
            in_section = current == target
            continue
        if in_section:
            lines.append(line)
    return "\n".join(lines).strip()


def bullets(text: str) -> list[str]:
    items: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)(.+?)\s*$", line)
        if match:
            items.append(match.group(1).strip())
    return items


def extract_strong_route_plan(text: str) -> list[str]:
    target = "strong route plan"
    plan_lines: list[str] = []
    in_plan = False
    plan_level = 0
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("#"):
            level = len(stripped) - len(stripped.lstrip("#"))
            heading = stripped.lstrip("#").strip().lower()
            if in_plan and level <= plan_level:
                break
            if heading == target:
                in_plan = True
                plan_level = level
                continue
        if in_plan:
            plan_lines.append(raw_line)
    if not plan_lines:
        return []
    plan = "\n".join(plan_lines)
    lines: list[str] = []
    current_heading = ""
    for raw_line in plan.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("### "):
            current_heading = line.lstrip("#").strip()
            continue
        if line.startswith("1.") or line.startswith("2.") or line.startswith("3."):
            item = re.sub(r"^\d+[.)]\s*", "", line).strip()
            if current_heading:
                lines.append(f"{current_heading}: {item}")
            else:
                lines.append(item)
        elif line.startswith("- "):
            item = line[2:].strip()
            if current_heading in {"Primary route", "Secondary routes", "Round policy"}:
                lines.append(f"{current_heading}: {item}")
    return lines[:12]


def parse_markdown_table(path: Path) -> list[dict[str, str]]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    table_lines = [line for line in lines if line.startswith("|")]
    if len(table_lines) < 3:
        return []
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows: list[dict[str, str]] = []
    for line in table_lines[2:]:
        values = [cell.strip() for cell in line.strip("|").split("|")]
        if len(values) == len(headers):
            rows.append(dict(zip(headers, values)))
    return rows


def default_failure_diagnosis_path(task_root: Path) -> Path | None:
    for name in ["failure_diagnosis.json", "matched_smoke_outcome_diagnosis.json"]:
        path = task_root / name
        if path.is_file():
            return path
    return None


def future_safe_repair_actions(diagnosis: dict[str, Any]) -> list[str]:
    actions = diagnosis.get("repair_actions")
    if not isinstance(actions, list):
        return []
    output: list[str] = []
    for action in actions:
        if not isinstance(action, dict):
            continue
        if action.get("leakage_safe") is not True:
            continue
        if action.get("uses_current_endpoint_outcomes") is not False:
            continue
        action_type = str(action.get("action_type") or "").strip()
        rationale = str(action.get("rationale") or "").strip()
        boundary = str(action.get("execution_boundary") or "").strip()
        if not action_type:
            continue
        item = f"{action_type}: {rationale or 'Apply this repair only to future runs.'}"
        if boundary:
            item += f" Boundary: {boundary}"
        output.append(item)
    return output[:8]


def future_safe_repair_specs(diagnosis: dict[str, Any]) -> list[str]:
    actions = diagnosis.get("repair_actions")
    if not isinstance(actions, list):
        return []
    output: list[str] = []
    for action in actions:
        if not isinstance(action, dict):
            continue
        if action.get("leakage_safe") is not True:
            continue
        if action.get("uses_current_endpoint_outcomes") is not False:
            continue
        action_type = str(action.get("action_type") or "").strip()
        spec = action.get("repair_spec")
        if not action_type or not isinstance(spec, dict):
            continue
        target_stage = render_value(spec.get("target_stage"))
        system_change = render_value(spec.get("system_change"))
        validation_gates = render_value(spec.get("validation_gates"))
        next_run_signals = render_value(spec.get("next_run_signals"))
        generalization_guard = render_value(spec.get("generalization_guard"))
        leakage_boundary = render_value(spec.get("leakage_boundary"))
        parts = [f"{action_type} repair spec"]
        if target_stage:
            parts.append(f"target_stage={target_stage}")
        if system_change:
            parts.append(f"system_change={system_change}")
        if validation_gates:
            parts.append(f"validation_gates={validation_gates}")
        if next_run_signals:
            parts.append(f"next_run_signals={next_run_signals}")
        if generalization_guard:
            parts.append(f"generalization_guard={generalization_guard}")
        if leakage_boundary:
            parts.append(f"leakage_boundary={leakage_boundary}")
        output.append("; ".join(parts))
    return output[:8]


REQUIRED_REPAIR_SPEC_FIELDS = [
    "target_stage",
    "system_change",
    "artifact_targets",
    "validation_gates",
    "next_run_signals",
    "generalization_guard",
    "leakage_boundary",
    "pre_rerun_requirement",
]


def future_safe_repair_spec_audit(diagnosis: dict[str, Any]) -> dict[str, Any]:
    actions = diagnosis.get("repair_actions")
    if not isinstance(actions, list):
        return {
            "checked_action_count": 0,
            "required_fields_present": True,
            "missing_fields": [],
        }
    missing: list[str] = []
    checked = 0
    for index, action in enumerate(actions):
        if not isinstance(action, dict):
            continue
        if action.get("leakage_safe") is not True or action.get("uses_current_endpoint_outcomes") is not False:
            continue
        action_type = str(action.get("action_type") or f"action_{index}").strip()
        spec = action.get("repair_spec")
        checked += 1
        if not isinstance(spec, dict):
            missing.append(f"{action_type}.repair_spec")
            continue
        for field in REQUIRED_REPAIR_SPEC_FIELDS:
            value = spec.get(field)
            if value in (None, "", []):
                missing.append(f"{action_type}.repair_spec.{field}")
    return {
        "checked_action_count": checked,
        "required_fields_present": not missing,
        "missing_fields": missing,
    }


def has_future_safe_action(diagnosis: dict[str, Any], action_type: str) -> bool:
    actions = diagnosis.get("repair_actions")
    if not isinstance(actions, list):
        return False
    for action in actions:
        if not isinstance(action, dict):
            continue
        if action.get("action_type") != action_type:
            continue
        if action.get("leakage_safe") is True and action.get("uses_current_endpoint_outcomes") is False:
            return True
    return False


def compact_list(values: Any, limit: int = 3) -> str:
    if not isinstance(values, list):
        return ""
    clean = [str(item).strip() for item in values if str(item).strip()]
    return ", ".join(clean[:limit])


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def render_value(value: Any) -> str:
    if isinstance(value, list):
        return ", ".join(str(item).strip() for item in value if str(item).strip())
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value or "").strip()


def policy_task_context(policy_ir: dict[str, Any]) -> dict[str, Any]:
    context = policy_ir.get("task_context")
    return context if isinstance(context, dict) else {}


def task_context_contract_items(task_context: dict[str, Any], policy_ir: dict[str, Any]) -> list[str]:
    context = dict(policy_task_context(policy_ir))
    context.update({key: value for key, value in task_context.items() if value not in (None, "", [])})
    profile = policy_ir.get("task_profile") if isinstance(policy_ir.get("task_profile"), dict) else {}
    if isinstance(profile, dict):
        for key in ["objective", "benchmark", "metric", "budget", "task_regime", "allowed_edits", "forbidden_edits", "success_rule"]:
            if key not in context and profile.get(key) not in (None, "", []):
                context[key] = profile[key]

    fields = [
        ("benchmark", "Benchmark"),
        ("metric", "Metric"),
        ("budget", "Budget"),
        ("resource_limits", "Resource limits"),
        ("task_regime", "Task regime"),
        ("allowed_edits", "Allowed edit surfaces"),
        ("forbidden_edits", "Forbidden surfaces"),
        ("success_rule", "Success rule"),
    ]
    items: list[str] = []
    objective = render_value(context.get("task_objective") or context.get("objective"))
    if objective:
        items.append(f"Objective: {objective}")
    for key, label in fields:
        rendered = render_value(context.get(key))
        if rendered:
            items.append(f"{label}: {rendered}")

    pivot_rules = normalize_list(policy_ir.get("pivot_rules"))
    claim_boundaries = normalize_list(policy_ir.get("claim_boundaries"))
    avoid_list = normalize_list(policy_ir.get("avoid_list"))
    if pivot_rules:
        items.append(f"Pivot rules from policy_ir.json: {'; '.join(pivot_rules[:3])}")
    if claim_boundaries:
        items.append(f"Claim boundaries from policy_ir.json: {'; '.join(claim_boundaries[:3])}")
    if avoid_list:
        items.append(f"Avoid-list from policy_ir.json: {'; '.join(avoid_list[:3])}")

    return items or ["No structured task_context.json or policy_ir task contract was supplied; treat benchmark, metric, budget, and edit surfaces as unresolved execution blockers."]


def task_contract_status(items: list[str]) -> dict[str, Any]:
    missing_marker = "No structured task_context.json or policy_ir task contract was supplied"
    structured = bool(items) and not any(item.startswith(missing_marker) for item in items)
    return {
        "structured_task_contract_present": structured,
        "task_contract_item_count": len(items),
        "required_for_candidate_selection": True,
    }


def candidate_label(summary: Any, fallback_arm: str) -> str:
    if not isinstance(summary, dict):
        return fallback_arm
    name = str(summary.get("candidate_name") or "").strip()
    score = summary.get("candidate_score")
    if score is None:
        score = summary.get("best_score")
    arm = str(summary.get("arm") or fallback_arm).strip() or fallback_arm
    label = name or arm
    if score is not None:
        label += f" score={score}"
    return label


def future_safe_outcome_comparison_items(diagnosis: dict[str, Any]) -> list[str]:
    if not has_future_safe_action(diagnosis, "compare_control_winner_route_for_future_policy"):
        return []
    comparison = diagnosis.get("outcome_comparison")
    if not isinstance(comparison, dict) or not comparison:
        return []
    control_arm = str(comparison.get("control_arm") or "control").strip()
    treatment_arm = str(comparison.get("treatment_arm") or "treatment").strip()
    metric = str(comparison.get("metric") or "endpoint").strip()
    direction = str(comparison.get("direction") or "").strip()
    improvement = comparison.get("normalized_improvement")
    control = comparison.get("control_best")
    treatment = comparison.get("treatment_best")
    parts = [
        "Future-only route comparison",
        f"{control_arm} best {candidate_label(control, control_arm)}",
        f"{treatment_arm} best {candidate_label(treatment, treatment_arm)}",
        f"metric={metric}",
    ]
    if direction:
        parts.append(f"direction={direction}_is_better")
    if improvement is not None:
        parts.append(f"normalized_improvement={improvement}")
    for summary_name, summary in [("control_changed_files", control), ("treatment_changed_files", treatment)]:
        if isinstance(summary, dict):
            changed_files = compact_list(summary.get("changed_files"))
            if changed_files:
                parts.append(f"{summary_name}={changed_files}")
            selected_artifact = str(summary.get("selected_artifact") or "").strip()
            if selected_artifact:
                parts.append(f"{summary_name.replace('changed_files', 'selected_artifact')}={selected_artifact}")
    parts.append(
        "Boundary: use this only to design future pre-registered reruns; do not recompile treatment artifacts for completed runs."
    )
    return ["; ".join(parts)]


def render_candidate(
    title: str,
    objective: str,
    task_contract: list[str],
    preferred_route: list[str],
    alternatives: list[str],
    metric_contract: list[str],
    required_checks: list[str],
    failure_modes: list[str],
    future_repairs: list[str],
    claim_restrictions: list[str],
    escalation_rules: list[str],
) -> str:
    sections = [
        ("Task objective", [objective]),
        ("Task execution contract", task_contract),
        ("Preferred route", preferred_route),
        ("Allowed alternatives", alternatives),
        ("Metric contract", metric_contract),
        ("Required checks", required_checks),
        ("Known failure modes", failure_modes),
        ("Future-only outcome repairs", future_repairs or ["No future-only post-run repair actions were supplied."]),
        ("Claim restrictions", claim_restrictions),
        ("Escalation rules", escalation_rules),
    ]
    lines = [f"# {title}", ""]
    for heading, items in sections:
        lines.extend([f"## {heading}", ""])
        for item in items:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate deterministic agent-brief execution candidates.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--failure-diagnosis", type=Path, help="Optional future-only post-run diagnosis JSON.")
    args = parser.parse_args()

    task_root = args.task_root
    memo_path = task_root / "reviewed_memo_v2.md"
    coverage_path = task_root / "coverage_matrix.md"
    gap_path = task_root / "gap_audit.md"
    for path in [memo_path, coverage_path, gap_path]:
        if not path.is_file():
            raise SystemExit(f"Missing required artifact: {path}")

    memo = read_text(memo_path)
    task_context = read_json(task_root / "task_context.json")
    policy_ir = read_json(task_root / "policy_ir.json")
    task_contract = task_context_contract_items(task_context, policy_ir)
    existing_agent_brief = read_text(task_root / "agent_brief.md") or read_text(task_root / "balanced_agent_brief.md")
    coverage_rows = parse_markdown_table(coverage_path)
    blocking_rows = [row for row in coverage_rows if row.get("must_answer_for_downstream") == "yes" and row.get("closure_status") != "sufficient"]
    blocking_questions = [row.get("question_id", "") for row in blocking_rows]
    repair_actions = [row.get("repair_action", "") for row in blocking_rows if row.get("repair_action") and row.get("repair_action") != "none"]
    strong_route_plan = extract_strong_route_plan(existing_agent_brief)
    route_evidence = strong_route_plan or bullets(section(memo, "Route evidence")) or ["Use the reviewed route evidence already retained."]
    failure_evidence = bullets(section(memo, "Failure-mode evidence")) or ["Track known workflow failure risks from the reviewed memo."]
    claim_boundary = bullets(section(memo, "Claim-boundary evidence")) or ["Do not make claims beyond the reviewed literature scope."]
    diagnosis_path = args.failure_diagnosis or default_failure_diagnosis_path(task_root)
    diagnosis = read_json(diagnosis_path) if diagnosis_path else {}
    future_repair_actions = future_safe_repair_actions(diagnosis)
    future_repair_specs = future_safe_repair_specs(diagnosis)
    future_repair_spec_audit = future_safe_repair_spec_audit(diagnosis)
    future_repairs = future_repair_actions + future_repair_specs + future_safe_outcome_comparison_items(diagnosis)

    candidates = [
        {
            "candidate_id": "balanced_execution_packet",
            "filename": "balanced_execution_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Balanced Execution Packet",
                "Use the retained route evidence while keeping unresolved questions visible.",
                task_contract,
                route_evidence,
                ["Use a focused fallback only if the preferred route fails a required check.", "Do not replace a ranked strong-route plan with an unranked route menu."],
                ["Do not change the metric contract while mandatory questions remain unresolved."],
                ["Verify linkage from each route step to reviewed evidence."] + [f"Recheck {question_id} before execution." for question_id in blocking_questions],
                failure_evidence,
                future_repairs,
                claim_boundary,
                ["Escalate if any mandatory question remains partial at execution time."],
            ),
        },
        {
            "candidate_id": "strict_evidence_gated_packet",
            "filename": "strict_evidence_gated_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Strict Evidence Gated Packet",
                "Do not advance beyond reviewed constraints until all mandatory questions are evidence-closed.",
                task_contract,
                ["Delay route commitment until all mandatory closures are sufficient."] + route_evidence,
                ["Fallbacks are blocked until evidence closure improves."],
                ["Freeze metric changes until benchmark and recency coverage are sufficient."],
                ["Require a sufficient closure status for every mandatory question."],
                failure_evidence,
                future_repairs,
                claim_boundary + ["Treat unresolved gaps as hard blockers, not soft warnings."],
                ["Escalate immediately when a mandatory question is partial or open."],
            ),
        },
        {
            "candidate_id": "repair_first_packet",
            "filename": "repair_first_packet.md",
            "content": render_candidate(
                "Agent Brief Candidate: Repair First Packet",
                "Run the documented repair loop before relying on downstream execution guidance.",
                task_contract,
                ["Use the preferred route only after the repair loop has been reviewed."] + route_evidence,
                ["Use a local-only planning fallback if no new evidence can be added."],
                ["Preserve the current metric contract and document every simulated no-new-evidence outcome."],
                ["Execute the repair loop and review the audit trail."] + [f"Repair action: {item}" for item in repair_actions],
                failure_evidence + ["Local-only repair rounds cannot fabricate literature refreshes."],
                future_repairs,
                claim_boundary + ["Explicitly mark simulated repair outcomes as non-evidence updates."],
                ["Escalate if simulated repair rounds leave any mandatory question unresolved."],
            ),
        },
    ]

    candidates_dir = task_root / "agent_brief_candidates"
    candidates_dir.mkdir(parents=True, exist_ok=True)
    manifest_candidates: list[dict[str, str]] = []
    for candidate in candidates:
        path = candidates_dir / candidate["filename"]
        path.write_text(candidate["content"], encoding="utf-8")
        manifest_candidates.append(
            {
                "candidate_id": candidate["candidate_id"],
                "path": str(path.relative_to(task_root)),
            }
        )

    manifest = {
        "schema_version": 1,
        "task_root": str(task_root),
        "failure_diagnosis": str(diagnosis_path) if diagnosis_path else "",
        "future_only_repair_action_count": len(future_repair_actions),
        "future_only_repair_spec_count": len(future_repair_specs),
        "future_only_repair_spec_required_fields_present": future_repair_spec_audit["required_fields_present"],
        "future_only_repair_spec_missing_fields": future_repair_spec_audit["missing_fields"],
        "future_only_repair_spec_validation_gates": sorted(
            {
                gate
                for action in diagnosis.get("repair_actions", [])
                if isinstance(action, dict)
                and action.get("leakage_safe") is True
                and action.get("uses_current_endpoint_outcomes") is False
                and isinstance(action.get("repair_spec"), dict)
                for gate in normalize_list(action["repair_spec"].get("validation_gates"))
            }
        ),
        "task_contract": task_contract_status(task_contract),
        "candidates": manifest_candidates,
    }
    manifest_path = candidates_dir / "candidate_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
