from __future__ import annotations

import math

import pytest

from scripts.analyze_task_belief_experiment import (
    analyze_task_belief_rows,
    join_task_belief_artifacts,
)
from scripts.task_belief_contracts import canonical_sha256


def row(
    *,
    arm: str = "DYNAMIC_EGAB",
    round_index: int = 1,
    seed: int = 1,
    probability: float = 0.6,
    next_probability: float | None = None,
    score: float = 1.0,
    attributable: bool = True,
    metric_before: float = 1.0,
    metric_after: float | None = 0.8,
    metric_direction: str = "decrease",
    endpoint_status: str = "ok",
    origin: str = "claim_linked",
    family: str = "loss-scaling",
    packet_sha256: str | None = None,
) -> dict[str, object]:
    suffix = f"{seed:02d}{round_index:02d}{arm[:2]}"
    digest = (suffix.encode().hex() + "a" * 64)[:64]
    return {
        "task_id": "fixture-task",
        "framework": "autoresearch",
        "seed": seed,
        "arm": arm,
        "round": round_index,
        "endpoint_status": endpoint_status,
        "metric_key": "validation_error",
        "metric_direction": metric_direction,
        "metric_before": metric_before,
        "metric_after": metric_after,
        "target_metric": 0.5,
        "origin": origin,
        "family": family,
        "primary_claim_id": "C001" if origin == "claim_linked" else None,
        "pre_probability": probability if origin == "claim_linked" else None,
        "next_probability": (
            probability if next_probability is None else next_probability
        )
        if origin == "claim_linked"
        else None,
        "outcome_score": score if endpoint_status == "ok" else None,
        "attributable": attributable if endpoint_status == "ok" else False,
        "metric_revealed_during_audit": False,
        "grounded": True,
        "locator_correct": True,
        "state_round": round_index - 1,
        "previous_state_sha256": digest,
        "next_state_sha256": (digest[::-1]),
        "hypothesis_sha256": "b" * 64,
        "audit_hypothesis_sha256": "b" * 64,
        "observation_hypothesis_sha256": "b" * 64,
        "update_hypothesis_sha256": "b" * 64,
        "packet_sha256": packet_sha256 or ("c" * 62 + f"{round_index:02d}"),
        "source_task_id": (
            "different-task" if arm == "SHUFFLED_DYNAMIC" else "fixture-task"
        ),
        "target_task_id": "fixture-task",
        "wall_time_seconds": 10.0,
        "model_tokens": 100,
    }


def test_analysis_scores_pre_experiment_probability_against_confirmation() -> None:
    rows = [
        row(round_index=1, probability=0.8, score=1.0),
        row(round_index=2, probability=0.6, score=-1.0),
        row(round_index=3, probability=0.4, score=-1.0),
        row(round_index=4, probability=0.5, score=0.0),
    ]
    report = analyze_task_belief_rows(rows)
    expected = ((0.8 - 1) ** 2 + (0.6 - 0) ** 2 + (0.4 - 0) ** 2) / 3
    assert report["mechanism"]["direction_accuracy"] == pytest.approx(2 / 3)
    assert report["mechanism"]["brier_score"] == pytest.approx(expected)
    assert report["mechanism"]["neutral_count"] == 1
    assert report["mechanism"]["calibration_scope"] == "process_diagnostic"


def test_neutral_and_nonattributable_are_excluded_but_failed_round_is_retained() -> None:
    rows = [
        row(round_index=1, score=0.0),
        row(round_index=2, score=1.0, attributable=False),
        row(
            round_index=3,
            endpoint_status="failed",
            metric_after=None,
            attributable=False,
        ),
    ]
    report = analyze_task_belief_rows(rows)
    assert report["mechanism"]["binary_calibration_count"] == 0
    assert report["mechanism"]["neutral_count"] == 1
    assert report["mechanism"]["non_attributable_count"] == 1
    assert report["downstream"]["failed_rounds"] == 1
    assert report["downstream"]["itt_round_count"] == 3


def test_analysis_reports_bounded_prior_rank_changes_by_arm() -> None:
    native = row(arm="NATIVE", origin="native_unlinked")
    native.update(
        {
            "candidate_set_sha256": "d" * 64,
            "prior_weight": 0.2,
            "native_score": 0.7,
            "prior_score": 0.0,
            "final_score": 0.7,
            "native_rank_changed": False,
        }
    )
    treatment = row(arm="STATIC_EGAB", origin="native_unlinked")
    treatment.update(
        {
            "candidate_set_sha256": "e" * 64,
            "prior_weight": 0.2,
            "native_score": 0.65,
            "prior_score": 0.5,
            "final_score": 0.75,
            "native_rank_changed": True,
        }
    )

    report = analyze_task_belief_rows([native, treatment])

    assert report["prior_reranking"] == {
        "audited_rounds": 2,
        "rank_changed_count": 1,
        "rank_changed_rate": 0.5,
        "by_arm": {
            "NATIVE": {"rounds": 1, "rank_changed_rate": 0.0},
            "STATIC_EGAB": {"rounds": 1, "rank_changed_rate": 1.0},
        },
    }


def test_downstream_metrics_are_direction_normalized(tmp_path) -> None:
    del tmp_path
    rows = [
        row(round_index=1, metric_before=1.0, metric_after=0.9),
        row(round_index=2, metric_before=0.9, metric_after=0.7),
        row(round_index=3, metric_before=0.7, metric_after=0.8),
    ]
    report = analyze_task_belief_rows(rows)
    trajectory = report["downstream"]["trajectories"][0]
    assert trajectory["final_best"] == pytest.approx(0.7)
    assert trajectory["improvement_count"] == 2
    assert trajectory["best_so_far_auc"]["3"] == pytest.approx(
        (-0.9 - 0.7 - 0.7) / 3
    )
    assert trajectory["rounds_to_target"] is None


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda rows: rows.append(dict(rows[0])), "duplicate row"),
        (lambda rows: rows[0].update(state_round=2), "stale state"),
        (
            lambda rows: rows[0].update(metric_revealed_during_audit=True),
            "result-informed attribution",
        ),
        (lambda rows: rows[0].update(metric_after=math.nan), "non-finite"),
        (
            lambda rows: rows[0].update(audit_hypothesis_sha256="f" * 64),
            "hash mismatch",
        ),
    ],
)
def test_analysis_rejects_untrusted_rows(mutate, message: str) -> None:
    rows = [row()]
    mutate(rows)
    with pytest.raises(ValueError, match=message):
        analyze_task_belief_rows(rows)


def test_cross_arm_posterior_reuse_is_rejected_after_round_one() -> None:
    dynamic = row(arm="DYNAMIC_EGAB", round_index=2)
    shuffled = row(arm="SHUFFLED_DYNAMIC", round_index=2)
    shuffled["previous_state_sha256"] = dynamic["previous_state_sha256"]
    with pytest.raises(ValueError, match="cross-arm posterior reuse"):
        analyze_task_belief_rows([dynamic, shuffled])


def test_static_arm_reuses_round_zero_prior_without_stale_state_error() -> None:
    first = row(arm="STATIC_EGAB", round_index=1)
    second = row(arm="STATIC_EGAB", round_index=2)
    second["state_round"] = 0

    report = analyze_task_belief_rows([first, second])

    assert report["downstream"]["trajectory_count"] == 1
    assert report["downstream"]["itt_round_count"] == 2


def test_shuffled_arm_requires_different_frozen_source_task() -> None:
    shuffled = row(arm="SHUFFLED_DYNAMIC")
    shuffled["source_task_id"] = "fixture-task"
    with pytest.raises(ValueError, match="shuffled source mismatch"):
        analyze_task_belief_rows([shuffled])


def test_diversity_entropy_and_packet_repetition_are_reported() -> None:
    rows = [
        row(round_index=1, origin="native_unlinked", family="native-a", packet_sha256="d" * 64),
        row(round_index=2, family="loss-scaling", packet_sha256="d" * 64),
        row(round_index=3, family="optimizer", packet_sha256="e" * 64),
    ]
    report = analyze_task_belief_rows(rows)
    assert report["diversity"]["native_share"] == pytest.approx(1 / 3)
    assert report["diversity"]["evidence_informed_share"] == pytest.approx(2 / 3)
    assert report["diversity"]["family_coverage"] == 3
    assert report["mechanism"]["packet_repetition_rate"] == pytest.approx(0.5)
    assert len(report["mechanism"]["entropy_trajectory"]) == 2


def test_endpoint_gain_without_belief_gain_does_not_support_paper_mechanism() -> None:
    rows = []
    endpoints = {
        "NATIVE": 1.0,
        "STATIC_EGAB": 0.9,
        "DYNAMIC_EGAB": 0.7,
        "SHUFFLED_DYNAMIC": 0.8,
    }
    for arm, endpoint in endpoints.items():
        origin = "native_unlinked" if arm == "NATIVE" else "claim_linked"
        rows.append(
            row(
                arm=arm,
                probability=0.6,
                score=-1.0,
                metric_after=endpoint,
                origin=origin,
            )
        )
    report = analyze_task_belief_rows(rows)
    dynamic_static = next(
        item
        for item in report["comparisons"]
        if item["contrast"] == "DYNAMIC_EGAB-STATIC_EGAB"
    )
    assert dynamic_static["mean_final_utility_delta"] > 0
    assert report["paper_mechanism_supported"] is False
    assert report["mechanism_failure_reason"] == (
        "downstream_gain_without_belief_mechanism_gain"
    )


def artifact_record() -> dict[str, object]:
    state = {
        "contract_version": "egab.task_belief_state.v1",
        "task_id": "fixture-task",
        "round": 0,
        "claims_sha256": "a" * 64,
        "previous_state_sha256": None,
        "claims": [
            {
                "claim_id": "C001",
                "source_reliability": 0.8,
                "task_applicability": 0.6,
                "update_count": 0,
            }
        ],
    }
    hypothesis = {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H001",
        "origin": "claim_linked",
        "statement": "Normalize residuals.",
        "family": "loss-scaling",
        "primary_claim_id": "C001",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "One mechanism.",
    }
    audit = {
        "contract_version": "egab.attribution_audit.v1",
        "status": "ok",
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "attributable": True,
        "metric_revealed": False,
    }
    evaluation = {
        "status": "ok",
        "metric_key": "validation_error",
        "metric_value": 0.8,
        "evaluator_sha256": "e" * 64,
    }
    observation = {
        "contract_version": "egab.belief_observation.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "H001",
        "primary_claim_id": "C001",
        "metric_key": "validation_error",
        "metric_before": 1.0,
        "metric_after": 0.8,
        "metric_direction": "decrease",
        "noise_threshold": 0.01,
        "normalization_scale": 0.1,
        "outcome_score": 1.0,
        "execution_status": "ok",
        "attributable": True,
        "metric_revealed_during_audit": False,
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "attribution_audit_sha256": canonical_sha256(audit),
        "evaluator_sha256": "e" * 64,
    }
    next_state = {
        **state,
        "round": 1,
        "previous_state_sha256": canonical_sha256(state),
        "claims": [
            {
                "claim_id": "C001",
                "source_reliability": 0.8,
                "task_applicability": 0.7,
                "update_count": 1,
            }
        ],
    }
    update = {
        "contract_version": "egab.belief_update.v1",
        "task_id": "fixture-task",
        "round": 1,
        "primary_claim_id": "C001",
        "status": "updated",
        "previous_probability": 0.6,
        "outcome_score": 1.0,
        "next_probability": 0.7,
        "previous_state_sha256": canonical_sha256(state),
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "observation_sha256": canonical_sha256(observation),
        "next_state_sha256": canonical_sha256(next_state),
    }
    return {
        "cell": {
            "task_id": "fixture-task",
            "framework": "autoresearch",
            "seed": 1,
            "arm": "DYNAMIC_EGAB",
            "source_task_id": "fixture-task",
            "evaluator_sha256": "e" * 64,
            "target_metric": 0.5,
        },
        "pre_state": state,
        "next_state": next_state,
        "hypothesis": hypothesis,
        "audit": audit,
        "evaluation": evaluation,
        "observation": observation,
        "update": update,
        "packet": {"contract_version": "egab.task_belief_packet.v1", "round": 1},
        "claim_audit": {"status": "ok", "violations": []},
        "agent": {"wall_time_seconds": 5.0, "model_tokens": 50},
    }


def test_trusted_artifact_join_verifies_hash_chain_before_analysis() -> None:
    rows = join_task_belief_artifacts([artifact_record()])
    assert len(rows) == 1
    assert rows[0]["pre_probability"] == 0.6
    assert rows[0]["next_probability"] == 0.7
    assert analyze_task_belief_rows(rows)["row_count"] == 1


def test_trusted_artifact_join_rejects_post_metric_audit_rewrite() -> None:
    record = artifact_record()
    record["audit"]["attributable"] = False
    with pytest.raises(ValueError, match="attribution audit hash mismatch"):
        join_task_belief_artifacts([record])
