#!/usr/bin/env python3
"""Generate physically isolated NO_PRIOR, EVIDENCE_ONLY, and SOFT_PRIOR trees."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
from pathlib import Path

from scripts.freeze_task_prior import verify_task_prior
from scripts.task_prior_contracts import atomic_write_json


ARM_FILES = {
    "NO_PRIOR": (),
    "EVIDENCE_ONLY": ("task_contract.json", "evidence.json", "sources"),
    "SOFT_PRIOR": (
        "task_contract.json",
        "evidence.json",
        "sources",
        "prior.md",
        "prior.json",
    ),
}


def artifact_bundle_sha256(root: Path, mount_files: list[str]) -> str:
    digest = hashlib.sha256()
    resolved_root = root.resolve()
    for relative in sorted(mount_files):
        path = (root / relative).resolve()
        try:
            path.relative_to(resolved_root)
        except ValueError as exc:
            raise ValueError(f"mount file escapes arm root: {relative}") from exc
        if not path.is_file():
            raise FileNotFoundError(f"mount file not found: {relative}")
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _copy_projection(task_prior: Path, arm_root: Path, names: tuple[str, ...]) -> None:
    for name in names:
        source = task_prior / name
        target = arm_root / name
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns(".git"))
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)


def _mount_files(arm_root: Path) -> list[str]:
    return sorted(
        path.relative_to(arm_root).as_posix()
        for path in arm_root.rglob("*")
        if path.is_file()
        and path.name not in {"mount_manifest.json", "empty_artifact_declaration.json"}
    )


def _make_tree_writable(root: Path) -> None:
    for path in root.rglob("*"):
        if path.is_file():
            path.chmod(stat.S_IWRITE)


def generate_prior_arms(
    task_prior: Path,
    output_root: Path,
    *,
    overwrite: bool = False,
) -> dict[str, dict[str, object]]:
    verification = verify_task_prior(task_prior)
    if verification["status"] != "ok":
        raise ValueError(
            "task prior verification failed: "
            + ", ".join(str(code) for code in verification["violation_codes"])
        )
    if output_root.exists():
        if not overwrite:
            raise FileExistsError(f"arm output already exists: {output_root}")
        _make_tree_writable(output_root)
        shutil.rmtree(output_root)
    output_root.mkdir(parents=True)
    package_manifest = task_prior / "manifest.json"
    package_manifest_sha256 = hashlib.sha256(package_manifest.read_bytes()).hexdigest()
    package = json.loads(package_manifest.read_text(encoding="utf-8"))
    evidence_hash = str(package["evidence_snapshot_sha256"])

    manifests: dict[str, dict[str, object]] = {}
    for arm, names in ARM_FILES.items():
        arm_root = output_root / arm
        arm_root.mkdir()
        if arm == "NO_PRIOR":
            atomic_write_json(
                arm_root / "empty_artifact_declaration.json",
                {"contract_version": "egab.empty_prior_arm.v1", "arm": arm, "mount_files": []},
            )
        else:
            _copy_projection(task_prior, arm_root, names)
        mount_files = _mount_files(arm_root)
        manifest: dict[str, object] = {
            "contract_version": "egab.prior_arm.v1",
            "arm": arm,
            "mount_files": mount_files,
            "evidence_snapshot_sha256": evidence_hash if arm != "NO_PRIOR" else "",
            "artifact_bundle_sha256": artifact_bundle_sha256(arm_root, mount_files),
            "source_package_manifest_sha256": package_manifest_sha256,
        }
        atomic_write_json(arm_root / "mount_manifest.json", manifest)
        manifests[arm] = manifest
    return manifests


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_prior", type=Path)
    parser.add_argument("output_root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    task_prior = args.task_prior.expanduser().resolve()
    output_root = args.output_root.expanduser().resolve()
    manifests = generate_prior_arms(task_prior, output_root, overwrite=args.overwrite)
    print(
        json.dumps(
            {
                "status": "ok",
                "task_prior": str(task_prior),
                "output_root": str(output_root),
                "arms": list(manifests),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
