from __future__ import annotations

import json
import csv
from pathlib import Path

from scripts.run_egab_experiment import ARMS, _run_arm, main


ROOT = Path(__file__).resolve().parents[1]


def test_external_prior_is_isolated_to_egab_arm(tmp_path) -> None:
    seen_specs = {}

    class Adapter:
        direction = "higher"

        def __init__(self, arm, run_spec):
            self.arm = arm
            seen_specs[arm] = run_spec

        def valid_actions(self):
            return {"change": 1}

        def initial_result(self):
            return {"score": 0, "candidate": "baseline"}

        def propose(self, summary, actions):
            return {"next_action": actions[0]}

        def propose_base(self, summary, actions):
            return {"next_action": actions[0]}

        def execute(self, action, cost):
            return {"score": 1, "candidate": f"{self.arm}-candidate"}

    def factory(_task_id, _seed, arm, _output_dir, run_spec):
        return Adapter(arm, run_spec)

    prior = {
        "guidance": ["Test one cheap route."],
        "sources": ["https://example.org/paper"],
    }
    spec = {"task_id": "demo", "seed": 1, "budget": 1, "external_prior": prior}
    states = {
        arm: _run_arm(factory, spec, arm, tmp_path)
        for arm in ARMS
    }

    assert seen_specs["EGAB"]["external_prior"] == prior
    assert "external_prior" not in seen_specs["Base"]
    assert "external_prior" not in seen_specs["No-reflection"]
    assert states["EGAB"]["external_prior"] == prior
    assert states["Base"]["external_prior"] is None
    assert states["No-reflection"]["external_prior"] is None


def test_matched_runner_executes_three_arms(tmp_path, capsys) -> None:
    input_path = ROOT / "examples/minimal/egab_demo_input.json"
    output = tmp_path / "runs"
    assert main([str(input_path), "--output", str(output)]) == 0
    payload = json.loads((output / "experiment.json").read_text(encoding="utf-8"))
    assert payload["run_count"] == 3
    assert payload["arms"] == ["Base", "EGAB", "No-reflection"]
    by_arm = {row["arm"]: row for row in payload["runs"]}
    assert by_arm["EGAB"]["best_score"] == 2.0
    assert by_arm["EGAB"]["baseline_score"] == 0.0
    assert by_arm["EGAB"]["gain_over_baseline"] == 2.0
    assert by_arm["EGAB"]["cost_to_success"] == 2.0
    assert by_arm["EGAB"]["stop_reason"] == "budget_exhausted"
    assert by_arm["Base"]["stop_reason"] == "budget_exhausted"
    assert by_arm["Base"]["budget_remaining"] == 0.0
    with (output / "summary.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert {row["arm"] for row in rows} == {"Base", "EGAB", "No-reflection"}
    assert json.loads(capsys.readouterr().out)["run_count"] == 3
