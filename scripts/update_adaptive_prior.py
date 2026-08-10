#!/usr/bin/env python3
"""Initialize, update, or validate adaptive public-feedback prior state."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.adaptive_prior import (
        apply_runtime_event,
        initial_candidate_portfolio,
        initial_runtime_state,
        render_planning_view,
        validate_candidate_portfolio,
        validate_runtime_event,
        validate_runtime_state,
    )
    from scripts.prior_protocol import (
        read_json,
        sha256_payload,
        validate_bundle,
        validate_manifest,
        validate_source_snapshots,
        write_json,
    )
except ModuleNotFoundError:
    from adaptive_prior import (
        apply_runtime_event,
        initial_candidate_portfolio,
        initial_runtime_state,
        render_planning_view,
        validate_candidate_portfolio,
        validate_runtime_event,
        validate_runtime_state,
    )
    from prior_protocol import (
        read_json,
        sha256_payload,
        validate_bundle,
        validate_manifest,
        validate_source_snapshots,
        write_json,
    )


STATE_NAME = "prior_runtime_state.json"
PORTFOLIO_NAME = "candidate_portfolio.json"
VIEW_NAME = "prior_planning_view.md"


def add_output_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--state-output", type=Path)
    parser.add_argument("--portfolio-output", type=Path)
    parser.add_argument("--view-output", type=Path)
    parser.add_argument("--overwrite", action="store_true")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Maintain an adaptive prior state from public treatment-arm observations."
    )
    subparsers = parser.add_subparsers(dest="operation", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize adaptive state and a baseline portfolio.")
    init_parser.add_argument("--bundle", type=Path, required=True)
    init_parser.add_argument("--manifest", type=Path, required=True)
    init_parser.add_argument("--task-contract", type=Path, required=True)
    init_parser.add_argument("--agents", type=Path, required=True)
    init_parser.add_argument("--direction", choices=["higher", "lower"], required=True)
    init_parser.add_argument("--baseline-candidate-id", default="baseline")
    init_parser.add_argument("--baseline-score", type=float)
    init_parser.add_argument("--baseline-artifact-ref")
    init_parser.add_argument("--baseline-artifact-hash")
    init_parser.add_argument("--lambda-0", type=float, default=0.5)
    init_parser.add_argument("--beta", type=float, default=2.0)
    init_parser.add_argument("--normal-gate-multiplier", type=float, default=0.25)
    init_parser.add_argument("--stagnation-window", type=int, default=2)
    init_parser.add_argument("--finalization-reserve", type=float, default=0.0)
    add_output_options(init_parser)

    update_parser = subparsers.add_parser("update", help="Apply one validated public observation event.")
    update_parser.add_argument("--state", type=Path, required=True)
    update_parser.add_argument("--portfolio", type=Path, required=True)
    update_parser.add_argument("--event", type=Path, required=True)
    add_output_options(update_parser)

    validate_parser = subparsers.add_parser("validate", help="Validate and replay adaptive-state invariants.")
    validate_parser.add_argument("--state", type=Path, required=True)
    validate_parser.add_argument("--portfolio", type=Path, required=True)
    validate_parser.add_argument("--event", type=Path)
    validate_parser.add_argument("--bundle", type=Path)
    validate_parser.add_argument("--manifest", type=Path)
    return parser.parse_args(argv)


def fail(message: str, details: Any | None = None) -> int:
    payload: dict[str, Any] = {"status": "failed", "errors": [message]}
    if details is not None:
        payload["details"] = details
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 1


def resolved(path: Path) -> Path:
    return path.expanduser().resolve()


def load_json(path: Path, label: str) -> Any:
    try:
        return read_json(resolved(path))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc


def output_paths(
    args: argparse.Namespace,
    default_dir: Path,
    *,
    default_state_output: Path | None = None,
    default_portfolio_output: Path | None = None,
) -> tuple[Path, Path, Path]:
    output_dir = resolved(args.output_dir) if args.output_dir else default_dir
    state_output = (
        resolved(args.state_output)
        if args.state_output
        else (
            default_state_output
            if args.output_dir is None and default_state_output is not None
            else output_dir / STATE_NAME
        )
    )
    portfolio_output = (
        resolved(args.portfolio_output)
        if args.portfolio_output
        else (
            default_portfolio_output
            if args.output_dir is None and default_portfolio_output is not None
            else output_dir / PORTFOLIO_NAME
        )
    )
    view_output = resolved(args.view_output) if args.view_output else output_dir / VIEW_NAME
    if len({state_output, portfolio_output, view_output}) != 3:
        raise ValueError("state, portfolio, and planning-view outputs must be distinct paths")
    return state_output, portfolio_output, view_output


def write_outputs(
    state: dict[str, Any],
    portfolio: dict[str, Any],
    paths: tuple[Path, Path, Path],
    *,
    overwrite: bool,
) -> dict[str, Any]:
    state_output, portfolio_output, view_output = paths
    existing = [path for path in paths if path.exists()]
    if existing and not overwrite:
        raise ValueError(
            "output exists; pass --overwrite to replace it: " + ", ".join(str(path) for path in existing)
        )
    view = render_planning_view(state, portfolio)
    write_json(state_output, state)
    write_json(portfolio_output, portfolio)
    view_output.parent.mkdir(parents=True, exist_ok=True)
    view_output.write_text(view, encoding="utf-8")
    return {
        "state_output": str(state_output),
        "state_hash": sha256_payload(state),
        "portfolio_output": str(portfolio_output),
        "portfolio_hash": sha256_payload(portfolio),
        "view_output": str(view_output),
    }


def frozen_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    bundle_path = resolved(args.bundle)
    manifest_path = resolved(args.manifest)
    task_contract = resolved(args.task_contract)
    agents_path = resolved(args.agents)
    bundle = load_json(bundle_path, "prior bundle")
    manifest = load_json(manifest_path, "prior manifest")
    validation = validate_bundle(bundle)
    if validation["status"] != "ok":
        raise ValueError("prior bundle validation failed: " + "; ".join(validation["errors"]))
    snapshots = validate_source_snapshots(bundle, bundle_path.parent)
    if snapshots["status"] != "ok":
        raise ValueError("source snapshot validation failed: " + "; ".join(snapshots["errors"]))
    try:
        rendered = agents_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"cannot read rendered prior: {exc}") from exc
    manifest_validation = validate_manifest(manifest, bundle, rendered, task_contract)
    if manifest_validation["status"] != "ok":
        raise ValueError("prior manifest validation failed: " + "; ".join(manifest_validation["errors"]))
    return bundle, manifest, {
        "bundle": validation,
        "snapshots": snapshots,
        "manifest": manifest_validation,
    }


def init_runtime(args: argparse.Namespace) -> int:
    try:
        bundle, manifest, frozen_validation = frozen_inputs(args)
        portfolio = initial_candidate_portfolio(
            bundle,
            manifest,
            score_direction=args.direction,
            baseline_candidate_id=args.baseline_candidate_id,
            baseline_score=args.baseline_score,
            baseline_artifact_ref=args.baseline_artifact_ref,
            baseline_artifact_hash=args.baseline_artifact_hash,
        )
        state = initial_runtime_state(
            bundle,
            manifest,
            portfolio,
            lambda_0=args.lambda_0,
            beta=args.beta,
            normal_gate_multiplier=args.normal_gate_multiplier,
            stagnation_window=args.stagnation_window,
            finalization_reserve=args.finalization_reserve,
        )
        portfolio_validation = validate_candidate_portfolio(portfolio, bundle=bundle, manifest=manifest)
        state_validation = validate_runtime_state(
            state, portfolio=portfolio, bundle=bundle, manifest=manifest
        )
        if portfolio_validation["status"] != "ok" or state_validation["status"] != "ok":
            return fail(
                "generated adaptive runtime failed validation",
                {"state": state_validation, "portfolio": portfolio_validation},
            )
        default_dir = resolved(args.output_dir) if args.output_dir else resolved(args.bundle).parent
        outputs = write_outputs(
            state,
            portfolio,
            output_paths(args, default_dir),
            overwrite=args.overwrite,
        )
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    payload = {
        "status": "ok",
        "operation": "init",
        **outputs,
        "state_validation": state_validation,
        "portfolio_validation": portfolio_validation,
        "frozen_input_validation": frozen_validation,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def update_runtime(args: argparse.Namespace) -> int:
    try:
        state_path = resolved(args.state)
        portfolio_path = resolved(args.portfolio)
        state = load_json(state_path, "runtime state")
        portfolio = load_json(portfolio_path, "candidate portfolio")
        event = load_json(args.event, "public runtime event")
        event_validation = validate_runtime_event(event, state=state, portfolio=portfolio)
        if event_validation["status"] != "ok":
            return fail("public runtime event validation failed", event_validation)
        next_state, next_portfolio = apply_runtime_event(state, portfolio, event)
        portfolio_validation = validate_candidate_portfolio(next_portfolio)
        state_validation = validate_runtime_state(next_state, portfolio=next_portfolio)
        if portfolio_validation["status"] != "ok" or state_validation["status"] != "ok":
            return fail(
                "updated adaptive runtime failed validation",
                {"state": state_validation, "portfolio": portfolio_validation},
            )
        default_dir = resolved(args.output_dir) if args.output_dir else state_path.parent
        outputs = write_outputs(
            next_state,
            next_portfolio,
            output_paths(
                args,
                default_dir,
                default_state_output=state_path,
                default_portfolio_output=portfolio_path,
            ),
            overwrite=args.overwrite,
        )
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    payload = {
        "status": "ok",
        "operation": "update",
        "event_hash": sha256_payload(event),
        "public_observation_hash": event["public_observation_hash"],
        **outputs,
        "event_validation": event_validation,
        "state_validation": state_validation,
        "portfolio_validation": portfolio_validation,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


def validate_runtime(args: argparse.Namespace) -> int:
    try:
        state = load_json(args.state, "runtime state")
        portfolio = load_json(args.portfolio, "candidate portfolio")
        if (args.bundle is None) != (args.manifest is None):
            return fail("--bundle and --manifest must be supplied together")
        bundle = load_json(args.bundle, "prior bundle") if args.bundle else None
        manifest = load_json(args.manifest, "prior manifest") if args.manifest else None
        portfolio_validation = validate_candidate_portfolio(
            portfolio, bundle=bundle, manifest=manifest
        )
        state_validation = validate_runtime_state(
            state, portfolio=portfolio, bundle=bundle, manifest=manifest
        )
        event_validation = None
        if args.event:
            event = load_json(args.event, "public runtime event")
            event_validation = validate_runtime_event(event, state=state, portfolio=portfolio)
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    errors = state_validation["errors"] + portfolio_validation["errors"]
    if event_validation:
        errors.extend(event_validation["errors"])
    payload = {
        "status": "ok" if not errors else "failed",
        "operation": "validate",
        "state_validation": state_validation,
        "portfolio_validation": portfolio_validation,
        "event_validation": event_validation,
        "errors": errors,
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if not errors else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.operation == "init":
        return init_runtime(args)
    if args.operation == "update":
        return update_runtime(args)
    if args.operation == "validate":
        return validate_runtime(args)
    return fail(f"unsupported operation: {args.operation}")


if __name__ == "__main__":
    sys.exit(main())
