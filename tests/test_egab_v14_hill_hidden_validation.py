from __future__ import annotations

import pytest

from scripts.run_egab_v14_hill_hidden_validation import (
    _valid_metric,
    paired_hidden_effects,
)


def _record(arm: str, value: float | None) -> dict[str, object]:
    valid = value is not None
    return {
        "block_id": "b",
        "framework": "AutoResearch",
        "task_id": "t",
        "replicate_id": 1,
        "pair_id": "t|1",
        "stratum": "literature_only_true",
        "arm": arm,
        "artifact_kind": "raw_candidate",
        "return_code": 0,
        "timed_out": False,
        "metrics": {
            "status": "ok" if valid else "invalid_submission",
            "submission_valid": valid,
            "roc_auc": value if valid else 0.0,
        },
    }


def test_valid_metric_rejects_payload_declared_invalid() -> None:
    assert _valid_metric(_record("LITERATURE_PRIOR", 0.8)) == pytest.approx(0.8)
    assert _valid_metric(_record("LITERATURE_PRIOR", None)) is None


def test_hidden_pair_uses_incumbent_for_invalid_candidate() -> None:
    pairs = paired_hidden_effects(
        [_record("LITERATURE_PRIOR", None), _record("UNIFORM_PRIOR", 0.6)],
        baseline_hidden={"t": 0.7},
        artifact_kind="raw_candidate",
    )
    assert len(pairs) == 1
    assert pairs[0]["literature_hidden_roc_auc"] == pytest.approx(0.7)
    assert pairs[0]["hidden_delta"] == pytest.approx(0.1)
    assert pairs[0]["literature_imputed_from_incumbent"] is True
