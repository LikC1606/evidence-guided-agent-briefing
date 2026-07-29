#!/usr/bin/env python3
"""Run the independent V12 conditional-novelty admission auditor."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.fixed_prior_admission import (
    ASSESSMENT_INPUT_FIELDS,
    NATIVE_RELATION_VALUES,
    SEPARATION_VALUES,
    TASK_OVERLAP_VALUES,
    build_fixed_prior_admission,
)
from scripts.fixed_task_prior import build_task_start_prior
from scripts.prior_source_robustness import neutralize_fragile_factors
from scripts.run_prior_compiler_codex import build_codex_command
from scripts.task_prior_contracts import atomic_write_json


AUDITOR_MODEL = "gpt-5.6-sol"
AUDITOR_REASONING = "xhigh"
FORBIDDEN_NATIVE_OUTCOME_KEYS = {
    "metric_value",
    "candidate_metric",
    "final_metric",
    "public_selection",
    "evaluation",
    "feedback",
    "treatment_arm",
}


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _contains_forbidden_key(value: object) -> bool:
    if isinstance(value, dict):
        if set(value).intersection(FORBIDDEN_NATIVE_OUTCOME_KEYS):
            return True
        return any(_contains_forbidden_key(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_forbidden_key(item) for item in value)
    return False


def admission_assessment_schema(factor_count: int) -> dict[str, object]:
    string = {"type": "string", "minLength": 1}
    fields = {
        "factor_id": string,
        "task_contract_overlap": {
            "type": "string",
            "enum": sorted(TASK_OVERLAP_VALUES),
        },
        "native_hypothesis_overlap": {
            "type": "string",
            "enum": sorted(NATIVE_RELATION_VALUES),
        },
        "decision_separation": {
            "type": "string",
            "enum": sorted(SEPARATION_VALUES),
        },
        "rationale": string,
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["assessments"],
        "properties": {
            "assessments": {
                "type": "array",
                "minItems": factor_count,
                "maxItems": factor_count,
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": sorted(ASSESSMENT_INPUT_FIELDS),
                    "properties": fields,
                },
            }
        },
    }


def render_admission_prompt(
    *,
    task_contract_path: Path,
    native_visible_contract_path: Path | None = None,
    prior_path: Path,
    decision_bridge_path: Path,
    native_hypothesis_path: Path,
    source_robustness_path: Path,
    response_path: Path,
) -> str:
    visible_contract = native_visible_contract_path or task_contract_path
    return f"""You are the independent EGAB V12 task-admission auditor.

Read exactly these frozen files:
- controller task contract and prior context: {task_contract_path}
- Native-visible task contract: {visible_contract}
- literature prior: {prior_path}
- decision bridge: {decision_bridge_path}
- Native round-1 scientific hypothesis: {native_hypothesis_path}
- source robustness: {source_robustness_path}

Write exactly one JSON object to {response_path} and create no other files. The
object has one `assessments` array and one row for every frozen factor. Each row
contains exactly: factor_id, task_contract_overlap, native_hypothesis_overlap,
decision_separation, and rationale.

Use `task_contract_overlap` only against the Native-visible task contract above;
controller-only fields in the full task contract are not Native knowledge. Use
overlap `present` when the same scientific mechanism is explicit, `partial`
when only part is explicit, and `absent` only when the source factor adds a
material scientific requirement. For `native_hypothesis_overlap`, use `opposing`
when Native explicitly commits to one state or mechanism family while the frozen
literature prior favors the competing state on the same latent axis. Opposing is
corrective prior information, not a collision. Use decision_separation `separating` only when
the rationale can name at least two materially different legal mechanism
families implementable through the declared edit surface and explain why the
true versus false state changes their expected-utility ordering. Use
`same_action` when both states still favor the same broad action, and `weak`
when the difference is ambiguous. Generic robustness, completion-mode
asymmetry, or an unobservable task label is not separating by itself. If the
agent cannot observe or act on the state and the same mechanism remains broadly
useful under both states, use `same_action` or `weak`. Judge executable
mechanisms, not wording.

Do not propose methods, edit factors, inspect source files, run the task, or use
endpoint results. This audit can only admit or reject the frozen task; it cannot
repair the prior. Return only a concise completion status after writing the file.
"""


def _write_failure_status(
    output: Path,
    *,
    task_id: str,
    model_invocations: int,
    output_transport: str,
    failure_stage: str,
    detail: object,
) -> None:
    atomic_write_json(
        output / "admission_status.json",
        {
            "contract_version": "egab.fixed_prior_admission_status.v1",
            "status": "failed",
            "task_id": task_id,
            "model_invocations": model_invocations,
            "automatic_retries": 0,
            "output_transport": output_transport,
            "treatment_generation_allowed": False,
            "failure": {"failure_stage": failure_stage, "detail": detail},
        },
    )


def run_admission_audit(
    *,
    package_root: Path,
    native_hypothesis_path: Path,
    native_visible_contract_path: Path | None = None,
    output_root: Path,
    codex_binary: Path = Path("codex"),
    codex_home: Path,
    model: str = AUDITOR_MODEL,
    reasoning: str = AUDITOR_REASONING,
    timeout_seconds: int = 900,
    assessment_replay: Path | None = None,
) -> dict[str, object]:
    if model != AUDITOR_MODEL or reasoning != AUDITOR_REASONING:
        raise ValueError(
            f"V12 admission requires {AUDITOR_MODEL} {AUDITOR_REASONING}"
        )
    package = package_root.expanduser().resolve()
    native_path = native_hypothesis_path.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"admission output already exists: {output}")
    output.mkdir(parents=True)
    task = _load_json(package / "task_contract.json")
    visible_contract_path = (
        native_visible_contract_path.expanduser().resolve()
        if native_visible_contract_path is not None
        else package / "task_contract.json"
    )
    visible_task = _load_json(visible_contract_path)
    if visible_task.get("task_id") != task.get("task_id"):
        raise ValueError("Native-visible task contract mismatch")
    latent = _load_json(package / "latent_prior.json")
    bridge = _load_json(package / "factor_decision_bridge.json")
    robustness = _load_json(package / "prior_robustness.json")
    native = _load_json(native_path)
    if native.get("task_id") != task.get("task_id") or native.get("round") != 1:
        raise ValueError("admission requires the matching Native round-1 hypothesis")
    if _contains_forbidden_key(native):
        raise ValueError("Native admission artifact contains outcome information")
    prior = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    prior = neutralize_fragile_factors(prior, robustness)
    atomic_write_json(output / "literature_prior.frozen.json", prior)
    atomic_write_json(output / "task_contract.frozen.json", task)
    atomic_write_json(output / "native_visible_task_contract.frozen.json", visible_task)
    atomic_write_json(output / "decision_bridge.frozen.json", bridge)
    atomic_write_json(output / "native_hypothesis.frozen.json", native)
    atomic_write_json(output / "source_robustness.frozen.json", robustness)
    schema_path = output / "admission_assessments.schema.json"
    response_path = output / "admission_assessments.json"

    model_invocations = 0
    output_transport = "replay" if assessment_replay is not None else "workspace_files"
    if assessment_replay is not None:
        replay = _load_json(assessment_replay.expanduser().resolve())
        atomic_write_json(response_path, replay)
    else:
        prompt = render_admission_prompt(
            task_contract_path=output / "task_contract.frozen.json",
            native_visible_contract_path=output / "native_visible_task_contract.frozen.json",
            prior_path=output / "literature_prior.frozen.json",
            decision_bridge_path=output / "decision_bridge.frozen.json",
            native_hypothesis_path=output / "native_hypothesis.frozen.json",
            source_robustness_path=output / "source_robustness.frozen.json",
            response_path=response_path,
        )
        files_before_model = {
            path.relative_to(output).as_posix()
            for path in output.rglob("*")
            if path.is_file()
        }
        command = build_codex_command(
            codex_binary=codex_binary,
            workspace=output,
            model=model,
            reasoning=reasoning,
            prompt=prompt,
        )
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
            returncode: int | None = completed.returncode
            timed_out = False
        except subprocess.TimeoutExpired as exc:
            stdout = str(exc.stdout or "")
            stderr = str(exc.stderr or "")
            returncode = None
            timed_out = True
        files_after_model = {
            path.relative_to(output).as_posix()
            for path in output.rglob("*")
            if path.is_file()
        }
        (output / "auditor.stdout.jsonl").write_text(
            stdout, encoding="utf-8"
        )
        (output / "auditor.stderr.log").write_text(
            stderr, encoding="utf-8"
        )
        model_invocations = 1
        expected_files = {*files_before_model, response_path.name}
        if returncode != 0 or files_after_model != expected_files:
            detail = {
                "returncode": returncode,
                "timed_out": timed_out,
                "created_files": sorted(files_after_model - files_before_model),
            }
            atomic_write_json(
                schema_path, admission_assessment_schema(len(prior["factors"]))
            )
            _write_failure_status(
                output,
                task_id=str(task["task_id"]),
                model_invocations=model_invocations,
                output_transport=output_transport,
                failure_stage="model_or_output_integrity",
                detail=detail,
            )
            raise RuntimeError(f"admission auditor failed: {returncode}")
    atomic_write_json(schema_path, admission_assessment_schema(len(prior["factors"])))
    try:
        response = _load_json(response_path)
        assessments = response.get("assessments")
        if not isinstance(assessments, list) or not all(
            isinstance(row, dict) for row in assessments
        ):
            raise ValueError("admission auditor response requires assessments")
        audit = build_fixed_prior_admission(
            prior=prior,
            decision_bridge=bridge,
            task_contract=task,
            native_hypothesis=native,
            source_robustness=robustness,
            assessments=assessments,
            auditor_model=model,
            auditor_reasoning_effort=reasoning,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        _write_failure_status(
            output,
            task_id=str(task["task_id"]),
            model_invocations=model_invocations,
            output_transport=output_transport,
            failure_stage="output_validation",
            detail=f"{type(exc).__name__}: {exc}",
        )
        raise
    atomic_write_json(output / "admission_audit.json", audit)
    atomic_write_json(
        output / "admission_status.json",
        {
            "contract_version": "egab.fixed_prior_admission_status.v1",
            "status": audit["status"],
            "task_id": audit["task_id"],
            "model_invocations": model_invocations,
            "automatic_retries": 0,
            "output_transport": output_transport,
            "treatment_generation_allowed": audit["status"] == "admitted",
        },
    )
    return audit


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", required=True, type=Path)
    parser.add_argument("--native-hypothesis", required=True, type=Path)
    parser.add_argument("--native-visible-contract", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--codex-binary", type=Path, default=Path("codex"))
    parser.add_argument(
        "--codex-home",
        type=Path,
        default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")),
    )
    parser.add_argument("--model", default=AUDITOR_MODEL)
    parser.add_argument("--reasoning", default=AUDITOR_REASONING)
    parser.add_argument("--timeout-seconds", type=int, default=900)
    parser.add_argument("--assessment-replay", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    audit = run_admission_audit(
        package_root=args.package,
        native_hypothesis_path=args.native_hypothesis,
        native_visible_contract_path=args.native_visible_contract,
        output_root=args.output,
        codex_binary=args.codex_binary,
        codex_home=args.codex_home,
        model=args.model,
        reasoning=args.reasoning,
        timeout_seconds=args.timeout_seconds,
        assessment_replay=args.assessment_replay,
    )
    print(json.dumps(audit, ensure_ascii=False, sort_keys=True))
    return 0 if audit["status"] == "admitted" else 2


if __name__ == "__main__":
    raise SystemExit(main())
