#!/usr/bin/env python3
"""Initialize, update, or validate the four-arm public study scaffold."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from scripts.adaptive_prior import render_planning_view
    from scripts.prior_protocol import read_json, sha256_file, sha256_payload
    from scripts.prior_study import (
        ADAPTIVE_ARM,
        STUDY_ARMS,
        apply_study_feedback,
        initial_feedback_binding,
        initial_public_state,
        render_public_state,
        validate_feedback_binding,
        validate_public_feedback,
        validate_public_state,
    )
except ModuleNotFoundError:
    from adaptive_prior import render_planning_view
    from prior_protocol import read_json, sha256_file, sha256_payload
    from prior_study import (
        ADAPTIVE_ARM,
        STUDY_ARMS,
        apply_study_feedback,
        initial_feedback_binding,
        initial_public_state,
        render_public_state,
        validate_feedback_binding,
        validate_public_feedback,
        validate_public_state,
    )


STATE_NAME = "public_run_state.json"
VIEW_NAME = "public_run_state.md"
BINDING_NAME = "public_feedback_binding.json"


def resolved(path: Path) -> Path:
    return path.expanduser().resolve()


def load_json(path: Path, label: str) -> Any:
    try:
        return read_json(resolved(path))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read {label}: {exc}") from exc


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def atomic_write_json(path: Path, payload: Any) -> None:
    atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def fail(message: str, details: Any | None = None) -> int:
    payload: dict[str, Any] = {"status": "failed", "errors": [message]}
    if details is not None:
        payload["details"] = details
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 1


def ensure_outputs(paths: list[Path], *, overwrite: bool) -> None:
    if len(paths) != len(set(paths)):
        raise ValueError("study output paths must be distinct")
    existing = [path for path in paths if path.exists()]
    if existing and not overwrite:
        raise ValueError(
            "output exists; pass --overwrite to replace it: "
            + ", ".join(str(path) for path in existing)
        )


def nested_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def ensure_surface_separation(public_dir: Path, verifier_dir: Path) -> None:
    if nested_within(verifier_dir, public_dir) or nested_within(public_dir, verifier_dir):
        raise ValueError("public and verifier output directories must be disjoint and non-nested")


def adapter_identity(args: argparse.Namespace) -> dict[str, str]:
    executable = resolved(args.adapter_executable)
    configuration = resolved(args.adapter_config)
    if not executable.is_file() or not configuration.is_file():
        raise ValueError("adapter executable and configuration must be existing files")
    return {
        "adapter_id": args.adapter_id,
        "adapter_version": args.adapter_version,
        "executable_hash": sha256_file(executable),
        "configuration_hash": sha256_file(configuration),
    }


def add_adapter_args(parser: argparse.ArgumentParser, *, identity_required: bool) -> None:
    parser.add_argument("--adapter-id", required=identity_required)
    parser.add_argument("--adapter-version", required=identity_required)
    parser.add_argument("--adapter-executable", type=Path, required=True)
    parser.add_argument("--adapter-config", type=Path, required=True)


def add_runtime_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--runtime-state", type=Path)
    parser.add_argument("--portfolio", type=Path)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Maintain an arm-invariant public state and adapt public feedback for ADAPTIVE_PRIOR."
    )
    subparsers = parser.add_subparsers(dest="operation", required=True)

    init_parser = subparsers.add_parser("init", help="Initialize one arm's public scaffold and verifier binding.")
    init_parser.add_argument("--task-id", required=True)
    init_parser.add_argument("--run-id", required=True)
    init_parser.add_argument("--arm", choices=sorted(STUDY_ARMS), required=True)
    init_parser.add_argument("--budget", type=float, required=True)
    init_parser.add_argument("--budget-unit", required=True)
    init_parser.add_argument("--direction", choices=["higher", "lower"], required=True)
    init_parser.add_argument("--baseline-candidate-id", default="baseline")
    init_parser.add_argument("--baseline-score", type=float)
    init_parser.add_argument("--baseline-artifact-ref")
    init_parser.add_argument("--baseline-artifact-hash")
    init_parser.add_argument("--finalization-reserve", type=float, default=0.0)
    init_parser.add_argument("--public-output-dir", type=Path, required=True)
    init_parser.add_argument("--verifier-output-dir", type=Path, required=True)
    init_parser.add_argument("--overwrite", action="store_true")
    add_adapter_args(init_parser, identity_required=True)
    add_runtime_args(init_parser)

    update_parser = subparsers.add_parser("update", help="Apply one frozen-producer public feedback envelope.")
    update_parser.add_argument("--state", type=Path, required=True)
    update_parser.add_argument("--binding", type=Path, required=True)
    update_parser.add_argument("--envelope", type=Path, required=True)
    update_parser.add_argument("--view-output", type=Path)
    update_parser.add_argument("--planning-view-output", type=Path)
    update_parser.add_argument("--runtime-event-output", type=Path)
    update_parser.add_argument("--overwrite", action="store_true")
    add_adapter_args(update_parser, identity_required=False)
    add_runtime_args(update_parser)

    validate_parser = subparsers.add_parser("validate", help="Validate scaffold, binding, producer, and optional next envelope.")
    validate_parser.add_argument("--state", type=Path, required=True)
    validate_parser.add_argument("--binding", type=Path, required=True)
    validate_parser.add_argument("--envelope", type=Path)
    add_adapter_args(validate_parser, identity_required=False)
    add_runtime_args(validate_parser)
    return parser.parse_args(argv)


def runtime_inputs(args: argparse.Namespace) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if (args.runtime_state is None) != (args.portfolio is None):
        raise ValueError("--runtime-state and --portfolio must be supplied together")
    if args.runtime_state is None:
        return None, None
    return load_json(args.runtime_state, "adaptive runtime state"), load_json(args.portfolio, "candidate portfolio")


def init_study(args: argparse.Namespace) -> int:
    try:
        public_dir = resolved(args.public_output_dir)
        verifier_dir = resolved(args.verifier_output_dir)
        ensure_surface_separation(public_dir, verifier_dir)
        state_path = public_dir / STATE_NAME
        view_path = public_dir / VIEW_NAME
        binding_path = verifier_dir / BINDING_NAME
        ensure_outputs([state_path, view_path, binding_path], overwrite=args.overwrite)
        adapter = adapter_identity(args)
        runtime_state, portfolio = runtime_inputs(args)
        state = initial_public_state(
            task_id=args.task_id,
            run_id=args.run_id,
            budget=args.budget,
            budget_unit=args.budget_unit,
            score_direction=args.direction,
            baseline_candidate_id=args.baseline_candidate_id,
            baseline_score=args.baseline_score,
            baseline_artifact_ref=args.baseline_artifact_ref,
            baseline_artifact_hash=args.baseline_artifact_hash,
            finalization_reserve=args.finalization_reserve,
        )
        binding = initial_feedback_binding(
            state,
            arm=args.arm,
            runtime_state=runtime_state,
            portfolio=portfolio,
            **adapter,
        )
        atomic_write_json(state_path, state)
        atomic_write_text(view_path, render_public_state(state))
        atomic_write_json(binding_path, binding)
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    print(
        json.dumps(
            {
                "status": "ok",
                "operation": "init",
                "arm": args.arm,
                "state_output": str(state_path),
                "view_output": str(view_path),
                "binding_output": str(binding_path),
                "public_state_hash": sha256_payload(state),
                "binding_hash": sha256_payload(binding),
            },
            sort_keys=True,
        )
    )
    return 0


def checked_adapter(args: argparse.Namespace, binding: dict[str, Any]) -> dict[str, str]:
    if not isinstance(binding, dict) or not isinstance(binding.get("adapter"), dict):
        raise ValueError("public feedback binding has no valid frozen adapter identity")
    args.adapter_id = binding["adapter"].get("adapter_id")
    args.adapter_version = binding["adapter"].get("adapter_version")
    current = adapter_identity(args)
    if current != binding.get("adapter"):
        raise ValueError("current adapter executable or configuration does not match frozen binding")
    return current


def update_study(args: argparse.Namespace) -> int:
    try:
        state_path = resolved(args.state)
        binding_path = resolved(args.binding)
        if nested_within(binding_path.parent, state_path.parent) or nested_within(state_path.parent, binding_path.parent):
            raise ValueError("public state and verifier binding directories must be disjoint and non-nested")
        state = load_json(state_path, "public run state")
        binding = load_json(binding_path, "public feedback binding")
        envelope = load_json(args.envelope, "public feedback envelope")
        checked_adapter(args, binding)
        runtime_state, portfolio = runtime_inputs(args)
        if binding.get("arm") == ADAPTIVE_ARM and (runtime_state is None or portfolio is None):
            raise ValueError("ADAPTIVE_PRIOR update requires --runtime-state and --portfolio")
        if binding.get("arm") != ADAPTIVE_ARM and (runtime_state is not None or portfolio is not None):
            raise ValueError("control-arm update cannot receive adaptive runtime artifacts")
        next_state, next_binding, next_runtime, next_portfolio, runtime_event = apply_study_feedback(
            state,
            binding,
            envelope,
            runtime_state=runtime_state,
            portfolio=portfolio,
        )
        view_path = resolved(args.view_output) if args.view_output else state_path.parent / VIEW_NAME
        outputs = [state_path, view_path, binding_path]
        runtime_event_path = None
        planning_view_path = None
        if next_runtime is not None and next_portfolio is not None and runtime_event is not None:
            runtime_state_path = resolved(args.runtime_state)
            portfolio_path = resolved(args.portfolio)
            planning_view_path = (
                resolved(args.planning_view_output)
                if args.planning_view_output
                else runtime_state_path.parent / "prior_planning_view.md"
            )
            runtime_event_path = (
                resolved(args.runtime_event_output)
                if args.runtime_event_output
                else binding_path.parent / f"prior_runtime_event_round_{next_state['round']:04d}.json"
            )
            outputs.extend(
                [runtime_state_path, portfolio_path, planning_view_path, runtime_event_path]
            )
        elif args.runtime_event_output or args.planning_view_output:
            raise ValueError("control-arm update cannot write card-indexed runtime outputs")
        ensure_outputs(outputs, overwrite=args.overwrite)
        atomic_write_json(state_path, next_state)
        atomic_write_text(view_path, render_public_state(next_state))
        if next_runtime is not None and next_portfolio is not None and runtime_event is not None:
            atomic_write_json(runtime_state_path, next_runtime)
            atomic_write_json(portfolio_path, next_portfolio)
            atomic_write_text(
                planning_view_path,
                render_planning_view(next_runtime, next_portfolio),
            )
            atomic_write_json(runtime_event_path, runtime_event)
        # The verifier binding is the commit marker and is intentionally written last.
        atomic_write_json(binding_path, next_binding)
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    payload = {
        "status": "ok",
        "operation": "update",
        "round": next_state["round"],
        "state_output": str(state_path),
        "view_output": str(view_path),
        "binding_output": str(binding_path),
        "planning_view_output": str(planning_view_path) if planning_view_path else None,
        "runtime_event_output": str(runtime_event_path) if runtime_event_path else None,
        "public_state_hash": sha256_payload(next_state),
        "binding_hash": sha256_payload(next_binding),
    }
    print(json.dumps(payload, sort_keys=True))
    return 0


def validate_study(args: argparse.Namespace) -> int:
    try:
        state = load_json(args.state, "public run state")
        binding = load_json(args.binding, "public feedback binding")
        checked_adapter(args, binding)
        runtime_state, portfolio = runtime_inputs(args)
        if binding.get("arm") == ADAPTIVE_ARM and (runtime_state is None or portfolio is None):
            raise ValueError("ADAPTIVE_PRIOR validation requires --runtime-state and --portfolio")
        if binding.get("arm") != ADAPTIVE_ARM and (runtime_state is not None or portfolio is not None):
            raise ValueError("control-arm validation cannot receive adaptive runtime artifacts")
        state_result = validate_public_state(state)
        binding_result = validate_feedback_binding(
            binding,
            state=state,
            runtime_state=runtime_state,
            portfolio=portfolio,
        )
        envelope_result = None
        if args.envelope and state_result["status"] == "ok" and binding_result["status"] == "ok":
            envelope = load_json(args.envelope, "public feedback envelope")
            envelope_result = validate_public_feedback(
                envelope,
                state=state,
                binding=binding,
                runtime_state=runtime_state,
            )
    except (OSError, ValueError) as exc:
        return fail(str(exc))
    errors = state_result["errors"] + binding_result["errors"]
    if envelope_result is not None:
        errors.extend(envelope_result["errors"])
    payload = {
        "status": "ok" if not errors else "failed",
        "operation": "validate",
        "state_validation": state_result,
        "binding_validation": binding_result,
        "envelope_validation": envelope_result,
        "errors": errors,
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if not errors else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.operation == "init":
        return init_study(args)
    if args.operation == "update":
        return update_study(args)
    if args.operation == "validate":
        return validate_study(args)
    return fail(f"unsupported operation: {args.operation}")


if __name__ == "__main__":
    sys.exit(main())
