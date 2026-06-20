#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def choose_candidate(evaluation: dict[str, object]) -> tuple[str, str]:
    dimensions = evaluation.get("dimensions", {})
    overall = evaluation.get("overall", {})
    coverage = int(dimensions.get("coverage", {}).get("score", 0))
    execution = int(dimensions.get("execution_readiness", {}).get("score", 0))
    claim_discipline = int(dimensions.get("claim_discipline", {}).get("score", 0))
    consistency = int(dimensions.get("consistency", {}).get("score", 0))

    if overall.get("status") == "needs_work" or coverage <= 2 or execution <= 2:
        return "repair_first_packet", "Coverage or execution readiness is too weak for a direct execution packet."
    if claim_discipline >= 4 and consistency >= 4 and coverage >= 4 and execution >= 4:
        return "strict_evidence_gated_packet", "High claim discipline and strong readiness support a strict gated packet."
    return "balanced_execution_packet", "A balanced packet best matches the current mixed evidence state."


def validate_task_contract(manifest: dict[str, object]) -> None:
    task_contract = manifest.get("task_contract")
    if not isinstance(task_contract, dict):
        raise SystemExit("Candidate manifest is missing task_contract audit metadata.")
    if task_contract.get("required_for_candidate_selection") is not True:
        raise SystemExit("Candidate manifest does not require a task execution contract for selection.")
    if task_contract.get("structured_task_contract_present") is not True:
        raise SystemExit(
            "Structured task execution contract is missing; add task_context.json or policy_ir task_context before selecting a candidate."
        )


def validate_future_repair_specs(manifest: dict[str, object]) -> None:
    action_count = int(manifest.get("future_only_repair_action_count") or 0)
    if action_count <= 0:
        return
    spec_count = int(manifest.get("future_only_repair_spec_count") or 0)
    if spec_count < action_count:
        raise SystemExit(
            "Future-only repair actions are missing repair_spec coverage; regenerate candidates from a structured failure diagnosis."
        )
    if manifest.get("future_only_repair_spec_required_fields_present") is not True:
        missing_fields = manifest.get("future_only_repair_spec_missing_fields")
        if isinstance(missing_fields, list) and missing_fields:
            detail = ", ".join(str(field) for field in missing_fields[:5])
            raise SystemExit(f"Future-only repair specs are incomplete: {detail}")
        raise SystemExit("Future-only repair specs are incomplete; regenerate candidates from a structured failure diagnosis.")
    validation_gates = manifest.get("future_only_repair_spec_validation_gates")
    if not isinstance(validation_gates, list) or not validation_gates:
        raise SystemExit("Future-only repair specs must declare validation gates before candidate selection.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Select the best deterministic agent-brief candidate.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--apply-selected-brief", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root
    manifest_path = task_root / "agent_brief_candidates" / "candidate_manifest.json"
    evaluation_path = task_root / "bootstrap_artifact_evaluation.json"
    if not manifest_path.is_file():
        raise SystemExit(f"Missing candidate manifest: {manifest_path}")
    if not evaluation_path.is_file():
        raise SystemExit(f"Missing evaluation report: {evaluation_path}")

    manifest = load_json(manifest_path)
    evaluation = load_json(evaluation_path)
    validate_task_contract(manifest)
    validate_future_repair_specs(manifest)
    repair_state_path = task_root / "repair_state.json"
    if repair_state_path.is_file():
        repair_state = load_json(repair_state_path)
        repair_summary = repair_state.get("summary", {})
        if isinstance(repair_summary, dict) and int(repair_summary.get("questions_needing_repair", 0)) > 0:
            selected_candidate_id, reason = (
                "repair_first_packet",
                "Repair state still shows unresolved questions, so the repair-first packet is required.",
            )
        else:
            selected_candidate_id, reason = choose_candidate(evaluation)
    else:
        selected_candidate_id, reason = choose_candidate(evaluation)
    candidates = {
        item["candidate_id"]: task_root / item["path"]
        for item in manifest.get("candidates", [])
        if isinstance(item, dict) and "candidate_id" in item and "path" in item
    }
    if selected_candidate_id not in candidates:
        raise SystemExit(f"Selected candidate missing from manifest: {selected_candidate_id}")

    selected_path = candidates[selected_candidate_id]
    selected_text = selected_path.read_text(encoding="utf-8")
    selected_output_path = task_root / "selected_agent_brief.md"
    selected_output_path.write_text(selected_text, encoding="utf-8")
    if args.apply_selected_brief:
        shutil.copyfile(selected_output_path, task_root / "agent_brief_v2.md")

    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "selected_candidate_id": selected_candidate_id,
        "selected_candidate_path": str(selected_path),
        "selection_reason": reason,
        "task_contract": manifest.get("task_contract", {}),
        "future_only_repair_spec_audit": {
            "action_count": manifest.get("future_only_repair_action_count", 0),
            "spec_count": manifest.get("future_only_repair_spec_count", 0),
            "required_fields_present": manifest.get("future_only_repair_spec_required_fields_present", True),
            "missing_fields": manifest.get("future_only_repair_spec_missing_fields", []),
            "validation_gates": manifest.get("future_only_repair_spec_validation_gates", []),
        },
        "applied_to_agent_brief_v2": args.apply_selected_brief,
    }
    output_path = task_root / "selected_agent_brief_candidate.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    print(f"Wrote: {selected_output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
