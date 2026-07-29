from __future__ import annotations

import json
from pathlib import Path

from scripts.build_cmapss_fd002_benchmark import TASK_ID
from scripts.build_cmapss_fd002_fixed_prior_replication import PROTOCOL_ID
from scripts.run_cmapss_fd002_prompt_fidelity_smoke import (
    ARM,
    CONTRACT_VERSION,
    EXPECTED_PROMPT_CLAUSES,
    _cell,
    prepare,
)


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def _source(root: Path) -> Path:
    source = root / "source"
    _write_json(
        source / "REPLICATION_PROTOCOL.json",
        {"protocol_id": PROTOCOL_ID},
    )
    _write_json(
        source / "execution_manifest.json",
        {
            "hidden_evaluation_allowed": False,
            "controller_public_validation": True,
            "execution_model": "gpt-5.6-terra",
            "execution_reasoning_effort": "medium",
            "baseline_metric": {TASK_ID: 27.9},
            "evaluator_sha256": {TASK_ID: "a" * 64},
            "remote_experiment_root": "/workspace/verified",
        },
    )
    _write_json(
        source / "BUILD_AUDIT.json",
        {"status": "frozen_before_replicate_2"},
    )
    workspace = source / "tasks" / TASK_ID / "workspace_seed"
    _write_json(
        workspace / "task_contract.json",
        {"metric_key": "rmse", "round_budget": 2},
    )
    (workspace / "method.py").write_text("pass\n", encoding="utf-8")
    _write_json(
        source / "arms" / TASK_ID / ARM / "arm_manifest.json",
        {"arm": ARM},
    )
    return source


def test_prepare_freezes_uncounted_single_round_contract(tmp_path: Path) -> None:
    source = _source(tmp_path)
    output = tmp_path / "smoke"

    contract = prepare(source_root=source, output_root=output, replicate_id=101)

    assert contract["contract_version"] == CONTRACT_VERSION
    assert contract["counted"] is False
    assert contract["efficacy_claim_allowed"] is False
    assert contract["hidden_evaluation_allowed"] is False
    assert contract["rounds"] == 1
    assert contract["framework"] == "deepscientist"
    assert contract["arm"] == ARM
    assert contract["expected_prompt_clauses"] == list(EXPECTED_PROMPT_CLAUSES)
    task_contract = json.loads(
        (output / "workspace_seed" / "task_contract.json").read_text(
            encoding="utf-8"
        )
    )
    assert task_contract["round_budget"] == 1
    assert json.loads(
        (source / "tasks" / TASK_ID / "workspace_seed" / "task_contract.json").read_text(
            encoding="utf-8"
        )
    )["round_budget"] == 2

    cell = _cell(contract)
    assert cell.rounds == 1
    assert cell.phase == "smoke"
    assert cell.counted is False


def test_prepare_rejects_package_that_allows_hidden_evaluation(
    tmp_path: Path,
) -> None:
    source = _source(tmp_path)
    manifest_path = source / "execution_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["hidden_evaluation_allowed"] = True
    _write_json(manifest_path, manifest)

    try:
        prepare(
            source_root=source,
            output_root=tmp_path / "smoke",
            replicate_id=101,
        )
    except ValueError as exc:
        assert "hidden evaluation" in str(exc)
    else:
        raise AssertionError("unsafe source package was accepted")
