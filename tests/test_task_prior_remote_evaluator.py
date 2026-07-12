from pathlib import Path

import pytest

from scripts.run_task_prior_remote_evaluator import build_evaluator_command


def make_layout(tmp_path: Path, task: str) -> tuple[Path, Path, Path]:
    experiment = tmp_path / "experiment"
    snapshot = experiment / "snapshots" / task / "owner_eval"
    workspace = experiment / "jobs" / "job-001" / "workspace"
    snapshot.mkdir(parents=True)
    workspace.mkdir(parents=True)
    (snapshot / "scorer.py").write_text("# scorer\n", encoding="utf-8")
    (workspace / "repo").mkdir()
    return experiment, snapshot, workspace


def test_pinn_smoke_launcher_uses_owner_dev_cases_and_agent_method(tmp_path: Path) -> None:
    experiment, snapshot, workspace = make_layout(tmp_path, "opt-for-pinns-optimizer-selection")
    (snapshot / "repo" / "src").mkdir(parents=True)
    (snapshot / "repo" / "src" / "models.py").write_text("# model\n", encoding="utf-8")
    (snapshot / "cases").mkdir()
    (snapshot / "cases" / "dev_cases.json").write_text("[]\n", encoding="utf-8")
    (snapshot / "private").mkdir()
    (snapshot / "private" / "hidden_cases.json").write_text("[]\n", encoding="utf-8")
    (workspace / "method.py").write_text("def choose_schedule(case): return {}\n", encoding="utf-8")

    launch = build_evaluator_command(
        task_id="opt-for-pinns-optimizer-selection",
        phase="smoke",
        experiment_root=experiment,
        owner_evaluator_root=snapshot,
        workspace=workspace,
        output_dir=experiment / "results" / "job-001" / "round-001",
    )

    assert launch.command[0].endswith("python") or "python" in Path(launch.command[0]).name
    assert str(snapshot / "cases" / "dev_cases.json") in launch.command
    assert str(workspace / "method.py") in launch.command
    assert launch.environment["OPT_FOR_PINNS_REPO"] == str(snapshot / "repo")


def test_walt_confirmatory_launcher_selects_all_owner_splits(tmp_path: Path) -> None:
    experiment, snapshot, workspace = make_layout(tmp_path, "walt-tool-routing")
    (workspace / "repo" / "egab_walt_method.py").write_text(
        "def select_tool(query, catalog): return []\n", encoding="utf-8"
    )
    (workspace / "repo" / "walt_tool_catalog.json").write_text("[]\n", encoding="utf-8")
    splits = snapshot / "splits"
    splits.mkdir()
    for name in ("dev_cases.json", "hidden_paraphrase_cases.json", "stress_cases.json"):
        (splits / name).write_text("[]\n", encoding="utf-8")

    launch = build_evaluator_command(
        task_id="walt-tool-routing",
        phase="confirmatory",
        experiment_root=experiment,
        owner_evaluator_root=snapshot,
        workspace=workspace,
        output_dir=experiment / "results" / "job-001" / "round-001",
    )

    assert launch.command[launch.command.index("--split") + 1] == "all"
    assert launch.cwd == snapshot


def test_launcher_rejects_workspace_outside_experiment_jobs(tmp_path: Path) -> None:
    experiment, snapshot, _ = make_layout(tmp_path, "miro-multishape-clustering")
    escaped = tmp_path / "other" / "workspace"
    (escaped / "repo").mkdir(parents=True)

    with pytest.raises(ValueError, match="workspace must be inside experiment jobs"):
        build_evaluator_command(
            task_id="miro-multishape-clustering",
            phase="smoke",
            experiment_root=experiment,
            owner_evaluator_root=snapshot,
            workspace=escaped,
            output_dir=experiment / "results" / "bad",
        )
