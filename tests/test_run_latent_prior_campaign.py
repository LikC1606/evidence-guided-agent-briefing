from __future__ import annotations

import json
import sys
from pathlib import Path

from scripts.run_latent_prior_campaign import (
    LatentPriorCampaignResources,
    LatentPriorCell,
    _agent_job,
    run_cell,
    startup_seed,
)


def _resources(tmp_path: Path, arm: str = "CORRECT") -> LatentPriorCampaignResources:
    workspace = tmp_path / "workspace-seed"
    bundle = tmp_path / "bundle"
    workspace.mkdir()
    bundle.mkdir()
    (workspace / "program.md").write_text("# fixture\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "metric_key": "rmse",
                "primary_metrics": ["rmse"],
            }
        ),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    return LatentPriorCampaignResources(
        campaign_root=tmp_path / "campaign",
        workspace_seed=workspace,
        arm_bundle=bundle,
        codex_binary=Path("codex"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home_root=tmp_path / "ds-homes",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root="/workspace/air/egab_runs/frozen",
    )


def _cell(arm: str = "CORRECT") -> LatentPriorCell:
    return LatentPriorCell(
        cell_id=f"fixture-autoresearch-7-{arm}",
        task_id="fixture-task",
        framework="autoresearch",
        arm=arm,
        seed=7,
        rounds=2,
        phase="smoke",
        allowed_edit_surface=("method.py",),
        metric_key="rmse",
        baseline_metric=5.0,
        evaluator_sha256="a" * 64,
        counted=False,
    )


def _agent(job):
    workspace = job.workspace
    (workspace / "method.py").write_text(
        f"VALUE = {job.round_index + 1}\n", encoding="utf-8"
    )
    payloads = {
        "evidence_queries.json": {"queries": []},
        "retrieval_results.json": {"results": []},
        "startup_belief.json": {"active_properties": []},
        "startup_sampling_audit.json": {"properties": []},
        "scientific_hypothesis.json": {"hypothesis_id": f"H{job.round_index}"},
        "evidence_use_trace.json": {"prior_decision": "rejected"},
        "public_validation_metrics.json": {"rmse": 4.5 - job.round_index},
    }
    for name, payload in payloads.items():
        (workspace / name).write_text(json.dumps(payload), encoding="utf-8")
    (workspace / "round_ledger.md").write_text("fixture\n", encoding="utf-8")
    return {"status": "ok", "startup_seed": job.startup_seed}


def _evaluate(plan):
    value = 5.0 - plan.round_index
    return {
        "status": "ok",
        "metric_key": plan.metric_key,
        "metric_value": value,
        "metrics": {
            plan.metric_key: value,
            "evaluator_sha256": plan.evaluator_sha256,
        },
        "evaluator_sha256": plan.evaluator_sha256,
    }


def test_campaign_runs_one_round_then_resumes_without_hidden_metric_leakage(
    tmp_path: Path,
) -> None:
    resources = _resources(tmp_path)
    cell = _cell()

    first = run_cell(cell, resources, agent=_agent, evaluate=_evaluate, max_new_rounds=1)
    final = run_cell(cell, resources, agent=_agent, evaluate=_evaluate)

    assert first["status"] == "running"
    assert first["completed_rounds"] == [1]
    assert final["status"] == "complete"
    assert final["completed_rounds"] == [1, 2]
    roots = list(resources.campaign_root.glob("cell-*"))
    assert len(roots) == 1
    root = roots[0]
    assert (root / "rounds" / "round_001" / "method.py").read_text() == "VALUE = 2\n"
    assert (root / "rounds" / "round_002" / "method.py").read_text() == "VALUE = 3\n"
    workspace_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (root / "workspace").rglob("*")
        if path.is_file()
    )
    assert '"metric_value": 4.0' not in workspace_text


def test_startup_common_random_numbers_do_not_depend_on_arm() -> None:
    values = {
        startup_seed("fixture-task", "deepscientist", 8301, 2)
        for _arm in ("NATIVE", "UNWEIGHTED", "CORRECT", "PERMUTED")
    }

    assert len(values) == 1
    assert next(iter(values)) != startup_seed(
        "fixture-task", "deepscientist", 8301, 3
    )


def test_deepscientist_runtime_is_isolated_per_round(tmp_path: Path) -> None:
    resources = _resources(tmp_path)
    cell = _cell()
    workspace = tmp_path / "cell-workspace"

    first = _agent_job(cell, resources, workspace, 1)
    second = _agent_job(cell, resources, workspace, 2)

    assert first.deepscientist_home != second.deepscientist_home
    assert first.deepscientist_home.name.endswith("-r001")
    assert second.deepscientist_home.name.endswith("-r002")
    assert first.quest_id != second.quest_id
    assert first.quest_id.endswith("-r001")
    assert second.quest_id.endswith("-r002")
