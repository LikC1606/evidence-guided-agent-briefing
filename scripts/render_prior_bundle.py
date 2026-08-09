#!/usr/bin/env python3
"""Render and freeze an agent-visible prior from a validated card bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from scripts.prior_protocol import (
        build_manifest,
        build_native_manifest,
        render_prior,
        sha256_payload,
        validate_bundle,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        build_manifest,
        build_native_manifest,
        render_prior,
        sha256_payload,
        validate_bundle,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate prior cards and freeze structured plus native arm manifests."
    )
    parser.add_argument("bundle", type=Path, help="Path to prior_cards.json.")
    parser.add_argument("--task-contract", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, help="Default: the bundle directory.")
    parser.add_argument("--agents-output", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    parser.add_argument("--native-manifest-output", type=Path)
    parser.add_argument("--allow-unreviewed", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def fail(message: str, details: object | None = None) -> int:
    payload: dict[str, object] = {"status": "failed", "errors": [message]}
    if details is not None:
        payload["details"] = details
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    bundle_path = args.bundle.expanduser().resolve()
    task_contract = args.task_contract.expanduser().resolve()
    output_dir = (args.output_dir or bundle_path.parent).expanduser().resolve()
    agents_output = (args.agents_output or output_dir / "AGENTS.md").expanduser().resolve()
    manifest_output = (args.manifest_output or output_dir / "prior_manifest.json").expanduser().resolve()
    native_manifest_output = (
        args.native_manifest_output or output_dir / "native_manifest.json"
    ).expanduser().resolve()
    try:
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return fail(f"cannot read prior bundle: {exc}")
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        return fail("prior bundle validation failed", validation)
    snapshots = validate_source_snapshots(bundle, bundle_path.parent)
    if snapshots["status"] != "ok":
        return fail("source snapshot validation failed", snapshots)
    if not args.allow_unreviewed and bundle["review"]["status"] == "unreviewed":
        return fail("refusing to freeze an unreviewed bundle; review it or pass --allow-unreviewed")
    if not task_contract.is_file():
        return fail(f"task contract does not exist: {task_contract}")
    for output in [agents_output, manifest_output, native_manifest_output]:
        if output.exists() and not args.overwrite:
            return fail(f"output exists; pass --overwrite to replace it: {output}")
    try:
        rendered = render_prior(bundle)
        manifest = build_manifest(bundle, task_contract, rendered)
        native_manifest = build_native_manifest(bundle, task_contract)
        manifest_validation = validate_manifest(manifest, bundle, rendered, task_contract)
        native_manifest_validation = validate_native_manifest(native_manifest, bundle, task_contract)
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    if manifest_validation["status"] != "ok":
        return fail("generated manifest validation failed", manifest_validation)
    if native_manifest_validation["status"] != "ok":
        return fail("generated native manifest validation failed", native_manifest_validation)
    agents_output.parent.mkdir(parents=True, exist_ok=True)
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    native_manifest_output.parent.mkdir(parents=True, exist_ok=True)
    agents_output.write_text(rendered, encoding="utf-8")
    write_json(manifest_output, manifest)
    write_json(native_manifest_output, native_manifest)
    payload = {
        "status": "ok",
        "bundle": str(bundle_path),
        "task_contract": str(task_contract),
        "agents_output": str(agents_output),
        "manifest_output": str(manifest_output),
        "native_manifest_output": str(native_manifest_output),
        "manifest_hash": sha256_payload(manifest),
        "native_manifest_hash": sha256_payload(native_manifest),
        "bundle_validation": validation,
        "snapshot_validation": snapshots,
        "manifest_validation": manifest_validation,
        "native_manifest_validation": native_manifest_validation,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
