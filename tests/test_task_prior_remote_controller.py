from pathlib import Path
import socket

import pytest

from scripts.task_prior_remote_controller import (
    RemoteRoundPlan,
    build_materialize_command,
    build_evaluator_command,
    build_owner_readonly_command,
    build_reuse_command,
    _run,
    _load_metrics,
    upload_declared_edits,
)


class FakeSftp:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, str]] = []

    def put(self, local: str, remote: str) -> None:
        self.uploads.append((local, remote))


class TimeoutStream:
    def read(self):
        raise socket.timeout("timed out")


class TimeoutSsh:
    def exec_command(self, command, *, get_pty, timeout):
        class Channel:
            def close(self):
                pass

        stream = TimeoutStream()
        stream.channel = Channel()
        return None, stream, stream


def make_plan(tmp_path: Path) -> RemoteRoundPlan:
    workspace = tmp_path / "workspace"
    (workspace / "repo").mkdir(parents=True)
    (workspace / "repo" / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("not synced\n", encoding="utf-8")
    return RemoteRoundPlan(
        experiment_root="/workspace/air/egab_runs/frozen",
        task_id="walt-tool-routing",
        job_id="smoke__walt__autoresearch__seed101__soft_prior",
        phase="smoke",
        round_index=1,
        local_workspace=workspace,
        local_results=tmp_path / "results",
        allowed_edit_surface=("repo/method.py",),
    )


def test_upload_declared_edits_syncs_only_the_allowed_surface(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    sftp = FakeSftp()

    records = upload_declared_edits(sftp, plan)

    assert len(records) == 1
    assert records[0]["path"] == "repo/method.py"
    assert sftp.uploads == [
        (
            str(plan.local_workspace / "repo" / "method.py"),
            plan.remote_workspace + "/repo/method.py",
        )
    ]


def test_remote_commands_keep_snapshot_read_only_and_use_owner_launcher(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)

    materialize = build_materialize_command(plan)
    evaluate = build_evaluator_command(plan)

    assert "find" in materialize and "chmod 0444" in materialize
    assert "chmod u+w" in materialize
    assert "-perm /222" in materialize
    assert "-perm /022" not in materialize
    assert "repo/method.py" in materialize
    assert "owner_eval/launcher.py" in evaluate
    assert "PYTHONNOUSERSITE=1" in evaluate
    assert "PYTHONDONTWRITEBYTECODE=1" in evaluate
    assert "OMP_NUM_THREADS=1" in evaluate
    assert "OPENBLAS_NUM_THREADS=1" in evaluate
    assert "MKL_NUM_THREADS=1" in evaluate
    assert "NUMEXPR_NUM_THREADS=1" in evaluate
    assert "--phase smoke" in evaluate
    assert "retry" not in (materialize + evaluate).lower()


def test_remote_plan_accepts_development_phase(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)

    development = RemoteRoundPlan(**{**plan.__dict__, "phase": "development"})

    assert development.phase == "development"
    assert "--phase smoke" in build_evaluator_command(development)
    assert "--phase development" not in build_evaluator_command(development)


def test_reuse_command_requires_exact_declared_writable_file_set(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    command = build_reuse_command(plan)

    assert "test -d" in command
    assert "-perm /222" in command
    assert "repo/method.py" in command
    assert "actual_writable" in command
    assert "owner_eval" in build_owner_readonly_command(plan)


def test_remote_command_timeout_returns_failure_instead_of_hanging() -> None:
    result = _run(TimeoutSsh(), "sleep forever", timeout=1)

    assert result["return_code"] == 124
    assert "timed out" in result["stderr"]


def test_metrics_without_status_are_valid_for_native_evaluators(tmp_path: Path) -> None:
    results = tmp_path / "results"
    results.mkdir()
    (results / "metrics.json").write_text(
        '{"primary_metric": 0.25, "valid_count": 6}\n', encoding="utf-8"
    )

    assert _load_metrics(results)["primary_metric"] == 0.25


def test_invalid_submission_is_feedback_not_infrastructure_failure(tmp_path: Path) -> None:
    results = tmp_path / "results"
    results.mkdir()
    (results / "metrics.json").write_text(
        '{"status": "invalid_submission", "submission_valid": false, "mae": 1000000.0}\n',
        encoding="utf-8",
    )

    assert _load_metrics(results)["status"] == "invalid_submission"


def test_remote_plan_rejects_unsafe_identifiers_and_paths(tmp_path: Path) -> None:
    plan = make_plan(tmp_path)
    with pytest.raises(ValueError, match="unsafe job_id"):
        RemoteRoundPlan(
            **{**plan.__dict__, "job_id": "../escaped"},
        )
    with pytest.raises(ValueError, match="unsafe edit path"):
        RemoteRoundPlan(
            **{**plan.__dict__, "allowed_edit_surface": ("../method.py",)},
        )


def test_remote_plan_accepts_new_frozen_task_ids_without_code_changes(
    tmp_path: Path,
) -> None:
    plan = make_plan(tmp_path)

    generic = RemoteRoundPlan(
        **{**plan.__dict__, "task_id": "cmapss-fd001-rul"},
    )

    assert generic.remote_snapshot.endswith("/snapshots/cmapss-fd001-rul")
    with pytest.raises(ValueError, match="unsafe task_id"):
        RemoteRoundPlan(**{**plan.__dict__, "task_id": "../escaped"})
