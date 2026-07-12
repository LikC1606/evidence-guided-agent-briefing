from __future__ import annotations

import json
from pathlib import Path

from scripts.task_prior_smoke_orchestrator import (
    freeze_round_outputs,
    prepare_cell_workspace,
    prepare_round,
)
from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def agent_seed(tmp_path: Path) -> Path:
    root = tmp_path / "agent-seed"
    (root / "repo").mkdir(parents=True)
    (root / "repo" / "base.py").write_text("BASE = 1\n", encoding="utf-8")
    (root / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "program.md").write_text("# Task\n", encoding="utf-8")
    write_json(root / "task_contract.json", {"contract_version": "fixture.task.v1"})
    return root


def arm_root(tmp_path: Path, arm: str) -> Path | None:
    if arm == "NO_PRIOR":
        return None
    root = tmp_path / arm
    write_json(root / "evidence.json", {"evidence": []})
    (root / "sources" / "S001").mkdir(parents=True)
    (root / "sources" / "S001" / "source.json").write_text("{}\n", encoding="utf-8")
    files = ["evidence.json", "sources/S001/source.json"]
    if arm in {"SOFT_PRIOR", "UNIFORM_PRIOR", "EGAB_PRIOR"}:
        (root / "prior.md").write_text("# Prior\n", encoding="utf-8")
        write_json(root / "prior.json", {"routes": []})
        files += ["prior.md", "prior.json"]
    write_json(
        root / "mount_manifest.json",
        {
            "contract_version": "egab.prior_arm.v1",
            "arm": arm,
            "artifact_bundle_sha256": artifact_bundle_sha256(root, sorted(files)),
            "evidence_snapshot_sha256": "b" * 64,
            "mount_files": sorted(files),
        },
    )
    (root / "search").mkdir()
    (root / "search" / "forbidden.json").write_text("{}\n", encoding="utf-8")
    return root


def job(arm: str, root: Path | None = None) -> dict[str, object]:
    bundle_hash = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    if root is not None:
        bundle_hash = json.loads((root / "mount_manifest.json").read_text())["artifact_bundle_sha256"]
    return {
        "job_id": f"smoke__fixture__autoresearch__seed101__{arm.lower()}",
        "phase": "smoke",
        "task_id": "fixture-task",
        "framework": "autoresearch",
        "seed": 101,
        "arm": arm,
        "rounds": 2,
        "model": "gpt-5.4",
        "reasoning_effort": "medium",
        "automatic_retry": False,
        "allowed_edit_surface": ["method.py"],
        "starting_code_sha256": "c" * 64,
        "starting_data_sha256": "d" * 64,
        "evaluator_sha256": "e" * 64,
        "hidden_data_sha256": "f" * 64,
        "launcher_sha256": "1" * 64,
        "artifact_bundle_sha256": bundle_hash,
        "evidence_snapshot_sha256": None if arm == "NO_PRIOR" else "b" * 64,
    }


def test_prepare_cells_preserves_task_tree_and_isolates_prior_arms(tmp_path: Path) -> None:
    seed = agent_seed(tmp_path)
    workspaces = {}
    for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"):
        root = arm_root(tmp_path, arm)
        workspaces[arm] = prepare_cell_workspace(
            job(arm, root), seed, root, tmp_path / "cells" / arm
        )

    base_hashes = {
        (workspace / "repo" / "base.py").read_bytes() for workspace in workspaces.values()
    }
    assert len(base_hashes) == 1
    task_contracts = {
        (workspace / "task_contract.json").read_bytes() for workspace in workspaces.values()
    }
    assert len(task_contracts) == 1
    assert not (workspaces["NO_PRIOR"] / "egab_prior").exists()
    assert (workspaces["EVIDENCE_ONLY"] / "egab_prior" / "evidence.json").is_file()
    assert not (workspaces["EVIDENCE_ONLY"] / "egab_prior" / "prior.md").exists()
    assert (workspaces["SOFT_PRIOR"] / "egab_prior" / "prior.md").is_file()
    for workspace in workspaces.values():
        assert not (workspace / "egab_prior" / "search").exists()
        contract = json.loads((workspace / "run_contract.json").read_text(encoding="utf-8"))
        assert contract["round"] == 1
        assert contract["automatic_retry"] is False
        assert contract["allowed_edit_surface"] == ["method.py"]


def test_prepare_cells_accepts_four_bayesian_experiment_arms(tmp_path: Path) -> None:
    seed = agent_seed(tmp_path)
    workspaces = {}
    for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
        root = arm_root(tmp_path, arm)
        workspaces[arm] = prepare_cell_workspace(
            job(arm, root), seed, root, tmp_path / "cells" / arm
        )

    assert not (workspaces["NO_PRIOR"] / "egab_prior").exists()
    assert not (workspaces["EVIDENCE_ONLY"] / "egab_prior" / "prior.json").exists()
    assert (workspaces["UNIFORM_PRIOR"] / "egab_prior" / "prior.json").is_file()
    assert (workspaces["EGAB_PRIOR"] / "egab_prior" / "prior.json").is_file()


def test_round_transition_and_freeze_are_append_only(tmp_path: Path) -> None:
    cell = tmp_path / "cell"
    workspace = prepare_cell_workspace(job("NO_PRIOR"), agent_seed(tmp_path), None, cell)
    (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    (workspace / "prior_use_trace.json").write_text("{}\n", encoding="utf-8")
    (workspace / "agent_round_status.json").write_text("{}\n", encoding="utf-8")
    (workspace / "autoresearch_stdout.jsonl").write_text("{}\n", encoding="utf-8")
    (workspace / "autoresearch_stderr.log").write_text("", encoding="utf-8")
    session = workspace / ".ds" / "codex-home" / "sessions" / "round.jsonl"
    session.parent.mkdir(parents=True)
    session.write_text('{"type":"token_count"}\n', encoding="utf-8")

    frozen = freeze_round_outputs(workspace, cell, 1, ["method.py"])
    assert (frozen / "method.py").read_text() == "VALUE = 2\n"
    assert (frozen / "autoresearch_stdout.jsonl").is_file()
    assert (frozen / "autoresearch_stderr.log").is_file()
    assert (frozen / "agent_sessions" / "round.jsonl").read_text(encoding="utf-8") == (
        '{"type":"token_count"}\n'
    )
    metrics = tmp_path / "metrics.json"
    metrics.write_text('{"score": 0.5}\n', encoding="utf-8")
    prepare_round(workspace, job("NO_PRIOR"), 2, previous_metrics=metrics)

    assert json.loads((workspace / "run_contract.json").read_text())["round"] == 2
    assert (workspace / "previous_metrics.json").is_file()
    assert (workspace / "previous_round_ledger.md").read_text() == "# Round 1\n"
    assert (workspace / "previous_prior_use_trace.json").is_file()
    assert not (workspace / "round_ledger.md").exists()
    assert (frozen / "method.py").read_text() == "VALUE = 2\n"


def test_prepare_cell_rejects_tampered_prior_bundle(tmp_path: Path) -> None:
    root = arm_root(tmp_path, "SOFT_PRIOR")
    assert root is not None
    (root / "prior.md").write_text("tampered\n", encoding="utf-8")

    import pytest

    with pytest.raises(ValueError, match="artifact bundle hash mismatch"):
        prepare_cell_workspace(job("SOFT_PRIOR", root), agent_seed(tmp_path), root, tmp_path / "cell")


def test_no_prior_rejects_seed_with_prior_mount(tmp_path: Path) -> None:
    seed = agent_seed(tmp_path)
    (seed / "egab_prior").mkdir()

    import pytest

    with pytest.raises(ValueError, match="seed contains an EGAB prior mount"):
        prepare_cell_workspace(job("NO_PRIOR"), seed, None, tmp_path / "cell")


def test_prepare_cell_requires_common_task_contract(tmp_path: Path) -> None:
    seed = agent_seed(tmp_path)
    (seed / "task_contract.json").unlink()

    import pytest

    with pytest.raises(FileNotFoundError, match="task contract"):
        prepare_cell_workspace(job("NO_PRIOR"), seed, None, tmp_path / "cell")
