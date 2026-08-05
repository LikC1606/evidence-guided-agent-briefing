#!/usr/bin/env python3
"""Verify isolated Codex model homes without reading authentication data."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import tomllib
from pathlib import Path
from typing import Any


FALLBACK_PATTERN = re.compile(r"\bfallback(?:\s+model)?\s+metadata\b", re.IGNORECASE)
MISSING_METADATA_PATTERNS = [
    re.compile(r"\bmodel\s+metadata\b.{0,80}\bnot\s+found\b", re.IGNORECASE),
    re.compile(r"\bmissing\s+model\s+metadata\b", re.IGNORECASE),
    re.compile(r"\bmodel\s+metadata\b.{0,80}\bunavailable\b", re.IGNORECASE),
]
SUBSTITUTION_PATTERNS = [
    re.compile(r"\bsubstitut(?:e|ed|ing)\s+(?:the\s+)?model\b", re.IGNORECASE),
    re.compile(r"\breplac(?:e|ed|ing)\s+(?:the\s+)?(?:requested\s+)?model\b", re.IGNORECASE),
    re.compile(r"\busing\s+model\s+\S+\s+instead\s+of\b", re.IGNORECASE),
]


def inspect_model_home(
    home: Path,
    expected_model: str,
    expected_reasoning: str | None,
    require_shell_tool: bool = False,
    config_name: str = "config.toml",
) -> dict[str, Any]:
    home = home.expanduser().resolve()
    if Path(config_name).name != config_name:
        raise ValueError("model config_name must be one file name")
    config_path = home / config_name
    report: dict[str, Any] = {
        "status": "failed",
        "home": str(home),
        "config_path": str(config_path),
        "config_sha256": "",
        "model": None,
        "reasoning_effort": None,
        "expected_model": expected_model,
        "expected_reasoning_effort": expected_reasoning,
        "shell_tool": None,
        "errors": [],
    }
    if not config_path.is_file():
        report["errors"] = ["missing_config_toml"]
        return report
    try:
        config_bytes = config_path.read_bytes()
        config = tomllib.loads(config_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        report["errors"] = ["invalid_config_toml"]
        return report
    report["config_sha256"] = hashlib.sha256(config_bytes).hexdigest()
    model = config.get("model")
    reasoning = config.get("model_reasoning_effort")
    features = config.get("features")
    shell_tool = features.get("shell_tool") if isinstance(features, dict) else None
    report["model"] = model if isinstance(model, str) else None
    report["reasoning_effort"] = reasoning if isinstance(reasoning, str) else None
    report["shell_tool"] = shell_tool if isinstance(shell_tool, bool) else None
    errors: list[str] = []
    if model != expected_model:
        errors.append("model_mismatch")
    if expected_reasoning is not None and reasoning != expected_reasoning:
        errors.append("reasoning_effort_mismatch")
    if require_shell_tool and shell_tool is False:
        errors.append("shell_tool_disabled")
    report["errors"] = errors
    report["status"] = "ok" if not errors else "failed"
    return report


def scan_log_for_model_violation(log: str, expected_model: str) -> list[str]:
    if not isinstance(log, str):
        raise TypeError("log must be a string")
    violations: list[str] = []
    fallback = FALLBACK_PATTERN.search(log) is not None
    if fallback:
        violations.append("fallback_model_metadata")
    elif any(pattern.search(log) for pattern in MISSING_METADATA_PATTERNS):
        violations.append("missing_model_metadata")
    if any(pattern.search(log) for pattern in SUBSTITUTION_PATTERNS):
        violations.append("unrequested_model_substitution")
    return violations


def _scan_logs(paths: list[Path], expected_model: str) -> list[dict[str, Any]]:
    reports: list[dict[str, Any]] = []
    for path in paths:
        resolved = path.expanduser().resolve()
        try:
            violations = scan_log_for_model_violation(
                resolved.read_text(encoding="utf-8", errors="replace"), expected_model
            )
        except OSError:
            violations = ["missing_model_metadata"]
        reports.append({"path": str(resolved), "expected_model": expected_model, "violations": violations})
    return reports


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control-home", type=Path, required=True)
    parser.add_argument("--execution-home", type=Path, required=True)
    parser.add_argument("--control-model", default="gpt-5.6")
    parser.add_argument("--control-reasoning", default="xhigh")
    parser.add_argument("--execution-model", default="gpt-5.4")
    parser.add_argument("--execution-reasoning")
    parser.add_argument("--control-log", action="append", type=Path, default=[])
    parser.add_argument("--execution-log", action="append", type=Path, default=[])
    args = parser.parse_args(argv)

    control = inspect_model_home(args.control_home, args.control_model, args.control_reasoning)
    execution = inspect_model_home(args.execution_home, args.execution_model, args.execution_reasoning)
    logs = [
        *_scan_logs(args.control_log, args.control_model),
        *_scan_logs(args.execution_log, args.execution_model),
    ]
    status = "ok" if control["status"] == execution["status"] == "ok" and not any(
        report["violations"] for report in logs
    ) else "failed"
    print(json.dumps({"status": status, "control": control, "execution": execution, "logs": logs}, sort_keys=True))
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
