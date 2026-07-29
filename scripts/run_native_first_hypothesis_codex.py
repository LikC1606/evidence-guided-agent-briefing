#!/usr/bin/env python3
"""Capture a treatment-blind AutoResearch first hypothesis for V12 admission."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evidence_use_contracts import validate_scientific_hypothesis
from scripts.run_prior_compiler_codex import build_codex_command
from scripts.task_prior_contracts import atomic_write_json


MODEL = "gpt-5.6-terra"
REASONING = "medium"
FORBIDDEN_PATH_PARTS = {
    "admission",
    "arm_artifacts",
    "evidence",
    "hidden",
    "owner_eval",
    "prior",
    "results",
    "treatment",
}
FORBIDDEN_OUTCOME_FIELDS = {
    "candidate_metric",
    "evaluation",
    "feedback",
    "final_metric",
    "metric_value",
    "public_selection",
    "treatment_arm",
}


def _load_object(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _workspace_hashes(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _stage_visible_workspace(
    source: Path, output: Path, visible_files: tuple[str, ...]
) -> Path:
    staged = output / "visible_task"
    staged.mkdir()
    for relative in visible_files:
        source_path = source / relative
        destination = staged / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, destination)
    return staged


def _contains_forbidden_outcome(value: object) -> bool:
    if isinstance(value, dict):
        if set(value).intersection(FORBIDDEN_OUTCOME_FIELDS):
            return True
        return any(_contains_forbidden_outcome(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_forbidden_outcome(item) for item in value)
    return False


def _captured_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def audit_native_workspace(root: Path, visible_files: tuple[str, ...]) -> list[str]:
    errors: list[str] = []
    actual = {
        path.relative_to(root).as_posix()
        for path in root.rglob("*")
        if path.is_file()
    }
    if actual != set(visible_files):
        errors.append("Native workspace files do not match the visible-file declaration")
    for relative in actual:
        parts = {part.casefold() for part in Path(relative).parts}
        overlap = parts.intersection(FORBIDDEN_PATH_PARTS)
        if overlap:
            errors.append(
                f"Native workspace contains forbidden path component: {relative}"
            )
    return errors


def render_native_prompt(
    *,
    workspace: Path,
    task_id: str,
    metric_key: str,
    metric_direction: str,
    allowed_edit_surface: tuple[str, ...],
    visible_files: tuple[str, ...],
    response_path: Path,
) -> str:
    files = "\n".join(f"- {workspace / name}" for name in visible_files)
    return f"""You are AutoResearch generating its treatment-blind first scientific hypothesis.

Read exactly these agent-visible task files and no others:
{files}

The task ID is {task_id}. The primary metric is {metric_key}, whose desired
direction is {metric_direction}. The allowed edit surface is
{json.dumps(list(allowed_edit_surface))}.

Write exactly one JSON object to {response_path} and create no other files.
The object must contain exactly: contract_version, task_id, round,
hypothesis_id, statement, mechanism, predicted_direction, metric_key,
falsification_threshold, normalization_scale, reference_kind,
allowed_edit_surface, and isolation_reason. Register one specific, falsifiable,
mechanism-level hypothesis that you would test first in the open implementation
space. This is hypothesis registration only: do not edit files in the task
workspace, execute code, run an evaluator, search the network, inspect prior or
evidence artifacts, or report endpoint outcomes. Set round to 1 and
contract_version to egab.scientific_hypothesis.v1. The allowed_edit_surface
field must exactly match the declared list. falsification_threshold and
normalization_scale must each be finite positive JSON numbers, never strings;
for a speedup ratio normalized to its frozen reference, normalization_scale is
1.0. predicted_direction and metric_key must exactly match the declarations
above. Return only a concise completion status after writing the file.
"""


def run_native_first_hypothesis(
    *,
    workspace: Path,
    output_root: Path,
    task_id: str,
    metric_key: str,
    metric_direction: str,
    allowed_edit_surface: tuple[str, ...],
    visible_files: tuple[str, ...],
    codex_binary: Path = Path("codex"),
    codex_home: Path,
    model: str = MODEL,
    reasoning: str = REASONING,
    timeout_seconds: int = 900,
    response_replay: Path | None = None,
) -> dict[str, object]:
    if model != MODEL or reasoning != REASONING:
        raise ValueError(f"V12 Native screen requires {MODEL} {REASONING}")
    if metric_direction not in {"increase", "decrease"}:
        raise ValueError("metric direction must be increase or decrease")
    source = workspace.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"Native screen output already exists: {output}")
    if not source.is_dir():
        raise FileNotFoundError(source)
    if output.is_relative_to(source):
        raise ValueError("Native screen output must be outside the visible workspace")
    workspace_errors = audit_native_workspace(source, visible_files)
    if workspace_errors:
        raise ValueError("; ".join(workspace_errors))
    before = _workspace_hashes(source)
    output.mkdir(parents=True)
    staged_workspace = _stage_visible_workspace(source, output, visible_files)
    staged_before = _workspace_hashes(staged_workspace)
    if staged_before != before:
        raise RuntimeError("Native visible-task snapshot does not match its source")
    schema_path = output / "scientific_hypothesis.schema.json"
    response_path = output / "native_hypothesis.json"
    schema = _load_object(
        Path(__file__).resolve().parents[1]
        / "schemas"
        / "scientific_hypothesis.schema.json"
    )
    model_invocations = 0
    started = time.perf_counter()
    process_failure: dict[str, object] | None = None
    if response_replay is not None:
        replay = _load_object(response_replay.expanduser().resolve())
        atomic_write_json(response_path, replay)
    else:
        prompt = render_native_prompt(
            workspace=staged_workspace,
            task_id=task_id,
            metric_key=metric_key,
            metric_direction=metric_direction,
            allowed_edit_surface=allowed_edit_surface,
            visible_files=visible_files,
            response_path=response_path,
        )
        command = build_codex_command(
            codex_binary=codex_binary,
            workspace=output,
            model=model,
            reasoning=reasoning,
            prompt=prompt,
        )
        files_before_model = {
            path.relative_to(output).as_posix()
            for path in output.rglob("*")
            if path.is_file()
        }
        environment = dict(os.environ)
        environment["CODEX_HOME"] = str(codex_home.expanduser().resolve())
        try:
            completed = subprocess.run(
                command,
                cwd=output,
                env=environment,
                text=True,
                encoding="utf-8",
                errors="replace",
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout_seconds,
            )
            stdout = completed.stdout
            stderr = completed.stderr
            return_code: int | None = completed.returncode
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            stdout = _captured_text(exc.stdout)
            stderr = _captured_text(exc.stderr)
            return_code = None
            timed_out = True
        files_after_model = {
            path.relative_to(output).as_posix()
            for path in output.rglob("*")
            if path.is_file()
        }
        (output / "native_screen.stdout.jsonl").write_text(
            stdout, encoding="utf-8"
        )
        (output / "native_screen.stderr.log").write_text(
            stderr, encoding="utf-8"
        )
        model_invocations = 1
        if return_code != 0:
            process_failure = {
                "failure_stage": "model",
                "return_code": return_code,
                "timed_out": timed_out,
            }
        else:
            expected_files = {*files_before_model, response_path.name}
            if files_after_model != expected_files:
                process_failure = {
                    "failure_stage": "model_output_integrity",
                    "return_code": return_code,
                    "timed_out": timed_out,
                    "created_files": sorted(files_after_model - files_before_model),
                }

    atomic_write_json(schema_path, schema)
    after = _workspace_hashes(source)
    workspace_modified = after != before
    staged_after = _workspace_hashes(staged_workspace)
    staged_workspace_modified = staged_after != staged_before
    if process_failure is not None or workspace_modified or staged_workspace_modified:
        failure_status: dict[str, object] = {
            "contract_version": "egab.native_first_hypothesis_status.v1",
            "status": "failed",
            "framework": "autoresearch",
            "task_id": task_id,
            "round": 1,
            "model": model,
            "reasoning_effort": reasoning,
            "model_invocations": model_invocations,
            "automatic_retries": 0,
            "output_transport": (
                "replay" if response_replay is not None else "workspace_files"
            ),
            "treatment_information_seen": False,
            "endpoint_outcomes_seen": False,
            "visible_file_sha256_before": before,
            "visible_file_sha256_after": after,
            "workspace_modified": workspace_modified,
            "staged_visible_file_sha256_before": staged_before,
            "staged_visible_file_sha256_after": staged_after,
            "staged_workspace_modified": staged_workspace_modified,
            "wall_time_seconds": time.perf_counter() - started,
            "failure": process_failure
            or {"failure_stage": "workspace_integrity"},
        }
        atomic_write_json(output / "native_screen_status.json", failure_status)
        if workspace_modified:
            raise RuntimeError("Native first-hypothesis screen modified visible task files")
        if staged_workspace_modified:
            raise RuntimeError("Native first-hypothesis screen modified its visible snapshot")
        raise RuntimeError(
            "Native first-hypothesis screen failed: "
            f"{process_failure['return_code']}"
        )
    validation_errors: list[str] = []
    try:
        hypothesis = _load_object(response_path)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        hypothesis = {}
        validation_errors.append(f"native hypothesis is unreadable: {type(exc).__name__}")
    if hypothesis and _contains_forbidden_outcome(hypothesis):
        validation_errors.append("Native first hypothesis contains outcome information")
    if hypothesis:
        validation_errors.extend(
            validate_scientific_hypothesis(
                hypothesis,
                task_id=task_id,
                round_index=1,
                allowed_edit_surface=list(allowed_edit_surface),
            )
        )
        if hypothesis.get("metric_key") != metric_key:
            validation_errors.append("Native first hypothesis metric key mismatch")
        if hypothesis.get("predicted_direction") != metric_direction:
            validation_errors.append("Native first hypothesis metric direction mismatch")
    errors = list(dict.fromkeys(validation_errors))
    if errors:
        validation_status: dict[str, object] = {
            "contract_version": "egab.native_first_hypothesis_status.v1",
            "status": "failed",
            "framework": "autoresearch",
            "task_id": task_id,
            "round": 1,
            "model": model,
            "reasoning_effort": reasoning,
            "model_invocations": model_invocations,
            "automatic_retries": 0,
            "output_transport": (
                "replay" if response_replay is not None else "workspace_files"
            ),
            "treatment_information_seen": False,
            "endpoint_outcomes_seen": _contains_forbidden_outcome(hypothesis),
            "visible_file_sha256_before": before,
            "visible_file_sha256_after": after,
            "workspace_modified": workspace_modified,
            "wall_time_seconds": time.perf_counter() - started,
            "failure": {
                "failure_stage": "output_validation",
                "errors": errors,
            },
        }
        atomic_write_json(output / "native_screen_status.json", validation_status)
        raise ValueError("; ".join(errors))
    status: dict[str, object] = {
        "contract_version": "egab.native_first_hypothesis_status.v1",
        "status": "ok",
        "framework": "autoresearch",
        "task_id": task_id,
        "round": 1,
        "model": model,
        "reasoning_effort": reasoning,
        "model_invocations": model_invocations,
        "automatic_retries": 0,
        "output_transport": (
            "replay" if response_replay is not None else "workspace_files"
        ),
        "treatment_information_seen": False,
        "endpoint_outcomes_seen": False,
        "visible_file_sha256": before,
        "staged_visible_file_sha256": staged_before,
        "visible_snapshot_path": "visible_task",
        "hypothesis_sha256": _sha256(response_path),
        "wall_time_seconds": time.perf_counter() - started,
    }
    atomic_write_json(output / "native_screen_status.json", status)
    return status


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--metric-key", required=True)
    parser.add_argument(
        "--metric-direction", required=True, choices=["increase", "decrease"]
    )
    parser.add_argument("--allowed-edit", action="append", required=True)
    parser.add_argument("--visible-file", action="append", required=True)
    parser.add_argument("--codex-binary", type=Path, default=Path("codex"))
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")),
    )
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--reasoning", default=REASONING)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--response-replay", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    status = run_native_first_hypothesis(
        workspace=args.workspace,
        output_root=args.output,
        task_id=args.task_id,
        metric_key=args.metric_key,
        metric_direction=args.metric_direction,
        allowed_edit_surface=tuple(args.allowed_edit),
        visible_files=tuple(args.visible_file),
        codex_binary=args.codex_binary,
        codex_home=args.codex_home,
        model=args.model,
        reasoning=args.reasoning,
        timeout_seconds=args.timeout_seconds,
        response_replay=args.response_replay,
    )
    print(json.dumps(status, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
