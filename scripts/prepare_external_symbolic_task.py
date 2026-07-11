#!/usr/bin/env python3
"""Prepare a frozen symbolic task with isolated canonical EGAB arms."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_external_symbolic_suite import build_suites
from scripts.external_symbolic_catalog import CATALOG_VERSION
from scripts.generate_arm_artifacts import generate_arm_artifacts
from scripts.route_action_constraints import validate_route_action_policy
from scripts.symbolic_route_action import SYMBOLIC_TAG_ADAPTER_ID
from scripts.symbolic_strategy_contract import fallback_strategy
from scripts.verify_policy_ir_artifacts import verify_task_root


ROOT = Path(__file__).resolve().parents[1]
REQUIRED_POLICY_FILES = [
    "evidence_registry.json",
    "reviewed_memo_v2.md",
    "policy_ir.json",
    "agent_brief.md",
]
OPTIONAL_POLICY_FILES = ["rejected_sources.json"]
FROZEN_SCRIPTS = [
    "external_symbolic_executor.py",
    "external_symbolic_scorer.py",
    "build_symbolic_public_feedback.py",
    "symbolic_feature_library.py",
    "symbolic_strategy_contract.py",
]
FROZEN_SCHEMAS = ["symbolic_strategy.schema.json", "symbolic_metrics.schema.json"]
V2_FROZEN_SCHEMAS = ["policy_ir.v2.schema.json", "decision_trace.schema.json"]
V3_FROZEN_SCRIPTS = ["action_binding.py", "symbolic_action_binding.py"]
V3_FROZEN_SCHEMAS = ["policy_ir.v2.schema.json", "decision_trace.v2.schema.json"]
V4_FROZEN_SCRIPTS = [
    "action_binding.py",
    "route_action_constraints.py",
    "symbolic_action_binding.py",
    "symbolic_route_action.py",
]
V4_FROZEN_SCHEMAS = ["policy_ir.v3.schema.json", "decision_trace.v2.schema.json"]


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _validate_production_audit(
    catalog: dict[str, Any], selection_audit: Path | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    if selection_audit is None or not selection_audit.is_file():
        raise ValueError("production task requires a passed selection audit")
    audit = _load_json(selection_audit)
    gates = audit.get("gates")
    if (
        audit.get("contract_version") != "egab.external_symbolic_selection_audit.v1"
        or audit.get("status") != "passed"
        or not isinstance(gates, dict)
        or not gates
        or not all(value is True for value in gates.values())
    ):
        raise ValueError("production task requires a passed selection audit with all gates true")
    source_commit = catalog.get("source_repository", {}).get("commit")
    if audit.get("source_commit") != source_commit:
        raise ValueError("passed selection audit source commit does not match catalog")
    catalog_ids = sorted(row["problem_id"] for row in catalog.get("problems", []))
    if sorted(audit.get("selected_problem_ids", [])) != catalog_ids:
        raise ValueError("passed selection audit problem identities do not match catalog")
    provenance = {
        "contract_version": "egab.symbolic_benchmark_provenance.v1",
        "catalog_version": catalog.get("catalog_version"),
        "catalog_sha256": "",
        "selection_audit_sha256": _sha256_file(selection_audit),
        "selection_status": audit["status"],
        "source_commit": source_commit,
        "development_count": sum(row.get("split") == "development" for row in catalog["problems"]),
        "evaluation_count": sum(row.get("split") == "evaluation" for row in catalog["problems"]),
        "suite_aliases": {"pilot": "development", "paper": "evaluation"},
    }
    return audit, provenance


def _formula_ids(manifest_path: Path) -> list[str]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return [str(row["formula_id"]) for row in manifest["problems"]]


def _write_frozen_hashes(task_root: Path) -> Path:
    output = task_root / "frozen_artifact_hashes.csv"
    files = sorted(path for path in task_root.rglob("*") if path.is_file() and path != output)
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "sha256"], lineterminator="\n")
        writer.writeheader()
        for path in files:
            writer.writerow({"path": path.relative_to(task_root).as_posix(), "sha256": _sha256_file(path)})
    return output


def _copy_policy_source(
    policy_source: Path,
    task_root: Path,
    *,
    action_binding: bool,
    route_action_policy: bool,
) -> None:
    for name in REQUIRED_POLICY_FILES:
        source = policy_source / name
        if not source.is_file():
            raise FileNotFoundError(f"required policy source artifact is missing: {name}")
    copied: list[dict[str, str]] = []
    for name in [*REQUIRED_POLICY_FILES, *OPTIONAL_POLICY_FILES]:
        source = policy_source / name
        if not source.is_file():
            continue
        shutil.copy2(source, task_root / name)
        copied.append({"path": name, "sha256": _sha256_file(task_root / name)})
    policy = _load_json(policy_source / "policy_ir.json")
    if route_action_policy:
        manifest = {
            "contract_version": "egab.symbolic_policy_source_manifest.v4",
            "policy_contract_version": "egab.policy_ir.v3",
            "policy_ir_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "policy_ir.v3.schema.json"
            ),
            "decision_trace_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "decision_trace.v2.schema.json"
            ),
            "decision_trace_contract_version": "egab.decision_trace.v2",
            "action_binding_contract_version": "egab.action_binding.v1",
            "action_binding_adapter_id": "external_symbolic.strategy-row.v1",
            "action_binding_source_artifact": "strategy.json",
            "route_action_contract_version": "egab.route_action_constraints.v1",
            "route_action_adapter_id": SYMBOLIC_TAG_ADAPTER_ID,
            "route_action_source_artifact": "strategy.json",
            "artifacts": copied,
        }
    elif policy.get("contract_version") == "egab.policy_ir.v2" and action_binding:
        manifest = {
            "contract_version": "egab.symbolic_policy_source_manifest.v3",
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "policy_ir.v2.schema.json"
            ),
            "decision_trace_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "decision_trace.v2.schema.json"
            ),
            "decision_trace_contract_version": "egab.decision_trace.v2",
            "action_binding_contract_version": "egab.action_binding.v1",
            "action_binding_adapter_id": "external_symbolic.strategy-row.v1",
            "action_binding_source_artifact": "strategy.json",
            "artifacts": copied,
        }
    elif policy.get("contract_version") == "egab.policy_ir.v2":
        manifest = {
            "contract_version": "egab.symbolic_policy_source_manifest.v2",
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "policy_ir.v2.schema.json"
            ),
            "decision_trace_schema_sha256": _sha256_file(
                task_root / "frozen" / "schemas" / "decision_trace.schema.json"
            ),
            "artifacts": copied,
        }
    else:
        manifest = {
            "contract_version": "egab.symbolic_policy_source_manifest.v1",
            "artifacts": copied,
        }
    _write_json(task_root / "policy_source_manifest.json", manifest)


def prepare_task(
    source_catalog: Path,
    output_root: Path,
    *,
    policy_source: Path,
    selection_audit: Path | None = None,
    seed: int = 20260711,
    pilot_count: int = 12,
    paper_count: int = 30,
    action_binding: bool = False,
    route_action_policy: bool = False,
) -> dict[str, Any]:
    source_catalog = source_catalog.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    policy_source = policy_source.expanduser().resolve()
    selection_audit = selection_audit.expanduser().resolve() if selection_audit is not None else None
    for name in REQUIRED_POLICY_FILES:
        if not (policy_source / name).is_file():
            raise FileNotFoundError(f"required policy source artifact is missing: {name}")
    policy = _load_json(policy_source / "policy_ir.json")
    if route_action_policy:
        if policy.get("contract_version") != "egab.policy_ir.v3":
            raise ValueError("route-action policy requires egab.policy_ir.v3 source")
        selectable, findings = validate_route_action_policy(policy)
        if findings or not selectable:
            raise ValueError("route-action policy source has invalid action constraints")
        routes = policy.get("route_clusters")
        assert isinstance(routes, list)
        adapters = {
            str(route["action_constraints"].get("adapter_id"))
            for route in routes
            if isinstance(route, dict)
            and isinstance(route.get("action_constraints"), dict)
        }
        if adapters != {SYMBOLIC_TAG_ADAPTER_ID}:
            raise ValueError("route-action adapter differs from package manifest")
    action_binding = action_binding or route_action_policy

    catalog_payload = _load_json(source_catalog)
    production_requested = (
        catalog_payload.get("catalog_version") == CATALOG_VERSION
        or (pilot_count, paper_count) == (12, 30)
    )
    benchmark_provenance: dict[str, Any] | None = None
    if production_requested:
        _, benchmark_provenance = _validate_production_audit(catalog_payload, selection_audit)
        benchmark_provenance["catalog_sha256"] = _sha256_file(source_catalog)

    task_root = output_root / "external_symbolic_task"
    if task_root.exists():
        raise FileExistsError(f"task root already exists: {task_root}")
    task_root.mkdir(parents=True)
    build_suites(source_catalog, task_root / "suites", pilot_count, paper_count, seed)
    provenance_path: Path | None = None
    if benchmark_provenance is not None:
        provenance_path = task_root / "benchmark_provenance.json"
        _write_json(provenance_path, benchmark_provenance)

    template_root = ROOT / "templates" / "external_symbolic_discovery"
    shutil.copy2(template_root / "program.md", task_root / "program.md")
    context = json.loads((template_root / "task_context.json").read_text(encoding="utf-8"))
    context["suite_problem_counts"] = {"pilot": pilot_count, "paper": paper_count}
    context["suite_semantic_aliases"] = {"pilot": "development", "paper": "evaluation"}
    _write_json(task_root / "task_context.json", context)

    pilot_ids = _formula_ids(task_root / "suites" / "pilot" / "public" / "manifest.json")
    paper_ids = _formula_ids(task_root / "suites" / "paper" / "public" / "manifest.json")
    _write_json(task_root / "starter_strategy.json", fallback_strategy(pilot_ids, 1))
    _write_json(task_root / "starter_strategy_paper.json", fallback_strategy(paper_ids, 1))

    frozen_scripts = task_root / "frozen" / "scripts"
    frozen_scripts.mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "__init__.py", frozen_scripts / "__init__.py")
    if route_action_policy:
        contract_scripts = V4_FROZEN_SCRIPTS
    elif action_binding:
        contract_scripts = V3_FROZEN_SCRIPTS
    else:
        contract_scripts = []
    frozen_script_names = [*FROZEN_SCRIPTS, *contract_scripts]
    for name in frozen_script_names:
        shutil.copy2(ROOT / "scripts" / name, frozen_scripts / name)
    frozen_schemas = task_root / "frozen" / "schemas"
    frozen_schemas.mkdir(parents=True)
    policy_version = policy.get("contract_version")
    if route_action_policy:
        versioned_schemas = V4_FROZEN_SCHEMAS
    elif policy_version == "egab.policy_ir.v2" and action_binding:
        versioned_schemas = V3_FROZEN_SCHEMAS
    elif policy_version == "egab.policy_ir.v2":
        versioned_schemas = V2_FROZEN_SCHEMAS
    else:
        versioned_schemas = []
    frozen_schema_names = [*FROZEN_SCHEMAS, *versioned_schemas]
    for name in frozen_schema_names:
        shutil.copy2(ROOT / "schemas" / name, frozen_schemas / name)

    _copy_policy_source(
        policy_source,
        task_root,
        action_binding=action_binding,
        route_action_policy=route_action_policy,
    )
    pre_verification = verify_task_root(task_root)
    if pre_verification["status"] != "ok":
        raise ValueError("policy source failed EGAB verification: " + "; ".join(pre_verification["errors"]))
    generate_arm_artifacts(task_root, task_root / "arm_artifacts", overwrite=False, diagnostic_arms=[])
    post_verification = verify_task_root(task_root)
    if post_verification["status"] != "ok":
        raise ValueError("generated arms failed EGAB verification: " + "; ".join(post_verification["errors"]))

    free_manifest = json.loads(
        (task_root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    verified_manifest = json.loads(
        (task_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json").read_text(
            encoding="utf-8"
        )
    )
    if free_manifest["evidence_fingerprint"] != verified_manifest["evidence_fingerprint"]:
        raise ValueError("free-text and verified-policy evidence fingerprints do not match")
    hash_path = _write_frozen_hashes(task_root)
    return {
        "status": "ok",
        "task_root": str(task_root),
        "verification_status": post_verification["status"],
        "evidence_fingerprint": free_manifest["evidence_fingerprint"],
        "frozen_artifact_hashes": str(hash_path),
        "benchmark_provenance": str(provenance_path) if provenance_path is not None else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-catalog", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--policy-source", type=Path, required=True)
    parser.add_argument("--selection-audit", type=Path)
    parser.add_argument("--seed", type=int, default=20260711)
    parser.add_argument("--pilot-count", type=int, default=12)
    parser.add_argument("--paper-count", type=int, default=30)
    parser.add_argument("--action-binding", action="store_true")
    parser.add_argument("--route-action-policy", action="store_true")
    args = parser.parse_args(argv)
    if args.pilot_count < 1 or args.paper_count < 1:
        parser.error("suite counts must be positive")
    result = prepare_task(
        args.source_catalog,
        args.output_root,
        policy_source=args.policy_source,
        selection_audit=args.selection_audit,
        seed=args.seed,
        pilot_count=args.pilot_count,
        paper_count=args.paper_count,
        action_binding=args.action_binding,
        route_action_policy=args.route_action_policy,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
