"""Deterministic adapter used to smoke-test the matched EGAB runner.

Replace this file with a task-specific adapter that calls the real Agent in
``propose`` and the benchmark evaluator in ``execute``.
"""

from __future__ import annotations


class DemoAdapter:
    name = "demo-adapter"

    def __init__(self, task_id: str, seed: int, arm: str, output_dir, run_spec) -> None:
        self.arm = arm
        self.step = 0

    def valid_actions(self):
        return {"repair": 1, "improve": 1}

    def propose_base(self, summary, actions):
        return {"next_action": "repair"}

    def propose(self, summary, actions):
        if self.arm == "No-reflection" or not summary:
            return {"next_action": "repair"}
        return {"next_action": "improve" if summary["no_improvement_rounds"] else "repair"}

    def execute(self, action, cost):
        self.step += 1
        scores = {"repair": 1.0, "improve": 2.0 if self.step > 1 else 0.5}
        return {
            "action": action,
            "cost": cost,
            "score": scores[action],
            "candidate": f"{self.arm}-{action}-{self.step}",
            "feedback": f"score={scores[action]}",
        }


def create_adapter(task_id, seed, arm, output_dir, run_spec):
    return DemoAdapter(task_id, seed, arm, output_dir, run_spec)
