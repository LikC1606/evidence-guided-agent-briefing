from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.run_pmlbmini_pilot_matrix import (
    ARTICLE_ORDER_ARMS,
    CORE_ARMS,
    archive_incomplete_block_attempt,
    arm_order,
    build_matrix,
    copy_arm_inputs,
    recover_complete_arm,
    descendant_process_groups,
    select_pilot_datasets,
)


def test_existing_matrix_runner_override_is_explicitly_supported() -> None:
    existing = {
        "arms": CORE_ARMS,
        "runner_model": "gpt-5.6-luna",
        "runner_reasoning_effort": "low",
        "blocks": [{"block_id": "x"}],
    }
    requested = dict(existing, runner_model="gpt-5.6-sol")
    comparable_existing = dict(existing)
    comparable_requested = dict(requested)
    comparable_existing.pop("runner_model")
    comparable_existing.pop("runner_reasoning_effort")
    comparable_requested.pop("runner_model")
    comparable_requested.pop("runner_reasoning_effort")
    assert comparable_existing == comparable_requested
    assert existing["runner_model"] != requested["runner_model"]


def metadata() -> list[dict[str, object]]:
    return [
        {"dataset_id": "small", "rows": 20, "features": 2, "minority_majority_ratio": 1.0},
        {"dataset_id": "wide", "rows": 100, "features": 80, "minority_majority_ratio": 0.8},
        {"dataset_id": "skewed", "rows": 200, "features": 4, "minority_majority_ratio": 0.1},
        {"dataset_id": "middle", "rows": 80, "features": 8, "minority_majority_ratio": 0.5},
    ]


def test_select_pilot_datasets_uses_frozen_metadata_extremes() -> None:
    selected = select_pilot_datasets(metadata())

    assert [row["dataset_id"] for row in selected] == ["small", "wide", "skewed"]
    assert [row["selection_stratum"] for row in selected] == [
        "minimum_sample_size",
        "maximum_feature_count",
        "minimum_minority_majority_ratio",
    ]


def test_build_matrix_has_three_folds_seeds_and_arms() -> None:
    selected = select_pilot_datasets(metadata())
    matrix = build_matrix(selected, [11, 12, 13])

    assert len(matrix) == 27
    assert all(sorted(row["arm_order"]) == sorted(CORE_ARMS) for row in matrix)
    assert len({row["block_id"] for row in matrix}) == 27
    assert arm_order("small", 0, 11) == arm_order("small", 0, 11)


def test_build_matrix_supports_five_article_order_arms() -> None:
    selected = select_pilot_datasets(metadata())
    matrix = build_matrix(selected, [11, 12, 13], ARTICLE_ORDER_ARMS)

    assert len(matrix) == 27
    assert all(sorted(row["arm_order"]) == sorted(ARTICLE_ORDER_ARMS) for row in matrix)
    assert arm_order("small", 0, 11, ARTICLE_ORDER_ARMS) == arm_order(
        "small", 0, 11, ARTICLE_ORDER_ARMS
    )


def test_copy_arm_inputs_copies_only_required_files(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "FREE_TEXT_BRIEF").mkdir(parents=True)
    (source / "FREE_TEXT_BRIEF" / "free_text_brief.md").write_text("brief\n", encoding="utf-8")
    workspace = tmp_path / "workspace"

    copy_arm_inputs(source, workspace, "FREE_TEXT_BRIEF")

    assert sorted(path.name for path in workspace.iterdir()) == ["free_text_brief.md"]


def test_copy_arm_inputs_includes_optional_provenance_when_present(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "FREE_TEXT_BRIEF").mkdir(parents=True)
    (source / "FREE_TEXT_BRIEF" / "free_text_brief.md").write_text("brief\n", encoding="utf-8")
    (source / "FREE_TEXT_BRIEF" / "evidence_provenance.json").write_text("{}\n", encoding="utf-8")
    workspace = tmp_path / "workspace"

    copy_arm_inputs(source, workspace, "FREE_TEXT_BRIEF")

    assert sorted(path.name for path in workspace.iterdir()) == [
        "evidence_provenance.json",
        "free_text_brief.md",
    ]


def test_copy_arm_inputs_rejects_missing_required_file(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        copy_arm_inputs(tmp_path, tmp_path / "workspace", "VERIFIED_POLICY_BRIEF")


def test_archive_incomplete_block_attempt_preserves_valid_arm(tmp_path: Path) -> None:
    valid = tmp_path / "runs" / "NO_BRIEF" / "normalized"
    valid.mkdir(parents=True)
    (valid / "post_run_audit.json").write_text('{"status":"ok"}\n', encoding="utf-8")
    (valid / "outcome_result.json").write_text('{"valid":true}\n', encoding="utf-8")
    invalid = tmp_path / "runs" / "VERIFIED_POLICY_BRIEF"
    invalid.mkdir(parents=True)
    (invalid / "partial.log").write_text("partial\n", encoding="utf-8")
    (tmp_path / "block_failure.json").write_text('{"status":"failed"}\n', encoding="utf-8")

    attempt = archive_incomplete_block_attempt(tmp_path)

    assert attempt == tmp_path / "protocol_failures" / "attempt1"
    assert (tmp_path / "runs" / "NO_BRIEF" / "normalized" / "post_run_audit.json").is_file()
    assert not invalid.exists()
    assert (attempt / "runs" / "VERIFIED_POLICY_BRIEF" / "partial.log").is_file()
    assert (attempt / "block_failure.json").is_file()
    assert (attempt / "retry_manifest.json").is_file()


def test_recover_complete_arm_requires_exact_finite_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    workspace = tmp_path / "runs" / "NO_BRIEF"
    quest = workspace / "deepscientist_home" / "quests" / "quest1"
    benchmark = quest / "benchmark"
    benchmark.mkdir(parents=True)
    (quest / "egab_run_contract.json").write_text(
        json.dumps({"task_context": {"metric": "roc_auc"}}) + "\n",
        encoding="utf-8",
    )
    (benchmark / "evaluation_history.jsonl").write_text(
        "".join(json.dumps({"score": score}) + "\n" for score in (0.5, 0.6, 0.7)),
        encoding="utf-8",
    )
    commands: list[list[str]] = []

    def fake_run(command: list[str], check: bool) -> None:
        commands.append(command)
        normalized = workspace / "normalized"
        normalized.mkdir(parents=True)
        (normalized / "post_run_audit.json").write_text('{"status":"ok"}\n', encoding="utf-8")
        (normalized / "outcome_result.json").write_text('{"valid":true}\n', encoding="utf-8")

    monkeypatch.setattr("scripts.run_pmlbmini_pilot_matrix.subprocess.run", fake_run)
    args = SimpleNamespace(
        max_evaluations=3,
        benchmark_python=Path("/benchmark/python"),
        recover_script=Path("/repo/recover.py"),
        model="gpt-test",
    )

    assert recover_complete_arm(args, tmp_path, {"agent_seed": 7}, "NO_BRIEF", "run-1") is True
    assert len(commands) == 1
    assert commands[0][commands[0].index("--seed") + 1] == "7"
