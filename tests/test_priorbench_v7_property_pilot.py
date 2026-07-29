from __future__ import annotations

from scripts.freeze_priorbench_v7_property_pilot import (
    GENERATORS,
    TASKS_PER_GENERATOR,
    task_specs,
)
from scripts.score_priorbench_v7_property_pilot import summarize


def test_v7_task_population_is_balanced_without_latent_state_assignment() -> None:
    specs = task_specs()
    assert len(specs) == len(GENERATORS) * TASKS_PER_GENERATOR
    assert len({row["task_id"] for row in specs}) == len(specs)
    assert all("latent_state" not in row for row in specs)
    assert {
        generator: sum(row["generator_family"] == generator for row in specs)
        for generator in GENERATORS
    } == {generator: TASKS_PER_GENERATOR for generator in GENERATORS}


def test_v7_gate_uses_empirical_states_and_proper_scores() -> None:
    rows = [
        {"property_state": "true" if index < 24 else "false"}
        for index in range(32)
    ]

    report = summarize(rows=rows, literature_probability=11 / 15)

    assert report["true_count"] == 24
    assert report["false_count"] == 8
    assert report["literature_brier_improvement"] > 0.02
    assert report["literature_log_loss_improvement"] > 0
    assert report["decision"] == "pass"


def test_v7_gate_rejects_degenerate_all_true_sample() -> None:
    report = summarize(
        rows=[{"property_state": "true"} for _ in range(32)],
        literature_probability=11 / 15,
    )

    assert report["gates"]["both_property_states_observed"] is False
    assert report["decision"] == "fail"
