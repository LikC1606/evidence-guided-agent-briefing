#!/usr/bin/env python3
"""Run one isolated local Codex Prior Compiler stage or replay recorded output."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from scripts.prior_compiler_prompts import (
    evidence_and_prior_prompt,
    query_generation_prompt,
    source_selection_prompt,
)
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
}


def build_codex_command(
    *, codex_binary: Path, workspace: Path, model: str, reasoning: str, prompt: str
) -> list[str]:
    return [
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
        prompt,
    ]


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
    if actual != expected:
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


def _validate_declared_outputs(stage: str, workspace: Path) -> list[Path]:
    outputs = [workspace / name for name in STAGE_OUTPUTS[stage]]
    missing = [path.name for path in outputs if not path.is_file()]
    if missing:
        raise ValueError(f"missing compiler outputs: {', '.join(missing)}")
    payloads = {
        path.name: json.loads(path.read_text(encoding="utf-8")) for path in outputs
    }
    if stage == "evidence-belief":
        expected_roots = {
            "evidence_candidates.json": "evidence",
            "claim_candidates.json": "claims",
            "claims_assessments.json": "assessments",
        }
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
    if stage == "query-generation":
        query_plan = json.loads(outputs[0].read_text(encoding="utf-8"))
        errors = validate_query_plan(query_plan)
        if errors:
            raise ValueError("; ".join(errors))
    return outputs


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
) -> dict[str, object]:
    if stage not in STAGE_OUTPUTS:
        raise ValueError(f"unknown compiler stage: {stage}")
    workspace.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    mode = "replay" if replay_dir is not None else "codex"
    model_invocations = 0
    command_metadata: list[str] = []
    if replay_dir is not None:
        replay_stage_outputs(stage, replay_dir, workspace)
    else:
        if codex_home is None:
            raise ValueError("codex_home is required in real mode")
        configured = configured_codex_model(codex_home)
        if configured != model:
            raise ValueError(f"configured Codex model mismatch: expected {model}, got {configured}")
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
        (workspace / "prior_compiler_stdout.jsonl").write_text(
            completed.stdout, encoding="utf-8"
        )
        (workspace / "prior_compiler_stderr.log").write_text(completed.stderr, encoding="utf-8")
        command_metadata = [*command[:-1], "<prompt omitted>"]
        if completed.returncode != 0:
            status = {
                "contract_version": "egab.prior_compiler_stage_status.v1",
                "status": "failed",
                "stage": stage,
                "mode": mode,
                "model": model,
                "reasoning": reasoning,
                "model_invocations": model_invocations,
                "automatic_retries": 0,
                "returncode": completed.returncode,
                "duration_seconds": round(time.perf_counter() - started, 6),
                "command": command_metadata,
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
        "model": model,
        "reasoning": reasoning,
        "model_invocations": model_invocations,
        "automatic_retries": 0,
        "returncode": 0,
        "duration_seconds": round(time.perf_counter() - started, 6),
        "command": command_metadata,
        "output_sha256": {path.name: _file_hash(path) for path in outputs},
    }
    atomic_write_json(workspace / "prior_compiler_stage_status.json", status)
    return status


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", required=True, choices=sorted(STAGE_OUTPUTS))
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
    parser.add_argument("--model", default="gpt-5.6")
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
    return evidence_and_prior_prompt(args.task_contract, args.sources)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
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
    )
    print(json.dumps(status, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
