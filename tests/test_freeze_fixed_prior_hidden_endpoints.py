from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.freeze_fixed_prior_hidden_endpoints import freeze


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_hidden_freeze_derives_multi_framework_multi_round_design(
    tmp_path: Path,
) -> None:
    public = tmp_path / "public"
    protocol = "fixture-v9"
    task_id = "fixture-task"
    frameworks = ["deepscientist", "autoresearch"]
    arms = ["NATIVE", "LITERATURE_PRIOR"]
    replicates = [1, 2]
    rows = [
        {
            "framework": framework,
            "arm": arm,
            "replicate_id": str(replicate),
        }
        for framework in frameworks
        for replicate in replicates
        for arm in arms
    ]
    _write_json(
        public / "execution_manifest.json",
        {
            "protocol_id": protocol,
            "task_ids": [task_id],
            "frameworks": frameworks,
            "arms": arms,
            "formal_replicate_ids": replicates,
            "formal_rounds": 3,
            "hidden_evaluation_allowed": False,
            "evaluator_sha256": {task_id: "a" * 64},
            "remote_experiment_root": "/workspace/fixture",
        },
    )
    _write_json(
        public / "PUBLIC_GATE_ANALYSIS.json",
        {"decision": "pass_to_frozen_owner_only_hidden_evaluation"},
    )
    _write_json(public / "PUBLIC_DEVELOPMENT_PLAN.json", {"rows": rows})
    _write_json(
        public / "tasks" / task_id / "workspace_seed" / "task_contract.json",
        {"metric_key": "roc_auc"},
    )

    for index, row in enumerate(rows, start=1):
        cell = public / "campaigns" / "development" / f"cell-{index:03d}"
        method = cell / "workspace" / "method.py"
        method.parent.mkdir(parents=True)
        method.write_text(f"VALUE = {index}\n", encoding="utf-8")
        method_hash = hashlib.sha256(method.read_bytes()).hexdigest()
        _write_json(
            cell / "cell_status.json",
            {
                "status": "complete",
                "cell_id": f"{protocol}|fixture|{index}",
                "framework": row["framework"],
                "arm": row["arm"],
                "replicate_id": int(row["replicate_id"]),
                "completed_rounds": [1, 2, 3],
            },
        )
        _write_json(
            cell / "workspace" / "fixed_prior_agent_round_status.json",
            {
                "status": "ok",
                "public_selection": {
                    "candidate_metric": 0.8,
                    "final_metric": 0.8,
                    "candidate_promoted": True,
                    "final_edit_sha256": {"method.py": method_hash},
                },
            },
        )

    output = tmp_path / "hidden"
    plan = freeze(public_root=public, output=output)

    assert plan["row_count"] == 8
    assert plan["frameworks"] == frameworks
    assert plan["round_budget"] == 3
    assert all(row["candidate_valid"] is True for row in plan["rows"])
    assert len({row["hidden_job_id"] for row in plan["rows"]}) == 8
    assert all(
        Path(row["local_workspace"]).parts[-3] == row["framework"]
        for row in plan["rows"]
    )
