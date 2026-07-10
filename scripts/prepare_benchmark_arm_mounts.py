#!/usr/bin/env python3
"""Prepare per-run EGAB arm mount directories for benchmark workspaces."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.benchmark_arm_mounts.v1"
NO_BRIEF = "NO_BRIEF"


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--task-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def arm_source_dir(task_root: Path, arm: str) -> Path:
    return task_root / "arm_artifacts" / arm


def mount_files_for_arm(task_root: Path, arm: str) -> list[str]:
    source_dir = arm_source_dir(task_root, arm)
    if arm == NO_BRIEF:
        declaration = source_dir / "empty_artifact_declaration.json"
        if not declaration.is_file():
            raise FileNotFoundError(f"missing NO_BRIEF empty artifact declaration: {declaration}")
        return []
    manifest_path = source_dir / "mount_manifest.json"
    manifest = load_json(manifest_path)
    mount_files = manifest.get("mount_files", [])
    if not isinstance(mount_files, list) or not all(isinstance(item, str) for item in mount_files):
        raise ValueError(f"invalid mount_files in {manifest_path}")
    return mount_files


def copy_mount_files(task_root: Path, arm: str, target_dir: Path, overwrite: bool) -> list[str]:
    mount_files = mount_files_for_arm(task_root, arm)
    if not mount_files:
        return []
    if target_dir.exists() and overwrite:
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    source_dir = arm_source_dir(task_root, arm)
    for filename in mount_files:
        source = source_dir / filename
        if not source.is_file():
            raise FileNotFoundError(f"missing mount file for {arm}: {source}")
        shutil.copy2(source, target_dir / filename)
    shutil.copy2(source_dir / "mount_manifest.json", target_dir / "mount_manifest.json")
    return mount_files


def update_run_manifest(run: dict[str, Any]) -> None:
    manifest_path = Path(run["workspace"]) / "run_manifest.json"
    if not manifest_path.is_file():
        return
    manifest = load_json(manifest_path)
    manifest.update(
        {
            "egab_mount_dir": run["egab_mount_dir"],
            "egab_mount_files": run["egab_mount_files"],
            "egab_mount_manifest": run["egab_mount_manifest"],
            "egab_mount_sha256": run["egab_mount_sha256"],
        }
    )
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prepare_mounts(matrix: dict[str, Any], task_root: Path, output_dir: Path, overwrite: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    runs = []
    report_rows = []
    for run in matrix["runs"]:
        updated_run = dict(run)
        arm = updated_run["arm"]
        if arm == NO_BRIEF:
            updated_run["egab_mount_dir"] = ""
            updated_run["egab_mount_files"] = []
            updated_run["egab_mount_manifest"] = ""
            updated_run["egab_mount_sha256"] = {}
            status = "no_mount_allowed"
        else:
            target_dir = Path(updated_run["workspace"]) / "egab_mount"
            mount_files = copy_mount_files(task_root, arm, target_dir, overwrite)
            updated_run["egab_mount_dir"] = str(target_dir)
            updated_run["egab_mount_files"] = mount_files
            updated_run["egab_mount_manifest"] = str(target_dir / "mount_manifest.json")
            updated_run["egab_mount_sha256"] = {
                filename: sha256_file(target_dir / filename) for filename in mount_files
            }
            status = "mounted"
        update_run_manifest(updated_run)
        runs.append(updated_run)
        report_rows.append(
            {
                "run_id": updated_run["run_id"],
                "arm": arm,
                "workspace": updated_run["workspace"],
                "egab_mount_dir": updated_run["egab_mount_dir"],
                "egab_mount_files": updated_run["egab_mount_files"],
                "status": status,
            }
        )
    mounted_matrix = {**matrix, "runs": runs, "arm_mounts_prepared": True}
    return mounted_matrix, report_rows


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# EGAB Benchmark Arm Mounts",
        "",
        "| run_id | arm | status | mount dir | files |",
        "|---|---|---|---|---|",
    ]
    for row in report["runs"]:
        lines.append(
            "| {run_id} | {arm} | {status} | {mount_dir} | {files} |".format(
                run_id=row["run_id"],
                arm=row["arm"],
                status=row["status"],
                mount_dir=row["egab_mount_dir"] or "-",
                files=", ".join(row["egab_mount_files"]) or "-",
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    matrix_path = args.matrix.expanduser().resolve()
    task_root = args.task_root.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    matrix = load_json(matrix_path)
    mounted_matrix, report_rows = prepare_mounts(matrix, task_root, output_dir, args.overwrite)
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "matrix_path": str(matrix_path),
        "task_root": str(task_root),
        "run_count": len(report_rows),
        "mounted_run_count": sum(1 for row in report_rows if row["status"] == "mounted"),
        "runs": report_rows,
    }
    matrix_output = output_dir / "benchmark_run_matrix_with_mounts.json"
    report_output = output_dir / "benchmark_arm_mounts.json"
    markdown_output = output_dir / "benchmark_arm_mounts.md"
    if not args.overwrite:
        for path in [matrix_output, report_output, markdown_output]:
            if path.exists():
                raise SystemExit(f"output already exists: {path}")
    matrix_output.write_text(json.dumps(mounted_matrix, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    report_output.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(markdown_output, report)
    print(
        json.dumps(
            {
                "status": "ok",
                "run_matrix_with_mounts": str(matrix_output),
                "mount_report": str(report_output),
                "mount_report_md": str(markdown_output),
                "mounted_run_count": report["mounted_run_count"],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
