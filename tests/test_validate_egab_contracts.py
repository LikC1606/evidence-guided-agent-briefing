#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate_egab_contracts.py"
SCHEMA_DIR = SKILL_ROOT / "schemas"


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_valid_bundle(root: Path) -> None:
    write_json(
        root / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Improve benchmark under equal budget.",
            "evidence_cards": [{"evidence_id": "E1", "title": "route evidence"}],
            "route_clusters": [{"family": "attention_kv", "supporting_evidence_ids": ["E1"], "score": 0.9}],
            "review_actions": {},
            "pivot_rules": ["pivot after invalid route"],
            "avoid_list": ["do not change evaluator"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
            "abstention": {"no_strong_route_available": False, "reason": ""},
            "generated_artifacts": {"agent_brief": "agent_brief.md"},
        },
    )
    write_json(
        root / "route_trajectory_summary.json",
        {
            "contract_version": "egab.route_trajectory.v1",
            "runs": [
                {
                    "run_dir": "/tmp/run",
                    "arm": "EGAB",
                    "seed_base": "1",
                    "rounds": 10,
                    "frontier_route_count": 2,
                    "frontier_adoption_rate": 0.7,
                    "invalid_proposal_rate": 0.1,
                    "repeat_failure_rate": 0.0,
                    "route_entropy": 1.2,
                    "time_to_best_round": 6,
                }
            ],
        },
    )
    write_json(
        root / "valid_run_summary.json",
        {
            "contract_version": "egab.valid_run_curation.v1",
            "tables": {
                "main": {
                    "claim_tier": "primary_matched",
                    "included_rows": 2,
                    "excluded_rows": 1,
                    "matched_seeds": ["1"],
                    "arms": ["CONTROL", "EGAB"],
                }
            },
        },
    )


def test_contract_schema_files_exist() -> None:
    assert (SCHEMA_DIR / "policy_ir.schema.json").is_file()
    assert (SCHEMA_DIR / "route_trajectory.schema.json").is_file()
    assert (SCHEMA_DIR / "valid_run_curation.schema.json").is_file()
    assert (SCHEMA_DIR / "failure_diagnosis.schema.json").is_file()


def test_validate_egab_contracts_accepts_valid_bundle() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)

        completed = subprocess.run(
            [
                "python3",
                str(SCRIPT),
                "--policy-ir",
                str(root / "policy_ir.json"),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--valid-run-summary",
                str(root / "valid_run_summary.json"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["policy_ir"] == "egab.policy_ir.v1"
        assert result["validated"]["route_trajectory"] == "egab.route_trajectory.v1"
        assert result["validated"]["valid_run_curation"] == "egab.valid_run_curation.v1"


def test_validate_egab_contracts_rejects_missing_required_field() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        del policy["claim_boundaries"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            ["python3", str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("claim_boundaries" in error for error in result["errors"])


def test_validate_egab_contracts_accepts_csv_valid_run_summary() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_csv(
            root / "main_valid_runs.csv",
            [
                {
                    "claim_tier": "primary_matched",
                    "include_reason": "matched_complete_main",
                    "run_root": "/x/formal",
                    "run_dir": "/x/control_seed1",
                    "arm": "CONTROL",
                    "seed_base": "1",
                    "status": "complete",
                    "candidate_runs": "10",
                    "max_runs": "10",
                    "context_contract_ok": "true",
                }
            ],
            [
                "claim_tier",
                "include_reason",
                "run_root",
                "run_dir",
                "arm",
                "seed_base",
                "status",
                "candidate_runs",
                "max_runs",
                "context_contract_ok",
            ],
        )

        completed = subprocess.run(
            ["python3", str(SCRIPT), "--valid-run-csv", str(root / "main_valid_runs.csv")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["valid_run_csv"] == "egab.valid_run_curation.v1"


def test_validate_egab_contracts_accepts_failure_diagnosis() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "failure_diagnosis.json",
            {
                "contract_version": "egab.failure_diagnosis.v1",
                "status": "diagnosed",
                "failure_count": 1,
                "failures": [
                    {
                        "type": "brief_ignored",
                        "severity": "high",
                        "evidence": "EGAB frontier_adoption_rate=0.0",
                    }
                ],
                "diagnostic_boundary": "Heuristic post-run diagnosis. Use for failure analysis, not as proof of endpoint causality.",
            },
        )

        completed = subprocess.run(
            ["python3", str(SCRIPT), "--failure-diagnosis", str(root / "failure_diagnosis.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["failure_diagnosis"] == "egab.failure_diagnosis.v1"
