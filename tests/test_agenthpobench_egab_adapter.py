from __future__ import annotations

import pytest

from scripts.agenthpobench_egab_adapter import (
    AgentHPOBenchAdapter,
    _action_id,
    _decode_action,
    _proposal_schema,
    _resolve_metric_key,
)
from scripts.run_prior_yelp_autoresearch import parse_last_message


def test_metric_key_maps_task_metadata_onto_evaluator_output() -> None:
    assert _resolve_metric_key("roc_auc", {"test_auc": 0.87, "train_auc": 1.0}) == "test_auc"
    assert _resolve_metric_key("test_auc", {"test_auc": 0.87}) == "test_auc"
    with pytest.raises(KeyError):
        _resolve_metric_key("rmse", {"test_auc": 0.87})


def test_execute_edits_from_incumbent_after_regression() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id = "demo"
    adapter.module = None
    adapter.metric = "auc"
    adapter.direction = "higher"
    adapter.search_space = {"a": {"choices": [0, 1, 2]}, "b": {"choices": [0, 1]}}
    adapter.current = {"a": 0, "b": 0}
    adapter.history = []
    adapter._step = 0
    adapter._minimum_gain = 0.0
    adapter._incumbent = {"a": 0, "b": 0}
    adapter._incumbent_score = 0.5
    scores = {(1, 0): 0.4, (0, 1): 0.7, (2, 1): 0.6}
    evaluated: list[dict] = []

    def fake_eval(task_id, module, kind, trial, config):
        evaluated.append(dict(config))
        return {"trial": trial, "config": dict(config), "metrics": {"auc": scores[(config["a"], config["b"])]}}

    adapter._run_task_eval = fake_eval
    regressed = adapter.execute(_action_id("a", 1), 1.0)
    assert regressed["candidate"] == {"a": 1, "b": 0}
    assert regressed["active_candidate"] == {"a": 0, "b": 0}
    assert regressed["active_score"] == 0.5
    assert adapter.current == {"a": 0, "b": 0}

    improved = adapter.execute(_action_id("b", 1), 1.0)
    assert evaluated[1] == {"a": 0, "b": 1}
    assert improved["active_candidate"] == {"a": 0, "b": 1}
    assert improved["active_score"] == 0.7

    adapter.execute(_action_id("a", 2), 1.0)
    assert evaluated[2] == {"a": 2, "b": 1}
    assert adapter.current == {"a": 0, "b": 1}


def test_eval_cache_reuses_scores_per_task_seed_config_and_fingerprint(tmp_path) -> None:
    from scripts.agenthpobench_egab_adapter import cached_eval

    calls = []

    def run_eval(task_id, module, label, trial_idx, config):
        calls.append(dict(config))
        return {"trial": trial_idx, "kind": label, "config": dict(config), "metrics": {"auc": 0.1 * config["C"]}}

    stats: dict[str, int] = {}
    ev = cached_eval(run_eval, tmp_path, "fp1", 7, stats)
    first = ev("t", None, "baseline", 0, {"C": 1.0})
    again = ev("t", None, "intervention_3", 3, {"C": 1.0})
    assert len(calls) == 1 and stats == {"hits": 1, "misses": 1}
    assert again["metrics"] == first["metrics"] and again["cache_hit"] is True
    assert again["trial"] == 3 and again["kind"] == "intervention_3"
    # A different seed, config, or evaluator fingerprint is a miss.
    cached_eval(run_eval, tmp_path, "fp1", 8, stats)("t", None, "b", 0, {"C": 1.0})
    ev("t", None, "b", 1, {"C": 2.0})
    cached_eval(run_eval, tmp_path, "fp2", 7, stats)("t", None, "b", 0, {"C": 1.0})
    assert len(calls) == 4


def test_evaluator_fingerprint_tracks_sources_and_device_env(tmp_path, monkeypatch) -> None:
    from scripts.agenthpobench_egab_adapter import evaluator_fingerprint

    task = tmp_path / "tasks" / "main" / "demo"
    task.mkdir(parents=True)
    (task / "eval_demo.py").write_text("x = 1\n")
    base = evaluator_fingerprint(tmp_path, "demo")
    (task / "eval_demo.py").write_text("x = 2\n")
    changed = evaluator_fingerprint(tmp_path, "demo")
    monkeypatch.setenv("EGAB_AGENTHPOBENCH_CPU_ONLY", "1")
    assert len({base, changed, evaluator_fingerprint(tmp_path, "demo")}) == 3


def test_undeclared_direction_is_inferred_from_metric_name() -> None:
    from scripts.run_agenthpobench_sequential_pilot import _is_lower_better_metric

    for metric in ("fineweb10B_validation_loss", "MSE[0.5]", "wape", "FID", "WQL", "MAE", "test_rmse"):
        assert _is_lower_better_metric(metric), metric
    for metric in ("roc_auc", "accuracy_percent", "f1_fake", "win_rate", "success_rate"):
        assert not _is_lower_better_metric(metric), metric


def test_last_message_recovers_duplicated_stream_prefix() -> None:
    clean = '{"next_action": "a", "reason": "r"}'
    assert parse_last_message(clean) == ({"next_action": "a", "reason": "r"}, False)
    assert parse_last_message('{"' + clean) == ({"next_action": "a", "reason": "r"}, True)
    assert parse_last_message("{\n" + clean + "\n") == ({"next_action": "a", "reason": "r"}, True)
    with pytest.raises(ValueError):
        parse_last_message('{"next_action": ')


def test_agenthpobench_action_ids_round_trip() -> None:
    action = _action_id("scaler", "standard")
    assert '"' not in action
    assert "\\" not in action
    assert _decode_action(action) == ("scaler", "standard")
    assert _decode_action(_action_id("max_depth", None)) == ("max_depth", None)


def test_agenthpobench_proposal_schema_is_strict_output_compatible() -> None:
    schema = _proposal_schema([_action_id("C", 1.0)])
    assert set(schema["required"]) == set(schema["properties"])
    assert schema["properties"]["reason"]["minLength"] == 1


def test_agenthpobench_request_uses_bounded_controller_feedback() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id = "demo"
    adapter.seed = 7
    adapter.metric = "auc"
    adapter.direction = "higher"
    adapter.current = {"C": 3.0}
    adapter.history = [
        {"trial": 0, "config": {"C": 1.0}, "metrics": {"auc": 0.5}}
    ]
    recent = [
        {
            "round": 2,
            "action": _action_id("C", 2.0),
            "score": 0.6,
            "improved": True,
            "best_score": 0.6,
            "feedback": "auc=0.6",
        }
    ]
    external_prior = {
        "guidance": ["Try one linear calibration before changing model family."],
        "sources": ["https://example.org/paper"],
    }

    request = adapter._public_summary(
        {
            "best_candidate": {"C": 2.0},
            "best_score": 0.6,
            "current_score": 0.55,
            "current_objective_delta": -0.05,
            "budget_remaining": 1.0,
            "recent_history": recent,
            "external_prior": external_prior,
        },
        [_action_id("C", 4.0)],
    )

    assert request["best_config"] == {"C": 2.0}
    assert request["current_score"] == 0.55
    assert request["current_objective_delta"] == -0.05
    assert request["current_vs_best"] == {"C": {"current": 3.0, "best": 2.0}}
    assert request["history"] == recent
    assert request["legal_actions"] == [_action_id("C", 4.0)]
    assert request["external_prior"] == external_prior

    base_request = adapter._public_summary({}, [_action_id("C", 4.0)])
    assert base_request["history"] == [
        {"step": 0, "config": {"C": 1.0}, "score": 0.5}
    ]
    assert "external_prior" not in base_request


def test_minimum_public_gain_is_shared_by_every_arm() -> None:
    from scripts.agenthpobench_egab_adapter import _minimum_public_gain

    assert _minimum_public_gain({"minimum_public_gain": 0.01}) == 0.01
    # The runner reads acceptance_margin first; the adapter must agree.
    assert _minimum_public_gain({"acceptance_margin": 0.02, "minimum_public_gain": 0.01}) == 0.02
    assert _minimum_public_gain({}) == 0.0


def test_fresh_step_dir_never_collides_on_retry(tmp_path) -> None:
    from scripts.agenthpobench_egab_adapter import _fresh_step_dir

    first = _fresh_step_dir(tmp_path, "step-01")
    second = _fresh_step_dir(tmp_path, "step-01")
    third = _fresh_step_dir(tmp_path, "step-01")
    assert first.name == "step-01"
    assert second.name == "step-01-retry2"
    assert third.name == "step-01-retry3"
    assert all(path.is_dir() for path in (first, second, third))


def test_route_order_uses_prior_status_after_cold_start() -> None:
    from scripts.agenthpobench_egab_adapter import _prioritize_routes

    actions = ["x", "hint-contradicted", "hint-open"]
    summary = {
        "external_prior": None,
        "route_memory": [],
        "prior_status": [
            {"guidance_index": 0, "status": "contradicted", "hint_actions": [{"action": "hint-contradicted", "confidence": "high"}]},
            {"guidance_index": 1, "status": "untested", "hint_actions": [{"action": "hint-open", "confidence": "high"}]},
            {"guidance_index": 2, "status": "untested", "hint_actions": [{"action": "x", "confidence": "low"}]},
        ],
    }
    order = _prioritize_routes(actions, summary)
    # Only the open, non-low-confidence hint is promoted.
    assert order[0] == "hint-open"
    assert order.index("hint-contradicted") > 0


def test_route_order_uses_recent_window_when_route_memory_is_off() -> None:
    from scripts.agenthpobench_egab_adapter import _prioritize_routes

    summary = {
        "recent_history": [{"action": "a", "evidence_status": "regressed"}],
        "action_costs": {},
    }
    # Without route_memory the regressed route must still rank after untested ones.
    assert _prioritize_routes(["a", "b"], summary) == ["b", "a"]


def test_public_request_drops_current_best_duplicates_but_keeps_masked_nulls() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id, adapter.seed, adapter.metric, adapter.direction = "t", 1, "auc", "higher"
    adapter.current, adapter.history = {"C": 2.0}, []
    same = {"best_candidate": {"C": 2.0}, "best_score": 0.6, "current_score": 0.6,
            "current_objective_delta": 0.0, "recent_history": []}
    request = adapter._public_summary(same, ["x"])
    for field in ("best_config", "current_score", "current_objective_delta", "minimum_evidence_gain", "current_vs_best"):
        assert field not in request
    assert request["best_score"] == 0.6 and request["current_config"] == {"C": 2.0}
    # Masked views keep their explicit nulls.
    masked = adapter._public_summary({"best_candidate": None, "best_score": None, "current_score": None,
                                      "current_objective_delta": None, "recent_history": []}, ["x"])
    assert masked["current_score"] is None and "current_objective_delta" in masked


def test_egab_prompt_gates_delta_and_margin_rules(tmp_path) -> None:
    adapter = _bare_adapter(tmp_path)
    plain = adapter._egab_prompt({"legal_actions": _NATIVE})
    assert "direction-normalized" not in plain and "minimum_evidence_gain" not in plain
    full = adapter._egab_prompt({"legal_actions": _NATIVE, "current_objective_delta": -1, "minimum_evidence_gain": 0.1})
    assert "direction-normalized" in full and "minimum_evidence_gain" in full


def test_public_request_omits_cues_the_view_left_out() -> None:
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id, adapter.seed, adapter.metric, adapter.direction = "t", 1, "auc", "higher"
    adapter.current, adapter.history = {"C": 1.0}, []
    request = adapter._public_summary({"recent_history": [], "best_candidate": {"C": 1.0}, "prior_available": False}, ["x"])
    for field in ("best_action", "best_route", "feedback_signal", "decision_focus", "route_memory", "search_metrics"):
        assert field not in request
    assert request["prior_available"] is False
    request = adapter._public_summary({"recent_history": [], "route_memory": [], "decision_focus": "explore_untested"}, ["x"])
    assert request["route_memory"] == [] and request["decision_focus"] == "explore_untested"


def test_proposal_schema_includes_nullable_guidance_refs() -> None:
    schema = _proposal_schema([_action_id("C", 1.0)])
    assert "guidance_refs" in schema["required"]
    assert schema["properties"]["guidance_refs"]["type"] == ["array", "null"]


class _FakeResult:
    def __init__(self, payload):
        self.payload, self.error = payload, None


class _FakeProvider:
    def __init__(self, pick):
        self.pick, self.prompts = pick, []

    def propose(self, prompt, _step_dir):
        self.prompts.append(prompt)
        return _FakeResult({"next_action": self.pick, "reason": "test"})


def _bare_adapter(tmp_path, route_order="controller", provider_kind="scripted"):
    adapter = AgentHPOBenchAdapter.__new__(AgentHPOBenchAdapter)
    adapter.task_id, adapter.seed, adapter.metric, adapter.direction = "t", 1, "auc", "higher"
    adapter.current = {"C": 1.0}
    adapter.history = [{"trial": 0, "config": {"C": 1.0}, "metrics": {"auc": 0.5}}]
    adapter.search_space = {"C": {"choices": [1.0, 2.0, 4.0]}}
    adapter.route_order, adapter.provider_kind = route_order, provider_kind
    adapter.output_dir, adapter._step = tmp_path, 0
    return adapter


_NATIVE = [_action_id("C", 2.0), _action_id("C", 4.0)]
# The first native action just regressed, so the controller ranking demotes it.
_REGRESSED_FIRST = {"recent_history": [{"action": _NATIVE[0], "evidence_status": "regressed"}], "action_costs": {}}


def test_controller_order_reranks_and_neutral_order_keeps_native(tmp_path) -> None:
    controller = _bare_adapter(tmp_path).propose(_REGRESSED_FIRST, _NATIVE)
    assert controller["next_action"] == _NATIVE[1]
    assert controller["presented_rank"] == 0 and controller["fixed_order_agreement"] is False
    neutral = _bare_adapter(tmp_path, route_order="neutral").propose(_REGRESSED_FIRST, _NATIVE)
    assert neutral["next_action"] == _NATIVE[0]
    assert neutral["fixed_order_agreement"] is True


def test_egab_prompt_drops_follow_first_and_gates_same_factor_rule(tmp_path) -> None:
    adapter = _bare_adapter(tmp_path)
    plain = adapter._egab_prompt({"legal_actions": _NATIVE})
    assert "follow the first" not in plain
    assert "not a recommendation" in plain
    assert "same factor before leaving" not in plain
    cued = adapter._egab_prompt({"legal_actions": _NATIVE, "decision_focus": "test_nearby_sibling"})
    assert "same factor before leaving" in cued
    neutral = _bare_adapter(tmp_path, route_order="neutral")._egab_prompt({"legal_actions": _NATIVE})
    assert "carries no preference" in neutral


def test_superset_view_is_base_request_and_prompt_plus_egab_fields(tmp_path) -> None:
    base = _bare_adapter(tmp_path, provider_kind="codex")
    base.provider = _FakeProvider(_NATIVE[1])
    base.propose_base({"budget_remaining": 2}, _NATIVE)
    base_prompt = base.provider.prompts[0]

    adapter = _bare_adapter(tmp_path / "s", provider_kind="codex")
    adapter.egab_view, adapter._trial_notes, adapter._pending_reason = "superset", {}, None
    adapter._incumbent_score = 0.5
    adapter.provider = _FakeProvider(_NATIVE[1])
    # Controller ranking would demote nothing here; superset must keep native order anyway.
    proposal = adapter.propose(_REGRESSED_FIRST, _NATIVE)
    prompt = adapter.provider.prompts[0]
    assert proposal["next_action"] == _NATIVE[1]
    assert prompt.startswith(adapter.BASE_INSTRUCTIONS) and base_prompt.startswith(adapter.BASE_INSTRUCTIONS)
    request = adapter._superset_request({"budget_remaining": 2}, _NATIVE)
    base_request = base._base_request({"budget_remaining": 2}, _NATIVE)
    assert set(base_request) <= set(request)
    assert request["legal_actions"] == base_request["legal_actions"] == _NATIVE
    for compact_only in ("incumbent_anchor", "minimum_evidence_gain", "current_vs_best", "action_costs"):
        assert compact_only not in request
    assert adapter._pending_reason == (_NATIVE[1], "test")


def test_superset_history_carries_reason_and_outcome(tmp_path) -> None:
    adapter = _bare_adapter(tmp_path)
    adapter.egab_view, adapter._trial_notes = "superset", {}
    adapter.module, adapter._minimum_gain = None, 0.0
    adapter._incumbent, adapter._incumbent_score = {"C": 1.0}, 0.5
    adapter._run_task_eval = lambda _t, _m, _k, trial, config: {
        "trial": trial, "config": dict(config), "metrics": {"auc": 0.6 if config["C"] == 2.0 else 0.4}
    }
    adapter._pending_reason = (_NATIVE[0], "try larger C")
    adapter.execute(_NATIVE[0], 1.0)
    adapter._pending_reason = None
    adapter.execute(_NATIVE[1], 1.0)
    history = adapter._superset_request({"budget_remaining": 0}, [])["history"]
    assert "reason" not in history[0] and "outcome" not in history[0]
    assert history[1]["reason"] == "try larger C" and history[1]["outcome"] == "improved"
    assert history[2]["outcome"] == "not_improved" and "reason" not in history[2]
    assert adapter._superset_request({}, [])["best_score"] == 0.6


def test_codex_base_uses_an_independent_native_prompt(tmp_path) -> None:
    adapter = _bare_adapter(tmp_path, provider_kind="codex")
    adapter.provider = _FakeProvider(_NATIVE[1])
    proposal = adapter.propose_base({"budget_remaining": 2}, _NATIVE)
    assert proposal["next_action"] == _NATIVE[1]
    prompt = adapter.provider.prompts[0]
    for egab_only in ("external_prior", "prior_status", "incumbent_anchor", "decision_focus", "route_memory", "minimum_evidence_gain"):
        assert egab_only not in prompt
    assert '"score": 0.5' in prompt
    assert proposal["presented_rank"] == 1
