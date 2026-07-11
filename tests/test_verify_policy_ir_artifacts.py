#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.verify_policy_ir_artifacts import verify_task_root


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "verify_policy_ir_artifacts.py"
QUALITY_SCRIPT = SKILL_ROOT / "scripts" / "evaluate_agent_brief_quality.py"
CLI = SKILL_ROOT / "egab.py"


def write_valid_bundle(root: Path) -> None:
    (root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Machine-readable route policy: `policy_ir.json`.\n\n"
        "## Strong route plan\n\n"
        "### Primary route\n\n"
        "1. **Attention / KV sharing** (`attention_kv`, score=91.0)\n"
        "   - Evidence IDs: E_ATTENTION\n"
        "   - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n",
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
                "route_taxonomy": {
                    "mode": "lm_static_pack",
                    "lm_domain_pack_used": True,
                    "task_anchor_terms": ["benchmark"],
                    "route_families": {"attention_kv": "Attention / KV sharing"},
                },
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


def write_valid_v2_bundle(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    rules = {
        "candidate_rule": {
            "rule_id": "candidate-001",
            "instruction": "E001: Compare the bounded candidates.",
            "evidence_ids": ["E001"],
        },
        "ordered_guards": [
            {
                "rule_id": "guard-001",
                "check": "E001: Reject a candidate whose prerequisite is absent.",
                "on_fail": "reject_candidate",
                "evidence_ids": ["E001"],
            }
        ],
        "selection_rule": {
            "rule_id": "select-001",
            "instruction": "E001: Select among candidates that pass applicable guards.",
            "evidence_ids": ["E001"],
        },
        "incumbent_rule": {
            "rule_id": "retain-001",
            "instruction": "E001: Retain the incumbent without decisive evidence.",
            "evidence_ids": ["E001"],
        },
        "pivot_rule": {
            "rule_id": "pivot-001",
            "instruction": "E001: Pivot only after a declared trigger.",
            "evidence_ids": ["E001"],
        },
        "uncertainty_rule": {
            "rule_id": "uncertain-001",
            "instruction": "E001: Retain, abstain, or declare an exception under uncertainty.",
            "evidence_ids": ["E001"],
        },
    }
    ordered = [
        ("Candidate", rules["candidate_rule"]),
        ("Guard", rules["ordered_guards"][0]),
        ("Selection", rules["selection_rule"]),
        ("Incumbent", rules["incumbent_rule"]),
        ("Pivot", rules["pivot_rule"]),
        ("Uncertainty", rules["uncertainty_rule"]),
    ]
    protocol_lines = []
    for label, rule in ordered:
        text = rule.get("instruction") or rule["check"]
        protocol_lines.append(f"- **{label} `{rule['rule_id']}`:** {text}")
        protocol_lines.append("  - Evidence IDs: E001")
    (root / "agent_brief.md").write_text(
        "# Agent Brief\n\n"
        "Machine-readable route policy: `policy_ir.json`.\n\n"
        "## Decision Protocol\n\n"
        + "\n".join(protocol_lines)
        + "\n\n## Task objective\n\n- Choose a bounded route.\n\n"
        "## Preferred route\n\n- `route-a`: bounded candidate.\n  - Evidence IDs: E001\n",
        encoding="utf-8",
    )
    (root / "evidence_registry.json").write_text(
        json.dumps([{"evidence_id": "E001", "title": "route evidence"}], indent=2) + "\n",
        encoding="utf-8",
    )
    (root / "policy_ir.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.policy_ir.v2",
                "task": "Choose a bounded route.",
                "evidence_cards": [{"evidence_id": "E001"}],
                "route_clusters": [
                    {
                        "route_id": "route-a",
                        "family": "reviewed_route",
                        "supporting_evidence_ids": ["E001"],
                    }
                ],
                "review_actions": {},
                "route_taxonomy": {
                    "mode": "dynamic_task_derived",
                    "lm_domain_pack_used": False,
                    "route_families": {"reviewed_route": "Reviewed route"},
                },
                "pivot_rules": ["E001: Pivot only after a declared trigger."],
                "avoid_list": ["E001: Reject a candidate whose prerequisite is absent."],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False, "reason": ""},
                "decision_protocol": rules,
                "generated_artifacts": {"agent_brief": "agent_brief.md"},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return root


def test_verify_policy_ir_artifacts_accepts_valid_v2_bundle(tmp_path: Path) -> None:
    report = verify_task_root(write_valid_v2_bundle(tmp_path))

    assert report["status"] == "ok"
    assert report["contract_version"] == "egab.policy_ir.v2"


def test_v2_verifier_rejects_duplicate_rule_ids(tmp_path: Path) -> None:
    root = write_valid_v2_bundle(tmp_path)
    policy_path = root / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["decision_protocol"]["pivot_rule"]["rule_id"] = "select-001"
    policy_path.write_text(json.dumps(policy), encoding="utf-8")

    report = verify_task_root(root)

    assert report["status"] == "failed"
    assert "duplicate rule ID: select-001" in report["errors"]


def test_v2_verifier_requires_each_protocol_rule_exactly_once(tmp_path: Path) -> None:
    root = write_valid_v2_bundle(tmp_path)
    brief_path = root / "agent_brief.md"
    brief_path.write_text(
        brief_path.read_text(encoding="utf-8")
        + "\n- Pivot `pivot-001`: E001: Pivot only after a declared trigger.\n",
        encoding="utf-8",
    )

    report = verify_task_root(root)

    assert report["status"] == "failed"
    assert "protocol rule pivot-001 must appear exactly once in agent_brief.md" in report["errors"]
    assert "protocol instruction pivot-001 must appear exactly once in agent_brief.md" in report["errors"]


def test_v2_verifier_rejects_protocol_leakage(tmp_path: Path) -> None:
    root = write_valid_v2_bundle(tmp_path)
    policy_path = root / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["decision_protocol"]["selection_rule"]["instruction"] = (
        "E001: Select using the private metric calibration outcome."
    )
    policy_path.write_text(json.dumps(policy), encoding="utf-8")

    report = verify_task_root(root)

    assert report["status"] == "failed"
    assert "decision_protocol contains private or calibration leakage" in report["errors"]


def write_arm_manifests(root: Path, free_text_fingerprint: str, verified_fingerprint: str) -> None:
    free_text = root / "arm_artifacts" / "FREE_TEXT_BRIEF"
    verified = root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF"
    free_text.mkdir(parents=True, exist_ok=True)
    verified.mkdir(parents=True, exist_ok=True)
    (free_text / "mount_manifest.json").write_text(
        json.dumps(
            {
                "arm": "FREE_TEXT_BRIEF",
                "mount_files": ["free_text_brief.md"],
                "policy_ir_mounted": False,
                "verified_policy_mounted": False,
                "evidence_content_rule": "Same retained evidence content as verified arm, with route-policy structure removed.",
                "evidence_fingerprint": free_text_fingerprint,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (verified / "mount_manifest.json").write_text(
        json.dumps(
            {
                "arm": "VERIFIED_POLICY_BRIEF",
                "mount_files": ["agent_brief.md", "policy_ir.json"],
                "policy_ir_mounted": True,
                "verified_policy_mounted": True,
                "evidence_content_rule": "Same retained evidence content as verified arm, with route-policy structure removed.",
                "evidence_fingerprint": verified_fingerprint,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def write_no_brief_declaration(root: Path) -> Path:
    no_brief = root / "arm_artifacts" / "NO_BRIEF"
    no_brief.mkdir(parents=True, exist_ok=True)
    (no_brief / "empty_artifact_declaration.json").write_text(
        json.dumps(
            {
                "arm": "NO_BRIEF",
                "mount_allowed": False,
                "forbidden_artifacts": [
                    "memo_for_review.md",
                    "reviewed_memo_v2.md",
                    "agent_brief.md",
                    "policy_ir.json",
                    "evidence_registry.json",
                ],
                "purpose": "Declare that no EGAB artifact may be exposed to the downstream agent.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return no_brief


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
        assert result["route_taxonomy_status"] == "ok"
        assert result["route_taxonomy"]["mode"] == "lm_static_pack"
        assert result["route_taxonomy"]["lm_domain_pack_used"] is True
        assert result["route_taxonomy"]["explicit_non_lm_task"] is False
        assert result["route_taxonomy"]["route_families"] == ["attention_kv"]


def test_verify_policy_ir_artifacts_rejects_contaminated_no_brief_arm() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        no_brief = write_no_brief_declaration(root)
        (no_brief / "agent_brief.md").write_text("contaminating brief", encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["no_brief_isolation_status"] == "failed"
        assert result["no_brief_isolation"]["contaminating_artifacts"] == ["agent_brief.md"]
        assert any("NO_BRIEF" in error and "agent_brief.md" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_accepts_matching_arm_evidence_fingerprints() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)

        generated = subprocess.run(
            [sys.executable, str(CLI), "arm-artifacts", str(root), "--overwrite"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["evidence_pool_status"] == "ok"
        assert result["evidence_pool"]["free_text_arm"] == "FREE_TEXT_BRIEF"
        assert result["evidence_pool"]["verified_policy_arm"] == "VERIFIED_POLICY_BRIEF"
        assert result["evidence_pool"]["fingerprints_match"] is True
        assert result["arm_manifest_schema_status"] == "ok"
        assert result["arm_manifest_schema"]["present"] is True
        assert result["arm_manifest_schema"]["bundle_hashes"]["FREE_TEXT_BRIEF"].startswith("sha256:")
        assert result["arm_manifest_schema"]["bundle_hashes"]["NO_BRIEF"] == "NO_ARTIFACTS"


def test_verify_policy_ir_artifacts_rejects_mismatched_arm_evidence_fingerprints() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        write_arm_manifests(root, "free-text-fingerprint", "verified-policy-fingerprint")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["evidence_pool_status"] == "failed"
        assert result["evidence_pool"]["fingerprints_match"] is False
        assert any("evidence fingerprint" in error.lower() for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_mismatched_arm_token_counts() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [sys.executable, str(CLI), "arm-artifacts", str(root), "--overwrite"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr
        manifest_path = root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["token_count"] = 1
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["evidence_pool_status"] == "failed"
        assert any("token counts differ" in error.lower() for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_malformed_free_text_mount_manifest() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [sys.executable, str(CLI), "arm-artifacts", str(root), "--overwrite"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr
        manifest_path = root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["policy_ir_mounted"] = True
        manifest["mount_files"].append("policy_ir.json")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["arm_manifest_schema_status"] == "failed"
        assert any("FREE_TEXT_BRIEF" in error and "policy_ir" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_malformed_verified_policy_mount_manifest() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [sys.executable, str(CLI), "arm-artifacts", str(root), "--overwrite"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr
        manifest_path = root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["verified_policy_mounted"] = False
        manifest["mount_files"] = ["agent_brief.md"]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["arm_manifest_schema_status"] == "failed"
        assert any("VERIFIED_POLICY_BRIEF" in error and "policy_ir.json" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_accepts_optional_diagnostic_arms() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [
                sys.executable,
                str(CLI),
                "arm-artifacts",
                str(root),
                "--overwrite",
                "--diagnostic-arms",
                "IRRELEVANT_BRIEF,SEARCH_ONLY",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["diagnostic_arm_status"] == "ok"
        assert result["diagnostic_arms"]["present"] is True
        assert result["diagnostic_arms"]["arms"] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]


def test_verify_policy_ir_artifacts_rejects_search_only_policy_leakage() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [
                sys.executable,
                str(CLI),
                "arm-artifacts",
                str(root),
                "--overwrite",
                "--diagnostic-arms",
                "SEARCH_ONLY",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr
        manifest_path = root / "arm_artifacts" / "SEARCH_ONLY" / "mount_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["policy_ir_mounted"] = True
        manifest["mount_files"].append("policy_ir.json")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["diagnostic_arm_status"] == "failed"
        assert any("SEARCH_ONLY" in error and "policy_ir" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_missing_manifest_bundle_hash() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        generated = subprocess.run(
            [sys.executable, str(CLI), "arm-artifacts", str(root), "--overwrite"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert generated.returncode == 0, generated.stderr
        manifest_path = root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest.pop("artifact_bundle_hash")
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        completed = subprocess.run(
            ["python3", str(SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["arm_manifest_schema_status"] == "failed"
        assert any("artifact_bundle_hash" in error for error in result["errors"])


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


def test_verify_policy_ir_artifacts_rejects_wrong_generated_brief_path() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        payload = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        payload["generated_artifacts"]["agent_brief"] = "stale_agent_brief.md"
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
        assert any("generated_artifacts.agent_brief" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_abstention_with_strong_route_brief() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        payload = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        payload["route_clusters"] = []
        payload["abstention"] = {"no_strong_route_available": True, "reason": "no executable evidence"}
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
        assert any("abstains" in error and "Strong route plan" in error for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_current_ablation_feedback_leakage() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        payload = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        payload["local_feedback"] = {
            "present": True,
            "leakage_safe": False,
            "summary": "Current ablation treatment underperforms matched control seed60.",
        }
        (root / "policy_ir.json").write_text(json.dumps(payload), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Strong route plan\n\n"
            "### Primary route\n\n"
            "Evidence IDs: E_ATTENTION\n\n"
            "Current ablation treatment underperforms matched control seed60, so prioritize the control route.\n",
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
        assert any("current ablation" in error.lower() for error in result["errors"])


def test_verify_policy_ir_artifacts_rejects_lm_route_pack_for_non_lm_task() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "task_context.json").write_text(
            json.dumps(
                {
                    "task_objective": "Improve protein binding affinity regression.",
                    "benchmark": "protein binding scaffold split",
                    "metric": "Spearman correlation, higher is better",
                    "task_regime": "non-LM supervised regression",
                    "allowed_edits": ["featurizer", "model head", "optimizer"],
                    "forbidden_edits": ["labels", "evaluator", "split", "budget"],
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        payload = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        payload["task"] = "Improve protein binding affinity regression."
        payload["task_context"] = json.loads((root / "task_context.json").read_text(encoding="utf-8"))
        payload["route_taxonomy"] = {
            "mode": "lm_static_pack",
            "lm_domain_pack_used": True,
            "task_anchor_terms": ["protein", "binding", "affinity", "spearman"],
            "route_families": {"attention_kv": "Attention / KV sharing"},
        }
        payload["coverage"] = {
            "taxonomy_mode": "lm_static_pack",
            "lm_domain_pack_used": True,
            "route_families": {"attention_kv": "Attention / KV sharing"},
        }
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
        assert any("route taxonomy" in error.lower() and "non-lm" in error.lower() for error in result["errors"])


def test_evaluate_agent_brief_quality_scores_executable_verified_brief() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 0, completed.stderr
        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["score"] == 1.0
        assert result["passed"] is True
        assert result["missing_checks"] == []
        assert result["first_route_contract_complete"] is True
        first_route_contract = result["first_route_contract"]
        assert first_route_contract["complete"] is True
        assert first_route_contract["source"] == "first_route_item"
        assert first_route_contract["required_evidence_ids"] == ["E_ATTENTION"]
        assert first_route_contract["evidence_ids"] == ["E_ATTENTION"]
        assert first_route_contract["missing_checks"] == []
        assert first_route_contract["mandatory_missing_checks"] == []
        assert first_route_contract["checks"]["actionable_route_step"] is True
        assert first_route_contract["checks"]["route_scope_guard"] is True


def test_evaluate_agent_brief_quality_rejects_vague_unexecutable_brief() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\nTry to improve the model. This should beat the baseline.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root), "--pass-threshold", "0.85"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["passed"] is False
        assert "policy_reference" in result["missing_checks"]
        assert "evidence_traceability" in result["missing_checks"]
        assert "claim_boundary" in result["missing_checks"]
        assert "risk_controls" in result["missing_checks"]
        assert "round_policy" in result["missing_checks"]


def test_evaluate_agent_brief_quality_rejects_non_actionable_route_text() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Consider attention/KV sharing as background context.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "actionable_route_step" in result["missing_checks"]
        assert "actionable_route_step" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_action_inside_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Consider attention/KV sharing as background context.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Add logging and use a small reversible patch before pivoting if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "actionable_route_step" in result["missing_checks"]
        assert "actionable_route_step" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_action_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Attention/KV-sharing route is the preferred route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Start with a later fallback route only if the first route is invalid.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "actionable_route_step" in result["missing_checks"]
        assert "actionable_route_step" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_explicit_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "Start with an attention/KV-sharing route. Supporting evidence IDs: E_ATTENTION. "
            "Pivot rule: pivot if invalid. "
            "Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms. "
            "Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["first_route_contract_complete"] is False
        assert result["first_route_contract"]["complete"] is False
        assert result["first_route_contract"]["source"] == "route_section_fallback"
        assert "first_route_item_present" in result["missing_checks"]
        assert "first_route_item_present" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_route_section_evidence_link() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_evidence_link" in result["missing_checks"]
        assert "route_evidence_link" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_primary_route_evidence_ids_on_first_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["evidence_cards"] = [{"evidence_id": "E_PRIMARY"}, {"evidence_id": "E_OTHER"}]
        policy_ir["route_clusters"] = [
            {
                "rank": 1,
                "family": "primary_route",
                "label": "Primary route",
                "score": 95.0,
                "supporting_evidence_ids": ["E_PRIMARY"],
            },
            {
                "rank": 2,
                "family": "secondary_route",
                "label": "Secondary route",
                "score": 60.0,
                "supporting_evidence_ids": ["E_OTHER"],
            },
        ]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with the primary route.\n"
            "  - Supporting evidence IDs: E_OTHER\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_PRIMARY, E_OTHER\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["first_route_contract"]["required_evidence_ids"] == ["E_PRIMARY"]
        assert result["first_route_contract"]["evidence_ids"] == ["E_OTHER"]
        assert "route_evidence_link" in result["missing_checks"]
        assert "route_evidence_link" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_evidence_link_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_evidence_link" in result["missing_checks"]
        assert "route_evidence_link" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_allowed_edit_surface_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {"allowed_edits": ["model.py", "train.py"]}
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_edit_surface_link" in result["missing_checks"]
        assert "route_edit_surface_link" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_allowed_edit_surface_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {"allowed_edits": ["model.py"]}
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Allowed edit surface: model.py\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_edit_surface_link" in result["missing_checks"]
        assert "route_edit_surface_link" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_forbidden_edit_guard_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "allowed_edits": ["model.py"],
            "forbidden_edits": ["data", "evaluator"],
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Allowed edit surface: model.py\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_forbidden_surface_guard" in result["missing_checks"]
        assert "route_forbidden_surface_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_forbidden_edit_guard_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "forbidden_edits": ["data", "evaluator"],
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Do not edit: data, evaluator\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_forbidden_surface_guard" in result["missing_checks"]
        assert "route_forbidden_surface_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_budget_guard_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "budget": "5 rounds",
            "resource_limits": "single GPU",
            "allowed_edits": ["model.py"],
            "forbidden_edits": ["data"],
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Allowed edit surface: model.py\n"
            "  - Do not edit: data\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_budget_guard" in result["missing_checks"]
        assert "route_budget_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_budget_guard_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "budget": "5 rounds",
            "resource_limits": "single GPU",
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Budget/resource guard: 5 rounds; single GPU\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_budget_guard" in result["missing_checks"]
        assert "route_budget_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_pivot_rule_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_pivot_rule" in result["missing_checks"]
        assert "route_pivot_rule" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_pivot_rule_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Pivot rule: pivot if invalid\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_pivot_rule" in result["missing_checks"]
        assert "route_pivot_rule" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_policy_pivot_rule_anchor_on_first_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["pivot_rules"] = ["pivot when validation loss diverges or accuracy regresses"]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["first_route_contract"]["required_pivot_rules"] == [
            "pivot when validation loss diverges or accuracy regresses"
        ]
        assert "route_pivot_rule" in result["missing_checks"]
        assert "route_pivot_rule" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_metric_guard_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "metric": "validation loss, lower is better",
            "success_rule": "lower validation loss under comparable run",
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_metric_guard" in result["missing_checks"]
        assert "route_metric_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_metric_guard_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "metric": "validation loss, lower is better",
            "success_rule": "lower validation loss under comparable run",
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Metric/success guard: validation loss, lower is better; lower validation loss under comparable run\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_metric_guard" in result["missing_checks"]
        assert "route_metric_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_context_fit_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "benchmark": "NanoGPT validation benchmark",
            "task_regime": "fixed-budget language modeling",
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_context_fit" in result["missing_checks"]
        assert "route_context_fit" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_context_fit_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["task_context"] = {
            "benchmark": "NanoGPT validation benchmark",
            "task_regime": "fixed-budget language modeling",
        }
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Context fit: NanoGPT validation benchmark; fixed-budget language modeling\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_context_fit" in result["missing_checks"]
        assert "route_context_fit" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_route_risk_control_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["known_failure_modes"] = ["OOM risk when widening attention."]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid because widening can cause OOM.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_risk_control" in result["missing_checks"]
        assert "route_risk_control" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_risk_control_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["known_failure_modes"] = ["OOM risk when widening attention."]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Risk control: use a small reversible patch because widening can cause OOM.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- OOM risk when widening attention.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_risk_control" in result["missing_checks"]
        assert "route_risk_control" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_rejects_generic_route_risk_control() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["known_failure_modes"] = ["OOM risk when widening attention."]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir, ensure_ascii=False, indent=2), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Risk control: use caution and keep changes reversible.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- OOM risk when widening attention.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_risk_control" in result["missing_checks"]
        assert "route_risk_control" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_route_claim_boundary_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_claim_boundary" in result["missing_checks"]
        assert "route_claim_boundary" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_claim_boundary_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_claim_boundary" in result["missing_checks"]
        assert "route_claim_boundary" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_policy_claim_boundary_anchor_on_first_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy_ir = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy_ir["claim_boundaries"] = ["Endpoint claims require matched seeds and confidence intervals."]
        (root / "policy_ir.json").write_text(json.dumps(policy_ir), encoding="utf-8")
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Endpoint claims require matched seeds and confidence intervals.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert result["first_route_contract"]["required_claim_boundaries"] == [
            "Endpoint claims require matched seeds and confidence intervals."
        ]
        assert "route_claim_boundary" in result["missing_checks"]
        assert "route_claim_boundary" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_scope_guard_in_route_section() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_scope_guard" in result["missing_checks"]
        assert "route_scope_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_rejects_scope_guard_without_no_combine_clause() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism.\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_scope_guard" in result["missing_checks"]
        assert "route_scope_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_rejects_scope_guard_without_single_mechanism_clause() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Scope guard: Do not combine unrelated mechanisms in the first candidate.\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_scope_guard" in result["missing_checks"]
        assert "route_scope_guard" in result["mandatory_missing_checks"]


def test_evaluate_agent_brief_quality_requires_scope_guard_on_first_route_item() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n"
            "- Use a later fallback only if the first route is invalid.\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 1
        result = json.loads(completed.stdout)
        assert result["status"] == "failed"
        assert "route_scope_guard" in result["missing_checks"]
        assert "route_scope_guard" in result["mandatory_missing_checks"]


def test_cli_brief_quality_forwards_to_quality_script() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(CLI), "brief-quality", str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 0, completed.stderr
        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["passed"] is True
        assert result["brief_evidence_ids"] == ["E_ATTENTION"]


def test_evaluate_agent_brief_quality_does_not_treat_egab_as_evidence_id() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        (root / "agent_brief.md").write_text(
            "# Agent Brief\n\n"
            "EGAB compiled this brief.\n\n"
            "Machine-readable route policy: `policy_ir.json`.\n\n"
            "## Task objective\n\n"
            "- Improve a benchmark under equal budget.\n\n"
            "## Preferred route\n\n"
            "- Start with an attention/KV-sharing route.\n"
            "  - Supporting evidence IDs: E_ATTENTION\n"
            "  - Pivot rule: pivot if invalid\n"
            "  - Scope guard: Use the smallest reversible patch that tests one mechanism; do not combine unrelated mechanisms.\n"
            "  - Claim boundary: Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Evidence-to-context fit\n\n"
            "- Evidence IDs: E_ATTENTION\n\n"
            "## Known failure modes and risk controls\n\n"
            "- Use a small reversible patch and pivot if invalid.\n\n"
            "## Claim restrictions\n\n"
            "- Evidence supports route priority only, not endpoint superiority.\n\n"
            "## Round policy\n\n"
            "- If the route fails, diagnose and pivot under the same budget.\n",
            encoding="utf-8",
        )

        completed = subprocess.run(
            ["python3", str(QUALITY_SCRIPT), str(root)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        assert completed.returncode == 0, completed.stderr
        result = json.loads(completed.stdout)
        assert result["brief_evidence_ids"] == ["E_ATTENTION"]
