from __future__ import annotations

import pytest

from scripts.prepare_pmlb_mixed_prospective_pilot import (
    NEUTRAL_STARTER,
    contextual_reference_cases,
    render_additive_starter,
    validate_p001_target_scope,
    visible_feature_types,
)
from scripts.pmlb_gametes_owner_launcher import audit_candidate_source


def test_prospective_neutral_starter_is_model_family_agnostic() -> None:
    assert audit_candidate_source(NEUTRAL_STARTER) == []
    assert "LogisticRegression" not in NEUTRAL_STARTER
    assert "ExtraTrees" not in NEUTRAL_STARTER


def test_additive_starter_matches_visible_probe_scope() -> None:
    source = render_additive_starter(
        {
            "f000": "continuous",
            "f001": "ordinal",
            "f002": "binary",
            "f003": "categorical",
        }
    )

    assert audit_candidate_source(source) == []
    assert "LogisticRegression" in source
    assert "ExtraTrees" not in source
    assert "ORDERED_FEATURES = ['f000', 'f001']" in source
    assert "CATEGORICAL_FEATURES = ['f002', 'f003']" in source
    assert "C=1.0" in source


def test_contextual_reference_uses_only_old_22_cases() -> None:
    selection = {
        "tasks": [
            {
                "task_id": f"old-{index:02d}",
                "source_family": f"family-{index:02d}",
                "feature_type_counts": {"continuous": index + 1},
            }
            for index in range(22)
        ]
    }
    diagnostics = {
        "diagnostics": [
            {
                "task_id": f"old-{index:02d}",
                "P001": {"state": "true" if index % 2 else "false"},
            }
            for index in range(22)
        ]
    }

    cases = contextual_reference_cases(selection, diagnostics)

    assert len(cases) == 22
    assert cases[0]["source_id"] == "S001"
    assert cases[-1]["source_id"] == "S022"
    assert {row["state"] for row in cases} == {"true", "false"}


def test_anonymous_feature_types_are_exposed_without_source_names() -> None:
    identity = {
        "features": {
            "f001": {"source_name": "private_b", "feature_type": "categorical"},
            "f000": {"source_name": "private_a", "feature_type": "continuous"},
        }
    }

    assert visible_feature_types(identity) == {
        "f000": "continuous",
        "f001": "categorical",
    }


def test_p001_scope_gate_rejects_targets_above_fifty_features() -> None:
    validate_p001_target_scope(
        [{"task_id": "inside", "feature_types": {f"f{i}": "continuous" for i in range(50)}}]
    )

    with pytest.raises(ValueError, match="outside the frozen P001 feature-count scope"):
        validate_p001_target_scope(
            [
                {
                    "task_id": "outside",
                    "feature_types": {f"f{i}": "continuous" for i in range(51)},
                }
            ]
        )
