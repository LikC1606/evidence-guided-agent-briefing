from __future__ import annotations

import json

import pytest

from scripts.analyze_egab_v14_deepscientist_native_followup import (
    _literature_absolute,
)
from scripts.run_egab_v14_deepscientist_native_followup import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    FRAMEWORK,
    _replicate_ids,
    _validate_autoresearch_gate,
)


def test_protocol_identifies_fresh_deepscientist_native_cells() -> None:
    assert FRAMEWORK == "deepscientist"
    assert CONTRACT_NAME == "DEEPSCIENTIST_NATIVE_FOLLOWUP_CONTRACT.json"
    assert CONTRACT_VERSION.endswith(".v1")


def test_replicate_ids_require_six_unique_parent_replicates() -> None:
    contract = {
        "rows": [
            {"task_id": "task-a", "replicate_id": value, "arm": arm}
            for value in (1, 2, 3, 5, 8, 9)
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
        ]
    }

    assert _replicate_ids(contract, "task-a") == [1, 2, 3, 5, 8, 9]


def test_resource_gate_requires_both_positive_domains(tmp_path) -> None:
    path = tmp_path / "analysis.json"
    path.write_text(
        json.dumps(
            {
                "continue_to_deepscientist_native": True,
                "cell_count": 24,
                "native_invalid_count": 0,
                "hidden_metrics_used": False,
                "domains": [
                    {"literature_minus_native_candidate_delta": 0.2},
                    {"literature_minus_native_candidate_delta": 0.1},
                ],
            }
        ),
        encoding="utf-8",
    )

    assert _validate_autoresearch_gate(path)["cell_count"] == 24


def test_literature_absolute_uses_deepscientist_parent_weights() -> None:
    contract = {
        "estimator": {
            "stratum_probabilities": {
                "shared_true": 0.5,
                "literature_only_true": 0.4,
                "shared_false": 0.1,
            }
        }
    }
    analysis = {
        "pairs": [
            {
                "task_id": "task-a",
                "stratum": stratum,
                "literature_candidate_public_auprc": value,
            }
            for stratum, value in (
                ("shared_true", 0.8),
                ("shared_true", 1.0),
                ("literature_only_true", 0.7),
                ("shared_false", 0.2),
            )
        ]
    }

    result = _literature_absolute(
        parent_analysis=analysis,
        parent_contract=contract,
        task_id="task-a",
        metric_key="auprc",
        stage="candidate",
    )

    assert result == pytest.approx(0.5 * 0.9 + 0.4 * 0.7 + 0.1 * 0.2)
