#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_json(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def summarize_state(state: dict[str, object]) -> dict[str, int]:
    questions = [item for item in state.get("questions", []) if isinstance(item, dict)]
    rounds = [item for item in state.get("rounds", []) if isinstance(item, dict)]
    return {
        "total_questions": len(questions),
        "questions_needing_repair": sum(1 for question in questions if question.get("status") == "needs_repair"),
        "mandatory_questions_needing_repair": sum(
            1
            for question in questions
            if question.get("status") == "needs_repair" and question.get("must_answer_for_downstream") == "yes"
        ),
        "rounds_completed": len(rounds),
        "simulated_actions": sum(int(round_entry.get("simulated_actions", 0)) for round_entry in rounds),
    }


def run_round(task_root: Path, state: dict[str, object], plan: dict[str, object], round_index: int) -> dict[str, object]:
    actions = [item for item in plan.get("actions", []) if isinstance(item, dict)]
    executed_actions: list[dict[str, object]] = []
    questions_by_id = {
        item["question_id"]: item
        for item in state.get("questions", [])
        if isinstance(item, dict) and "question_id" in item
    }
    for action in actions:
        executed_actions.append(
            {
                "action_id": action.get("action_id"),
                "question_id": action.get("question_id"),
                "action_type": action.get("action_type"),
                "status": "simulated_no_new_evidence",
                "execution_mode": action.get("execution_mode"),
                "network_used": False,
                "evidence_delta": {
                    "new_registry_entries": 0,
                    "new_evidence_cards": 0,
                    "new_findings": 0,
                },
                "notes": (
                    "No real evidence refresh was possible from local artifacts alone; "
                    "this round records a simulated placeholder repair action for auditability."
                ),
            }
        )
        question = questions_by_id.get(action.get("question_id"))
        if question is not None:
            question["last_action_status"] = "simulated_no_new_evidence"
            question["last_round_index"] = round_index
            question["status"] = "needs_repair"

    round_payload = {
        "schema_version": 1,
        "round_index": round_index,
        "summary": {
            "total_actions": len(executed_actions),
            "simulated_actions": len(executed_actions),
            "result_status": "no_actions_planned" if not executed_actions else "simulated_no_new_evidence",
        },
        "actions": executed_actions,
    }
    logs_dir = task_root / "repair_logs"
    write_json(logs_dir / f"repair_round_{round_index:02d}.json", round_payload)
    return {
        "round_index": round_index,
        "actions_executed": len(executed_actions),
        "simulated_actions": len(executed_actions),
        "result_status": round_payload["summary"]["result_status"],
        "log_path": str(logs_dir / f"repair_round_{round_index:02d}.json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run a deterministic local-only repair loop over repair_plan.json.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--rounds", type=int, default=1)
    args = parser.parse_args()

    if args.rounds < 1:
        raise SystemExit("--rounds must be >= 1")

    task_root = args.task_root
    repair_state_path = task_root / "repair_state.json"
    repair_plan_path = task_root / "repair_plan.json"
    if not repair_state_path.is_file():
        raise SystemExit(f"Missing repair state: {repair_state_path}")
    if not repair_plan_path.is_file():
        raise SystemExit(f"Missing repair plan: {repair_plan_path}")

    state = load_json(repair_state_path)
    plan = load_json(repair_plan_path)
    rounds = state.get("rounds", [])
    if not isinstance(rounds, list):
        rounds = []
    for _ in range(args.rounds):
        round_index = len(rounds) + 1
        rounds.append(run_round(task_root, state, plan, round_index))
    state["rounds"] = rounds
    state["summary"] = summarize_state(state)
    write_json(repair_state_path, state)
    print(f"Wrote: {repair_state_path}")
    print(f"Wrote: {task_root / 'repair_logs'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
