from __future__ import annotations

import numpy as np

from scripts.build_priorbench_v2_heldout_tasks import _boolean_target
from scripts.prepare_priorbench_v4_budget_pilot import (
    FALSE_GENERATORS,
    SELECTION_NAMESPACE,
    TASK_IDS,
    TRUE_GENERATORS,
    build_selection,
)


def test_budget_selection_is_frozen_and_outcome_blind() -> None:
    first = build_selection(probability_true=11 / 15)
    second = build_selection(probability_true=11 / 15)

    assert first == second
    assert first["selection_namespace"] == SELECTION_NAMESPACE
    assert tuple(first["task_ids"]) == TASK_IDS
    assert first["target_agent_calls_seen"] is False
    assert first["target_metrics_computed"] is False
    for task in first["tasks"]:
        if task["latent_state"] == "true":
            assert task["generator_family"] in TRUE_GENERATORS
        else:
            assert task["generator_family"] in FALSE_GENERATORS
        assert task["target_outcomes_used"] is False


def test_two_way_xor_generator_is_supported() -> None:
    features = np.asarray([[0, 0], [0, 1], [1, 0], [1, 1]], dtype=np.int64)
    target = _boolean_target(features, "interaction_xor2")
    assert target.tolist() == [0, 1, 1, 0]
