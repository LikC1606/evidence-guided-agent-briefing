#!/usr/bin/env python3
"""Run the EGAB pre-downstream gate: retrieval quality, memo compile, policy verification, and brief quality."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
PIPELINE_VERSION = "egab.pipeline_gate.v1"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--overwrite", action="store_true", help="Allow recompiling agent_brief.md and policy_ir.json.")
    parser.add_argument("--output", type=Path, help="Optional report path; defaults to task_root/pipeline_gate_report.json.")
    parser.add_argument(
        "--diagnostic-arms",
        default="",
        help="Optional comma-separated diagnostic arms to pass to arm-artifacts, e.g. IRRELEVANT_BRIEF,SEARCH_ONLY.",
    )
    return parser.parse_args(argv)


def run_json_step(name: str, command: list[str]) -> dict[str, Any]:
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        payload = {"status": "failed", "stdout": result.stdout[-4000:], "stderr": result.stderr[-4000:]}
    status = "ok" if result.returncode == 0 and payload.get("status") == "ok" else "failed"
    return {
        "name": name,
        "status": status,
        "returncode": result.returncode,
        "command": command,
        "payload": payload,
        "stderr": result.stderr[-4000:] if result.stderr else "",
    }


def run_compile_step(task_root: Path, overwrite: bool) -> dict[str, Any]:
    command = [sys.executable, str(ROOT / "scripts" / "compile_reviewed_memo_to_brief.py"), str(task_root)]
    if overwrite:
        command.append("--overwrite")
    result = subprocess.run(command, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return {
        "name": "compile_reviewed_memo",
        "status": "ok" if result.returncode == 0 else "failed",
        "returncode": result.returncode,
        "command": command,
        "payload": {
            "status": "ok" if result.returncode == 0 else "failed",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "agent_brief": str((task_root / "agent_brief.md").resolve()),
            "policy_ir": str((task_root / "policy_ir.json").resolve()),
        },
        "stderr": result.stderr[-4000:] if result.stderr else "",
    }


def parse_diagnostic_arms(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def run_arm_artifacts_step(task_root: Path, overwrite: bool, diagnostic_arms: list[str]) -> dict[str, Any]:
    command = [sys.executable, str(ROOT / "scripts" / "generate_arm_artifacts.py"), str(task_root)]
    if overwrite:
        command.append("--overwrite")
    if diagnostic_arms:
        command.extend(["--diagnostic-arms", ",".join(diagnostic_arms)])
    return run_json_step("arm_artifacts", command)


def write_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def markdown_path_for(json_path: Path) -> Path:
    return json_path.with_suffix(".md")


def step_score(step: dict[str, Any]) -> str:
    payload = step.get("payload") if isinstance(step.get("payload"), dict) else {}
    score = payload.get("score")
    if isinstance(score, (int, float)):
        return f"{score:.3f}"
    return ""


def step_missing(step: dict[str, Any]) -> str:
    payload = step.get("payload") if isinstance(step.get("payload"), dict) else {}
    missing = payload.get("missing_checks")
    if isinstance(missing, list):
        return ", ".join(str(item) for item in missing)
    errors = payload.get("errors")
    if isinstance(errors, list):
        return ", ".join(str(item) for item in errors)
    stderr = str(step.get("stderr") or "").strip()
    return stderr.replace("\n", " ")[:240]


def verify_payload(payload: dict[str, Any]) -> dict[str, Any]:
    for step in payload.get("steps", []):
        if not isinstance(step, dict) or step.get("name") != "verify_policy_ir":
            continue
        step_payload = step.get("payload")
        return step_payload if isinstance(step_payload, dict) else {}
    return {}


def verify_taxonomy_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = verify_payload(payload)
    taxonomy = step_payload.get("route_taxonomy")
    if isinstance(taxonomy, dict):
        return taxonomy
    return {}


def verify_evidence_pool_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = verify_payload(payload)
    evidence_pool = step_payload.get("evidence_pool")
    if isinstance(evidence_pool, dict):
        return evidence_pool
    return {}


def verify_no_brief_isolation_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = verify_payload(payload)
    isolation = step_payload.get("no_brief_isolation")
    if isinstance(isolation, dict):
        return isolation
    return {}


def verify_arm_manifest_schema_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = verify_payload(payload)
    schema = step_payload.get("arm_manifest_schema")
    if isinstance(schema, dict):
        return schema
    return {}


def verify_diagnostic_arm_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = verify_payload(payload)
    diagnostic_arms = step_payload.get("diagnostic_arms")
    if isinstance(diagnostic_arms, dict):
        return diagnostic_arms
    return {}


def brief_quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    for step in payload.get("steps", []):
        if not isinstance(step, dict) or step.get("name") != "brief_quality":
            continue
        step_payload = step.get("payload")
        return step_payload if isinstance(step_payload, dict) else {}
    return {}


def profile_quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    for step in payload.get("steps", []):
        if not isinstance(step, dict) or step.get("name") != "profile_quality":
            continue
        step_payload = step.get("payload")
        return step_payload if isinstance(step_payload, dict) else {}
    return {}


def profile_binding_quality_payload(payload: dict[str, Any]) -> dict[str, Any]:
    profile_payload = profile_quality_payload(payload)
    binding_quality = profile_payload.get("route_evidence_mechanism_binding_quality")
    return binding_quality if isinstance(binding_quality, dict) else {}


def brief_first_route_contract_payload(payload: dict[str, Any]) -> dict[str, Any]:
    step_payload = brief_quality_payload(payload)
    contract = step_payload.get("first_route_contract")
    if isinstance(contract, dict):
        return contract
    return {}


def render_bool(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value or "unknown")


def render_list(value: Any) -> str:
    if isinstance(value, list) and value:
        return ", ".join(str(item) for item in value)
    return "<none>"


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Pipeline Gate Report",
        "",
        f"- Status: `{payload['status']}`",
        f"- Passed: `{payload['passed']}`",
        f"- Task root: `{payload['task_root']}`",
        f"- Checked at: `{payload['checked_at_utc']}`",
        "",
        "| Step | Status | Score | Missing checks / errors |",
        "|---|---|---:|---|",
    ]
    for step in payload["steps"]:
        lines.append(f"| {step['name']} | {step['status']} | {step_score(step)} | {step_missing(step)} |")
    taxonomy = verify_taxonomy_payload(payload)
    if taxonomy:
        step_payload = verify_payload(payload)
        families = taxonomy.get("route_families")
        family_text = ", ".join(str(item) for item in families) if isinstance(families, list) and families else "<none>"
        lines.extend(
            [
                "",
                "## Route Taxonomy Audit",
                "",
                f"- Status: `{step_payload.get('route_taxonomy_status', 'unknown')}`",
                f"- Mode: `{taxonomy.get('mode', 'unknown')}`",
                f"- LM domain pack used: `{render_bool(taxonomy.get('lm_domain_pack_used'))}`",
                f"- Explicit non-LM task: `{render_bool(taxonomy.get('explicit_non_lm_task'))}`",
                f"- Route families: `{family_text}`",
            ]
        )
    evidence_pool = verify_evidence_pool_payload(payload)
    if evidence_pool:
        step_payload = verify_payload(payload)
        lines.extend(
            [
                "",
                "## Evidence Pool Audit",
                "",
                f"- Status: `{step_payload.get('evidence_pool_status', 'unknown')}`",
                f"- Present: `{render_bool(evidence_pool.get('present'))}`",
                f"- Free-text arm: `{evidence_pool.get('free_text_arm', 'FREE_TEXT_BRIEF')}`",
                f"- Verified-policy arm: `{evidence_pool.get('verified_policy_arm', 'VERIFIED_POLICY_BRIEF')}`",
                f"- Fingerprints match: `{render_bool(evidence_pool.get('fingerprints_match'))}`",
            ]
        )
    isolation = verify_no_brief_isolation_payload(payload)
    if isolation:
        step_payload = verify_payload(payload)
        contaminating = isolation.get("contaminating_artifacts")
        contaminating_text = ", ".join(str(item) for item in contaminating) if isinstance(contaminating, list) and contaminating else "<none>"
        lines.extend(
            [
                "",
                "## No-Brief Isolation Audit",
                "",
                f"- Status: `{step_payload.get('no_brief_isolation_status', 'unknown')}`",
                f"- Present: `{render_bool(isolation.get('present'))}`",
                f"- Mount allowed: `{render_bool(isolation.get('mount_allowed'))}`",
                f"- Contaminating artifacts: `{contaminating_text}`",
            ]
        )
    manifest_schema = verify_arm_manifest_schema_payload(payload)
    if manifest_schema:
        step_payload = verify_payload(payload)
        manifest_names = manifest_schema.get("manifests")
        if isinstance(manifest_names, dict) and manifest_names:
            manifest_text = ", ".join(sorted(str(name) for name in manifest_names))
        else:
            manifest_text = "<none>"
        lines.extend(
            [
                "",
                "## Arm Manifest Schema Audit",
                "",
                f"- Status: `{step_payload.get('arm_manifest_schema_status', 'unknown')}`",
                f"- Present: `{render_bool(manifest_schema.get('present'))}`",
                f"- Manifests: `{manifest_text}`",
            ]
        )
    first_route_contract = brief_first_route_contract_payload(payload)
    if first_route_contract:
        lines.extend(
            [
                "",
                "## First Route Contract Audit",
                "",
                f"- Complete: `{render_bool(first_route_contract.get('complete'))}`",
                f"- Source: `{first_route_contract.get('source', 'unknown')}`",
                f"- Required evidence IDs: `{render_list(first_route_contract.get('required_evidence_ids'))}`",
                f"- Required pivot rules: `{render_list(first_route_contract.get('required_pivot_rules'))}`",
                f"- Required claim boundaries: `{render_list(first_route_contract.get('required_claim_boundaries'))}`",
                f"- Evidence IDs: `{render_list(first_route_contract.get('evidence_ids'))}`",
                f"- Missing checks: `{render_list(first_route_contract.get('missing_checks'))}`",
                f"- Mandatory missing checks: `{render_list(first_route_contract.get('mandatory_missing_checks'))}`",
            ]
        )
    profile_payload = profile_quality_payload(payload)
    if profile_payload:
        summary = profile_payload.get("profile_summary")
        summary = summary if isinstance(summary, dict) else {}
        lines.extend(
            [
                "",
                "## Task Profile Audit",
                "",
                f"- Status: `{profile_payload.get('status', 'unknown')}`",
                f"- Score: `{profile_payload.get('score', 'unknown')}`",
                f"- Execution mode: `{summary.get('execution_mode', 'unknown')}`",
                f"- Domain pack: `{summary.get('domain_pack', 'unknown')}`",
                f"- Repair status: `{profile_payload.get('repair_status', 'unknown')}`",
                f"- Missing checks: `{render_list(profile_payload.get('missing_checks'))}`",
                f"- Mandatory missing checks: `{render_list(profile_payload.get('mandatory_missing_checks'))}`",
            ]
        )
    binding_quality = profile_binding_quality_payload(payload)
    if binding_quality:
        routes = binding_quality.get("routes")
        routes = routes if isinstance(routes, list) else []
        weak_routes = [
            row for row in routes
            if isinstance(row, dict) and str(row.get("status") or "") != "ok"
        ]
        weak_text = ", ".join(
            f"{row.get('route_id', 'unknown')}:{row.get('status', 'unknown')}"
            for row in weak_routes[:5]
        ) or "<none>"
        lines.extend(
            [
                "",
                "## Route-Evidence Binding Quality",
                "",
                f"- Status: `{binding_quality.get('status', 'unknown')}`",
                f"- Score: `{binding_quality.get('score', 'unknown')}`",
                f"- Routes: `{binding_quality.get('route_count', 'unknown')}`",
                f"- OK routes: `{binding_quality.get('ok_route_count', 'unknown')}`",
                f"- Weak routes: `{binding_quality.get('weak_route_count', 'unknown')}`",
                f"- Failed routes: `{binding_quality.get('failed_route_count', 'unknown')}`",
                f"- Non-ok route summary: `{weak_text}`",
            ]
        )
    diagnostic_arms = verify_diagnostic_arm_payload(payload)
    requested_diagnostic_arms = payload.get("diagnostic_arms")
    if diagnostic_arms or requested_diagnostic_arms:
        step_payload = verify_payload(payload)
        arm_names = diagnostic_arms.get("arms")
        if isinstance(arm_names, list) and arm_names:
            arm_text = ", ".join(str(item) for item in arm_names)
        elif isinstance(requested_diagnostic_arms, list) and requested_diagnostic_arms:
            arm_text = ", ".join(str(item) for item in requested_diagnostic_arms)
        else:
            arm_text = "<none>"
        lines.extend(
            [
                "",
                "## Diagnostic Arm Audit",
                "",
                f"- Status: `{step_payload.get('diagnostic_arm_status', 'unknown')}`",
                f"- Diagnostic arms requested: `{arm_text}`",
            ]
        )
    lines.extend(
        [
            "",
            "## Interpretation",
            "",
            "- `ok` means the task root is ready for downstream execution under the current EGAB gates.",
            "- `failed` means downstream experiments should not start until the listed missing checks are repaired.",
        ]
    )
    return "\n".join(lines) + "\n"


def write_markdown_report(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown(payload), encoding="utf-8")


def policy_has_task_profile_gate(task_root: Path) -> bool:
    policy_path = task_root / "policy_ir.json"
    if not (task_root / "task_profile.json").is_file() or not (task_root / "task_context_repair.json").is_file() or not policy_path.is_file():
        return False
    try:
        policy_ir = json.loads(policy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return False
    return isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_profile"), dict) and isinstance(policy_ir.get("task_context_repair"), dict)


def run_pipeline(task_root: Path, overwrite: bool, output: Path | None, diagnostic_arms: list[str] | None = None) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    diagnostic_arms = diagnostic_arms or []
    steps: list[dict[str, Any]] = []

    retrieval = run_json_step(
        "retrieval_quality",
        [sys.executable, str(ROOT / "scripts" / "evaluate_retrieval_quality_gate.py"), str(task_root)],
    )
    steps.append(retrieval)
    if retrieval["status"] == "ok":
        compile_step = run_compile_step(task_root, overwrite)
        steps.append(compile_step)
    if steps[-1]["status"] == "ok" and policy_has_task_profile_gate(task_root):
        profile = run_json_step("profile_quality", [sys.executable, str(ROOT / "scripts" / "evaluate_task_profile_quality.py"), str(task_root)])
        steps.append(profile)
    if steps[-1]["status"] == "ok" and steps[-1]["name"] in {"compile_reviewed_memo", "profile_quality"}:
        arm_artifacts = run_arm_artifacts_step(task_root, overwrite, diagnostic_arms)
        steps.append(arm_artifacts)
    if steps[-1]["status"] == "ok" and steps[-1]["name"] == "arm_artifacts":
        verify = run_json_step("verify_policy_ir", [sys.executable, str(ROOT / "scripts" / "verify_policy_ir_artifacts.py"), str(task_root)])
        steps.append(verify)
    if steps[-1]["status"] == "ok" and steps[-1]["name"] == "verify_policy_ir":
        brief = run_json_step("brief_quality", [sys.executable, str(ROOT / "scripts" / "evaluate_agent_brief_quality.py"), str(task_root)])
        steps.append(brief)

    expected_steps = [
        "retrieval_quality",
        "compile_reviewed_memo",
    ]
    if any(step["name"] == "profile_quality" for step in steps):
        expected_steps.append("profile_quality")
    expected_steps.extend(["arm_artifacts", "verify_policy_ir", "brief_quality"])
    passed = all(step["status"] == "ok" for step in steps) and [step["name"] for step in steps] == expected_steps
    report_path = output.expanduser().resolve() if output else task_root / "pipeline_gate_report.json"
    report_md_path = markdown_path_for(report_path)
    payload = {
        "contract_version": PIPELINE_VERSION,
        "status": "ok" if passed else "failed",
        "passed": passed,
        "checked_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "task_root": str(task_root),
        "diagnostic_arms": diagnostic_arms,
        "steps": steps,
        "report_path": str(report_path.resolve()),
        "report_md_path": str(report_md_path.resolve()),
    }
    write_report(report_path, payload)
    write_markdown_report(report_md_path, payload)
    return payload


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = run_pipeline(args.task_root, args.overwrite, args.output, parse_diagnostic_arms(args.diagnostic_arms))
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
