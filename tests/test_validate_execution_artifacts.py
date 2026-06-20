#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "validate_execution_artifacts.py"
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_policy(path: Path) -> None:
    write_json(
        path,
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Run a model-backed reasoning route.",
            "route_clusters": [
                {
                    "route_id": "route_model_reasoning",
                    "rank": 1,
                    "family": "model_reasoning",
                    "supporting_evidence_ids": ["E1"],
                    "execution_contract": {
                        "contract_version": "egab.route_execution_contract.v1",
                        "required_execution_mode": "model_backed_reasoning",
                        "required_artifacts": [
                            "model_config.json",
                            "raw_model_outputs.jsonl",
                            "parse_report.json",
                        ],
                        "downgrade_policy": {
                            "allowed_without_review": False,
                            "requires_new_route_label": True,
                            "required_record_fields": [
                                "original_required_execution_mode",
                                "proxy_execution_mode",
                                "downgrade_reason",
                            ],
                        },
                        "forbidden_shortcuts": [
                            "Do not replace required model-backed reasoning with deterministic keyword or regex rules without a downgrade record."
                        ],
                    },
                }
            ],
        },
    )


def test_validate_execution_artifacts_accepts_model_backed_outputs(tmp_path: Path) -> None:
    policy = tmp_path / "policy_ir.json"
    run_root = tmp_path / "round_01"
    write_policy(policy)
    write_json(run_root / "model_config.json", {"provider": "openai", "model": "gpt-test"})
    (run_root / "raw_model_outputs.jsonl").write_text(
        json.dumps({"case_id": "c1", "prompt": "why did it fail?", "output": "agent A at step 3"}, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    write_json(run_root / "parse_report.json", {"status": "ok", "parsed_count": 1})

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), "--policy-ir", str(policy), "--run-root", str(run_root)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    assert payload["status"] == "ok"
    assert payload["checks"]["all_required_artifacts_present"] is True
    assert payload["route_reports"][0]["checks"]["raw_model_outputs_valid"] is True


def test_validate_execution_artifacts_rejects_silent_heuristic_downgrade(tmp_path: Path) -> None:
    policy = tmp_path / "policy_ir.json"
    run_root = tmp_path / "round_01"
    write_policy(policy)
    run_root.mkdir()
    (run_root / "generate_predictions.py").write_text(
        "# deterministic heuristic fallback\n"
        "import re\n"
        "REGEX = re.compile('failure|wrong|error')\n",
        encoding="utf-8",
    )

    completed = subprocess.run(
        [sys.executable, str(CLI), "execution-artifacts", "--policy-ir", str(policy), "--run-root", str(run_root)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 1
    assert payload["status"] == "failed"
    assert payload["checks"]["any_silent_downgrade"] is True
    assert "raw_model_outputs.jsonl" in "; ".join(payload["errors"])
    assert "without a valid downgrade_record.json" in "; ".join(payload["errors"])
