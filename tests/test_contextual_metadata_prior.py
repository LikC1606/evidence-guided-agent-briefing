from __future__ import annotations

from scripts.contextual_metadata_prior import (
    condition_predictive_prior_on_metadata,
    metadata_context,
    source_family_loo_report,
)
from scripts.reference_class_predictive_prior import (
    VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL,
    compile_reference_class_predictive_prior,
)
from tests.test_reference_class_predictive_prior import _reference


def _cases() -> list[dict[str, object]]:
    states = ["false", "false", "false", "true", "true", "true"]
    return [
        {
            "source_id": f"source-{index}",
            "source_family": f"family-{index}",
            "state": state,
            "context": metadata_context(
                {
                    "continuous": 4 + index * 8,
                    "categorical": 8 if state == "false" else 0,
                }
            ),
        }
        for index, state in enumerate(states, start=1)
    ]


def test_contextual_metadata_prior_is_calibrated_and_conditions_probability() -> None:
    cases = _cases()
    reference = _reference(tuple(row["state"] for row in cases))
    for source_ref, case in zip(reference["factors"][0]["cases"], cases, strict=True):
        case["source_id"] = source_ref["source_id"]
        case["source_family"] = source_ref["source_id"]
    base = compile_reference_class_predictive_prior(reference)
    report = source_family_loo_report(cases)

    conditioned, audit = condition_predictive_prior_on_metadata(
        base,
        cases=cases,
        target_context=metadata_context({"continuous": 60}),
    )

    assert report["contextual_beats_global"] is True
    assert report["contextual_beats_uniform"] is True
    assert conditioned["probability_model"] == (
        VISIBLE_TASK_CONDITIONED_PROBABILITY_MODEL
    )
    assert conditioned["factors"][0]["probability_true"] > 0.5
    assert audit["metadata_uses_target_labels"] is False
    assert audit["treatment_outcomes_seen"] is False


def test_metadata_context_uses_only_counts_and_normalizes_categorical_types() -> None:
    context = metadata_context({"continuous": 6, "categorical": 2, "binary": 2})

    assert context["feature_count"] == 10.0
    assert context["categorical_fraction"] == 0.4
