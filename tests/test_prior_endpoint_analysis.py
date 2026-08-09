from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from scripts.prior_protocol import sha256_file, sha256_payload, write_json


ROOT = Path(__file__).resolve().parents[1]
ARMS = ["NATIVE", "FREE_TEXT", "STRUCTURED_PRIOR"]


def build_fixture(root: Path) -> tuple[Path, Path, Path]:
    run_rows: list[dict[str, str]] = []
    observation_specs: list[dict[str, Any]] = []
    evaluator_hash = sha256_payload({"evaluator": "frozen-v1"})
    parser_hash = sha256_payload({"parser": "frozen-v1"})
    values = {
        "NATIVE": 0.50,
        "FREE_TEXT": 0.60,
        "STRUCTURED_PRIOR": 0.75,
    }
    for task_index in range(1, 7):
        task_id = f"task-{task_index}"
        task_root = root / task_id
        task_contract = task_root / "task_context.json"
        write_json(task_contract, {"task_id": task_id, "endpoint": "benchmark_score"})
        execution_fingerprint = sha256_payload({"task_id": task_id, "execution": "matched-v1"})
        for arm in ARMS:
            run_root = task_root / arm.lower()
            ledger = run_root / "belief_ledger.json"
            audit = run_root / "prior_workspace_audit.json"
            endpoint_source = run_root / "endpoint.json"
            write_json(ledger, {"task_id": task_id, "arm": arm, "seed": "1"})
            write_json(audit, {"status": "ok", "arm": arm})
            endpoint_value = values[arm] + task_index * 0.01
            write_json(endpoint_source, {"benchmark_score": endpoint_value})
            run_rows.append(
                {
                    "bundle": "unused-prior_cards.json",
                    "ledger": str(ledger.relative_to(root)),
                    "manifest": "unused-manifest.json",
                    "task_contract": str(task_contract.relative_to(root)),
                    "workspace": str(run_root.relative_to(root)),
                    "workspace_audit": str(audit.relative_to(root)),
                }
            )
            observation_specs.append(
                {
                    "task_id": task_id,
                    "task_family": f"family-{(task_index - 1) // 2 + 1}",
                    "seed": "1",
                    "arm": arm,
                    "endpoint_name": "benchmark_score",
                    "endpoint_value": endpoint_value,
                    "endpoint_unit": "score",
                    "score_direction": "max",
                    "practical_effect": 0.1,
                    "harm_threshold": 0.05,
                    "budget_value": 8,
                    "budget_unit": "measurements",
                    "task_contract_hash": sha256_file(task_contract),
                    "workspace_audit_hash": sha256_file(audit),
                    "evaluator_id": "synthetic-evaluator-v1",
                    "evaluator_hash": evaluator_hash,
                    "execution_fingerprint": execution_fingerprint,
                    "parser_id": "synthetic-parser-v1",
                    "parser_hash": parser_hash,
                    "source_artifact": str(endpoint_source.relative_to(root)),
                    "source_artifact_hash": sha256_file(endpoint_source),
                    "valid": True,
                    "exclusion_reason": None,
                }
            )
    run_index = root / "run_index.json"
    write_json(run_index, {"runs": run_rows})
    process_report = root / "information_efficiency_by_arm.json"
    write_json(
        process_report,
        {
            "contract_version": "egab.information_efficiency.v1",
            "status": "ok",
            "contract_gate_pass": True,
            "workspace_gate_pass": True,
            "run_count": len(run_rows),
        },
    )
    observations = root / "endpoint_observations.json"
    write_json(
        observations,
        {
            "contract_version": "egab.prior_endpoint_observations.v1",
            "run_index_hash": sha256_file(run_index),
            "observations": observation_specs,
        },
    )
    return observations, run_index, process_report


def run_analysis(
    observations: Path,
    run_index: Path,
    process_report: Path,
    output: Path,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(ROOT / "egab.py"),
            "prior-endpoints",
            "--observations",
            str(observations),
            "--run-index",
            str(run_index),
            "--process-report",
            str(process_report),
            "--output",
            str(output),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_endpoint_analysis_uses_task_native_thresholds_and_task_sign_test(tmp_path: Path) -> None:
    observations, run_index, process_report = build_fixture(tmp_path)
    output = tmp_path / "endpoint_analysis.json"

    result = run_analysis(observations, run_index, process_report, output)

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["claim_recommendation"] == "ENDPOINT_SUPPORTED"
    assert payload["valid_task_count"] == 6
    assert payload["valid_block_count"] == 6
    assert payload["primary"]["meaningful_task_count"] == 6
    assert payload["primary"]["practical_sign_test"]["p_value"] == 0.03125
    assert payload["guardrails"]["raw_cross_task_mean_allowed"] is False
    assert output.with_suffix(".md").is_file()


def test_endpoint_analysis_rejects_changed_evaluator_within_block(tmp_path: Path) -> None:
    observations, run_index, process_report = build_fixture(tmp_path)
    payload = json.loads(observations.read_text(encoding="utf-8"))
    payload["observations"][0]["evaluator_hash"] = sha256_payload({"evaluator": "changed"})
    write_json(observations, payload)

    result = run_analysis(
        observations,
        run_index,
        process_report,
        tmp_path / "endpoint_analysis.json",
    )

    assert result.returncode == 1
    assert "changes matched field evaluator_hash" in result.stdout


def test_endpoint_analysis_rejects_tampered_raw_endpoint_artifact(tmp_path: Path) -> None:
    observations, run_index, process_report = build_fixture(tmp_path)
    payload = json.loads(observations.read_text(encoding="utf-8"))
    source = tmp_path / payload["observations"][0]["source_artifact"]
    write_json(source, {"benchmark_score": -999})

    result = run_analysis(
        observations,
        run_index,
        process_report,
        tmp_path / "endpoint_analysis.json",
    )

    assert result.returncode == 1
    assert "source_artifact_hash does not match" in result.stdout
