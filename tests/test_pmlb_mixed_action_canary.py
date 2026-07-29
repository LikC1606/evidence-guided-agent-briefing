from __future__ import annotations

from scripts.pmlb_gametes_owner_launcher import audit_candidate_source
from scripts.run_pmlb_mixed_action_canary import (
    NEUTRAL_STARTER,
    _candidate_source,
    _mechanism_family,
    select_canary_tasks,
)


def test_neutral_starter_is_valid_and_does_not_encode_a_model_family() -> None:
    assert audit_candidate_source(NEUTRAL_STARTER) == []
    assert "LogisticRegression" not in NEUTRAL_STARTER
    assert "RandomForest" not in NEUTRAL_STARTER
    assert 'train["target"].mean()' in NEUTRAL_STARTER


def test_canary_selection_is_balanced_and_task_id_deterministic() -> None:
    suite = {
        "tasks": [
            {
                "task_id": f"task-{state}-{index:02d}",
                "target_p001_state_owner_only": state,
            }
            for state in ("true", "false")
            for index in (3, 1, 2)
        ]
    }

    selected = select_canary_tasks(suite)

    assert [row["task_id"] for row in selected] == [
        "task-false-01",
        "task-false-02",
        "task-true-01",
        "task-true-02",
    ]


def test_candidate_source_reads_the_fixed_prior_candidate_snapshot(tmp_path) -> None:
    candidate = tmp_path / "candidate_edit_surface"
    candidate.mkdir()
    (candidate / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (tmp_path / "method.py").write_text("VALUE = 1\n", encoding="utf-8")

    assert _candidate_source(tmp_path) == "VALUE = 2\n"


def test_mechanism_family_distinguishes_hybrids_and_interaction_logistic() -> None:
    assert (
        _mechanism_family("LogisticRegression()\nExtraTreesClassifier()")
        == "additive_joint_hybrid"
    )
    assert (
        _mechanism_family("LogisticRegression()  # pairwise interactions")
        == "interaction_logistic"
    )
    assert _mechanism_family("LogisticRegression()") == "additive_logistic"
