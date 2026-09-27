from __future__ import annotations

import json
import csv
from pathlib import Path

from scripts.run_egab_experiment import ARMS, _read_specs, _run_arm, main


ROOT = Path(__file__).resolve().parents[1]


def test_read_specs_loads_external_prior_path_relative_to_config(tmp_path) -> None:
    prior = {
        "guidance": ["Test one cheap route."],
        "sources": ["https://example.org/paper"],
    }
    priors = tmp_path / "priors"
    priors.mkdir()
    (priors / "demo.json").write_text(json.dumps(prior), encoding="utf-8")
    config = tmp_path / "run.json"
    config.write_text(
        json.dumps(
            {
                "runs": [
                    {
                        "task_id": "demo",
                        "seed": 1,
                        "budget": 1,
                        "external_prior_path": "priors/demo.json",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    specs = _read_specs(config)

    assert specs[0]["external_prior"] == prior
    assert "external_prior_path" not in specs[0]


def test_read_specs_rejects_two_prior_inputs(tmp_path) -> None:
    config = tmp_path / "run.json"
    config.write_text(
        json.dumps(
            {
                "runs": [
                    {
                        "task_id": "demo",
                        "seed": 1,
                        "budget": 1,
                        "external_prior": {
                            "guidance": ["inline"],
                            "sources": ["https://example.org/inline"],
                        },
                        "external_prior_path": "prior.json",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    try:
        _read_specs(config)
    except ValueError as error:
        assert "both external_prior and external_prior_path" in str(error)
    else:
        raise AssertionError("two prior inputs must be rejected")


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
    assert states["EGAB"]["external_prior_hash"].startswith("sha256:")
    assert states["Base"]["external_prior_hash"] is None
    assert states["Base"]["run_context"] == "native-context-reference-under-shared-runner"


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


def test_feedback_diagnostic_is_treatment_local_and_audited(tmp_path) -> None:
    seen_specs = {}

    class Adapter:
        direction = "higher"

        def valid_actions(self):
            return {"a": 1, "b": 1}

        def initial_result(self):
            return {"score": 0, "candidate": "baseline"}

        def propose(self, summary, actions):
            return {"next_action": actions[0]}

        def propose_base(self, summary, actions):
            return {"next_action": actions[0]}

        def execute(self, action, cost):
            return {"action": action, "cost": cost, "score": 1, "candidate": action}

    spec = {
        "task_id": "diagnostic",
        "seed": 3,
        "budget": 2,
        "feedback_observation_mode": "randomized",
        "feedback_observation_seed": 19,
    }

    def factory(_task_id, _seed, arm, _output_dir, run_spec):
        seen_specs[arm] = run_spec
        return Adapter()

    states = {arm: _run_arm(factory, spec, arm, tmp_path) for arm in ARMS}
    assert "feedback_observation_mode" in seen_specs["EGAB"]
    assert "feedback_observation_mode" not in seen_specs["Base"]
    assert "feedback_observation_mode" not in seen_specs["No-reflection"]
    assert states["EGAB"]["feedback_observation_mode"] == "randomized"
    assert states["EGAB"]["feedback_observation_seed"] == 19
    assert states["Base"]["feedback_observation_mode"] == "true"
    assert states["No-reflection"]["feedback_observation_mode"] == "true"
    assert all(
        event["feedback_observation_mode"] == "randomized"
        for event in states["EGAB"]["history"]
    )
    assert all(
        event["feedback_observation_seed"] == 19
        for event in states["EGAB"]["history"]
    )


def test_failing_proposer_falls_back_so_every_arm_spends_the_budget(tmp_path) -> None:
    class Adapter:
        direction = "higher"

        def valid_actions(self):
            return {"a": 1, "b": 1}

        def initial_result(self):
            return {"score": 0, "candidate": "baseline"}

        def propose(self, summary, actions):
            return {"_stop": "proposal_error"}

        def propose_base(self, summary, actions):
            return {"next_action": actions[0]}

        def execute(self, action, cost):
            return {"action": action, "cost": cost, "score": 1, "candidate": action}

    spec = {"task_id": "fallback", "seed": 1, "budget": 2}
    states = {arm: _run_arm(lambda *_args: Adapter(), spec, arm, tmp_path) for arm in ARMS}
    assert {arm: state["budget_spent"] for arm, state in states.items()} == {arm: 2.0 for arm in ARMS}
    assert states["EGAB"]["fallback_count"] == 2
    assert states["EGAB"]["process_metrics"]["proposal_failures"] == 6
    assert states["Base"]["fallback_count"] == 0

    strict = {**spec, "task_id": "strict", "proposal_fallback": "none", "max_proposal_attempts": 1}
    state = _run_arm(lambda *_args: Adapter(), strict, "EGAB", tmp_path)
    assert state["stop_reason"] == "proposal_error"
    assert state["budget_spent"] == 0.0
