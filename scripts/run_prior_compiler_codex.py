#!/usr/bin/env python3
"""Run one isolated local Codex Prior Compiler stage or replay recorded output."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Mapping
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prior_compiler_prompts import (
    evidence_and_prior_prompt,
    query_generation_prompt,
    source_selection_prompt,
)
from scripts.multiv1_prior import validate_multiv1_candidate
from scripts.task_prior_contracts import atomic_write_json, validate_query_plan


STAGE_OUTPUTS = {
    "query-generation": ("queries.json",),
    "source-selection": ("source_selection.json",),
    "evidence-prior": ("evidence_candidates.json", "prior_candidate.json"),
    "evidence-belief": (
        "evidence_candidates.json",
        "claim_candidates.json",
        "claims_assessments.json",
    ),
    "evidence-latent": (
        "evidence_candidates.json",
        "property_candidates.json",
        "property_assessments.json",
    ),
    "evidence-decision": (
        "evidence_candidates.json",
        "property_candidates.json",
        "property_assessments.json",
    ),
    "evidence-multiv1": ("evidence_candidates.json", "multiv1_candidate.json"),
}

REPLAY_STATUS_NAME = "prior_compiler_stage_status.json"


def hash_input_paths(paths: Mapping[str, Path]) -> dict[str, str]:
    """Hash named compiler inputs without binding a replay to absolute paths."""
    hashes: dict[str, str] = {}
    for label, raw_path in sorted(paths.items()):
        path = raw_path.resolve()
        if path.is_file():
            hashes[label] = hashlib.sha256(path.read_bytes()).hexdigest()
            continue
        if path.is_dir():
            files = sorted(
                item
                for item in path.rglob("*")
                if item.is_file() and ".git" not in item.relative_to(path).parts
            )
            if not files:
                raise ValueError(f"compiler input directory is empty: {label}")
            for item in files:
                relative = item.relative_to(path).as_posix()
                content = item.read_bytes()
                if item.name == "source.json":
                    payload = json.loads(content.decode("utf-8"))
                    if not isinstance(payload, dict):
                        raise ValueError(f"source record must be an object: {relative}")
                    payload.pop("retrieved_at", None)
                    content = json.dumps(
                        payload,
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode("utf-8")
                hashes[f"{label}/{relative}"] = hashlib.sha256(content).hexdigest()
            continue
        raise FileNotFoundError(f"compiler input does not exist: {label}")
    if not hashes:
        raise ValueError("compiler inputs cannot be empty")
    return hashes


def task_belief_bundle_schema() -> dict[str, object]:
    string = {"type": "string", "minLength": 1}
    single_line_string = {"type": "string", "minLength": 1, "pattern": r"^[^\r\n]+$"}
    string_list = {"type": "array", "minItems": 1, "items": string}
    evidence_fields = {
        "evidence_id": string,
        "source_id": string,
        "evidence_kind": {"type": "string", "enum": ["fact", "inference", "proposal"]},
        "claim": string,
        "quote": single_line_string,
        "locator": {
            "type": "object",
            "additionalProperties": False,
            "required": ["artifact"],
            "properties": {
                "artifact": string,
                "page": {"type": "integer", "minimum": 1},
            },
        },
        "task_relation": string,
        "route_implication": string,
        "limitations": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "review_status": {"type": "string", "enum": ["accepted"]},
    }
    claim_fields = {
        "claim_id": string,
        "claim_role": {
            "type": "string",
            "enum": ["mechanism_prior", "procedure_guardrail"],
        },
        "statement": string,
        "scope_conditions": string_list,
        "predicted_observation": string,
        "metric_direction": {"type": "string", "enum": ["increase", "decrease"]},
        "evidence_ids": string_list,
        "required_capabilities": string_list,
        "intervention_dimension": string,
        "forbidden_edit_markers": string_list,
    }
    assessment_fields = {
        "claim_id": string,
        "evidence_id": string,
        "relevance": {"type": "number", "minimum": 0, "maximum": 1},
        "scope_match": {"type": "number", "minimum": 0, "maximum": 1},
        "directional_support": {"type": "number", "minimum": -1, "maximum": 1},
    }

    def strict_object(properties: dict[str, object]) -> dict[str, object]:
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(properties),
            "properties": properties,
        }

    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["evidence", "claims", "assessments"],
        "properties": {
            "evidence": {
                "type": "array",
                "minItems": 5,
                "maxItems": 8,
                "items": strict_object(evidence_fields),
            },
            "claims": {
                "type": "array",
                "minItems": 5,
                "maxItems": 5,
                "items": strict_object(claim_fields),
            },
            "assessments": {
                "type": "array",
                "minItems": 1,
                "items": strict_object(assessment_fields),
            },
        },
    }


def latent_prior_bundle_schema(
    *, decision_separating: bool = False
) -> dict[str, object]:
    string = {"type": "string", "minLength": 1}
    string_list = {"type": "array", "minItems": 1, "items": string}

    def strict_object(properties: dict[str, object]) -> dict[str, object]:
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(properties),
            "properties": properties,
        }

    evidence_fields = {
        "evidence_id": string,
        "source_id": string,
        "evidence_kind": {"type": "string", "enum": ["fact", "inference", "proposal"]},
        "claim": string,
        "quote": string,
        "locator": {
            "type": "object",
            "additionalProperties": False,
            "required": ["artifact"],
            "properties": {
                "artifact": string,
                "page": {"type": "integer", "minimum": 1},
            },
        },
        "task_relation": string,
        "route_implication": string,
        "limitations": {"type": "array", "items": string},
        "confidence": {"type": "string", "enum": ["low", "medium", "high"]},
        "review_status": {"type": "string", "enum": ["accepted"]},
    }
    property_fields = {
        "property_id": string,
        "property_type": {
            "type": "string",
            "enum": ["property", "mechanism", "assumption", "failure_mode"],
        },
        "proposition": string,
        "scope_conditions": string_list,
        "observable_implications": string_list,
        "evidence_ids": string_list,
    }
    if decision_separating:
        property_fields.update(
            {
                "utility_if_true": string,
                "utility_if_false": string,
                "discriminating_observation": string,
            }
        )
    assessment_fields = {
        "property_id": string,
        "evidence_id": string,
        "relevance": {"type": "number", "minimum": 0, "maximum": 1},
        "scope_match": {"type": "number", "minimum": 0, "maximum": 1},
        "directional_support": {"type": "number", "minimum": -1, "maximum": 1},
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["evidence", "properties", "assessments"],
        "properties": {
            "evidence": {
                "type": "array",
                "minItems": 5,
                "maxItems": 8,
                "items": strict_object(evidence_fields),
            },
            "properties": {
                "type": "array",
                "minItems": 0,
                "maxItems": 3 if decision_separating else 5,
                "items": strict_object(property_fields),
            },
            "assessments": {
                "type": "array",
                "minItems": 0,
                "items": strict_object(assessment_fields),
            },
        },
    }


def build_codex_command(
    *,
    codex_binary: Path,
    workspace: Path,
    model: str,
    reasoning: str,
    prompt: str,
    output_schema: Path | None = None,
    output_last_message: Path | None = None,
) -> list[str]:
    command = [
        str(codex_binary),
        "exec",
        "--json",
        "--ephemeral",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--color",
        "never",
        "--model",
        model,
        "--sandbox",
        "workspace-write",
        "--cd",
        str(workspace),
        "-c",
        f'model_reasoning_effort="{reasoning}"',
        "-c",
        "features.apps=false",
        "-c",
        "features.plugins=false",
        "-c",
        "features.remote_plugin=false",
    ]
    if output_schema is not None:
        command.extend(["--output-schema", str(output_schema)])
    if output_last_message is not None:
        command.extend(["--output-last-message", str(output_last_message)])
    command.append(prompt)
    return command


def configured_codex_model(codex_home: Path) -> str:
    config_path = codex_home / "config.toml"
    if not config_path.is_file():
        raise FileNotFoundError(f"Codex config not found: {config_path}")
    text = config_path.read_text(encoding="utf-8")
    match = re.search(r"(?m)^\s*model\s*=\s*['\"]([^'\"]+)['\"]\s*(?:#.*)?$", text)
    if not match:
        raise ValueError(f"Codex model is not configured in {config_path}")
    return match.group(1)


def replay_stage_outputs(stage: str, replay_dir: Path, workspace: Path) -> list[Path]:
    if stage not in STAGE_OUTPUTS:
        raise ValueError(f"unknown compiler stage: {stage}")
    expected = set(STAGE_OUTPUTS[stage])
    actual = {path.name for path in replay_dir.glob("*.json")}
    missing = expected - actual
    unexpected = actual - expected - {REPLAY_STATUS_NAME}
    if missing or unexpected:
        raise ValueError(
            f"unexpected replay outputs: expected {sorted(expected)}, got {sorted(actual)}"
        )
    workspace.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []
    for name in STAGE_OUTPUTS[stage]:
        payload = json.loads((replay_dir / name).read_text(encoding="utf-8"))
        target = workspace / name
        atomic_write_json(target, payload)
        copied.append(target)
    return copied


def _validate_replay_inputs(
    stage: str,
    replay_dir: Path,
    input_sha256: Mapping[str, str],
) -> None:
    status_path = replay_dir / REPLAY_STATUS_NAME
    if not status_path.is_file():
        raise ValueError(
            f"replay input binding is missing for {stage}: {REPLAY_STATUS_NAME} is required"
        )
    status = json.loads(status_path.read_text(encoding="utf-8"))
    if not isinstance(status, dict) or status.get("stage") != stage:
        raise ValueError(f"replay input binding has the wrong stage for {stage}")
    if status.get("input_sha256") != dict(input_sha256):
        raise ValueError(f"replay input snapshot mismatch for {stage}")
    output_hashes = status.get("output_sha256")
    expected_outputs = set(STAGE_OUTPUTS[stage])
    if not isinstance(output_hashes, dict) or set(output_hashes) != expected_outputs:
        raise ValueError(f"replay output binding is incomplete for {stage}")
    for name in STAGE_OUTPUTS[stage]:
        path = replay_dir / name
        if not path.is_file() or _file_hash(path) != output_hashes[name]:
            raise ValueError(f"replay output snapshot mismatch for {stage}: {name}")


def _validate_declared_outputs(stage: str, workspace: Path) -> list[Path]:
    outputs = [workspace / name for name in STAGE_OUTPUTS[stage]]
    missing = [path.name for path in outputs if not path.is_file()]
    if missing:
        raise ValueError(f"missing compiler outputs: {', '.join(missing)}")
    payloads = {
        path.name: json.loads(path.read_text(encoding="utf-8")) for path in outputs
    }
    if stage in {"evidence-belief", "evidence-latent", "evidence-decision"}:
        expected_roots = {
            "evidence_candidates.json": "evidence",
        }
        expected_roots.update(
            {
                "claim_candidates.json": "claims",
                "claims_assessments.json": "assessments",
            }
            if stage == "evidence-belief"
            else {
                "property_candidates.json": "properties",
                "property_assessments.json": "assessments",
            }
        )
        for name, root_key in expected_roots.items():
            payload = payloads[name]
            if (
                not isinstance(payload, dict)
                or set(payload) != {root_key}
                or not isinstance(payload[root_key], list)
            ):
                raise ValueError(
                    f"{name} must use a root object containing only {root_key}"
                )
        if stage in {"evidence-latent", "evidence-decision"}:
            properties = payloads["property_candidates.json"]["properties"]
            maximum = 3 if stage == "evidence-decision" else 5
            if not 0 <= len(properties) <= maximum:
                bound = "three" if stage == "evidence-decision" else "five"
                raise ValueError(
                    f"{stage} must produce zero to {bound} latent properties"
                )
    if stage == "evidence-multiv1":
        evidence_payload = payloads["evidence_candidates.json"]
        if (
            not isinstance(evidence_payload, dict)
            or set(evidence_payload) != {"evidence"}
            or not isinstance(evidence_payload["evidence"], list)
        ):
            raise ValueError("evidence_candidates.json must contain only evidence")
        candidate_payload = payloads["multiv1_candidate.json"]
        errors = validate_multiv1_candidate(candidate_payload)
        if errors:
            raise ValueError("; ".join(errors))
    if stage == "query-generation":
        query_plan = json.loads(outputs[0].read_text(encoding="utf-8"))
        errors = validate_query_plan(query_plan)
        if errors:
            raise ValueError("; ".join(errors))
    return outputs


def _materialize_task_belief_bundle(workspace: Path) -> None:
    bundle_path = workspace / "compiler_bundle.json"
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    expected = {"evidence", "claims", "assessments"}
    if not isinstance(bundle, dict) or set(bundle) != expected:
        raise ValueError("task-belief compiler bundle has invalid root fields")
    for key in expected:
        if not isinstance(bundle[key], list):
            raise ValueError(f"task-belief compiler bundle {key} must be a list")
    atomic_write_json(
        workspace / "evidence_candidates.json", {"evidence": bundle["evidence"]}
    )
    atomic_write_json(workspace / "claim_candidates.json", {"claims": bundle["claims"]})
    atomic_write_json(
        workspace / "claims_assessments.json", {"assessments": bundle["assessments"]}
    )


def _materialize_latent_prior_bundle(workspace: Path) -> None:
    bundle_path = workspace / "compiler_bundle.json"
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    expected = {"evidence", "properties", "assessments"}
    if not isinstance(bundle, dict) or set(bundle) != expected:
        raise ValueError("latent-prior compiler bundle has invalid root fields")
    for key in expected:
        if not isinstance(bundle[key], list):
            raise ValueError(f"latent-prior compiler bundle {key} must be a list")
    atomic_write_json(
        workspace / "evidence_candidates.json", {"evidence": bundle["evidence"]}
    )
    atomic_write_json(
        workspace / "property_candidates.json", {"properties": bundle["properties"]}
    )
    atomic_write_json(
        workspace / "property_assessments.json", {"assessments": bundle["assessments"]}
    )


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _captured_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def run_prior_compiler_stage(
    *,
    stage: str,
    workspace: Path,
    model: str,
    reasoning: str,
    prompt: str,
    replay_dir: Path | None = None,
    codex_binary: Path = Path("codex"),
    codex_home: Path | None = None,
    timeout_seconds: int = 1800,
    input_sha256: Mapping[str, str] | None = None,
) -> dict[str, object]:
    if stage not in STAGE_OUTPUTS:
        raise ValueError(f"unknown compiler stage: {stage}")
    workspace.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    mode = "replay" if replay_dir is not None else "codex"
    output_transport = "replay" if replay_dir is not None else "workspace_files"
    model_invocations = 0
    command_metadata: list[str] = []
    timed_out_after_outputs = False
    configured_default_model: str | None = None
    bound_inputs = dict(input_sha256 or {})
    if replay_dir is not None:
        if bound_inputs:
            _validate_replay_inputs(stage, replay_dir, bound_inputs)
        replay_stage_outputs(stage, replay_dir, workspace)
    else:
        if codex_home is None:
            raise ValueError("codex_home is required in real mode")
        configured_default_model = configured_codex_model(codex_home)
        command = build_codex_command(
            codex_binary=codex_binary,
            workspace=workspace,
            model=model,
            reasoning=reasoning,
            prompt=prompt,
        )
        env = dict(os.environ)
        env["CODEX_HOME"] = str(codex_home.resolve())
        model_invocations = 1
        try:
            completed = subprocess.run(
                command,
                env=env,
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
        except subprocess.TimeoutExpired as exc:
            stdout = _captured_text(exc.stdout)
            stderr = _captured_text(exc.stderr)
            returncode = None
            (workspace / "prior_compiler_stdout.jsonl").write_text(
                stdout, encoding="utf-8"
            )
            (workspace / "prior_compiler_stderr.log").write_text(
                stderr, encoding="utf-8"
            )
            try:
                _validate_declared_outputs(stage, workspace)
            except (OSError, ValueError, json.JSONDecodeError):
                raise exc
            timed_out_after_outputs = True
        (workspace / "prior_compiler_stdout.jsonl").write_text(
            stdout, encoding="utf-8"
        )
        (workspace / "prior_compiler_stderr.log").write_text(stderr, encoding="utf-8")
        command_metadata = [*command[:-1], "<prompt omitted>"]
        if returncode not in {0, None}:
            status = {
                "contract_version": "egab.prior_compiler_stage_status.v1",
                "status": "failed",
                "stage": stage,
                "mode": mode,
                "output_transport": output_transport,
                "model": model,
                "configured_default_model": configured_default_model,
                "reasoning": reasoning,
                "model_invocations": model_invocations,
                "automatic_retries": 0,
                "returncode": returncode,
                "timed_out_after_outputs": False,
                "duration_seconds": round(time.perf_counter() - started, 6),
                "command": command_metadata,
                "input_sha256": bound_inputs,
                "output_sha256": {},
            }
            atomic_write_json(workspace / "prior_compiler_stage_status.json", status)
            raise RuntimeError(f"Prior Compiler stage failed: {stage}")

    outputs = _validate_declared_outputs(stage, workspace)
    status = {
        "contract_version": "egab.prior_compiler_stage_status.v1",
        "status": "ok",
        "stage": stage,
        "mode": mode,
        "output_transport": output_transport,
        "model": model,
        "configured_default_model": configured_default_model,
        "reasoning": reasoning,
        "model_invocations": model_invocations,
        "automatic_retries": 0,
        "returncode": None if timed_out_after_outputs else 0,
        "timed_out_after_outputs": timed_out_after_outputs,
        "duration_seconds": round(time.perf_counter() - started, 6),
        "command": command_metadata,
        "input_sha256": bound_inputs,
        "output_sha256": {path.name: _file_hash(path) for path in outputs},
    }
    atomic_write_json(workspace / "prior_compiler_stage_status.json", status)
    return status


def parse_args(
    argv: list[str] | None = None, *, fixed_stage: str | None = None
) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    if fixed_stage is None:
        parser.add_argument("--stage", required=True, choices=sorted(STAGE_OUTPUTS))
    else:
        if fixed_stage not in STAGE_OUTPUTS:
            raise ValueError(f"unsupported fixed Prior Compiler stage: {fixed_stage}")
        parser.set_defaults(stage=fixed_stage)
    parser.add_argument("--workspace", required=True, type=Path)
    parser.add_argument("--task-contract", required=True, type=Path)
    parser.add_argument("--queries", type=Path)
    parser.add_argument("--candidates", type=Path)
    parser.add_argument("--sources", type=Path)
    parser.add_argument("--replay-dir", type=Path)
    parser.add_argument("--codex-binary", type=Path, default=Path("codex"))
    parser.add_argument(
        "--codex-home", type=Path, default=Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning", default="xhigh")
    parser.add_argument("--timeout-seconds", type=int, default=1800)
    return parser.parse_args(argv)


def _prompt_for_args(args: argparse.Namespace) -> str:
    if args.stage == "query-generation":
        return query_generation_prompt(args.task_contract)
    if args.stage == "source-selection":
        if args.candidates is None:
            raise ValueError("--candidates is required for source-selection")
        return source_selection_prompt(args.task_contract, args.candidates, args.queries)
    if args.sources is None:
        raise ValueError("--sources is required for evidence-prior")
    if args.stage == "evidence-belief":
        return evidence_and_prior_prompt(
            args.task_contract,
            args.sources,
            prior_mode="dynamic-task-belief",
        )
    if args.stage == "evidence-latent":
        return evidence_and_prior_prompt(
            args.task_contract,
            args.sources,
            prior_mode="latent-scientific-prior",
        )
    if args.stage == "evidence-decision":
        return evidence_and_prior_prompt(
            args.task_contract,
            args.sources,
            prior_mode="decision-separating-prior",
        )
    if args.stage == "evidence-multiv1":
        return evidence_and_prior_prompt(
            args.task_contract,
            args.sources,
            prior_mode="multiv1",
        )
    return evidence_and_prior_prompt(args.task_contract, args.sources)


def main(
    argv: list[str] | None = None, *, fixed_stage: str | None = None
) -> int:
    args = parse_args(argv, fixed_stage=fixed_stage)
    input_paths = {"task_contract": args.task_contract}
    if args.stage == "source-selection":
        if args.candidates is None:
            raise ValueError("--candidates is required for source-selection")
        input_paths["candidates"] = args.candidates
        if args.queries is not None:
            input_paths["queries"] = args.queries
    elif args.stage != "query-generation":
        if args.sources is None:
            raise ValueError("--sources is required for evidence compilation")
        input_paths["sources"] = args.sources
    status = run_prior_compiler_stage(
        stage=args.stage,
        workspace=args.workspace,
        model=args.model,
        reasoning=args.reasoning,
        prompt=_prompt_for_args(args),
        replay_dir=args.replay_dir,
        codex_binary=args.codex_binary,
        codex_home=args.codex_home,
        timeout_seconds=args.timeout_seconds,
        input_sha256=hash_input_paths(input_paths),
    )
    print(json.dumps(status, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
