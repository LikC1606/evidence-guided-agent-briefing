from __future__ import annotations

from scripts.freeze_pmlb_mixed_loo_campaign import build_blueprint


def test_mixed_blueprint_has_balanced_deterministic_probability_arms() -> None:
    suite = {
        "tasks": [
            {"task_id": "task-1", "target_source_family": "family-1"},
            {"task_id": "task-2", "target_source_family": "family-2"},
        ]
    }
    first = build_blueprint(suite)
    second = build_blueprint(suite)
    assert first == second
    assert len(first) == 8
    assert {row["arm"] for row in first} == {
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    }
    assert {row["replicate_id"] for row in first} == {1, 2}
    assert {row["source_family"] for row in first} == {"family-1", "family-2"}
    assert [row["execution_order"] for row in first] == list(range(1, 9))
