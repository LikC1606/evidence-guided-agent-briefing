#!/usr/bin/env python3
"""Render an evidence-equivalent prose control from a frozen prior bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from scripts.prior_protocol import (
        build_free_text_manifest,
        render_free_text_prior,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        build_free_text_manifest,
        render_free_text_prior,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_source_snapshots,
        write_json,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Render a deterministic prose control from the same reviewed prior "
            "bundle used by the structured-prior arm."
        )
    )
    parser.add_argument("bundle", type=Path, help="Path to prior_cards.json.")
    parser.add_argument("--task-contract", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, help="Default: the bundle directory.")
    parser.add_argument("--text-output", type=Path)
    parser.add_argument("--manifest-output", type=Path)
    parser.add_argument(
        "--match-agents",
        type=Path,
        help="Optional structured AGENTS.md used for the visible-word balance audit.",
    )
    parser.add_argument(
        "--max-relative-word-delta",
        type=float,
        default=0.25,
        help="Maximum relative visible-word difference when --match-agents is supplied.",
    )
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
    if args.max_relative_word_delta < 0:
        return fail("--max-relative-word-delta must be non-negative")
    bundle_path = args.bundle.expanduser().resolve()
    task_contract = args.task_contract.expanduser().resolve()
    output_dir = (args.output_dir or bundle_path.parent).expanduser().resolve()
    text_output = (args.text_output or output_dir / "free_text_prior.md").expanduser().resolve()
    manifest_output = (args.manifest_output or output_dir / "free_text_manifest.json").expanduser().resolve()
    try:
        bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return fail(f"cannot read prior bundle: {exc}")
    bundle_validation = validate_bundle(bundle)
    if bundle_validation["status"] != "ok":
        return fail("prior bundle validation failed", bundle_validation)
    snapshots = validate_source_snapshots(bundle, bundle_path.parent)
    if snapshots["status"] != "ok":
        return fail("source snapshot validation failed", snapshots)
    if not args.allow_unreviewed and bundle["review"]["status"] == "unreviewed":
        return fail("refusing to freeze an unreviewed bundle; review it or pass --allow-unreviewed")
    if not task_contract.is_file():
        return fail(f"task contract does not exist: {task_contract}")
    if args.match_agents and not args.match_agents.expanduser().is_file():
        return fail(f"structured reference does not exist: {args.match_agents}")
    outputs = [text_output, manifest_output]
    existing = [str(path) for path in outputs if path.exists()]
    if existing and not args.overwrite:
        return fail("output exists; pass --overwrite to replace it", existing)
    try:
        rendered = render_free_text_prior(bundle)
        structured = args.match_agents.expanduser().read_text(encoding="utf-8") if args.match_agents else None
        manifest = build_free_text_manifest(bundle, task_contract, rendered, structured)
        manifest_validation = validate_free_text_manifest(
            manifest,
            bundle,
            rendered,
            task_contract,
            structured,
            args.max_relative_word_delta if structured is not None else None,
        )
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    if manifest_validation["status"] != "ok":
        return fail("generated prose manifest validation failed", manifest_validation)
    text_output.parent.mkdir(parents=True, exist_ok=True)
    manifest_output.parent.mkdir(parents=True, exist_ok=True)
    text_output.write_text(rendered, encoding="utf-8")
    write_json(manifest_output, manifest)
    payload = {
        "status": "ok",
        "bundle": str(bundle_path),
        "task_contract": str(task_contract),
        "text_output": str(text_output),
        "manifest_output": str(manifest_output),
        "rendered_text_hash": manifest["rendered_text_hash"],
        "manifest_hash": sha256_payload(manifest),
        "word_count": manifest["word_count"],
        "structured_word_count": manifest.get("structured_word_count"),
        "relative_word_delta": manifest.get("relative_word_delta"),
        "bundle_validation": bundle_validation,
        "snapshot_validation": snapshots,
        "manifest_validation": manifest_validation,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
