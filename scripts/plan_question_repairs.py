#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
from pathlib import Path


ACTION_ORDER = {
    "targeted_retrieval_placeholder": 10,
    "recency_refresh_placeholder": 20,
    "benchmark_alignment_check": 30,
    "metric_alignment_check": 40,
    "route_support_check": 50,
    "contradiction_review": 60,
}

ACTION_NOTES = {
    "targeted_retrieval_placeholder": "Track that this question still lacks locally sufficient evidence.",
    "recency_refresh_placeholder": "Audit whether the evidence is stale and mark that no local refresh can add papers.",
    "benchmark_alignment_check": "Confirm benchmark alignment from the current registry only.",
    "metric_alignment_check": "Check metric comparability using only the current retained artifacts.",
    "route_support_check": "Reassess route support without inventing any new retrieval evidence.",
    "contradiction_review": "Review contradiction handling from existing notes and registry entries only.",
}


def load_state(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def action_priority(question: dict[str, object], repair_type: str) -> tuple[int, int, str, int]:
    mandatory_rank = 0 if question.get("must_answer_for_downstream") == "yes" else 1
    closure_rank = 0 if question.get("closure_status") == "open" else 1
    return (
        mandatory_rank,
        closure_rank,
        str(question.get("question_id", "")),
        ACTION_ORDER.get(repair_type, 999),
    )


def build_actions(state: dict[str, object]) -> list[dict[str, object]]:
    actions: list[dict[str, object]] = []
    questions = [item for item in state.get("questions", []) if isinstance(item, dict)]
    action_counter = 1
    for question in sorted(
        questions,
        key=lambda item: (
            0 if item.get("must_answer_for_downstream") == "yes" else 1,
            0 if item.get("closure_status") == "open" else 1,
            str(item.get("question_id", "")),
        ),
    ):
        if question.get("status") != "needs_repair":
            continue
        repair_types = sorted(
            question.get("recommended_repair_types", []),
            key=lambda repair_type: action_priority(question, repair_type),
        )
        for repair_type in repair_types:
            actions.append(
                {
                    "action_id": f"repair_action_{action_counter:02d}",
                    "question_id": question.get("question_id"),
                    "bucket": question.get("bucket"),
                    "action_type": repair_type,
                    "priority": action_priority(question, repair_type),
                    "execution_mode": "local_artifact_only",
                    "network_allowed": False,
                    "simulated_result_if_no_evidence": "simulated_no_new_evidence",
                    "notes": ACTION_NOTES.get(repair_type, "Review local artifacts without fabricating evidence."),
                }
            )
            action_counter += 1
    return actions


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert repair_state.json into deterministic repair_plan.json.")
    parser.add_argument("task_root", type=Path)
    args = parser.parse_args()

    task_root = args.task_root
    repair_state_path = task_root / "repair_state.json"
    if not repair_state_path.is_file():
        raise SystemExit(f"Missing repair state: {repair_state_path}")

    state = load_state(repair_state_path)
    actions = build_actions(state)
    payload = {
        "schema_version": 1,
        "task_root": str(task_root),
        "source_repair_state": str(repair_state_path),
        "summary": {
            "total_actions": len(actions),
            "questions_with_actions": len({action["question_id"] for action in actions}),
        },
        "actions": actions,
    }
    output_path = task_root / "repair_plan.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
