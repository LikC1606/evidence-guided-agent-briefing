#!/usr/bin/env python3
"""Run one counted symbolic round through the real DeepScientist CLI."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.check_model_contract import inspect_model_home, scan_log_for_model_violation
from scripts.symbolic_strategy_contract import validate_strategy
from scripts.symbolic_runtime_metadata import extract_token_usage


ROOT = Path(__file__).resolve().parents[1]
SKILL_ID = "egab-symbolic-experiment"
SKILL_SOURCE = ROOT / "templates" / "deepscientist_skills" / SKILL_ID / "SKILL.md"
ALLOWED_ARMS = {"NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}


@dataclass(frozen=True)
class DeepScientistRound:
    python: Path
    deepscientist_src: Path
    ds_home: Path
    quest_id: str
    execution_codex_home: Path
    workspace: Path
    arm: str
    round_index: int
    model: str = "gpt-5.4"
    timeout_seconds: int = 900
    codex_binary: Path | None = None


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def install_skill(deepscientist_src: Path) -> dict[str, str]:
    target = deepscientist_src / "skills" / SKILL_ID / "SKILL.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    source_bytes = SKILL_SOURCE.read_bytes()
    target.write_bytes(source_bytes)
    expected_hash = hashlib.sha256(source_bytes).hexdigest()
    actual_hash = _sha256_file(target)
    if actual_hash != expected_hash:
        raise ValueError("installed DeepScientist skill hash mismatch")
    return {"path": str(target), "sha256": actual_hash, "status": "ok"}


def build_command(job: DeepScientistRound) -> tuple[list[str], dict[str, str]]:
    if job.arm not in ALLOWED_ARMS:
        raise ValueError(f"unknown symbolic arm: {job.arm}")
    if not 1 <= job.round_index <= 4:
        raise ValueError(f"round out of range: {job.round_index}")
    command = [
        str(job.python),
        "-m",
        "deepscientist.cli",
        "--home",
        str(job.ds_home),
    ]
    if job.codex_binary is not None:
        command.extend(["--codex", str(job.codex_binary)])
    command.extend(
        [
            "run",
            SKILL_ID,
            "--quest-id",
            job.quest_id,
            "--message",
            (
                f"Execute symbolic round {job.round_index} for arm {job.arm}. "
                "Follow run_contract.json and stop after strategy.json and round_ledger.md are written."
            ),
            "--model",
            job.model,
            "--runner",
            "codex",
            "--prompt-version",
            "latest",
        ]
    )
    env = dict(os.environ)
    env["CODEX_HOME"] = str(job.execution_codex_home)
    existing_pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(job.deepscientist_src) + (
        os.pathsep + existing_pythonpath if existing_pythonpath else ""
    )
    return command, env


def _workspace_path(workspace: Path, relative_path: str) -> Path:
    path = (workspace / relative_path).resolve()
    try:
        path.relative_to(workspace.resolve())
    except ValueError as error:
        raise ValueError("run contract path escapes workspace") from error
    return path


def _result_payload(stdout: str) -> dict[str, Any]:
    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def validate_round_outputs(
    job: DeepScientistRound, *, return_code: int, stdout: str, stderr: str
) -> dict[str, Any]:
    errors: list[str] = []
    workspace = job.workspace.resolve()
    contract_path = workspace / "run_contract.json"
    contract: dict[str, Any] = {}
    if not contract_path.is_file():
        errors.append("missing_run_contract")
    else:
        try:
            loaded = json.loads(contract_path.read_text(encoding="utf-8"))
            contract = loaded if isinstance(loaded, dict) else {}
        except json.JSONDecodeError:
            errors.append("invalid_run_contract")
    if contract:
        if contract.get("arm") != job.arm:
            errors.append("run_contract_arm_mismatch")
        if contract.get("round") != job.round_index:
            errors.append("run_contract_round_mismatch")

    model_violations = scan_log_for_model_violation(stdout + "\n" + stderr, job.model)
    result = _result_payload(stdout)
    model = result.get("model") if isinstance(result.get("model"), str) else None
    if model is None:
        model_violations.append("missing_model_metadata")
    elif model != job.model:
        model_violations.append("unrequested_model_substitution")
    model_violations = list(dict.fromkeys(model_violations))
    if return_code != 0 or result.get("ok") is not True or result.get("exit_code") not in {None, 0}:
        errors.append("deepscientist_run_failed")

    formula_ids: list[str] = []
    manifest_relative = contract.get("public_manifest") if contract else None
    if isinstance(manifest_relative, str):
        try:
            manifest_path = _workspace_path(workspace, manifest_relative)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
        except (OSError, KeyError, TypeError, json.JSONDecodeError, ValueError):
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
        "model": model,
        "model_violations": model_violations,
        "errors": errors,
        "strategy_errors": strategy_errors,
        "strategy_path": str(strategy_path),
        "round_ledger_path": str(workspace / "round_ledger.md"),
    }


def _prepare_quest(job: DeepScientistRound, env: dict[str, str]) -> None:
    quest_root = job.ds_home / "quests" / job.quest_id
    if not (quest_root / "quest.yaml").is_file():
        command = [
            str(job.python),
            "-m",
            "deepscientist.cli",
            "--home",
            str(job.ds_home),
            "new",
            "Execute one isolated EGAB symbolic-discovery round.",
            "--quest-id",
            job.quest_id,
        ]
        completed = subprocess.run(
            command,
            cwd=job.workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if completed.returncode != 0:
            raise RuntimeError("failed to initialize DeepScientist quest")
    state_path = quest_root / ".ds" / "research_state.json"
    state_path.parent.mkdir(parents=True, exist_ok=True)
    if state_path.is_file():
        try:
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            state = {}
    else:
        state = {}
    state["current_workspace_root"] = str(job.workspace.resolve())
    state["workspace_mode"] = "quest"
    state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_deepscientist_round(job: DeepScientistRound) -> dict[str, Any]:
    job.workspace.mkdir(parents=True, exist_ok=True)
    model_home = inspect_model_home(job.execution_codex_home, job.model, None)
    if model_home["status"] != "ok":
        return {"status": "failed", "errors": ["execution_model_home_failed"], "model_home": model_home}
    if not (job.deepscientist_src / "deepscientist" / "cli.py").is_file():
        return {"status": "failed", "errors": ["invalid_deepscientist_source"]}
    skill = install_skill(job.deepscientist_src)
    command, env = build_command(job)
    started = time.perf_counter()
    try:
        _prepare_quest(job, env)
        completed = subprocess.run(
            command,
            cwd=job.workspace,
            env=env,
            capture_output=True,
            text=True,
            timeout=job.timeout_seconds,
            check=False,
        )
        stdout = completed.stdout
        stderr = completed.stderr
        return_code = completed.returncode
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout if isinstance(error.stdout, str) else ""
        stderr = error.stderr if isinstance(error.stderr, str) else ""
        return_code = 124
    wall_time_seconds = time.perf_counter() - started
    (job.workspace / "deepscientist_stdout.log").write_text(stdout, encoding="utf-8")
    (job.workspace / "deepscientist_stderr.log").write_text(stderr, encoding="utf-8")
    report = validate_round_outputs(job, return_code=return_code, stdout=stdout, stderr=stderr)
    report.update(
        {
            "framework": "deepscientist",
            "arm": job.arm,
            "round": job.round_index,
            "quest_id": job.quest_id,
            "skill": skill,
            "model_home": model_home,
            "command": command,
            "usage": extract_token_usage(stdout),
            "wall_time_seconds": wall_time_seconds,
        }
    )
    (job.workspace / "deepscientist_round_status.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return report
