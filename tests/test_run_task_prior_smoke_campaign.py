import json
from pathlib import Path

import pytest

from scripts.run_task_prior_smoke_campaign import (
    CampaignResources,
    _validate_smoke_matrix,
    run_smoke_cell,
)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_smoke_cell_runs_two_rounds_once_and_freezes_remote_metrics(tmp_path: Path) -> None:
    run_root = tmp_path / "run"
    seed = run_root / "local_snapshots" / "walt-tool-routing" / "agent_seed"
    (seed / "repo").mkdir(parents=True)
    (seed / "repo" / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    (seed / "program.md").write_text("# Task\n", encoding="utf-8")
    job = {
        "job_id": "smoke__walt__autoresearch__seed101__no_prior",
        "phase": "smoke",
        "task_id": "walt-tool-routing",
        "framework": "autoresearch",
        "seed": 101,
        "arm": "NO_PRIOR",
        "rounds": 2,
        "model": "gpt-5.4",
        "reasoning_effort": "medium",
        "automatic_retry": False,
        "allowed_edit_surface": ["repo/method.py"],
        "starting_code_sha256": "a" * 64,
        "starting_data_sha256": "b" * 64,
        "evaluator_sha256": "c" * 64,
        "hidden_data_sha256": "d" * 64,
        "launcher_sha256": "e" * 64,
        "artifact_bundle_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        "evidence_snapshot_sha256": None,
    }
    resources = CampaignResources(
        run_root=run_root,
        campaign_root=run_root / "smoke",
        remote_experiment_root="/workspace/air/egab_runs/frozen",
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        python=tmp_path / "python.exe",
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home_root=tmp_path / "ds-homes",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
    )
    agent_calls: list[int] = []
    remote_calls: list[tuple[int, bool]] = []

    def fake_agent(agent_job):
        agent_calls.append(agent_job.round_index)
        (agent_job.workspace / "repo" / "method.py").write_text(
            f"VALUE = {agent_job.round_index + 1}\n", encoding="utf-8"
        )
        (agent_job.workspace / "round_ledger.md").write_text(
            f"# Round {agent_job.round_index}\n", encoding="utf-8"
        )
        write_json(agent_job.workspace / "agent_round_status.json", {"status": "ok"})
        return {"status": "ok", "errors": [], "model_violations": []}

    def fake_remote(plan, *, timeout, reuse_workspace):
        remote_calls.append((plan.round_index, reuse_workspace))
        write_json(
            plan.local_results / "metrics.json",
            {"status": "ok", "score": plan.round_index / 10},
        )
        write_json(plan.local_results / "remote_round_report.json", {"status": "ok"})
        return {"status": "ok", "metrics": {"score": plan.round_index / 10}}

    report = run_smoke_cell(
        job,
        resources,
        agent_runner=fake_agent,
        remote_runner=fake_remote,
    )

    assert report["status"] == "complete"
    assert agent_calls == [1, 2]
    assert remote_calls == [(1, False), (2, True)]
    cell = resources.campaign_root / job["job_id"]
    assert (cell / "rounds" / "round_001" / "evaluation" / "metrics.json").is_file()
    assert (cell / "rounds" / "round_002" / "evaluation" / "metrics.json").is_file()
    assert json.loads((cell / "workspace" / "previous_metrics.json").read_text())["score"] == 0.1


def test_matrix_validation_rejects_non_two_round_rows() -> None:
    row = {
        "job_id": "smoke__task__autoresearch__seed101__no_prior",
        "phase": "smoke",
        "task_id": "walt-tool-routing",
        "framework": "autoresearch",
        "seed": 101,
        "arm": "NO_PRIOR",
        "rounds": 3,
        "order_index": 0,
        "automatic_retry": False,
    }
    matrix = {
        "contract_version": "egab.task_prior_run_matrix.v1",
        "phase": "smoke",
        "cell_count": 18,
        "agent_round_count": 36,
        "jobs": [row] * 18,
    }

    with pytest.raises(ValueError, match="exactly two rounds"):
        _validate_smoke_matrix(matrix)
