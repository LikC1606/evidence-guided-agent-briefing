from __future__ import annotations

import pytest

from scripts.analyze_egab_v14_autoresearch_native_followup import (
    _literature_absolute,
)
from scripts.run_egab_v14_autoresearch_native_followup import _replicate_ids


def test_replicate_ids_require_six_unique_parent_replicates() -> None:
    contract = {
        "rows": [
            {"task_id": "task-a", "replicate_id": value, "arm": arm}
            for value in (1, 2, 3, 4, 5, 8)
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
        ]
    }

    assert _replicate_ids(contract, "task-a") == [1, 2, 3, 4, 5, 8]


def test_literature_absolute_uses_frozen_natural_stratum_weights() -> None:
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
                "literature_candidate_public_roc_auc": value,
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
        metric_key="roc_auc",
        stage="candidate",
    )

    assert result == pytest.approx(0.5 * 0.9 + 0.4 * 0.7 + 0.1 * 0.2)
