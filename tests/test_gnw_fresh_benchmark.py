from pathlib import Path

import pandas as pd
import pytest

import scripts.build_gnw_fresh_benchmark as gnw
from scripts.task_prior_contracts import validate_task_contract


def test_render_settings_injects_seed_and_exact_frozen_overrides() -> None:
    template = "randomSeed = -1\n" + "\n".join(
        f"{key} = 9" for key in gnw.SETTINGS_KEYS
    ) + "\n"
    overrides = {key: index % 2 for index, key in enumerate(gnw.SETTINGS_KEYS)}

    rendered = gnw.render_settings(
        template, random_seed=1376685774, overrides=overrides
    )

    assert "randomSeed = 1376685774" in rendered
    for key, value in overrides.items():
        assert f"{key} = {value}" in rendered


def test_load_generated_case_anonymizes_and_completes_positive_only_gold(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gnw, "NODE_COUNT", 3)
    monkeypatch.setattr(gnw, "SAMPLE_COUNT", 2)
    pd.DataFrame([[1.0, 2.0, 3.0], [3.0, 2.0, 1.0]], columns=["a", "b", "c"]).to_csv(
        tmp_path / "fixture_multifactorial.tsv", sep="\t", index=False
    )
    (tmp_path / "fixture_goldstandard.tsv").write_text(
        "a\tb\t1\n", encoding="utf-8"
    )
    (tmp_path / "fixture_nonoise_multifactorial.tsv").write_text(
        "must\tnot\tbe\nselected\n", encoding="utf-8"
    )

    expression, gold, mapping = gnw._load_generated_case(tmp_path)

    assert list(expression.columns) == ["X001", "X002", "X003"]
    assert mapping == {"a": "X001", "b": "X002", "c": "X003"}
    assert len(gold) == 6
    assert int(gold["label"].sum()) == 1
    assert gold.loc[
        (gold["source"] == "X001") & (gold["target"] == "X002"), "label"
    ].item() == 1


def test_hidden_case_contract_is_locked() -> None:
    protocol = {
        "formal_cases": [
            {"case_id": "case-003", "role": "hidden_confirmatory"}
        ]
    }

    with pytest.raises(ValueError, match="hidden GNW case is locked"):
        gnw._case_contract(protocol, "case-003")


def test_baseline_submission_covers_all_directed_nonself_pairs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gnw, "NODE_COUNT", 3)
    expression = pd.DataFrame(
        [[1.0, 2.0, 4.0], [2.0, 1.0, 3.0], [3.0, 4.0, 1.0]],
        columns=["X001", "X002", "X003"],
    )

    submission = gnw._baseline_submission(expression)

    assert list(submission.columns) == ["source", "target", "score"]
    assert len(submission) == 6
    assert not (submission["source"] == submission["target"]).any()


def test_source_regulator_count_uses_full_source_graph(tmp_path: Path) -> None:
    source = tmp_path / "source.tsv"
    source.write_text("a\tz\nb\ty\nc\tc\n", encoding="utf-8")

    assert gnw._source_regulator_count(source, {"a", "b", "x"}) == 2


def test_agent_task_contract_passes_repository_validator() -> None:
    assert validate_task_contract(gnw._task_contract()) == []
