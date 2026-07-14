from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

import scripts.run_task_belief_campaign as campaign_module
from scripts.prior_reranking import candidate_set_sha256, rerank_native_candidates
from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
    run_task_belief_agent_round,
)
from scripts.run_task_belief_attribution_audit import AttributionAuditPlan
from scripts.run_task_belief_campaign import (
    TaskBeliefCampaignResources,
    TaskBeliefCell,
    TaskBeliefEvaluationPlan,
    evaluate_remote_round,
    run_cell,
)
from scripts.task_belief_contracts import canonical_sha256


EVALUATOR_SHA256 = "e" * 64
REPORTED_EVALUATOR_SHA256 = "d" * 64


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def claim_payload() -> dict[str, object]:
    claim = {
        "claim_id": "C001",
        "statement": "Residual normalization improves short-budget optimization.",
        "scope_conditions": ["short budget"],
        "predicted_observation": "Validation error decreases.",
        "metric_direction": "decrease",
        "source_ids": ["S001"],
        "evidence_ids": ["E001"],
        "source_locators": [
            {
                "source_id": "S001",
                "evidence_id": "E001",
                "path": "sources/S001/parsed.md",
                "locator": "Results",
            }
        ],
        "source_reliability": 0.8,
        "evidence_weight_sum": 0.6,
        "claim_score": 0.375,
        "initial_task_applicability": 0.6,
        "required_capabilities": ["loss:residual-normalization"],
        "intervention_dimension": "loss_scaling",
        "forbidden_edit_markers": ["num_layers", "num_neurons"],
    }
    unavailable = {
        **claim,
        "claim_id": "C002",
        "statement": "NNCG improves short-budget optimization.",
        "required_capabilities": ["optimizer:nncg"],
        "intervention_dimension": "terminal_optimizer_family",
        "initial_task_applicability": 0.9,
    }
    return {
        "contract_version": "egab.task_belief_claims.v1",
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": "a" * 64,
        "claim_count": 2,
        "compiler": {
            "transform": "evidence_weighted_task_applicability",
            "kappa": 1.0,
            "lower_prior": 0.25,
            "upper_prior": 0.75,
        },
        "available_capabilities": ["loss:residual-normalization"],
        "claims": [claim, unavailable],
    }


def make_resources(tmp_path: Path, events: list[str] | None = None) -> TaskBeliefCampaignResources:
    seed = tmp_path / "seed"
    seed.mkdir(parents=True)
    (seed / "program.md").write_text("# Improve the method\n", encoding="utf-8")
    write_json(
        seed / "task_contract.json",
        {
            "task_id": "fixture-task",
            "metric_key": "validation_error",
            "allowed_edit_surface": ["method.py"],
            "available_capabilities": ["loss:residual-normalization"],
        },
    )
    (seed / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    bundle = tmp_path / "arm"
    bundle.mkdir()
    claims = claim_payload()
    state = {
        "contract_version": "egab.task_belief_state.v1",
        "task_id": "fixture-task",
        "round": 0,
        "claims_sha256": canonical_sha256(claims),
        "previous_state_sha256": None,
        "claims": [
            {
                "claim_id": "C001",
                "source_reliability": 0.8,
                "task_applicability": 0.6,
                "update_count": 0,
            },
            {
                "claim_id": "C002",
                "source_reliability": 0.8,
                "task_applicability": 0.9,
                "update_count": 0,
            },
        ],
    }
    write_json(bundle / "claims.json", claims)
    write_json(bundle / "claim_audit.json", {"status": "ok", "task_id": "fixture-task"})
    write_json(bundle / "belief_states" / "round_000.json", state)
    source = bundle / "sources" / "S001"
    source.mkdir(parents=True)
    (source / "parsed.md").write_text("Source evidence.\n", encoding="utf-8")
    return TaskBeliefCampaignResources(
        campaign_root=tmp_path / "campaign",
        workspace_seed=seed,
        arm_bundle=bundle,
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "execution-home",
        control_codex_home=tmp_path / "control-home",
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home_root=tmp_path / "ds-homes",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root="/workspace/egab",
        event_sink=events.append if events is not None else None,
    )


def make_cell(
    *,
    arm: str = "DYNAMIC_EGAB",
    rounds: int = 2,
    counted: bool = True,
) -> TaskBeliefCell:
    return TaskBeliefCell(
        cell_id=f"fixture-{arm.lower()}",
        task_id="fixture-task",
        framework="autoresearch",
        arm=arm,
        seed=101,
        rounds=rounds,
        phase="canary" if not counted else "pilot",
        allowed_edit_surface=("method.py",),
        metric_key="validation_error",
        baseline_metric=1.0,
        evaluator_sha256=EVALUATOR_SHA256,
        reported_evaluator_sha256=REPORTED_EVALUATOR_SHA256,
        counted=counted,
    )


def registration(round_index: int, *, linked: bool = True) -> dict[str, object]:
    payload: dict[str, object] = {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": round_index,
        "hypothesis_id": f"H{round_index:03d}",
        "origin": "claim_linked" if linked else "native_unlinked",
        "statement": "Normalize residual terms.",
        "family": "loss-scaling",
        "primary_claim_id": "C001" if linked else None,
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only residual normalization changes.",
    }
    if linked:
        payload["intervention_dimension"] = "loss_scaling"
        payload["forbidden_edit_markers"] = ["num_layers", "num_neurons"]
    return payload


def runners(
    events: list[str],
    *,
    attributable: bool = True,
    metric_values: tuple[float, ...] = (0.8, 0.6),
    evaluator_sha256: str = EVALUATOR_SHA256,
):
    def agent(job: TaskBeliefAgentRound) -> dict[str, object]:
        events.append(f"r{job.round_index}-agent")
        packet_name = "control_packet.json" if job.arm == "NATIVE" else "belief_packet.json"
        packet = json.loads((job.treatment_bundle / packet_name).read_text(encoding="utf-8"))
        assert packet["round"] == job.round_index
        assert packet["control"] is (job.arm == "NATIVE")
        if job.arm != "NATIVE":
            assert packet["maximum_claims"] == 2
            assert [row["claim_id"] for row in packet["claims"]] == ["C001"]
        hypotheses = []
        for index in range(1, 4):
            row = registration(job.round_index, linked=False)
            row["hypothesis_id"] = f"R{job.round_index:03d}H{index}"
            row["statement"] = f"Test native mechanism {index}."
            row["family"] = f"native-family-{index}"
            hypotheses.append(row)
        native = {
            "contract_version": "egab.native_hypotheses.v2",
            "task_id": job.task_id,
            "round": job.round_index,
            "hypotheses": hypotheses,
            "native_scores": [
                {"hypothesis_id": hypotheses[0]["hypothesis_id"], "score": 0.70},
                {"hypothesis_id": hypotheses[1]["hypothesis_id"], "score": 0.65},
                {"hypothesis_id": hypotheses[2]["hypothesis_id"], "score": 0.40},
            ],
        }
        write_json(
            job.workspace / "native_hypotheses.json",
            native,
        )
        prior_values = (-0.25, 0.50, 0.0) if job.arm != "NATIVE" else (0.0, 0.0, 0.0)
        prior = {
            "contract_version": "egab.prior_scores.v1",
            "task_id": job.task_id,
            "round": job.round_index,
            "candidate_set_sha256": candidate_set_sha256(native),
            "scores": [
                {
                    "hypothesis_id": row["hypothesis_id"],
                    "prior_score": prior_values[index],
                    "evidence_ids": (
                        ["E001"] if job.arm != "NATIVE" and prior_values[index] else []
                    ),
                }
                for index, row in enumerate(hypotheses)
            ],
        }
        selected, selection = rerank_native_candidates(native, prior, arm=job.arm)
        write_json(job.workspace / "prior_scores.json", prior)
        write_json(job.workspace / "prior_selection.json", selection)
        write_json(job.workspace / "hypothesis_registration.json", selected)
        (job.workspace / "method.py").write_text(
            f"VALUE = {job.round_index + 1}\n", encoding="utf-8"
        )
        (job.workspace / "round_ledger.md").write_text(
            f"# Round {job.round_index}\n", encoding="utf-8"
        )
        return {"status": "ok", "candidate_count": 3, "model_invocations": 2}

    def audit(plan: AttributionAuditPlan) -> dict[str, object]:
        hypothesis = json.loads(
            (plan.staging_directory / "hypothesis_registration.json").read_text(
                encoding="utf-8"
            )
        )
        events.append(f"r{hypothesis['round']}-audit")
        report = {
            "contract_version": "egab.attribution_audit.v1",
            "status": "ok",
            "task_id": "fixture-task",
            "round": hypothesis["round"],
            "hypothesis_id": hypothesis["hypothesis_id"],
            "primary_claim_id": hypothesis["primary_claim_id"],
            "hypothesis_sha256": canonical_sha256(hypothesis),
            "attributable": attributable,
            "reason_code": "isolated_primary_claim" if attributable else "multiple_mechanisms",
            "primary_claim_isolated": attributable,
            "registration_matches_diff": True,
            "metric_definition_changed": False,
            "metric_revealed": False,
            "input_hashes": {},
            "model": "gpt-5.6",
            "reasoning_effort": "xhigh",
            "model_invocations": 1,
            "automatic_retry": False,
        }
        write_json(plan.output_path, report)
        return report

    def evaluate(plan: TaskBeliefEvaluationPlan) -> dict[str, object]:
        events.append(f"r{plan.round_index}-evaluator")
        return {
            "status": "ok",
            "metric_key": "validation_error",
            "metric_value": metric_values[plan.round_index - 1],
            "evaluator_sha256": evaluator_sha256,
            "metrics": {"validation_error": metric_values[plan.round_index - 1]},
        }

    return agent, audit, evaluate


def test_reranked_cell_orders_all_stages_and_freezes_hash_chain(tmp_path: Path) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(events)

    report = run_cell(
        make_cell(), resources, agent=agent, audit=audit, evaluate=evaluate
    )

    assert events == [
        "r1-agent",
        "r1-audit",
        "r1-evaluator",
        "r1-update",
        "r1-packet",
        "r2-agent",
        "r2-audit",
        "r2-evaluator",
        "r2-update",
        "r2-packet",
    ]
    assert report["status"] == "complete"
    assert report["primary_complete"] is True
    assert len(Path(report["cell_root"]).name) <= 24
    state = json.loads(
        (Path(report["cell_root"]) / "rounds" / "round_002" / "next_belief_state.json").read_text()
    )
    assert state["claims"][0]["task_applicability"] == 0.6
    assert state["claims"][0]["update_count"] == 0
    for round_index in (1, 2):
        frozen = Path(report["cell_root"]) / "rounds" / f"round_{round_index:03d}"
        for name in (
            "native_hypotheses.json",
            "prior_scores.json",
            "prior_selection.json",
            "hypothesis_registration.json",
            "attribution_audit.json",
            "evaluation.json",
            "observation.json",
            "belief_update.json",
            "next_packet.json",
            "round_manifest.json",
        ):
            assert (frozen / name).is_file()
    assert len(
        (Path(report["cell_root"]) / "belief_history.jsonl").read_text().splitlines()
    ) == 2


@pytest.mark.parametrize("arm", ["STATIC_EGAB", "NATIVE"])
def test_non_dynamic_arms_never_update_probabilities(tmp_path: Path, arm: str) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(events)
    report = run_cell(
        make_cell(arm=arm, rounds=2),
        resources,
        agent=agent,
        audit=audit,
        evaluate=evaluate,
    )
    assert report["status"] == "complete"
    second = Path(report["cell_root"]) / "rounds" / "round_002"
    update = json.loads((second / "belief_update.json").read_text())
    assert update["status"] == "not_updated"
    if arm == "STATIC_EGAB":
        state = json.loads((second / "next_belief_state.json").read_text())
        assert state["claims"][0]["task_applicability"] == 0.6
        assert state["claims"][0]["update_count"] == 0
    else:
        assert not (second / "next_belief_state.json").exists()


def test_non_attributable_dynamic_round_advances_without_probability_change(
    tmp_path: Path,
) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(events, attributable=False, metric_values=(0.8,))
    report = run_cell(
        make_cell(rounds=1), resources, agent=agent, audit=audit, evaluate=evaluate
    )
    frozen = Path(report["cell_root"]) / "rounds" / "round_001"
    update = json.loads((frozen / "belief_update.json").read_text())
    state = json.loads((frozen / "next_belief_state.json").read_text())
    assert update["status"] == "not_updated"
    assert state["round"] == 1
    assert state["claims"][0]["task_applicability"] == 0.6
    assert state["claims"][0]["update_count"] == 0


def test_initial_prior_reranking_does_not_update_online(tmp_path: Path) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(events, metric_values=(0.995,))
    report = run_cell(
        make_cell(rounds=1), resources, agent=agent, audit=audit, evaluate=evaluate
    )
    update = json.loads(
        (
            Path(report["cell_root"])
            / "rounds"
            / "round_001"
            / "belief_update.json"
        ).read_text()
    )
    assert update["status"] == "not_updated"
    assert update["primary_claim_id"] is None
    assert update["previous_probability"] is None
    assert update["next_probability"] is None


@pytest.mark.parametrize("failure_stage", ["agent", "audit", "evaluator"])
def test_first_failed_stage_is_terminal_and_never_retried(
    tmp_path: Path, failure_stage: str
) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    good_agent, good_audit, good_evaluate = runners(events, metric_values=(0.8,))

    def fail(*args, **kwargs):
        return {"status": "failed", "error": failure_stage}

    report = run_cell(
        make_cell(rounds=1),
        resources,
        agent=fail if failure_stage == "agent" else good_agent,
        audit=fail if failure_stage == "audit" else good_audit,
        evaluate=fail if failure_stage == "evaluator" else good_evaluate,
    )
    calls_before_resume = list(events)
    resumed = run_cell(
        make_cell(rounds=1),
        resources,
        agent=good_agent,
        audit=good_audit,
        evaluate=good_evaluate,
    )
    assert report["status"] == "failed"
    assert report["failure_stage"] == failure_stage
    assert resumed == report
    assert events == calls_before_resume


def test_failed_controller_validation_stops_before_audit_and_remote_evaluation(
    tmp_path: Path,
) -> None:
    resources = replace(make_resources(tmp_path), python=Path(sys.executable))

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == "native-hypotheses":
            hypotheses = []
            for index in range(1, 4):
                row = registration(1, linked=False)
                row["hypothesis_id"] = f"native-{index:03d}"
                hypotheses.append(row)
            write_json(
                cwd / "native_hypotheses.json",
                {
                    "contract_version": "egab.native_hypotheses.v2",
                    "task_id": "fixture-task",
                    "round": 1,
                    "hypotheses": hypotheses,
                    "native_scores": [
                        {"hypothesis_id": row["hypothesis_id"], "score": score}
                        for row, score in zip(hypotheses, (0.7, 0.6, 0.5))
                    ],
                },
            )
        else:
            native = json.loads(
                (cwd / "native_hypotheses.json").read_text(encoding="utf-8")
            )
            prior = {
                "contract_version": "egab.prior_scores.v1",
                "task_id": "fixture-task",
                "round": 1,
                "candidate_set_sha256": candidate_set_sha256(native),
                "scores": [
                    {
                        "hypothesis_id": row["hypothesis_id"],
                        "prior_score": 0.0,
                        "evidence_ids": [],
                    }
                    for row in native["hypotheses"]
                ],
            }
            selected, selection = rerank_native_candidates(
                native, prior, arm="DYNAMIC_EGAB"
            )
            write_json(cwd / "prior_scores.json", prior)
            write_json(cwd / "prior_selection.json", selection)
            write_json(cwd / "hypothesis_registration.json", selected)
            (cwd / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
            (cwd / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
        return StageInvocationResult(0, "", "", False)

    def agent(job: TaskBeliefAgentRound) -> dict[str, object]:
        return run_task_belief_agent_round(
            job,
            invoke=invoke,
            validate=lambda *args, **kwargs: StageInvocationResult(
                1, "", "SyntaxError: invalid syntax", False
            ),
        )

    def must_not_run(*args, **kwargs):
        pytest.fail("audit and remote evaluation must not follow failed validation")

    report = run_cell(
        make_cell(rounds=1),
        resources,
        agent=agent,
        audit=must_not_run,
        evaluate=must_not_run,
    )

    assert report["status"] == "failed"
    assert report["failure_stage"] == "agent"
    assert report["stage_report"]["errors"] == ["public_validation_failed"]
    assert report["stage_report"]["public_validation"]["status"] == "failed"


def test_evaluator_hash_mismatch_stops_before_update(tmp_path: Path) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(
        events, metric_values=(0.8,), evaluator_sha256="f" * 64
    )
    report = run_cell(
        make_cell(rounds=1), resources, agent=agent, audit=audit, evaluate=evaluate
    )
    assert report["status"] == "failed"
    assert report["failure_stage"] == "evaluator"
    assert "evaluator hash mismatch" in report["error"]
    assert "r1-update" not in events


def test_remote_evaluation_rejects_reported_scorer_hash_mismatch(
    tmp_path: Path, monkeypatch
) -> None:
    plan = TaskBeliefEvaluationPlan(
        task_id="opt-for-pinns-optimizer-selection",
        cell_id="fixture-cell",
        phase="canary",
        round_index=1,
        workspace=tmp_path / "workspace",
        output_directory=tmp_path / "results",
        allowed_edit_surface=("method.py",),
        metric_key="validation_error",
        evaluator_sha256=EVALUATOR_SHA256,
        remote_experiment_root="/workspace/egab",
        timeout_seconds=120,
        reported_evaluator_sha256=REPORTED_EVALUATOR_SHA256,
    )
    monkeypatch.setattr(
        campaign_module,
        "run_remote_round",
        lambda remote, timeout, reuse_workspace: {
            "status": "ok",
            "metrics": {
                "validation_error": 0.8,
                "scorer_sha256": "f" * 64,
            },
        },
    )

    report = evaluate_remote_round(plan)

    assert report["status"] == "failed"
    assert report["failure_stage"] == "evaluator_integrity"
    assert report["expected_reported_evaluator_sha256"] == REPORTED_EVALUATOR_SHA256
    assert report["actual_reported_evaluator_sha256"] == "f" * 64


def test_partial_cell_resumes_without_rerunning_completed_round(tmp_path: Path) -> None:
    events: list[str] = []
    resources = make_resources(tmp_path, events)
    agent, audit, evaluate = runners(events)
    partial = run_cell(
        make_cell(),
        resources,
        agent=agent,
        audit=audit,
        evaluate=evaluate,
        max_new_rounds=1,
    )
    assert partial["status"] == "running"
    first_events = list(events)
    report = run_cell(
        make_cell(), resources, agent=agent, audit=audit, evaluate=evaluate
    )
    assert report["status"] == "complete"
    assert events[: len(first_events)] == first_events
    assert events.count("r1-agent") == 1
    assert events.count("r2-agent") == 1


def test_controller_exception_preserves_traceback_and_canary_status(tmp_path: Path) -> None:
    resources = make_resources(tmp_path)

    def explode(job):
        raise RuntimeError("controller fixture failure")

    report = run_cell(
        make_cell(rounds=1, counted=False),
        resources,
        agent=explode,
        audit=lambda plan: {},
        evaluate=lambda plan: {},
    )
    assert report["status"] == "failed"
    assert report["primary_complete"] is False
    assert report["canary_status"] == "failed"
    assert report["uncounted_canary"] is True
    assert "RuntimeError: controller fixture failure" in report["traceback"]
