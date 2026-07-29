from __future__ import annotations

import pytest

from scripts.fixed_prior_v12_protocol import (
    analyze_v12_results,
    build_attrition_report,
    build_v12_protocol,
    validate_v12_protocol,
)


def _audit(task_id: str, status: str) -> dict[str, object]:
    return {
        "task_id": task_id,
        "status": status,
        "reason_codes": [] if status == "admitted" else ["route_collision"],
        "eligible_factor_ids": ["P1"] if status == "admitted" else [],
    }


def _protocol(*, include_permuted: bool = False) -> dict[str, object]:
    attrition = build_attrition_report(
        [_audit("task-a", "admitted"), _audit("task-b", "admitted")]
    )
    return build_v12_protocol(
        protocol_id="v12-pilot",
        task_ids=["task-a", "task-b"],
        frameworks=["autoresearch"],
        replicate_ids=[1, 2, 3],
        rounds=3,
        phase="mechanism_pilot",
        attrition_report=attrition,
        include_permuted=include_permuted,
    )


def _rows(
    literature_bonus: float = 0.08, *, include_permuted: bool = False
) -> list[dict[str, object]]:
    protocol = _protocol(include_permuted=include_permuted)
    base = {
        "NATIVE": 0.55,
        "EVIDENCE_ONLY": 0.58,
        "UNIFORM_PRIOR": 0.60,
        "LITERATURE_PRIOR": 0.60 + literature_bonus,
        "PERMUTED_PRIOR": 0.59,
    }
    return [
        {
            "task_id": task,
            "framework": framework,
            "replicate_id": replicate,
            "arm": arm,
            "round": round_index,
            "normalized_utility": min(1.0, base[arm] + 0.02 * round_index),
            "valid": True,
            "input_tokens": 100.0 + (20.0 if arm != "NATIVE" else 0.0),
            "wall_time_seconds": 5.0,
            "startup_knowledge_bytes": 1000.0 if arm != "NATIVE" else 0.0,
        }
        for task in protocol["task_ids"]
        for framework in protocol["frameworks"]
        for replicate in protocol["replicate_ids"]
        for arm in protocol["arms"]
        for round_index in range(1, protocol["rounds"] + 1)
    ]


def test_protocol_requires_multi_task_multi_seed_multi_round_complete_design() -> None:
    protocol = _protocol()

    assert validate_v12_protocol(protocol) == []
    assert protocol["rounds"] == 3
    assert len(protocol["replicate_ids"]) == 3
    assert len(protocol["arms"]) == 4
    assert "PERMUTED_PRIOR" not in protocol["arms"]


def test_analyzer_separates_system_factor_probability_and_assignment_effects() -> None:
    report = analyze_v12_results(
        _protocol(include_permuted=True), _rows(include_permuted=True)
    )

    assert report["claim_status"] == "mechanism_pilot_supported"
    assert report["contrasts"]["EVIDENCE_ONLY-NATIVE"]["mean_difference"] > 0
    assert report["contrasts"]["UNIFORM_PRIOR-EVIDENCE_ONLY"]["mean_difference"] > 0
    assert report["contrasts"]["LITERATURE_PRIOR-UNIFORM_PRIOR"]["mean_difference"] > 0
    assert report["contrasts"]["LITERATURE_PRIOR-PERMUTED_PRIOR"]["mean_difference"] > 0
    assert report["cost_summary"]["LITERATURE_PRIOR"]["input_tokens"] > report[
        "cost_summary"
    ]["NATIVE"]["input_tokens"]


def test_analyzer_refuses_incomplete_single_cell_evidence() -> None:
    rows = _rows()
    rows.pop()

    with pytest.raises(ValueError, match="incomplete V12 block"):
        analyze_v12_results(_protocol(), rows)


def test_negative_probability_effect_stays_not_supported() -> None:
    report = analyze_v12_results(_protocol(), _rows(literature_bonus=-0.03))

    assert report["claim_status"] == "not_supported"
    assert (
        report["contrasts"]["LITERATURE_PRIOR-UNIFORM_PRIOR"]["mean_difference"]
        < 0
    )


def test_paper_protocol_requires_three_tasks_both_agents_and_six_seeds() -> None:
    attrition = build_attrition_report(
        [_audit("task-a", "admitted"), _audit("task-b", "admitted")]
    )

    with pytest.raises(ValueError, match="insufficient or duplicate tasks"):
        build_v12_protocol(
            protocol_id="paper",
            task_ids=["task-a", "task-b"],
            frameworks=["autoresearch"],
            replicate_ids=[1, 2, 3],
            rounds=3,
            phase="paper",
            attrition_report=attrition,
        )
