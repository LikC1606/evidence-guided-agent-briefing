from __future__ import annotations

from pathlib import Path

from scripts.run_five_paper_prompt_pilots import archive_incomplete_task_attempt


def make_valid_arm(task: Path, arm: str) -> None:
    normalized = task / "runs" / arm / "normalized"
    normalized.mkdir(parents=True)
    (normalized / "post_run_audit.json").write_text('{"status":"ok"}\n', encoding="utf-8")
    (normalized / "outcome_result.json").write_text('{"valid":true}\n', encoding="utf-8")


def test_archive_incomplete_task_attempt_preserves_valid_arm(tmp_path: Path) -> None:
    make_valid_arm(tmp_path, "NO_BRIEF")
    invalid = tmp_path / "runs" / "FREE_TEXT_BRIEF"
    invalid.mkdir(parents=True)
    (invalid / "partial.log").write_text("partial\n", encoding="utf-8")
    (tmp_path / "arm_execution_results.json").write_text("[]\n", encoding="utf-8")

    attempt = archive_incomplete_task_attempt(tmp_path)

    assert attempt == tmp_path / "protocol_failures" / "attempt1"
    assert (tmp_path / "runs" / "NO_BRIEF" / "normalized" / "post_run_audit.json").is_file()
    assert not invalid.exists()
    assert (attempt / "runs" / "FREE_TEXT_BRIEF" / "partial.log").is_file()
    assert (attempt / "arm_execution_results.json").is_file()
    assert (attempt / "retry_manifest.json").is_file()


def test_archive_incomplete_task_attempt_is_noop_for_valid_arms(tmp_path: Path) -> None:
    make_valid_arm(tmp_path, "VERIFIED_POLICY_BRIEF")

    assert archive_incomplete_task_attempt(tmp_path) is None
