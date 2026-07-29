from __future__ import annotations

from scripts.prepare_priorbench_v3_c0_pilot import (
    CASE_CONTEXTS,
    POSTERIOR_TRUE,
    TASK_IDS,
    build_selection,
)


def test_c0_selection_is_fixed_prior_predictive_and_not_resampled() -> None:
    selection = build_selection()

    assert selection["task_ids"] == list(TASK_IDS)
    assert selection["reference_posterior_true"] == round(POSTERIOR_TRUE, 12)
    assert [row["latent_state"] for row in selection["tasks"]] == ["true", "true"]
    assert [row["generator_family"] for row in selection["tasks"]] == [
        "interaction_parity3",
        "interaction_multiplexer",
    ]
    assert all(row["target_outcomes_used"] is False for row in selection["tasks"])


def test_c0_rule_matches_only_the_five_twenty_feature_references() -> None:
    matched = [
        case_id
        for case_id, context in CASE_CONTEXTS.items()
        if context == {"feature_count": 20, "feature_value_type": "binary"}
    ]

    assert matched == ["RC-001", "RC-002", "RC-003", "RC-004", "RC-005"]
