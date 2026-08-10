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
    PORTFOLIO_VERSION,
    RUNTIME_EVENT_VERSION,
    RUNTIME_STATE_VERSION,
    apply_runtime_event,
    initial_candidate_portfolio,
    initial_runtime_state,
    render_planning_view,
    validate_candidate_portfolio,
    validate_runtime_event,
    validate_runtime_state,
)
from scripts.prior_protocol import (
    BUNDLE_VERSION,
    CARD_VERSION,
    build_manifest,
    render_prior,
    sha256_file,
    sha256_payload,
    source_fingerprint,
)


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def make_card(card_id: str, source: dict[str, Any], relevance: float) -> dict[str, Any]:
    return {
        "contract_version": CARD_VERSION,
        "card_id": card_id,
        "source_ids": [source["source_id"]],
        "role": f"Role {card_id}",
        "claim": f"A controlled change for {card_id} improves the public endpoint.",
        "rival": f"The response for {card_id} is null or caused by another factor.",
        "test": {
            "design": f"Run a matched contrast for {card_id}",
            "cost": 1,
            "expected_observation": "A stable public matched contrast",
        },
        "applicability": ["The task exposes the named factor."],
        "falsification": ["A repeated valid matched null or reversal."],
        "abstain_if": ["The factor is absent or the test is illegal."],
        "provenance": {
            "source_spans": source["spans"],
            "source_fingerprint": source_fingerprint([source]),
            "review_status": "proxy_reviewed",
            "reviewer_type": "proxy_llm",
        },
        "priority": {"decision_relevance": relevance, "criticality": "important"},
        "transfer": {
            "source_reliability": "high",
            "task_fit": "moderate",
            "transfer_uncertainty": "moderate",
        },
        "state": "unresolved",
        "evidence_count": 0,
        "contradiction_count": 0,
    }


def frozen_fixture(root: Path) -> tuple[dict[str, Any], dict[str, Any], Path, Path, Path, Path]:
    snapshot_dir = root / "source_snapshots"
    snapshot_dir.mkdir(parents=True)
    sources = []
    for index in range(1, 4):
        passage = f"Public source passage {index} supports a controlled discriminating experiment."
        path = snapshot_dir / f"S{index:03d}.txt"
        path.write_text(passage + "\n", encoding="utf-8")
        sources.append(
            {
                "source_id": f"S{index:03d}",
                "title": f"Source {index}",
                "locator": f"https://example.test/{index}",
                "snapshot_path": f"source_snapshots/S{index:03d}.txt",
                "snapshot_hash": sha256_file(path),
                "snapshot_kind": "content",
                "spans": [passage],
            }
        )
    bundle = {
        "contract_version": BUNDLE_VERSION,
        "task_id": "adaptive-test",
        "prior_version": "v1",
        "objective": "Improve a public score under four units of budget.",
        "runtime": {
            "required_reads": ["program.md", "feedback.json"],
            "budget": 4,
            "budget_unit": "rounds",
            "finalization_rule": "Finalize after the experiment budget closes.",
        },
        "sources": sources,
        "cards": [
            make_card("C001", sources[0], 0.9),
            make_card("C002", sources[1], 0.8),
            make_card("C003", sources[2], 0.7),
        ],
        "review": {"status": "proxy_reviewed", "reviewer_type": "proxy_llm"},
        "abstention": {"active": False, "reason": ""},
    }
    bundle_path = root / "prior_cards.json"
    task_path = root / "task_context.json"
    agents_path = root / "AGENTS.md"
    manifest_path = root / "prior_manifest.json"
    bundle_path.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    task_path.write_text('{"task_id": "adaptive-test"}\n', encoding="utf-8")
    rendered = render_prior(bundle)
    agents_path.write_text(rendered, encoding="utf-8")
    manifest = build_manifest(bundle, task_path, rendered)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return bundle, manifest, bundle_path, manifest_path, task_path, agents_path


def make_event(
    round_index: int,
    *,
    card_id: str = "C001",
    outcome: str = "supported",
    score: float | None = 0.6,
    candidate_id: str | None = None,
    parent_ids: list[str] | None = None,
    branch_type: str = "prior_guided",
    quality: str = "valid",
    phase: str = "diagnose",
    retain: bool = True,
) -> dict[str, Any]:
    target_ids = [] if branch_type == "outside_prior" else [card_id]
    outcomes = []
    if target_ids:
        outcomes = [
            {
                "card_id": card_id,
                "outcome": outcome,
                "evidence_refs": [f"public-observation-{round_index}"],
                "reason": "Public feedback supports this state transition.",
                "next_test": f"Next public contrast after round {round_index}",
                "materially_new_evidence": outcome == "reactivated",
            }
        ]
    candidate = None
    if candidate_id:
        candidate = {
            "candidate_id": candidate_id,
            "parent_ids": parent_ids or ["baseline"],
            "branch_type": branch_type,
            "artifact_ref": None,
            "artifact_hash": None,
            "hypothesis": "This candidate improves the public endpoint.",
            "rival": "The change is neutral or harmful.",
            "changed_dimensions": [f"dimension-{round_index}"],
            "target_card_ids": target_ids,
            "public_score": score,
            "retain": retain,
        }
    return {
        "contract_version": RUNTIME_EVENT_VERSION,
        "task_id": "adaptive-test",
        "round": round_index,
        "event_type": "experiment",
        "phase": phase,
        "action_id": f"action-{round_index}",
        "observation_id": f"observation-{round_index}",
        "public_observation_hash": sha256_payload({"public_observation": round_index}),
        "public_only": True,
        "action_summary": f"Run public experiment {round_index}.",
        "selected_reason": "Test a declared distinction under the public contract.",
        "cost": 1,
        "observation_quality": quality,
        "expected_discrimination": 0.8,
        "target_card_ids": target_ids,
        "card_outcomes": outcomes,
        "candidate": candidate,
        "final_uncertainties": [],
    }


def finalize_event(round_index: int) -> dict[str, Any]:
    return {
        "contract_version": RUNTIME_EVENT_VERSION,
        "task_id": "adaptive-test",
        "round": round_index,
        "event_type": "finalize",
        "phase": "finalize",
        "action_id": f"finalize-{round_index}",
        "observation_id": f"final-observation-{round_index}",
        "public_observation_hash": sha256_payload({"finalize": round_index}),
        "public_only": True,
        "action_summary": "Finalize the incumbent and report uncertainty.",
        "selected_reason": "The public runtime contract requires finalization.",
        "cost": 0,
        "observation_quality": "missing",
        "expected_discrimination": 0,
        "target_card_ids": [],
        "card_outcomes": [],
        "candidate": None,
        "final_uncertainties": ["The remaining outside-prior space was not exhausted."],
    }


def initialized(root: Path) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any]]:
    bundle, manifest, *_ = frozen_fixture(root)
    portfolio = initial_candidate_portfolio(
        bundle, manifest, score_direction="higher", baseline_score=0.5
    )
    state = initial_runtime_state(bundle, manifest, portfolio)
    return bundle, manifest, state, portfolio


def test_initial_state_and_portfolio_validate_against_schemas(tmp_path: Path) -> None:
    bundle, manifest, state, portfolio = initialized(tmp_path)

    assert state["contract_version"] == RUNTIME_STATE_VERSION
    assert portfolio["contract_version"] == PORTFOLIO_VERSION
    assert state["policy"]["gate"] == "cold_start"
    assert state["policy"]["global_influence"] == 0.5
    assert state["cards"][0]["influence"] == 0.45
    assert state["suggestion"]["outside_prior_required"] is True
    assert validate_candidate_portfolio(portfolio, bundle=bundle, manifest=manifest)["status"] == "ok"
    assert validate_runtime_state(
        state, portfolio=portfolio, bundle=bundle, manifest=manifest
    )["status"] == "ok"

    state_schema = json.loads((ROOT / "schemas/prior_runtime_state.schema.json").read_text(encoding="utf-8"))
    portfolio_schema = json.loads((ROOT / "schemas/candidate_portfolio.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(state_schema)
    Draft202012Validator.check_schema(portfolio_schema)
    Draft202012Validator(state_schema).validate(state)
    Draft202012Validator(portfolio_schema).validate(portfolio)


def test_valid_improvement_updates_decay_card_and_incumbent(tmp_path: Path) -> None:
    bundle, manifest, state, portfolio = initialized(tmp_path)
    event = make_event(1, candidate_id="candidate-1", score=0.6)

    assert validate_runtime_event(event, state=state, portfolio=portfolio)["status"] == "ok"
    next_state, next_portfolio = apply_runtime_event(state, portfolio, event)

    assert next_state["round"] == 1
    assert next_state["valid_observation_count"] == 1
    assert next_state["policy"]["gate"] == "normal"
    assert next_state["policy"]["no_improvement_count"] == 0
    assert next_state["policy"]["global_influence"] == pytest.approx(1 / 12)
    assert next_state["cards"][0]["state"] == "supported"
    assert next_state["cards"][0]["use_count"] == 1
    assert next_state["cards"][0]["influence"] == pytest.approx(0.0375)
    assert next_portfolio["incumbent_candidate_id"] == "candidate-1"
    assert next_portfolio["nodes"][0]["status"] == "retained"
    assert next_portfolio["nodes"][1]["status"] == "incumbent"
    assert validate_runtime_state(
        next_state, portfolio=next_portfolio, bundle=bundle, manifest=manifest
    )["status"] == "ok"


def test_contradiction_zeroes_card_and_stagnation_reinvokes_prior(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    first = make_event(
        1,
        outcome="contradicted",
        candidate_id="candidate-1",
        score=0.4,
        retain=False,
    )
    state, portfolio = apply_runtime_event(state, portfolio, first)

    assert state["cards"][0]["state"] == "contradicted"
    assert state["cards"][0]["influence"] == 0
    assert state["policy"]["no_improvement_count"] == 1
    normal_influence = state["policy"]["global_influence"]

    second = make_event(
        2,
        card_id="C002",
        outcome="supported",
        candidate_id="candidate-2",
        parent_ids=["baseline"],
        score=0.45,
        retain=True,
    )
    state, portfolio = apply_runtime_event(state, portfolio, second)

    assert state["policy"]["gate"] == "stagnation"
    assert state["policy"]["no_improvement_count"] == 2
    assert state["policy"]["global_influence"] == 0.25
    assert state["policy"]["global_influence"] > normal_influence
    assert state["suggestion"]["mode"] == "explore"
    assert state["suggestion"]["outside_prior_required"] is True


def test_invalid_observation_cannot_contradict_card(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    event = make_event(
        1,
        outcome="contradicted",
        candidate_id="candidate-1",
        score=None,
        quality="invalid",
    )

    result = validate_runtime_event(event, state=state, portfolio=portfolio)

    assert result["status"] == "failed"
    assert any("state-changing outcome requires a valid observation" in error for error in result["errors"])


def test_outside_prior_branch_and_composition_are_preserved(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    outside = make_event(
        1,
        branch_type="outside_prior",
        candidate_id="outside-1",
        score=0.55,
    )
    state, portfolio = apply_runtime_event(state, portfolio, outside)
    guided = make_event(
        2,
        candidate_id="guided-1",
        parent_ids=["outside-1"],
        score=0.56,
        card_id="C001",
    )
    state, portfolio = apply_runtime_event(state, portfolio, guided)
    composition = make_event(
        3,
        candidate_id="composition-1",
        parent_ids=["outside-1", "guided-1"],
        branch_type="composition",
        phase="compose",
        card_id="C001",
        score=0.6,
    )
    state, portfolio = apply_runtime_event(state, portfolio, composition)

    assert [node["branch_type"] for node in portfolio["nodes"]] == [
        "baseline",
        "outside_prior",
        "prior_guided",
        "composition",
    ]
    assert portfolio["incumbent_candidate_id"] == "composition-1"
    assert state["portfolio_hash"] == sha256_payload(portfolio)


def test_finalize_closes_runtime_and_rejects_more_events(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    state, portfolio = apply_runtime_event(state, portfolio, finalize_event(1))

    assert state["status"] == "finalized"
    assert portfolio["status"] == "finalized"
    assert state["policy"]["gate"] == "finalized"
    assert state["policy"]["global_influence"] == 0
    assert state["suggestion"]["mode"] == "finalize"
    with pytest.raises(ValueError, match="finalized adaptive runtime"):
        apply_runtime_event(state, portfolio, make_event(2, candidate_id="late"))


def test_validation_rejects_tampered_influence_and_portfolio_hash(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    state["cards"][0]["influence"] = 0.01
    state["portfolio_hash"] = "sha256:" + "0" * 64

    result = validate_runtime_state(state, portfolio=portfolio)

    assert result["status"] == "failed"
    assert any("deterministic state value" in error for error in result["errors"])
    assert any("does not match candidate portfolio" in error for error in result["errors"])


def test_validation_reports_independent_state_and_card_errors(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    state["status"] = "invalid-status"
    state["cards"][0]["influence"] = 0.01

    result = validate_runtime_state(state, portfolio=portfolio)

    assert result["status"] == "failed"
    assert any("status is invalid" in error for error in result["errors"])
    assert any("deterministic state value" in error for error in result["errors"])


def test_state_validation_binds_portfolio_manifest_status_and_round(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    portfolio["prior_manifest_hash"] = "sha256:" + "1" * 64
    portfolio["status"] = "finalized"
    portfolio["nodes"].append(
        {
            "candidate_id": "future-candidate",
            "round": 1,
            "parent_ids": ["baseline"],
            "branch_type": "outside_prior",
            "status": "retained",
            "artifact_ref": None,
            "artifact_hash": None,
            "hypothesis": "A public outside-prior branch improves the endpoint.",
            "rival": "The branch is neutral or harmful.",
            "changed_dimensions": ["outside-prior-factor"],
            "target_card_ids": [],
            "public_score": 0.5,
            "observation_id": "future-observation",
        }
    )
    state["portfolio_hash"] = sha256_payload(portfolio)

    result = validate_runtime_state(state, portfolio=portfolio)

    assert result["status"] == "failed"
    assert any("prior_manifest_hash does not match candidate portfolio" in error for error in result["errors"])
    assert any("status does not match candidate portfolio" in error for error in result["errors"])
    assert any("node after the runtime round" in error for error in result["errors"])


def test_portfolio_requires_replayable_candidate_nodes(tmp_path: Path) -> None:
    bundle, manifest, _, portfolio = initialized(tmp_path)
    portfolio["nodes"].append(
        {
            "candidate_id": "candidate-without-observation",
            "round": 1,
            "parent_ids": ["baseline"],
            "branch_type": "outside_prior",
            "status": "retained",
            "artifact_ref": None,
            "artifact_hash": None,
            "hypothesis": "A candidate hypothesis.",
            "rival": "A candidate rival.",
            "changed_dimensions": ["factor"],
            "target_card_ids": [],
            "public_score": 0.5,
            "observation_id": None,
        }
    )

    result = validate_candidate_portfolio(portfolio, bundle=bundle, manifest=manifest)

    assert result["status"] == "failed"
    assert any("require an observation_id" in error for error in result["errors"])


def test_planning_view_contains_public_state_and_native_backoff(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)

    view = render_planning_view(state, portfolio)

    assert "Adaptive Prior Planning State" in view
    assert "`C001`" in view
    assert "`baseline`" in view
    assert "Outside-prior actions remain legal" in view
    assert "belief_ledger" not in view


def test_prior_runtime_cli_round_trip(tmp_path: Path) -> None:
    _, _, bundle_path, manifest_path, task_path, agents_path = frozen_fixture(tmp_path / "task")
    runtime_dir = tmp_path / "runtime"
    state_path = runtime_dir / "state" / "custom-state.json"
    portfolio_path = runtime_dir / "portfolio" / "custom-portfolio.json"
    initial_view_path = runtime_dir / "initial-view.md"
    init = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-runtime",
            "init",
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(manifest_path),
            "--task-contract",
            str(task_path),
            "--agents",
            str(agents_path),
            "--direction",
            "higher",
            "--baseline-score",
            "0.5",
            "--state-output",
            str(state_path),
            "--portfolio-output",
            str(portfolio_path),
            "--view-output",
            str(initial_view_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert init.returncode == 0, init.stdout + init.stderr
    assert json.loads(init.stdout)["status"] == "ok"

    event_path = tmp_path / "event.json"
    event_path.write_text(
        json.dumps(make_event(1, candidate_id="candidate-1", score=0.6), indent=2) + "\n",
        encoding="utf-8",
    )
    update = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-runtime",
            "update",
            "--state",
            str(state_path),
            "--portfolio",
            str(portfolio_path),
            "--event",
            str(event_path),
            "--overwrite",
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert update.returncode == 0, update.stdout + update.stderr
    update_payload = json.loads(update.stdout)
    assert update_payload["status"] == "ok"
    assert Path(update_payload["state_output"]) == state_path
    assert Path(update_payload["portfolio_output"]) == portfolio_path
    assert not (state_path.parent / "candidate_portfolio.json").exists()

    validate = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "prior-runtime",
            "validate",
            "--state",
            str(state_path),
            "--portfolio",
            str(portfolio_path),
            "--bundle",
            str(bundle_path),
            "--manifest",
            str(manifest_path),
        ],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert validate.returncode == 0, validate.stdout + validate.stderr
    assert json.loads(validate.stdout)["status"] == "ok"
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["round"] == 1
    assert state["cards"][0]["state"] == "supported"


def test_runtime_event_schema_accepts_valid_event() -> None:
    schema = json.loads((ROOT / "schemas/prior_runtime_event.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(make_event(1, candidate_id="candidate-1"))


def test_doctor_lists_prior_runtime_command() -> None:
    completed = subprocess.run(
        [sys.executable, str(CLI), "doctor"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert completed.returncode == 0
    payload = json.loads(completed.stdout)
    assert payload["commands"]["prior-runtime"] == "scripts/update_adaptive_prior.py"


def test_replayed_public_observation_hash_is_rejected(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    first = make_event(1, candidate_id="candidate-1")
    state, portfolio = apply_runtime_event(state, portfolio, first)
    replay = make_event(2, candidate_id="candidate-2")
    replay["public_observation_hash"] = first["public_observation_hash"]

    result = validate_runtime_event(replay, state=state, portfolio=portfolio)

    assert result["status"] == "failed"
    assert any("already been applied" in error for error in result["errors"])


def test_state_copy_is_not_mutated_by_update(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    original_state = deepcopy(state)
    original_portfolio = deepcopy(portfolio)

    apply_runtime_event(state, portfolio, make_event(1, candidate_id="candidate-1"))

    assert state == original_state
    assert portfolio == original_portfolio


def test_finalized_runtime_rejects_event_before_event_validation(tmp_path: Path) -> None:
    _, _, state, portfolio = initialized(tmp_path)
    state, portfolio = apply_runtime_event(state, portfolio, finalize_event(1))

    with pytest.raises(ValueError, match="finalized adaptive runtime"):
        apply_runtime_event(state, portfolio, {})
