from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from scripts.adaptive_prior import (
    ADAPTIVE_ARM,
    apply_runtime_event,
    initial_candidate_portfolio,
    initial_runtime_state,
)
from scripts.prior_protocol import sha256_file, sha256_payload
from scripts.prior_study import (
    FEEDBACK_BINDING_VERSION,
    PUBLIC_FEEDBACK_VERSION,
    PUBLIC_STATE_VERSION,
    STUDY_ARMS,
    apply_study_feedback,
    initial_feedback_binding,
    initial_public_state,
    observation_hash,
    render_public_state,
    runtime_event_from_envelope,
    validate_feedback_binding,
    validate_public_feedback,
    validate_public_state,
)


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def adaptive_fixture() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    bundle = {
        "task_id": "study-task",
        "runtime": {"budget": 4, "budget_unit": "rounds"},
        "cards": [
            {
                "card_id": "C001",
                "state": "unresolved",
                "priority": {"decision_relevance": 0.9},
                "test": {"design": "Run a public matched contrast."},
                "evidence_count": 0,
                "contradiction_count": 0,
            },
            {
                "card_id": "C002",
                "state": "unresolved",
                "priority": {"decision_relevance": 0.7},
                "test": {"design": "Run a public robustness contrast."},
                "evidence_count": 0,
                "contradiction_count": 0,
            },
        ],
    }
    manifest = {"contract_version": "fixture", "task_id": "study-task"}
    portfolio = initial_candidate_portfolio(
        bundle,
        manifest,
        score_direction="higher",
        baseline_score=0.5,
    )
    runtime = initial_runtime_state(bundle, manifest, portfolio)
    public_state = initial_public_state(
        task_id="study-task",
        run_id="run-1",
        budget=4,
        budget_unit="rounds",
        score_direction="higher",
        baseline_score=0.5,
    )
    return public_state, runtime, portfolio, manifest


def adapter_files(root: Path) -> tuple[Path, Path, dict[str, str]]:
    executable = root / "public_adapter.py"
    configuration = root / "public_adapter.json"
    executable.write_text("print('public adapter fixture')\n", encoding="utf-8")
    configuration.write_text('{"public_score_field": "score"}\n', encoding="utf-8")
    producer = {
        "adapter_id": "fixture-public-adapter",
        "adapter_version": "v1",
        "executable_hash": sha256_file(executable),
        "configuration_hash": sha256_file(configuration),
    }
    return executable, configuration, producer


def make_envelope(
    producer: dict[str, str],
    *,
    round_index: int = 1,
    adaptive: bool = True,
    score: float | None = 0.6,
    candidate_id: str | None = "candidate-1",
    parent_ids: list[str] | None = None,
    phase: str = "diagnose",
    quality: str = "valid",
) -> dict[str, Any]:
    target_ids = ["C001"] if adaptive else []
    signals = (
        [
            {
                "card_id": "C001",
                "outcome": "supported",
                "evidence_refs": [f"public-feedback-{round_index}"],
                "reason": "The public matched contrast supports this route.",
                "next_test": "Run the public robustness contrast.",
                "materially_new_evidence": False,
            }
        ]
        if adaptive
        else []
    )
    candidate = None
    if candidate_id is not None:
        candidate = {
            "candidate_id": candidate_id,
            "parent_ids": parent_ids or ["baseline"],
            "artifact_ref": None,
            "artifact_hash": None,
            "hypothesis": "This public candidate improves the task-native score.",
            "rival": "The candidate is neutral or harmful.",
            "changed_dimensions": [f"public-factor-{round_index}"],
            "public_score": score,
            "retain": True,
        }
    return {
        "contract_version": PUBLIC_FEEDBACK_VERSION,
        "task_id": "study-task",
        "run_id": "run-1",
        "round": round_index,
        "event_type": "experiment",
        "phase": phase,
        "public_only": True,
        "producer": producer,
        "action_id": f"action-{round_index}",
        "observation_id": f"observation-{round_index}",
        "action_summary": f"Run public experiment {round_index}.",
        "selected_reason": "Test a declared distinction using public feedback.",
        "cost": 1,
        "observation_quality": quality,
        "expected_discrimination": 0.8,
        "target_card_ids": target_ids,
        "public_payload": {"score": score, "status": "public"},
        "card_signals": signals,
        "candidate": candidate,
        "final_uncertainties": [],
    }


def finalize_envelope(producer: dict[str, str], round_index: int) -> dict[str, Any]:
    envelope = make_envelope(
        producer,
        round_index=round_index,
        adaptive=False,
        score=None,
        candidate_id=None,
        phase="finalize",
        quality="missing",
    )
    envelope.update(
        {
            "event_type": "finalize",
            "cost": 0,
            "public_payload": {"status": "finalized"},
            "final_uncertainties": ["The legal search space was not exhausted."],
        }
    )
    return envelope


def binding_for(
    state: dict[str, Any],
    producer: dict[str, str],
    arm: str,
    runtime: dict[str, Any] | None = None,
    portfolio: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return initial_feedback_binding(
        state,
        arm=arm,
        runtime_state=runtime,
        portfolio=portfolio,
        **producer,
    )


def test_public_state_is_arm_invariant_and_hides_treatment_identity(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)

    bindings = {
        arm: binding_for(
            state,
            producer,
            arm,
            runtime if arm == ADAPTIVE_ARM else None,
            portfolio if arm == ADAPTIVE_ARM else None,
        )
        for arm in STUDY_ARMS
    }

    assert all(binding["public_state_hash"] == sha256_payload(state) for binding in bindings.values())
    assert "arm" not in state
    assert "card" not in json.dumps(state).lower()
    assert "ADAPTIVE_PRIOR" not in render_public_state(state)
    assert validate_public_state(state)["status"] == "ok"


def test_adaptive_feedback_updates_generic_and_card_indexed_state(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, ADAPTIVE_ARM, runtime, portfolio)
    envelope = make_envelope(producer)

    next_state, next_binding, next_runtime, next_portfolio, runtime_event = apply_study_feedback(
        state,
        binding,
        envelope,
        runtime_state=runtime,
        portfolio=portfolio,
    )

    assert next_state["incumbent_candidate_id"] == "candidate-1"
    assert next_runtime is not None and next_runtime["cards"][0]["state"] == "supported"
    assert next_portfolio is not None and next_portfolio["incumbent_candidate_id"] == "candidate-1"
    assert runtime_event is not None and runtime_event["candidate"]["branch_type"] == "prior_guided"
    assert runtime_event["public_observation_hash"] == observation_hash(envelope)
    assert len(next_binding["envelope_hashes"]) == 1
    assert next_binding["runtime_state_hash"] == sha256_payload(next_runtime)


def test_support_after_contradiction_keeps_card_inactive_and_accepts_candidate(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, ADAPTIVE_ARM, runtime, portfolio)
    first = make_envelope(producer)
    first["card_signals"][0]["outcome"] = "contradicted"
    state, binding, runtime, portfolio, _ = apply_study_feedback(
        state, binding, first, runtime_state=runtime, portfolio=portfolio,
    )
    second = make_envelope(producer, round_index=2, candidate_id="candidate-2", score=0.7)
    original = deepcopy(second)
    before = deepcopy(runtime["cards"][0])
    state, binding, runtime, portfolio, event = apply_study_feedback(
        state, binding, second, runtime_state=runtime, portfolio=portfolio,
    )
    assert second == original
    assert event["public_observation_hash"] == observation_hash(second)
    assert event["card_outcomes"][0]["outcome"] == "no_change"
    assert "explicit reactivation" in event["card_outcomes"][0]["reason"]
    card = runtime["cards"][0]
    for field in ["state", "influence", "evidence_count", "contradiction_count", "override_reason", "next_test"]:
        assert card[field] == before[field]
    assert card["use_count"] == before["use_count"] + 1
    assert state["round"] == runtime["round"] == 2
    assert state["incumbent_candidate_id"] == portfolio["incumbent_candidate_id"] == "candidate-2"
    assert state["budget"]["consumed"] == runtime["budget"]["consumed"] == 2
    assert validate_feedback_binding(binding, state=state, runtime_state=runtime, portfolio=portfolio)["status"] == "ok"


def test_explicit_reactivation_still_requires_materially_new_evidence(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, ADAPTIVE_ARM, runtime, portfolio)
    first = make_envelope(producer)
    first["card_signals"][0]["outcome"] = "contradicted"
    state, binding, runtime, portfolio, _ = apply_study_feedback(
        state, binding, first, runtime_state=runtime, portfolio=portfolio,
    )
    second = make_envelope(producer, round_index=2, candidate_id="candidate-2", score=0.7)
    second["card_signals"][0]["outcome"] = "reactivated"
    with pytest.raises(ValueError, match="reactivation requires materially_new_evidence=true"):
        apply_study_feedback(state, binding, second, runtime_state=runtime, portfolio=portfolio)
    second["card_signals"][0]["materially_new_evidence"] = True
    _, _, next_runtime, _, event = apply_study_feedback(
        state, binding, second, runtime_state=runtime, portfolio=portfolio,
    )
    assert event["card_outcomes"][0]["outcome"] == "reactivated"
    assert next_runtime["cards"][0]["state"] == "unresolved"


def test_same_public_feedback_produces_identical_four_arm_public_state(tmp_path: Path) -> None:
    initial, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    public_states: dict[str, dict[str, Any]] = {}
    for arm in STUDY_ARMS:
        state = deepcopy(initial)
        binding = binding_for(
            state,
            producer,
            arm,
            runtime if arm == ADAPTIVE_ARM else None,
            portfolio if arm == ADAPTIVE_ARM else None,
        )
        envelope = make_envelope(producer, adaptive=arm == ADAPTIVE_ARM)
        next_state, _, _, _, _ = apply_study_feedback(
            state,
            binding,
            envelope,
            runtime_state=deepcopy(runtime) if arm == ADAPTIVE_ARM else None,
            portfolio=deepcopy(portfolio) if arm == ADAPTIVE_ARM else None,
        )
        public_states[arm] = next_state

    assert len({json.dumps(state, sort_keys=True) for state in public_states.values()}) == 1


def test_control_arm_rejects_card_indexed_feedback(tmp_path: Path) -> None:
    state, _, _, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, "STATIC_CARDS")
    envelope = make_envelope(producer, adaptive=True)

    result = validate_public_feedback(envelope, state=state, binding=binding)

    assert result["status"] == "failed"
    assert any("non-adaptive arms cannot receive card-indexed feedback" in error for error in result["errors"])


def test_frozen_producer_hash_mismatch_is_rejected(tmp_path: Path) -> None:
    state, _, _, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, "NATIVE")
    envelope = make_envelope(producer, adaptive=False)
    envelope["producer"]["configuration_hash"] = "sha256:" + "0" * 64

    result = validate_public_feedback(envelope, state=state, binding=binding)

    assert result["status"] == "failed"
    assert any("producer does not match frozen binding" in error for error in result["errors"])


def test_replay_and_finalize_are_enforced(tmp_path: Path) -> None:
    state, _, _, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, "NATIVE")
    first = make_envelope(producer, adaptive=False)
    state, binding, _, _, _ = apply_study_feedback(state, binding, first)

    replay = make_envelope(producer, round_index=2, adaptive=False, candidate_id="candidate-2")
    replay["observation_id"] = first["observation_id"]
    replay["public_payload"] = deepcopy(first["public_payload"])
    replay_result = validate_public_feedback(replay, state=state, binding=binding)
    assert any("already been applied" in error for error in replay_result["errors"])

    final = finalize_envelope(producer, 2)
    state, binding, _, _, _ = apply_study_feedback(state, binding, final)
    assert state["status"] == "finalized"
    assert binding["status"] == "finalized"
    with pytest.raises(ValueError, match="finalized"):
        apply_study_feedback(state, binding, make_envelope(producer, round_index=3, adaptive=False))


def test_binding_detects_public_state_tampering(tmp_path: Path) -> None:
    state, _, _, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, "EVIDENCE_PROSE")
    state["budget"]["remaining"] = 3.5

    result = validate_feedback_binding(binding, state=state)

    assert result["status"] == "failed"
    assert any("public_state_hash does not match" in error for error in result["errors"])


def test_new_contracts_validate_against_json_schemas(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    _, _, producer = adapter_files(tmp_path)
    binding = binding_for(state, producer, ADAPTIVE_ARM, runtime, portfolio)
    envelope = make_envelope(producer)
    fixtures = [
        ("public_run_state.schema.json", state),
        ("public_feedback_binding.schema.json", binding),
        ("public_feedback_envelope.schema.json", envelope),
    ]
    for schema_name, payload in fixtures:
        schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(payload)
    assert state["contract_version"] == PUBLIC_STATE_VERSION
    assert binding["contract_version"] == FEEDBACK_BINDING_VERSION


def test_prior_study_cli_adaptive_round_trip(tmp_path: Path) -> None:
    state, runtime, portfolio, _ = adaptive_fixture()
    executable, configuration, producer = adapter_files(tmp_path)
    runtime_path = tmp_path / "runtime" / "prior_runtime_state.json"
    portfolio_path = tmp_path / "runtime" / "candidate_portfolio.json"
    runtime_path.parent.mkdir()
    runtime_path.write_text(json.dumps(runtime, indent=2) + "\n", encoding="utf-8")
    portfolio_path.write_text(json.dumps(portfolio, indent=2) + "\n", encoding="utf-8")
    public_dir = tmp_path / "agent" / "public"
    verifier_dir = tmp_path / "verifier"
    init = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "init",
            "--task-id",
            state["task_id"],
            "--run-id",
            state["run_id"],
            "--arm",
            ADAPTIVE_ARM,
            "--budget",
            "4",
            "--budget-unit",
            "rounds",
            "--direction",
            "higher",
            "--baseline-score",
            "0.5",
            "--adapter-id",
            producer["adapter_id"],
            "--adapter-version",
            producer["adapter_version"],
            "--adapter-executable",
            str(executable),
            "--adapter-config",
            str(configuration),
            "--public-output-dir",
            str(public_dir),
            "--verifier-output-dir",
            str(verifier_dir),
            "--runtime-state",
            str(runtime_path),
            "--portfolio",
            str(portfolio_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert init.returncode == 0, init.stdout + init.stderr
    assert not (public_dir / "public_feedback_binding.json").exists()

    envelope_path = tmp_path / "envelope.json"
    envelope_path.write_text(json.dumps(make_envelope(producer), indent=2) + "\n", encoding="utf-8")
    update = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "update",
            "--state",
            str(public_dir / "public_run_state.json"),
            "--binding",
            str(verifier_dir / "public_feedback_binding.json"),
            "--envelope",
            str(envelope_path),
            "--adapter-executable",
            str(executable),
            "--adapter-config",
            str(configuration),
            "--runtime-state",
            str(runtime_path),
            "--portfolio",
            str(portfolio_path),
            "--overwrite",
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert update.returncode == 0, update.stdout + update.stderr
    update_payload = json.loads(update.stdout)
    assert update_payload["runtime_event_output"].endswith("prior_runtime_event_round_0001.json")
    assert update_payload["planning_view_output"].endswith("prior_planning_view.md")
    planning_view = Path(update_payload["planning_view_output"]).read_text(encoding="utf-8")
    assert "`candidate-1`" in planning_view

    validate = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "validate",
            "--state",
            str(public_dir / "public_run_state.json"),
            "--binding",
            str(verifier_dir / "public_feedback_binding.json"),
            "--adapter-executable",
            str(executable),
            "--adapter-config",
            str(configuration),
            "--runtime-state",
            str(runtime_path),
            "--portfolio",
            str(portfolio_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert validate.returncode == 0, validate.stdout + validate.stderr
    assert json.loads(validate.stdout)["status"] == "ok"


def test_prior_study_cli_rejects_nested_verifier_surface(tmp_path: Path) -> None:
    executable, configuration, producer = adapter_files(tmp_path)
    public_dir = tmp_path / "agent"
    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-study",
            "init",
            "--task-id",
            "study-task",
            "--run-id",
            "run-1",
            "--arm",
            "NATIVE",
            "--budget",
            "4",
            "--budget-unit",
            "rounds",
            "--direction",
            "higher",
            "--adapter-id",
            producer["adapter_id"],
            "--adapter-version",
            producer["adapter_version"],
            "--adapter-executable",
            str(executable),
            "--adapter-config",
            str(configuration),
            "--public-output-dir",
            str(public_dir),
            "--verifier-output-dir",
            str(public_dir / "verifier"),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert completed.returncode == 1
    assert "disjoint and non-nested" in completed.stdout


def test_runtime_event_conversion_preserves_outside_prior_route(tmp_path: Path) -> None:
    _, _, producer = adapter_files(tmp_path)
    envelope = make_envelope(producer, adaptive=False)

    event = runtime_event_from_envelope(envelope)

    assert event["candidate"]["branch_type"] == "outside_prior"
    assert event["target_card_ids"] == []
