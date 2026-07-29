from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from scripts.run_native_first_hypothesis_codex import (
    MODEL,
    REASONING,
    audit_native_workspace,
    render_native_prompt,
    run_native_first_hypothesis,
)
from scripts.task_prior_contracts import atomic_write_json


VISIBLE = ("description.txt", "program.md", "solver.py", "task_contract.json")


def _workspace(root: Path) -> Path:
    root.mkdir()
    for name in VISIBLE:
        (root / name).write_text(f"visible {name}\n", encoding="utf-8")
    return root


def _hypothesis() -> dict[str, object]:
    return {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "task-v0",
        "round": 1,
        "hypothesis_id": "h1",
        "statement": "A structured mechanism will improve runtime.",
        "mechanism": "The declared temporal coupling concentrates useful computation locally.",
        "predicted_direction": "increase",
        "metric_key": "speedup",
        "falsification_threshold": 0.05,
        "normalization_scale": 1.0,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["solver.py"],
        "isolation_reason": "The first test changes one mechanism class.",
    }


def test_native_prompt_is_hypothesis_only() -> None:
    prompt = render_native_prompt(
        workspace=Path("workspace"),
        task_id="task-v0",
        metric_key="speedup",
        metric_direction="increase",
        allowed_edit_surface=("solver.py",),
        visible_files=VISIBLE,
        response_path=Path("output") / "native_hypothesis.json",
    )

    normalized = " ".join(prompt.split())
    assert "hypothesis registration only" in normalized
    assert "do not edit files" in normalized
    assert "search the network" in normalized
    assert "create no other files" in normalized


def test_native_workspace_rejects_forbidden_or_undeclared_files(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path / "workspace")
    (workspace / "evidence").mkdir()
    (workspace / "evidence" / "packet.json").write_text("{}\n", encoding="utf-8")

    errors = audit_native_workspace(workspace, VISIBLE)

    assert any("visible-file declaration" in error for error in errors)
    assert any("forbidden path component" in error for error in errors)


def test_replay_native_screen_is_bound_and_does_not_modify_workspace(
    tmp_path: Path,
) -> None:
    workspace = _workspace(tmp_path / "workspace")
    replay = tmp_path / "replay.json"
    atomic_write_json(replay, _hypothesis())

    status = run_native_first_hypothesis(
        workspace=workspace,
        output_root=tmp_path / "output",
        task_id="task-v0",
        metric_key="speedup",
        metric_direction="increase",
        allowed_edit_surface=("solver.py",),
        visible_files=VISIBLE,
        codex_home=tmp_path / "unused",
        response_replay=replay,
    )

    assert status["status"] == "ok"
    assert status["framework"] == "autoresearch"
    assert status["model"] == MODEL
    assert status["reasoning_effort"] == REASONING
    assert status["model_invocations"] == 0
    assert status["output_transport"] == "replay"
    assert json.loads((tmp_path / "output" / "native_hypothesis.json").read_text())[
        "hypothesis_id"
    ] == "h1"


def test_native_screen_rejects_outcome_fields(tmp_path: Path) -> None:
    workspace = _workspace(tmp_path / "workspace")
    replay = tmp_path / "replay.json"
    payload = _hypothesis()
    payload["metric_value"] = 1.2
    atomic_write_json(replay, payload)

    with pytest.raises(ValueError, match="outcome information"):
        run_native_first_hypothesis(
            workspace=workspace,
            output_root=tmp_path / "output",
            task_id="task-v0",
            metric_key="speedup",
            metric_direction="increase",
            allowed_edit_surface=("solver.py",),
            visible_files=VISIBLE,
            codex_home=tmp_path / "unused",
            response_replay=replay,
        )
    status = json.loads(
        (tmp_path / "output" / "native_screen_status.json").read_text()
    )
    assert status["failure"]["failure_stage"] == "output_validation"
    assert status["endpoint_outcomes_seen"] is True


def test_native_screen_persists_model_failure_status(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = _workspace(tmp_path / "workspace")
    monkeypatch.setattr(
        "scripts.run_native_first_hypothesis_codex.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=[], returncode=1, stdout="failed\n", stderr="upstream 502\n"
        ),
    )

    with pytest.raises(RuntimeError, match="screen failed"):
        run_native_first_hypothesis(
            workspace=workspace,
            output_root=tmp_path / "output",
            task_id="task-v0",
            metric_key="speedup",
            metric_direction="increase",
            allowed_edit_surface=("solver.py",),
            visible_files=VISIBLE,
            codex_binary=tmp_path / "codex",
            codex_home=tmp_path / "codex-home",
        )

    status = json.loads(
        (tmp_path / "output" / "native_screen_status.json").read_text()
    )
    assert status["status"] == "failed"
    assert status["automatic_retries"] == 0
    assert status["workspace_modified"] is False
    assert status["failure"] == {
        "failure_stage": "model",
        "return_code": 1,
        "timed_out": False,
    }


def test_real_native_screen_uses_isolated_workspace_file_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    workspace = _workspace(tmp_path / "workspace")
    output = tmp_path / "output"

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert "--output-schema" not in command
        assert "--output-last-message" not in command
        assert command[command.index("--cd") + 1] == str(output.resolve())
        assert Path(str(kwargs["cwd"])) == output.resolve()
        prompt = command[-1]
        assert str(output.resolve() / "visible_task" / "program.md") in prompt
        assert (output / "visible_task" / "solver.py").read_text() == "visible solver.py\n"
        atomic_write_json(output / "native_hypothesis.json", _hypothesis())
        return subprocess.CompletedProcess(command, 0, stdout="ok\n", stderr="")

    monkeypatch.setattr(
        "scripts.run_native_first_hypothesis_codex.subprocess.run", fake_run
    )
    status = run_native_first_hypothesis(
        workspace=workspace,
        output_root=output,
        task_id="task-v0",
        metric_key="speedup",
        metric_direction="increase",
        allowed_edit_surface=("solver.py",),
        visible_files=VISIBLE,
        codex_binary=tmp_path / "codex",
        codex_home=tmp_path / "codex-home",
    )

    assert status["status"] == "ok"
    assert status["output_transport"] == "workspace_files"
    assert status["visible_file_sha256"] == {
        name: hashlib.sha256((workspace / name).read_bytes()).hexdigest()
        for name in VISIBLE
    }
    assert status["staged_visible_file_sha256"] == status["visible_file_sha256"]
    assert status["visible_snapshot_path"] == "visible_task"
