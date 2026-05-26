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
        "applied_to_agent_brief_v2": args.apply_selected_brief,
    }
    output_path = task_root / "selected_agent_brief_candidate.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    print(f"Wrote: {selected_output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
