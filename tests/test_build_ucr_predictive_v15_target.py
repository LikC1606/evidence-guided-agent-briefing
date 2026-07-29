from __future__ import annotations

import ast
import inspect

import pandas as pd

from scripts.build_ucr_predictive_v15_target import build_training_only_profile
from scripts.build_ucr_predictive_v15_target import QUEUE_SELECTION_CONTRACT


def test_training_profile_uses_only_visible_training_frame() -> None:
    frame = pd.DataFrame(
        {
            "row_id": [f"tr{index:06d}" for index in range(40)],
            **{
                f"f{coordinate:03d}": [
                    float((index + coordinate) % (coordinate + 3))
                    for index in range(40)
                ]
                for coordinate in range(12)
            },
            "target": [index % 2 for index in range(40)],
        }
    )
    profile = build_training_only_profile(frame)
    assert profile["input_scope"] == "agent_visible_training_rows_only"
    assert profile["official_public_labels_used"] is False
    assert profile["official_test_labels_used"] is False
    assert profile["training_rows"] == 40
    assert profile["sequence_length"] == 12
    assert set(profile["factor_signals"]) == {"P001", "P003"}
    assert profile["factor_signals"]["P003"]["signal_present"] is False


def test_target_builder_has_no_full_target_diagnostic_call() -> None:
    tree = ast.parse(inspect.getsource(inspect.getmodule(build_training_only_profile)))
    called = {
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    }
    assert "diagnose_arrays" not in called


def test_queue_selection_contract_is_distinct_from_single_target_contract() -> None:
    assert QUEUE_SELECTION_CONTRACT == "egab.ucr_predictive_v15_target_queue.v1"
