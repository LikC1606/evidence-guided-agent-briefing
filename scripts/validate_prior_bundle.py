#!/usr/bin/env python3
"""Validate a prior bundle and any frozen runtime artifacts supplied with it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        read_json,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        read_json,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Validate source snapshots, prior cards, manifest hashes, rendered prior, and ledger."
    )
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--task-contract", type=Path)
    parser.add_argument("--agents", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--free-text-prior", type=Path)
    parser.add_argument("--free-text-manifest", type=Path)
    parser.add_argument("--native-manifest", type=Path)
    parser.add_argument(
        "--max-relative-word-delta",
        type=float,
        default=0.25,
        help="Maximum FREE_TEXT versus structured visible-word difference.",
    )
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--require-reviewed", action="store_true")
    parser.add_argument("--skip-snapshot-check", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    frozen = [args.task_contract, args.agents, args.manifest]
    if any(frozen) and not all(frozen):
        parser.error("--task-contract, --agents, and --manifest must be supplied together")
    prose = [args.free_text_prior, args.free_text_manifest]
    if any(prose) and not all(prose):
        parser.error("--free-text-prior and --free-text-manifest must be supplied together")
    if any(prose) and not all(frozen):
        parser.error(
            "FREE_TEXT validation requires --task-contract, --agents, and --manifest "
            "for the frozen structured reference"
        )
    if args.native_manifest and not args.task_contract:
        parser.error("--native-manifest requires --task-contract")
    if args.max_relative_word_delta < 0:
        parser.error("--max-relative-word-delta must be non-negative")
    return args


def exception_check(name: str, exc: Exception) -> dict[str, Any]:
    return {"status": "failed", "errors": [f"{name}: {exc}"], "warnings": []}


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    bundle_path = args.bundle.expanduser().resolve()
    checks: dict[str, dict[str, Any]] = {}
    try:
        bundle = read_json(bundle_path)
    except (OSError, json.JSONDecodeError) as exc:
        bundle = {}
        checks["bundle"] = exception_check("cannot read prior bundle", exc)
    else:
        checks["bundle"] = validate_bundle(bundle)
    if not args.skip_snapshot_check and checks["bundle"]["status"] == "ok":
        checks["source_snapshots"] = validate_source_snapshots(bundle, bundle_path.parent)
    if args.require_reviewed and checks["bundle"]["status"] == "ok":
        review_status = bundle["review"]["status"]
        checks["review_gate"] = {
            "status": "ok" if review_status != "unreviewed" else "failed",
            "errors": [] if review_status != "unreviewed" else ["prior bundle is unreviewed"],
            "warnings": [],
        }
    manifest: dict[str, Any] | None = None
    structured_rendered: str | None = None
    if args.manifest and checks["bundle"]["status"] == "ok":
        try:
            manifest = read_json(args.manifest.expanduser().resolve())
            structured_rendered = args.agents.expanduser().resolve().read_text(encoding="utf-8")
            checks["manifest"] = validate_manifest(
                manifest,
                bundle,
                structured_rendered,
                args.task_contract.expanduser().resolve(),
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            checks["manifest"] = exception_check("cannot validate frozen prior", exc)
    if args.free_text_manifest and checks["bundle"]["status"] == "ok":
        try:
            free_text_manifest = read_json(args.free_text_manifest.expanduser().resolve())
            free_text_rendered = args.free_text_prior.expanduser().resolve().read_text(encoding="utf-8")
            checks["free_text_manifest"] = validate_free_text_manifest(
                free_text_manifest,
                bundle,
                free_text_rendered,
                args.task_contract.expanduser().resolve(),
                structured_rendered,
                args.max_relative_word_delta,
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            checks["free_text_manifest"] = exception_check("cannot validate frozen free-text prior", exc)
    if args.native_manifest and checks["bundle"]["status"] == "ok":
        try:
            native_manifest = read_json(args.native_manifest.expanduser().resolve())
            checks["native_manifest"] = validate_native_manifest(
                native_manifest,
                bundle,
                args.task_contract.expanduser().resolve(),
            )
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            checks["native_manifest"] = exception_check("cannot validate native manifest", exc)
    if args.ledger and checks["bundle"]["status"] == "ok":
        try:
            ledger = read_json(args.ledger.expanduser().resolve())
            checks["ledger"] = validate_ledger(ledger, bundle, manifest)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            checks["ledger"] = exception_check("cannot validate belief ledger", exc)
    failed = [name for name, check in checks.items() if check.get("status") != "ok"]
    payload: dict[str, Any] = {
        "status": "failed" if failed else "ok",
        "bundle": str(bundle_path),
        "checks": checks,
        "failed_checks": failed,
    }
    if args.output:
        output = args.output.expanduser().resolve()
        write_json(output, payload)
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
