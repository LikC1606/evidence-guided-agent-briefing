#!/usr/bin/env python3
"""Run one bounded AutoResearch-style symbolic round through local Codex."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_model_contract import inspect_model_home, scan_log_for_model_violation
from scripts.symbolic_strategy_contract import validate_strategy
from scripts.symbolic_runtime_metadata import extract_token_usage


OFFICIAL_REMOTES = {
    "https://github.com/karpathy/autoresearch",
    "https://github.com/karpathy/autoresearch.git",
}
ALLOWED_ARMS = {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
EXECUTION_REASONING_EFFORT = "medium"


def _execution_reasoning_effort(mode: str) -> str:
    return "low" if mode == "smoke" else EXECUTION_REASONING_EFFORT


@dataclass(frozen=True)
class AutoResearchRound:
    codex_binary: Path
    execution_codex_home: Path
    autoresearch_root: Path
    workspace: Path
    arm: str
    round_index: int
    mode: str = "pilot"
    model: str = "gpt-5.4"
    timeout_seconds: int = 900


@dataclass(frozen=True)
class CapturedProcessResult:
    return_code: int
    stdout: str
    stderr: str
    timed_out: bool


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=30,
    )
    if completed.returncode != 0:
        raise ValueError(f"AutoResearch Git inspection failed: {' '.join(args)}")
    return completed.stdout.strip()


def inspect_autoresearch_checkout(root: Path) -> dict[str, str]:
    root = root.expanduser().resolve()
    if not (root / ".git").exists():
        raise ValueError("AutoResearch root is not a Git checkout")
    remote = _git(root, "remote", "get-url", "origin")
    if remote not in OFFICIAL_REMOTES:
        raise ValueError(f"AutoResearch origin is not the official upstream: {remote}")
    commit_sha = _git(root, "rev-parse", "HEAD")
    if re.fullmatch(r"[0-9a-f]{40}", commit_sha) is None:
        raise ValueError("AutoResearch commit SHA is invalid")
    dirty = _git(root, "status", "--porcelain=v1", "--untracked-files=all")
    if dirty:
        raise ValueError("AutoResearch checkout is dirty")
    return {"status": "ok", "remote": remote, "commit_sha": commit_sha}


def render_prompt(workspace: Path, arm: str, round_index: int, mode: str = "pilot") -> str:
    if arm not in ALLOWED_ARMS:
        raise ValueError(f"unknown symbolic arm: {arm}")
    if not 1 <= round_index <= 4:
        raise ValueError(f"round out of range: {round_index}")
    if mode == "smoke":
        return "\n".join(
            [
                "Run one fixed AutoResearch infrastructure smoke.",
                f"The counted arm is {arm}; the round is {round_index}.",
                "The starter is already prevalidated: copy starter_strategy.json to strategy.json.",
                "Do not inspect or parse run_contract.json, program.md, public data, or mounted evidence.",
                "Do not parse or revalidate JSON.",
                "Use exactly one shell tool call and execute this exact PowerShell command:",
                "$ErrorActionPreference = 'Stop'; Copy-Item -LiteralPath 'starter_strategy.json' -Destination 'strategy.json' -Force; Set-Content -LiteralPath 'round_ledger.md' -Encoding ascii -Value '# Round Ledger`n`n- mode: infrastructure smoke`n- status: complete'",
                "Return immediately after that call. Do not run family search or fit candidate formulas.",
            ]
        )
    if arm == "NO_BRIEF":
        arm_instruction = "The absent EGAB mount is intentional. Do not search for or reconstruct one."
    elif arm == "FREE_TEXT_BRIEF":
        arm_instruction = "Read only the free-text file listed in run_contract.json before choosing the strategy."
    else:
        arm_instruction = "Read only agent_brief.md and policy_ir.json from the mount listed in run_contract.json."
    lines = [
            "Run one bounded round using AutoResearch's inspect-edit-check-stop loop semantics.",
            f"The counted arm is {arm}; the round is {round_index}.",
            "Read run_contract.json and program.md first, then public manifest/data and same-run public feedback if present.",
            arm_instruction,
            "Edit only strategy.json and write round_ledger.md. Include exactly one strategy row per public formula ID.",
            "Do not read private/answer_key.json, any private directory, sibling-arm files, old result summaries, or hidden metrics.",
            "Do not run the hidden scorer, executor, or public-feedback builder; the outer orchestrator owns them.",
            "Do not modify mounted policy, public data, run_contract.json, program.md, or frozen code.",
            "Validate the JSON shape locally, write the two allowed outputs, and stop after this one bounded round.",
        ]
    return "\n".join(lines)


def build_codex_command(job: AutoResearchRound) -> tuple[list[str], dict[str, str]]:
    prompt = render_prompt(job.workspace, job.arm, job.round_index, job.mode)
    command = [
        str(job.codex_binary),
        "exec",
        "--ephemeral",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--color",
        "never",
        "--json",
        "--model",
        job.model,
        "--sandbox",
        "workspace-write",
        "--cd",
        str(job.workspace),
        "-c",
        f'model_reasoning_effort="{_execution_reasoning_effort(job.mode)}"',
        prompt,
    ]
    env = dict(os.environ)
    env["CODEX_HOME"] = str(job.execution_codex_home)
    return command, env


def _workspace_path(workspace: Path, relative_path: str) -> Path:
    path = (workspace / relative_path).resolve()
    try:
        path.relative_to(workspace.resolve())
    except ValueError as error:
        raise ValueError("run contract path escapes workspace") from error
    return path


def _load_contract(workspace: Path) -> tuple[dict[str, Any], list[str]]:
    path = workspace / "run_contract.json"
    if not path.is_file():
        return {}, ["missing_run_contract"]
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}, ["invalid_run_contract"]
    return (payload, []) if isinstance(payload, dict) else ({}, ["invalid_run_contract"])


def validate_round_outputs(
    job: AutoResearchRound, *, return_code: int, stdout: str, stderr: str
) -> dict[str, Any]:
    workspace = job.workspace.resolve()
    contract, errors = _load_contract(workspace)
    if contract:
        if contract.get("arm") != job.arm:
            errors.append("run_contract_arm_mismatch")
        if contract.get("round") != job.round_index:
            errors.append("run_contract_round_mismatch")
    if return_code != 0:
        errors.append("codex_run_failed")
    model_violations = scan_log_for_model_violation(stdout + "\n" + stderr, job.model)

    formula_ids: list[str] = []
    manifest_relative = contract.get("public_manifest") if contract else None
    if isinstance(manifest_relative, str):
        try:
            manifest = json.loads(
                _workspace_path(workspace, manifest_relative).read_text(encoding="utf-8")
            )
            formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            errors.append("invalid_public_manifest")
    else:
        errors.append("missing_public_manifest_contract")

    strategy_errors: list[str] = []
    strategy_path = workspace / "strategy.json"
    if not strategy_path.is_file():
        strategy_errors.append("missing strategy.json")
    elif formula_ids:
        try:
            strategy = json.loads(strategy_path.read_text(encoding="utf-8"))
            strategy_errors.extend(validate_strategy(strategy, formula_ids))
        except json.JSONDecodeError:
            strategy_errors.append("invalid strategy.json")
    if not (workspace / "round_ledger.md").is_file():
        errors.append("missing_round_ledger")
    status = "ok" if not errors and not model_violations and not strategy_errors else "failed"
    return {
        "status": status,
        "return_code": return_code,
        "model": job.model,
        "model_metadata_source": "explicit_command_and_preflighted_home",
        "model_violations": model_violations,
        "errors": errors,
        "strategy_errors": strategy_errors,
        "strategy_path": str(strategy_path),
        "round_ledger_path": str(workspace / "round_ledger.md"),
    }


def _write_provenance_to_contract(
    job: AutoResearchRound, provenance: dict[str, str]
) -> None:
    contract, errors = _load_contract(job.workspace)
    if errors:
        raise ValueError(errors[0])
    if contract.get("arm") != job.arm or contract.get("round") != job.round_index:
        raise ValueError("run contract does not match AutoResearch job")
    contract["framework"] = "autoresearch"
    contract["execution_model"] = job.model
    contract["autoresearch_provenance"] = {
        "remote": provenance["remote"],
        "commit_sha": provenance["commit_sha"],
    }
    (job.workspace / "run_contract.json").write_text(
        json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if os.name == "nt":
        completed = subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False,
        )
        if completed.returncode != 0 and process.poll() is None:
            process.kill()
        return
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def _run_captured(
    command: list[str], *, cwd: Path, env: dict[str, str], timeout: int
) -> CapturedProcessResult:
    options: dict[str, Any] = {
        "cwd": cwd,
        "env": env,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        options["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        options["start_new_session"] = True
    process = subprocess.Popen(command, **options)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _terminate_process_tree(process)
        stdout, stderr = process.communicate()
        return CapturedProcessResult(124, stdout, stderr, True)
    return CapturedProcessResult(process.returncode, stdout, stderr, False)


def run_autoresearch_round(job: AutoResearchRound) -> dict[str, Any]:
    job.workspace.mkdir(parents=True, exist_ok=True)
    try:
        provenance = inspect_autoresearch_checkout(job.autoresearch_root)
    except ValueError as error:
        return {"status": "failed", "errors": [str(error)], "framework": "autoresearch"}
    model_home = inspect_model_home(job.execution_codex_home, job.model, None)
    if model_home["status"] != "ok":
        return {"status": "failed", "errors": ["execution_model_home_failed"], "model_home": model_home}
    try:
        _write_provenance_to_contract(job, provenance)
    except ValueError as error:
        return {"status": "failed", "errors": [str(error)], "framework": "autoresearch"}
    command, env = build_codex_command(job)
    started = time.perf_counter()
    completed = _run_captured(
        command, cwd=job.workspace, env=env, timeout=job.timeout_seconds
    )
    stdout = completed.stdout
    stderr = completed.stderr
    return_code = completed.return_code
    wall_time_seconds = time.perf_counter() - started
    (job.workspace / "autoresearch_stdout.jsonl").write_text(stdout, encoding="utf-8")
    (job.workspace / "autoresearch_stderr.log").write_text(stderr, encoding="utf-8")
    report = validate_round_outputs(job, return_code=return_code, stdout=stdout, stderr=stderr)
    report.update(
        {
            "framework": "autoresearch",
            "arm": job.arm,
            "round": job.round_index,
            "mode": job.mode,
            "provenance": provenance,
            "model_home": model_home,
            "command": command,
            "execution_reasoning_effort": _execution_reasoning_effort(job.mode),
            "usage": extract_token_usage(stdout),
            "wall_time_seconds": wall_time_seconds,
        }
    )
    (job.workspace / "autoresearch_round_status.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
