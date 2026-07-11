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
from scripts.generate_arm_artifacts import generate_arm_artifacts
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


def _sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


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


def _copy_policy_source(policy_source: Path, task_root: Path) -> None:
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
    _write_json(
        task_root / "policy_source_manifest.json",
        {"contract_version": "egab.symbolic_policy_source_manifest.v1", "artifacts": copied},
    )


def prepare_task(
    source_catalog: Path,
    output_root: Path,
    *,
    policy_source: Path,
    seed: int = 20260711,
    pilot_count: int = 12,
    paper_count: int = 30,
) -> dict[str, Any]:
    source_catalog = source_catalog.expanduser().resolve()
    output_root = output_root.expanduser().resolve()
    policy_source = policy_source.expanduser().resolve()
    for name in REQUIRED_POLICY_FILES:
        if not (policy_source / name).is_file():
            raise FileNotFoundError(f"required policy source artifact is missing: {name}")

    task_root = output_root / "external_symbolic_task"
    if task_root.exists():
        raise FileExistsError(f"task root already exists: {task_root}")
    task_root.mkdir(parents=True)
    build_suites(source_catalog, task_root / "suites", pilot_count, paper_count, seed)

    template_root = ROOT / "templates" / "external_symbolic_discovery"
    shutil.copy2(template_root / "program.md", task_root / "program.md")
    context = json.loads((template_root / "task_context.json").read_text(encoding="utf-8"))
    context["suite_problem_counts"] = {"pilot": pilot_count, "paper": paper_count}
    _write_json(task_root / "task_context.json", context)

    pilot_ids = _formula_ids(task_root / "suites" / "pilot" / "public" / "manifest.json")
    paper_ids = _formula_ids(task_root / "suites" / "paper" / "public" / "manifest.json")
    _write_json(task_root / "starter_strategy.json", fallback_strategy(pilot_ids, 1))
    _write_json(task_root / "starter_strategy_paper.json", fallback_strategy(paper_ids, 1))

    frozen_scripts = task_root / "frozen" / "scripts"
    frozen_scripts.mkdir(parents=True)
    shutil.copy2(ROOT / "scripts" / "__init__.py", frozen_scripts / "__init__.py")
    for name in FROZEN_SCRIPTS:
        shutil.copy2(ROOT / "scripts" / name, frozen_scripts / name)
    frozen_schemas = task_root / "frozen" / "schemas"
    frozen_schemas.mkdir(parents=True)
    for name in FROZEN_SCHEMAS:
        shutil.copy2(ROOT / "schemas" / name, frozen_schemas / name)

    _copy_policy_source(policy_source, task_root)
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
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-catalog", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--policy-source", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20260711)
    parser.add_argument("--pilot-count", type=int, default=12)
    parser.add_argument("--paper-count", type=int, default=30)
    args = parser.parse_args(argv)
    if args.pilot_count < 1 or args.paper_count < 1:
        parser.error("suite counts must be positive")
    result = prepare_task(
        args.source_catalog,
        args.output_root,
        policy_source=args.policy_source,
        seed=args.seed,
        pilot_count=args.pilot_count,
        paper_count=args.paper_count,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
