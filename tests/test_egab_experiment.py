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


class _PriorRecordingAdapter:
    direction = "higher"

    def __init__(self, seen, arm):
        self.seen, self.arm = seen, arm

    def valid_actions(self):
        return {"a": 1, "b": 1}

    def initial_result(self):
        return {"score": 0, "candidate": "baseline"}

    def propose(self, summary, actions):
        self.seen.setdefault(self.arm, []).append(summary)
        return {"next_action": actions[0]}

    def propose_base(self, summary, actions):
        return {"next_action": actions[0]}

    def execute(self, action, cost):
        return {"action": action, "cost": cost, "score": 1, "candidate": action}


_REAL_PRIOR = {"guidance": ["Real route."], "sources": ["https://example.org/real"]}
_IRRELEVANT_PRIOR = {"guidance": ["Unrelated advice."], "sources": ["https://example.org/other"]}


def test_factorial_arms_isolate_prior_and_feedback(tmp_path) -> None:
    from scripts.run_egab_experiment import ARM_PRESETS

    seen = {}
    spec = {"task_id": "f", "seed": 1, "budget": 2, "external_prior": _REAL_PRIOR, "irrelevant_prior": _IRRELEVANT_PRIOR}
    arms = (*ARM_PRESETS["factorial"], "EGAB-IrrelevantPrior")
    states = {arm: _run_arm(lambda _t, _s, arm, _o, _spec: _PriorRecordingAdapter(seen, arm), spec, arm, tmp_path) for arm in arms}
    assert seen["EGAB"][0]["external_prior"]["guidance"] == ["Real route."]
    assert seen["EGAB-MaskedFeedback"][0]["external_prior"]["guidance"] == ["Real route."]
    assert seen["EGAB-NoPrior"][0]["external_prior"] is None
    assert seen["EGAB-NoPrior-MaskedFeedback"][0]["external_prior"] is None
    assert seen["EGAB-IrrelevantPrior"][0]["external_prior"]["guidance"] == ["Unrelated advice."]
    assert seen["EGAB-MaskedFeedback"][1]["current_score"] is None
    assert seen["EGAB-NoPrior"][1]["current_score"] == 1
    assert states["EGAB-MaskedFeedback"]["arm_feedback"] == "masked"
    assert states["Base"]["external_prior"] is None
    assert all(state["budget_spent"] == 2.0 for state in states.values())


def test_irrelevant_prior_arm_requires_its_prior(tmp_path) -> None:
    import pytest

    spec = {"task_id": "i", "seed": 1, "budget": 1}
    with pytest.raises(ValueError, match="irrelevant_prior"):
        _run_arm(lambda *_args: _PriorRecordingAdapter({}, "x"), spec, "EGAB-IrrelevantPrior", tmp_path)


def test_resolve_arms_accepts_presets_and_rejects_unknown() -> None:
    import pytest
    from scripts.run_egab_experiment import _resolve_arms

    assert _resolve_arms({}) == ARMS
    assert "EGAB-NoPrior-MaskedFeedback" in _resolve_arms({"arms": "factorial"})
    assert _resolve_arms({"arms": ["EGAB", "Base"]}) == ("EGAB", "Base")
    with pytest.raises(ValueError, match="unknown arms"):
        _resolve_arms({"arms": ["EGAB", "Oracle"]})
    with pytest.raises(ValueError, match="preset"):
        _resolve_arms({"arms": "everything"})


def test_incumbent_auc_integrates_best_so_far_gain() -> None:
    from scripts.run_egab_experiment import _incumbent_auc

    state = {"history": [{"cost": 1, "best_score": 0}, {"cost": 1, "best_score": 2}, {"cost": 2, "best_score": 2}]}
    # gain 0 for 2 units, then 2 for 2 units -> mean 1.0
    assert _incumbent_auc(state, 0.0, "higher", 4) == 1.0
    # early stop after one improving unit keeps the last gain for the rest
    assert _incumbent_auc({"history": [{"cost": 1, "best_score": 3}]}, 0.0, "higher", 3) == 2.0
    assert _incumbent_auc({"history": [{"cost": 1, "best_score": 4}]}, 5.0, "lower", 1) == 0.0


def test_factorial_summary_computes_effects_and_skips_bad_blocks() -> None:
    from scripts.run_egab_experiment import _factorial_summary

    def row(arm, seed, gain, feedback="true"):
        return {"arm": arm, "task_id": "t", "seed": seed, "gain_over_baseline": gain, "incumbent_auc": gain / 2, "arm_feedback": feedback}

    results = [
        row("EGAB", 1, 4), row("EGAB-NoPrior", 1, 2), row("EGAB-MaskedFeedback", 1, 1), row("EGAB-NoPrior-MaskedFeedback", 1, 1),
        row("EGAB", 2, 4, feedback="randomized"), row("EGAB-NoPrior", 2, 2), row("EGAB-MaskedFeedback", 2, 1), row("EGAB-NoPrior-MaskedFeedback", 2, 1),
        row("EGAB", 3, 4),
    ]
    summary = _factorial_summary(results)
    effects = summary["blocks"][0]["gain_over_baseline"]
    assert effects == {"prior_effect": 1.0, "feedback_effect": 2.0, "interaction": 2.0}
    assert summary["mean"]["incumbent_auc"]["feedback_effect"] == 1.0
    assert {item["reason"] for item in summary["skipped"]} == {"egab_feedback_not_true", "incomplete_cells"}
    assert _factorial_summary([row("Base", 1, 0)]) is None


def test_factorial_preset_runs_end_to_end(tmp_path) -> None:
    payload = json.loads((ROOT / "examples/minimal/egab_demo_input.json").read_text(encoding="utf-8"))
    payload["adapter"] = str(ROOT / "examples/minimal" / payload["adapter"])
    payload["arms"] = "factorial"
    input_path = tmp_path / "input.json"
    input_path.write_text(json.dumps(payload), encoding="utf-8")
    assert main([str(input_path), "--output", str(tmp_path / "runs")]) == 0
    result = json.loads((tmp_path / "runs" / "experiment.json").read_text(encoding="utf-8"))
    assert result["run_count"] == 6
    assert len(result["factorial"]["blocks"]) == 1
    assert set(result["factorial"]["mean"]) == {"gain_over_baseline", "incumbent_auc"}
    with (tmp_path / "runs" / "summary.csv").open(encoding="utf-8", newline="") as handle:
        assert {"incumbent_auc", "arm_prior", "arm_feedback"} <= set(next(csv.DictReader(handle)))


def test_neutral_order_arm_passes_route_order_and_reports_anchoring(tmp_path) -> None:
    from scripts.run_egab_experiment import ARM_PRESETS

    specs_seen = {}

    class Adapter(_PriorRecordingAdapter):
        def propose(self, summary, actions):
            # Pick the second action once, the first otherwise.
            rank = 1 if len(actions) > 1 and not self.seen.get("picked") else 0
            self.seen["picked"] = True
            return {"next_action": actions[rank], "presented_rank": rank, "presented_count": len(actions), "fixed_order_agreement": rank == 0}

    def factory(_task_id, _seed, arm, _output_dir, run_spec):
        specs_seen[arm] = run_spec
        return Adapter({}, arm)

    spec = {"task_id": "n", "seed": 1, "budget": 2}
    state = _run_arm(factory, spec, "EGAB-NeutralOrder", tmp_path)
    assert specs_seen["EGAB-NeutralOrder"]["route_order"] == "neutral"
    assert state["arm_route_order"] == "neutral"
    assert [event["presented_rank"] for event in state["history"]] == [1, 0]
    assert state["process_metrics"]["first_choice_rate"] == 0.5
    assert state["process_metrics"]["fixed_order_agreement_rate"] == 0.5
    _run_arm(factory, {**spec, "task_id": "c"}, "EGAB", tmp_path)
    assert specs_seen["EGAB"]["route_order"] == "controller"
    assert ARM_PRESETS["diagnostic"] == ("EGAB", "EGAB-NeutralOrder", "No-reflection")


def test_anchoring_rates_are_none_without_rank_metadata(tmp_path) -> None:
    state = _run_arm(lambda _t, _s, arm, _o, _spec: _PriorRecordingAdapter({}, arm), {"task_id": "r", "seed": 1, "budget": 1}, "EGAB", tmp_path)
    assert state["process_metrics"]["first_choice_rate"] is None
    assert state["process_metrics"]["fixed_order_agreement_rate"] is None


def test_superset_arm_passes_view_and_random_arm_is_seeded(tmp_path) -> None:
    from scripts.run_egab_experiment import ARM_PRESETS

    specs_seen = {}

    def factory(_task_id, _seed, arm, _output_dir, run_spec):
        specs_seen[arm] = run_spec
        return _PriorRecordingAdapter({}, arm)

    spec = {"task_id": "s", "seed": 3, "budget": 4, "external_prior": _REAL_PRIOR}
    state = _run_arm(factory, spec, "EGAB-Superset-NoPrior", tmp_path)
    assert specs_seen["EGAB-Superset-NoPrior"]["egab_view"] == "superset"
    assert "external_prior" not in specs_seen["EGAB-Superset-NoPrior"]
    assert state["arm_egab_view"] == "superset"
    _run_arm(factory, spec, "EGAB", tmp_path)
    assert specs_seen["EGAB"]["egab_view"] == "compact"

    first = _run_arm(factory, {**spec, "task_id": "r1"}, "Random", tmp_path)
    again = _run_arm(factory, {**spec, "task_id": "r1"}, "Random", tmp_path / "again")
    assert [e["selected_route"] for e in first["history"]] == [e["selected_route"] for e in again["history"]]
    assert first["fallback_count"] == 0
    assert ARM_PRESETS["superset"] == ("Base", "Random", "EGAB-NoPrior", "EGAB-Superset-NoPrior")


def test_paired_summary_counts_wins_and_excludes_fallback_pairs() -> None:
    from scripts.run_egab_experiment import _paired_summary, _sign_test_p

    def row(arm, seed, gain, fallback=0):
        return {"task_id": "t", "seed": seed, "arm": arm, "gain_over_baseline": gain, "incumbent_auc": gain, "fallback_count": fallback}

    results = [
        row("Base", 1, 1.0), row("EGAB", 1, 2.0),
        row("Base", 2, 1.0), row("EGAB", 2, 1.0),
        row("Base", 3, 2.0), row("EGAB", 3, 0.0, fallback=2),
    ]
    entry = _paired_summary(results)["comparisons"][0]
    assert entry["arm"] == "EGAB"
    gain = entry["all"]["metrics"]["gain_over_baseline"]
    assert (gain["wins"], gain["losses"], gain["ties"]) == (1, 1, 1)
    assert entry["clean"]["pairs"] == 2
    assert entry["clean"]["metrics"]["gain_over_baseline"]["mean_diff"] == 0.5
    assert "cost_to_success" not in entry["all"]["metrics"]
    assert _sign_test_p(0, 0) is None
    assert _sign_test_p(5, 0) == 0.0625
    assert _paired_summary([row("EGAB", 1, 1.0)]) is None


def test_paired_summary_reports_censored_cost_to_success_with_threshold() -> None:
    from scripts.run_egab_experiment import _paired_summary

    def row(arm, seed, cost):
        return {"task_id": "t", "seed": seed, "arm": arm, "gain_over_baseline": 0.0, "incumbent_auc": 0.0,
                "fallback_count": 0, "quality_threshold": 0.9, "budget": 5.0, "cost_to_success": cost}

    results = [
        row("Base", 1, 4.0), row("EGAB", 1, 2.0),   # EGAB reaches it sooner
        row("Base", 2, None), row("EGAB", 2, 5.0),  # only EGAB reaches it; Base censored at 6
        row("Base", 3, 3.0), row("EGAB", 3, None),  # only Base reaches it
    ]
    block = _paired_summary(results)["comparisons"][0]["all"]
    cost = block["metrics"]["cost_to_success"]
    assert (cost["wins"], cost["losses"], cost["ties"]) == (2, 1, 0)
    assert cost["mean_diff"] == (2.0 + 1.0 - 3.0) / 3
    assert block["successes"] == {"arm": 2, "reference": 2}


def test_proposal_errors_back_off_exponentially_and_reset(tmp_path, monkeypatch) -> None:
    import scripts.run_egab_experiment as runner

    sleeps = []
    monkeypatch.setattr(runner.time, "sleep", sleeps.append)
    outcomes = iter([{"_stop": "proposal_error"}] * 3 + [{"next_action": "a"}] + [{"_stop": "proposal_error"}] + [{"next_action": "b"}])

    class Adapter(_PriorRecordingAdapter):
        def propose(self, summary, actions):
            return next(outcomes)

    spec = {"task_id": "bk", "seed": 1, "budget": 2, "max_proposal_attempts": 4,
            "proposal_retry_delay_seconds": 60, "proposal_retry_max_delay_seconds": 150}
    _run_arm(lambda _t, _s, arm, _o, _spec: Adapter({}, arm), spec, "EGAB", tmp_path)
    # 60, 120, then capped at 150; the success resets the next wait to 60.
    assert sleeps == [60, 120, 150, 60]


def test_runner_withdraws_prior_by_default_and_records_cap(tmp_path) -> None:
    state = _run_arm(lambda _t, _s, arm, _o, _spec: _PriorRecordingAdapter({}, arm),
                     {"task_id": "w", "seed": 1, "budget": 1, "external_prior": _REAL_PRIOR}, "EGAB", tmp_path)
    assert state["max_unsupported_prior_actions"] == 2
    off = _run_arm(lambda _t, _s, arm, _o, _spec: _PriorRecordingAdapter({}, arm),
                   {"task_id": "w2", "seed": 1, "budget": 1, "max_unsupported_prior_actions": None}, "EGAB", tmp_path)
    assert off["max_unsupported_prior_actions"] is None
