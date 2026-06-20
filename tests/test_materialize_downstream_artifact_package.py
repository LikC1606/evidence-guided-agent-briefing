#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def write_source_task(root: Path) -> None:
    root.mkdir(parents=True)
    task_context = {
        "task_objective": "Improve DeepScientist performance on Who&When Agent Failure Attribution.",
        "benchmark": "Who&When Agent Failure Attribution; Algorithm-Generated and Hand-Crafted splits.",
        "metric": "step_accuracy_percent, higher is better; agent_accuracy_percent secondary.",
        "budget": "50 rounds",
        "allowed_edits": ["prompting strategy", "prediction parser"],
        "forbidden_edits": ["hidden labels", "evaluator", "data files"],
    }
    (root / "task_context.json").write_text(json.dumps(task_context, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Task: Who&When Agent Failure Attribution.\n"
        "Metric: step_accuracy_percent, with agent_accuracy_percent secondary.\n"
        "Use A2P-style responsible agent and decisive error step reasoning.\n",
        encoding="utf-8",
    )
    (root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Who&When Agent Failure Attribution",
                "task_context": task_context,
                "route_taxonomy": {
                    "mode": "dynamic_task_derived",
                    "lm_domain_pack_used": False,
                    "task_anchor_terms": [
                        "who&when",
                        "agent failure attribution",
                        "step_accuracy_percent",
                        "agent_accuracy_percent",
                    ],
                },
                "route_clusters": [],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def test_brief_only_audit_rejects_stale_policy_and_canonical_brief(tmp_path: Path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "EGAB_AGENT_BRIEF.md").write_text("Who&When brief\n", encoding="utf-8")
    (package / "agent_brief.md").write_text("stale calibration brief\n", encoding="utf-8")
    (package / "policy_ir.json").write_text('{"task": "binary classification"}\n', encoding="utf-8")

    completed = run_cli(
        "materialize-downstream-package",
        str(package),
        "--mode",
        "brief-only",
        "--brief-name",
        "EGAB_AGENT_BRIEF.md",
        "--audit-only",
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 1
    assert payload["status"] == "failed"
    assert payload["contaminating_artifacts"] == ["agent_brief.md", "policy_ir.json"]


def test_materialize_brief_only_package_quarantines_stale_artifacts(tmp_path: Path) -> None:
    source = tmp_path / "source"
    package = tmp_path / "package"
    quarantine = tmp_path / "quarantine"
    write_source_task(source)
    package.mkdir()
    (package / "BENCHMARK.md").write_text("Benchmark files stay in place.\n", encoding="utf-8")
    (package / "agent_brief.md").write_text("stale calibration brief\n", encoding="utf-8")
    (package / "agent_brief_audit.md").write_text("stale audit appendix\n", encoding="utf-8")
    (package / "policy_ir.json").write_text('{"task": "binary classification"}\n', encoding="utf-8")

    completed = run_cli(
        "materialize-downstream-package",
        str(package),
        "--source-task-root",
        str(source),
        "--mode",
        "brief-only",
        "--brief-name",
        "EGAB_AGENT_BRIEF.md",
        "--overwrite-mounted-artifacts",
        "--quarantine-dir",
        str(quarantine),
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 0, payload
    assert payload["status"] == "ok"
    assert (package / "BENCHMARK.md").is_file()
    assert (package / "EGAB_AGENT_BRIEF.md").is_file()
    assert (package / "egab_mount_manifest.json").is_file()
    assert not (package / "agent_brief.md").exists()
    assert not (package / "agent_brief_audit.md").exists()
    assert not (package / "policy_ir.json").exists()
    assert (quarantine / "agent_brief.md").is_file()
    assert (quarantine / "agent_brief_audit.md").is_file()
    assert (quarantine / "policy_ir.json").is_file()
    manifest = json.loads((package / "egab_mount_manifest.json").read_text(encoding="utf-8"))
    assert manifest["contract_version"] == "egab.downstream_artifact_package.v1"
    assert manifest["mode"] == "brief-only"
    assert manifest["mount_files"] == ["EGAB_AGENT_BRIEF.md"]
    assert manifest["source_consistency"]["status"] == "ok"


def test_materialize_verified_policy_rejects_unreviewed_policy(tmp_path: Path) -> None:
    source = tmp_path / "source"
    package = tmp_path / "package"
    write_source_task(source)
    policy_path = source / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["review_status"] = {
        "contract_version": "egab.review_status.v1",
        "review_bridge_required": True,
        "status": "missing_review",
        "verified_policy_ready": False,
        "sources": [],
    }
    policy_path.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    completed = run_cli(
        "materialize-downstream-package",
        str(package),
        "--source-task-root",
        str(source),
        "--mode",
        "verified-policy",
        "--overwrite-mounted-artifacts",
    )

    payload = json.loads(completed.stdout)
    assert completed.returncode == 1
    assert payload["status"] == "failed"
    assert any("requires a human/proxy review artifact" in error for error in payload["errors"])
