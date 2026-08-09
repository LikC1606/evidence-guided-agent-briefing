#!/usr/bin/env python3
"""Initialize, append to, or validate an evidence-guided belief ledger."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        apply_ledger_event,
        finalize_ledger,
        initial_ledger,
        read_json,
        sha256_payload,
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
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        apply_ledger_event,
        finalize_ledger,
        initial_ledger,
        read_json,
        sha256_payload,
        validate_bundle,
        validate_free_text_manifest,
        validate_ledger,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
        write_json,
    )


def add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Maintain an egab.belief_ledger.v1 trace.")
    subparsers = parser.add_subparsers(dest="operation", required=True)

    init_parser = subparsers.add_parser("init", help="Create a ledger from a frozen prior.")
    add_common(init_parser)
    init_parser.add_argument("--task-contract", type=Path, required=True)
    init_parser.add_argument("--agents", type=Path, help="Structured AGENTS.md (compatibility alias for --visible-prior).")
    init_parser.add_argument("--visible-prior", type=Path)
    init_parser.add_argument("--structured-reference", type=Path)
    init_parser.add_argument("--annotation-manifest", type=Path)
    init_parser.add_argument("--output", type=Path, required=True)
    init_parser.add_argument("--arm", required=True)
    init_parser.add_argument("--seed", default="")
    init_parser.add_argument("--overwrite", action="store_true")

    append_parser = subparsers.add_parser("append", help="Append one validated round event.")
    add_common(append_parser)
    append_parser.add_argument("--ledger", type=Path, required=True)
    append_parser.add_argument("--event", type=Path, required=True)
    append_parser.add_argument("--output", type=Path)
    append_parser.add_argument("--final-uncertainty", action="append", default=[])
    append_parser.add_argument("--overwrite", action="store_true")

    annotate_parser = subparsers.add_parser("annotate", help="Attach frozen annotation provenance after tracing.")
    add_common(annotate_parser)
    annotate_parser.add_argument("--ledger", type=Path, required=True)
    annotate_parser.add_argument("--annotation-manifest", type=Path, required=True)
    annotate_parser.add_argument("--output", type=Path)
    annotate_parser.add_argument("--replace-annotation", action="store_true")
    annotate_parser.add_argument("--overwrite", action="store_true")

    validate_parser = subparsers.add_parser("validate", help="Validate and replay a ledger.")
    add_common(validate_parser)
    validate_parser.add_argument("--ledger", type=Path, required=True)
    return parser.parse_args(argv)


def fail(message: str, details: object | None = None) -> int:
    payload: dict[str, object] = {"status": "failed", "errors": [message]}
    if details is not None:
        payload["details"] = details
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 1


def load_frozen_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    bundle_path = args.bundle.expanduser().resolve()
    bundle = read_json(bundle_path)
    manifest = read_json(args.manifest.expanduser().resolve())
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(validation["errors"]))
    snapshots = validate_source_snapshots(bundle, bundle_path.parent)
    if snapshots["status"] != "ok":
        raise ValueError("invalid source snapshots: " + "; ".join(snapshots["errors"]))
    return bundle, manifest


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        bundle, manifest = load_frozen_inputs(args)
        if args.operation == "init":
            task_contract = args.task_contract.expanduser().resolve()
            if args.agents and args.visible_prior and args.agents.expanduser().resolve() != args.visible_prior.expanduser().resolve():
                return fail("--agents and --visible-prior refer to different files")
            visible_path = args.visible_prior or args.agents
            version = manifest.get("contract_version")
            if version == MANIFEST_VERSION:
                if visible_path is None:
                    return fail("structured manifest requires --agents or --visible-prior")
                if args.arm in {"NATIVE", "FREE_TEXT"}:
                    return fail(f"arm {args.arm} may not use the structured manifest")
                rendered = visible_path.expanduser().resolve().read_text(encoding="utf-8")
                manifest_validation = validate_manifest(manifest, bundle, rendered, task_contract)
            elif version == FREE_TEXT_VERSION:
                if args.arm != "FREE_TEXT":
                    return fail("free-text manifest requires --arm FREE_TEXT")
                if visible_path is None or args.structured_reference is None:
                    return fail("free-text manifest requires --visible-prior and --structured-reference")
                rendered = visible_path.expanduser().resolve().read_text(encoding="utf-8")
                structured = args.structured_reference.expanduser().resolve().read_text(encoding="utf-8")
                manifest_validation = validate_free_text_manifest(
                    manifest,
                    bundle,
                    rendered,
                    task_contract,
                    structured,
                    max_relative_word_delta=0.25,
                )
            elif version == NATIVE_MANIFEST_VERSION:
                if args.arm != "NATIVE":
                    return fail("native manifest requires --arm NATIVE")
                if visible_path is not None or args.structured_reference is not None:
                    return fail("native manifest may not receive a visible prior")
                manifest_validation = validate_native_manifest(manifest, bundle, task_contract)
            else:
                return fail(f"unsupported manifest contract_version: {version}")
            if manifest_validation["status"] != "ok":
                return fail("frozen prior validation failed", manifest_validation)
            output = args.output.expanduser().resolve()
            if output.exists() and not args.overwrite:
                return fail(f"output exists; pass --overwrite to replace it: {output}")
            annotation = read_json(args.annotation_manifest.expanduser().resolve()) if args.annotation_manifest else None
            ledger = initial_ledger(
                bundle,
                sha256_payload(manifest),
                arm=args.arm,
                seed=args.seed,
                annotation=annotation,
            )
        else:
            ledger_path = args.ledger.expanduser().resolve()
            ledger = read_json(ledger_path)
            validation = validate_ledger(ledger, bundle, manifest)
            if validation["status"] != "ok":
                return fail("existing ledger validation failed", validation)
            if args.operation == "validate":
                print(json.dumps(validation, ensure_ascii=False, sort_keys=True))
                return 0
            if args.operation == "annotate":
                if "annotation" in ledger and not args.replace_annotation:
                    return fail("ledger already has annotation provenance; pass --replace-annotation to replace it")
                annotation = read_json(args.annotation_manifest.expanduser().resolve())
                ledger = dict(ledger)
                ledger["annotation"] = annotation
            else:
                event = read_json(args.event.expanduser().resolve())
                if event.get("finalization"):
                    ledger = finalize_ledger(ledger, event, args.final_uncertainty)
                else:
                    if args.final_uncertainty:
                        return fail("--final-uncertainty requires an event with finalization=true")
                    ledger = apply_ledger_event(ledger, event)
            output = (args.output or ledger_path).expanduser().resolve()
            if output != ledger_path and output.exists() and not args.overwrite:
                return fail(f"output exists; pass --overwrite to replace it: {output}")
        final_validation = validate_ledger(ledger, bundle, manifest)
        if final_validation["status"] != "ok":
            return fail("updated ledger validation failed", final_validation)
        write_json(output, ledger)
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return fail(str(exc))
    payload = {
        "status": "ok",
        "operation": args.operation,
        "output": str(output),
        "ledger_status": ledger["status"],
        "round_count": len(ledger["rounds"]),
        "validation": final_validation,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
