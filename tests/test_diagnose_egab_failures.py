#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "diagnose_egab_failures.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_route_summary(path: Path, runs: list[dict]) -> None:
    write_json(path, {"contract_version": "egab.route_trajectory.v1", "runs": runs})


def write_valid_summary(path: Path, excluded_rows: int = 0) -> None:
    write_json(
        path,
        {
            "contract_version": "egab.valid_run_curation.v1",
            "tables": {
                "main": {
                    "claim_tier": "primary_matched",
                    "included_rows": 2,
                    "excluded_rows": excluded_rows,
                    "matched_seeds": ["1"],
                    "arms": ["CONTROL", "EGAB"],
                }
            },
        },
    )


def test_diagnose_flags_retrieval_mismatch_and_weak_route_compile() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve a transformer benchmark.",
                "evidence_cards": [
                    {"evidence_id": "E_BAD", "title": "Quantum protein robotics", "source": "arxiv"}
                ],
                "route_clusters": [],
                "review_actions": {},
                "pivot_rules": [],
                "avoid_list": [],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": True, "reason": "no strong route"},
            },
        )
        write_json(
            root / "rejected_sources.json",
            [{"title": "Quantum protein robotics", "reason": "off-task retrieval mismatch"}],
        )

        completed = subprocess.run(
            ["python3", str(SCRIPT), "--policy-ir", str(root / "policy_ir.json"), "--rejected-sources", str(root / "rejected_sources.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        assert result["contract_version"] == "egab.failure_diagnosis.v1"
        failure_types = {item["type"] for item in result["failures"]}
        assert "retrieval_mismatch" in failure_types
        assert "weak_route_compilation" in failure_types
        assert result["status"] == "diagnosed"


def test_diagnose_flags_brief_ignored_and_invalid_proposal() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve benchmark.",
                "evidence_cards": [{"evidence_id": "E1"}],
                "route_clusters": [{"family": "attention_kv", "supporting_evidence_ids": ["E1"]}],
                "review_actions": {},
                "pivot_rules": ["pivot"],
                "avoid_list": ["avoid evaluator changes"],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False},
            },
        )
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {
                    "run_dir": "/tmp/treatment",
                    "arm": "EGAB",
                    "rounds": 10,
                    "frontier_route_count": 1,
                    "frontier_adoption_rate": 0.0,
                    "invalid_proposal_rate": 0.4,
                    "repeat_failure_rate": 0.3,
                    "route_entropy": 0.1,
                    "time_to_best_round": 10,
                }
            ],
        )

        completed = subprocess.run(
            ["python3", str(SCRIPT), "--policy-ir", str(root / "policy_ir.json"), "--route-summary", str(root / "route_trajectory_summary.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_ignored" in failure_types
        assert "invalid_proposal" in failure_types


def test_diagnose_flags_post_hoc_contamination_and_endpoint_variance() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "local_feedback.json",
            {
                "scope": "current ablation control and treatment results",
                "summary": "Control won, so prioritize its route.",
            },
        )
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {"run_dir": "/tmp/control", "arm": "CONTROL", "rounds": 10, "invalid_proposal_rate": 0.0, "route_entropy": 1.2, "time_to_best_round": 3},
                {"run_dir": "/tmp/egab", "arm": "EGAB", "rounds": 10, "invalid_proposal_rate": 0.0, "route_entropy": 1.2, "time_to_best_round": 9},
            ],
        )
        write_valid_summary(root / "valid_run_summary.json", excluded_rows=5)

        completed = subprocess.run(
            [
                "python3",
                str(SCRIPT),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--valid-run-summary",
                str(root / "valid_run_summary.json"),
                "--local-feedback",
                str(root / "local_feedback.json"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "post_hoc_contamination" in failure_types
        assert "endpoint_variance" in failure_types
        assert "valid_run_curation_risk" in failure_types
