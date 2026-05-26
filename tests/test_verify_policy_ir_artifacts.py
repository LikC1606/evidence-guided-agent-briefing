#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "verify_policy_ir_artifacts.py"


def write_valid_bundle(root: Path) -> None:
    (root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Machine-readable route policy: `policy_ir.json`.\n\n"
        "## Strong route plan\n\n"
        "### Primary route\n\n"
        "1. **Attention / KV sharing** (`attention_kv`, score=91.0)\n"
        "   - Evidence IDs: E_ATTENTION\n",
        encoding="utf-8",
    )
    (root / "evidence_registry.json").write_text(
        json.dumps(
            [
                {
                    "evidence_id": "E_ATTENTION",
                    "title": "Attention route evidence",
                    "source": "arxiv",
                    "evidence_type": "scholarly",
                }
            ],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve a benchmark.",
                "evidence_cards": [{"evidence_id": "E_ATTENTION"}],
                "route_clusters": [
                    {
                        "rank": 1,
                        "family": "attention_kv",
                        "label": "Attention / KV sharing",
                        "score": 91.0,
                        "supporting_evidence_ids": ["E_ATTENTION"],
                    }
                ],
                "review_actions": {},
                "pivot_rules": ["pivot if invalid"],
                "avoid_list": ["do not change evaluator"],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False, "reason": ""},
                "generated_artifacts": {"agent_brief": "agent_brief.md"},
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_verify_policy_ir_artifacts_accepts_valid_bundle() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["route_cluster_count"] == 1


def test_verify_policy_ir_artifacts_rejects_missing_evidence_reference() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        payload = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        payload["route_clusters"][0]["supporting_evidence_ids"] = ["E_MISSING"]
        (root / "policy_ir.json").write_text(json.dumps(payload), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert any("E_MISSING" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_full_brief_without_policy_reference() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n## Strong route plan\n\n### Primary route\n\nEvidence IDs: E_ATTENTION\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert any("policy_ir.json" in error for error in result["errors"])
