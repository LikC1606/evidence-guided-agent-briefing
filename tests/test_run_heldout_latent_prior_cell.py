import json
from pathlib import Path

from scripts.run_heldout_latent_prior_cell import build_cell_and_resources


def test_launcher_reads_frozen_contract_values(tmp_path: Path) -> None:
    root = tmp_path / "experiment"
    workspace = root / "tasks" / "task-a" / "workspace_seed"
    arm = root / "arms" / "task-a" / "CORRECT"
    workspace.mkdir(parents=True)
    arm.mkdir(parents=True)
    (workspace / "task_contract.json").write_text(
        json.dumps({"allowed_edit_surface": ["method.py"], "metric_key": "rmse"}),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("", encoding="utf-8")
    (root / "execution_manifest.json").write_text(
        json.dumps(
            {
                "task_ids": ["task-a"],
                "arms": ["CORRECT"],
                "baseline_rmse": {"task-a": 2.5},
                "evaluator_sha256": {"task-a": "a" * 64},
                "remote_experiment_root": "/remote/experiment",
            }
        ),
        encoding="utf-8",
    )

    cell, resources = build_cell_and_resources(
        experiment_root=root,
        task_id="task-a",
        framework="deepscientist",
        arm="CORRECT",
        seed=7,
        rounds=3,
        phase="smoke",
        counted=False,
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        python=tmp_path / "python.exe",
        deepscientist_src=tmp_path / "ds-src",
        deepscientist_home_root=tmp_path / "ds-runtime",
        deepscientist_home_template=tmp_path / "ds-home",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root=None,
        agent_timeout_seconds=90,
        remote_timeout_seconds=30,
        attempt=2,
    )

    assert cell.metric_key == "rmse"
    assert cell.baseline_metric == 2.5
    assert cell.allowed_edit_surface == ("method.py",)
    assert cell.counted is False
    assert resources.arm_bundle == arm.resolve()
    assert resources.deepscientist_home_root == (tmp_path / "ds-runtime").resolve()
    assert resources.remote_experiment_root == "/remote/experiment"
    assert cell.cell_id.endswith("attempt=2")
