import hashlib
from pathlib import Path

from scripts.check_model_contract import inspect_model_home, scan_log_for_model_violation


def test_control_and_execution_homes_are_accepted(tmp_path: Path) -> None:
    control = tmp_path / "control"
    execution = tmp_path / "execution"
    control.mkdir()
    execution.mkdir()
    control_config = b'model = "gpt-5.6"\nmodel_reasoning_effort = "xhigh"\n'
    (control / "config.toml").write_bytes(control_config)
    (execution / "config.toml").write_text('model = "gpt-5.4"\n', encoding="utf-8")
    (control / ("auth" + ".json")).write_text('{"secret":"must-not-appear"}', encoding="utf-8")

    control_report = inspect_model_home(control, "gpt-5.6", "xhigh")
    execution_report = inspect_model_home(execution, "gpt-5.4", None)

    assert control_report["status"] == "ok"
    assert control_report["config_sha256"] == hashlib.sha256(control_config).hexdigest()
    assert "secret" not in str(control_report)
    assert execution_report["status"] == "ok"


def test_model_home_rejects_model_reasoning_and_missing_config(tmp_path: Path) -> None:
    root = tmp_path / "missing-home"
    missing = inspect_model_home(root, "gpt-5.6", "xhigh")
    assert missing["status"] == "failed"
    assert missing["errors"] == ["missing_config_toml"]


def test_model_home_rejects_mismatched_declared_values(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        'model = "gpt-5.4"\nmodel_reasoning_effort = "high"\n', encoding="utf-8"
    )

    report = inspect_model_home(home, "gpt-5.6", "xhigh")

    assert report["status"] == "failed"
    assert report["errors"] == ["model_mismatch", "reasoning_effort_mismatch"]


def test_model_home_can_validate_an_isolated_runner_profile(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.toml").write_text(
        'model = "gpt-5.6-sol"\nmodel_reasoning_effort = "xhigh"\n',
        encoding="utf-8",
    )
    profile = home / "egab-task-prior.config.toml"
    profile.write_text(
        'model = "gpt-5.6-terra"\nmodel_reasoning_effort = "medium"\n'
        "[features]\nshell_tool = true\n",
        encoding="utf-8",
    )

    report = inspect_model_home(
        home,
        "gpt-5.6-terra",
        "medium",
        True,
        config_name="egab-task-prior.config.toml",
    )

    assert report["status"] == "ok"
    assert report["config_path"] == str(profile.resolve())


def test_model_home_rejects_disabled_required_shell_tool(tmp_path: Path) -> None:
    home = tmp_path / "execution"
    home.mkdir()
    (home / "config.toml").write_text(
        'model = "gpt-5.4"\nmodel_reasoning_effort = "medium"\n'
        "[features]\nshell_tool = false\n",
        encoding="utf-8",
    )

    report = inspect_model_home(home, "gpt-5.4", "medium", True)

    assert report["status"] == "failed"
    assert report["errors"] == ["shell_tool_disabled"]


def test_fallback_metadata_warning_blocks_counted_run_without_double_counting() -> None:
    log = "Model metadata for `gpt-5.6-sol` not found. Defaulting to fallback metadata"

    violations = scan_log_for_model_violation(log, expected_model="gpt-5.6")

    assert violations == ["fallback_model_metadata"]


def test_missing_metadata_and_explicit_substitution_are_blocked() -> None:
    assert scan_log_for_model_violation(
        "Requested model metadata not found", expected_model="gpt-5.6"
    ) == ["missing_model_metadata"]
    assert scan_log_for_model_violation(
        "Substituting model gpt-5.4 for requested model gpt-5.6", expected_model="gpt-5.6"
    ) == ["unrequested_model_substitution"]


def test_normal_model_metadata_log_is_not_rejected() -> None:
    assert scan_log_for_model_violation(
        "Loaded model metadata for gpt-5.6 successfully", expected_model="gpt-5.6"
    ) == []
