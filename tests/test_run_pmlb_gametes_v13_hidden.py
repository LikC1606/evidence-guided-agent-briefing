from __future__ import annotations

import hashlib
import json
from pathlib import Path

import scripts.run_pmlb_gametes_v13_hidden as hidden_runner


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_hidden_runner_uses_only_frozen_workspaces_and_zero_model_calls(
    tmp_path: Path, monkeypatch
) -> None:
    evaluator_hash = "a" * 64
    workspace = tmp_path / "workspace"
    (workspace / "public").mkdir(parents=True)
    method = workspace / "method.py"
    train = workspace / "public" / "train.csv"
    method.write_text("VALUE = 1\n", encoding="utf-8")
    train.write_text("row_id,target\n0,0\n", encoding="utf-8")
    plan_path = tmp_path / "HIDDEN_CONFIRMATORY_PLAN.json"
    _write_json(
        plan_path,
        {
            "contract_version": "egab.pmlb_gametes_v13_hidden_freeze.v1",
            "status": "frozen",
            "model_calls_allowed": False,
            "treatment_outcomes_seen_before_freeze": False,
            "task_ids": ["pmlb-anon-binary-a-v0"],
            "remote_experiment_root": "/workspace/fixture",
            "evaluator_sha256": {"pmlb-anon-binary-a-v0": evaluator_hash},
            "row_count": 1,
            "rows": [
                {
                    "order": 1,
                    "hidden_job_id": "hidden-fixture",
                    "task_id": "pmlb-anon-binary-a-v0",
                    "kind": "baseline",
                    "arm": "BASELINE",
                    "replicate_id": None,
                    "method_role": "baseline",
                    "method_sha256": _sha256(method),
                    "train_sha256": _sha256(train),
                    "local_workspace": str(workspace),
                }
            ],
        },
    )
    calls = []

    def fake_remote(plan, *, timeout, reuse_workspace):
        calls.append((plan, timeout, reuse_workspace))
        plan.local_results.mkdir(parents=True)
        _write_json(
            plan.local_results / "metrics.json",
            {
                "status": "ok",
                "submission_valid": True,
                "roc_auc": 0.5,
                "evaluator_sha256": evaluator_hash,
            },
        )
        return {
            "status": "ok",
            "metrics": {
                "status": "ok",
                "submission_valid": True,
                "roc_auc": 0.5,
                "evaluator_sha256": evaluator_hash,
            },
        }

    monkeypatch.setattr(hidden_runner, "run_remote_round", fake_remote)

    audit = hidden_runner.run(
        plan_path=plan_path,
        output_root=tmp_path / "execution" / "results",
        timeout=17,
        cooldown=0,
    )

    assert audit["status"] == "complete"
    assert audit["model_calls"] == 0
    assert audit["row_count"] == 1
    assert len(calls) == 1
    assert calls[0][0].phase == "confirmatory"
    assert calls[0][1:] == (17, False)
