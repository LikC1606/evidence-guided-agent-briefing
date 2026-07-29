from __future__ import annotations

from pathlib import Path

import pytest

from scripts.deploy_heldout_remote_snapshot import _deployment_files, deploy


@pytest.mark.parametrize("name", ["", ".", "../launcher.py", "owner/launcher.py"])
def test_deployment_rejects_unsafe_required_owner_files(
    tmp_path: Path, name: str
) -> None:
    snapshot = tmp_path / "snapshot"
    (snapshot / "agent_seed").mkdir(parents=True)
    (snapshot / "owner_eval").mkdir()
    with pytest.raises(ValueError, match="safe basenames"):
        deploy(
            local_snapshot=snapshot,
            remote_experiment_root="/workspace/fixture",
            task_id="fixture",
            output=tmp_path / "report.json",
            required_owner_files=(name,),
        )


def test_single_file_launcher_contract_fails_before_connect_when_missing(
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "snapshot"
    (snapshot / "agent_seed").mkdir(parents=True)
    (snapshot / "owner_eval").mkdir()
    with pytest.raises(FileNotFoundError, match="launcher.py"):
        deploy(
            local_snapshot=snapshot,
            remote_experiment_root="/workspace/fixture",
            task_id="fixture",
            output=tmp_path / "report.json",
            required_owner_files=("launcher.py",),
        )


def test_deployment_file_set_is_allowlisted_and_rejects_runtime_files(
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "snapshot"
    (snapshot / "agent_seed").mkdir(parents=True)
    (snapshot / "owner_eval").mkdir()
    (snapshot / "local_results").mkdir()
    (snapshot / "agent_seed" / "method.py").write_text("VALUE = 1\n")
    (snapshot / "owner_eval" / "launcher.py").write_text("pass\n")
    (snapshot / "local_results" / "metrics.json").write_text("{}\n")

    assert [
        path.relative_to(snapshot).as_posix()
        for path in _deployment_files(snapshot)
    ] == ["agent_seed/method.py", "owner_eval/launcher.py"]

    (snapshot / "agent_seed" / "submission.public-validation.csv").write_text(
        "row_id,prediction\n"
    )
    with pytest.raises(ValueError, match="transient runtime files"):
        _deployment_files(snapshot)
