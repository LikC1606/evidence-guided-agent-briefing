#!/usr/bin/env python3
"""Run EGAB self-test and print a short CI-friendly summary."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def render_summary_line(payload: dict) -> str:
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    passed = summary.get("passed", "?")
    total = summary.get("total", "?")
    failed = summary.get("failed", "?")
    failed_checks = summary.get("failed_checks", [])
    failed_text = ",".join(str(item) for item in failed_checks) if isinstance(failed_checks, list) and failed_checks else "none"
    return f"EGAB self-test summary: passed={passed}/{total} failed={failed} failed_checks={failed_text}"


def main() -> int:
    result = subprocess.run(
        [sys.executable, str(ROOT / "egab.py"), "self-test"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.stderr:
        print(result.stderr, end="", file=sys.stderr)
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        print(result.stdout, end="")
        return result.returncode or 1
    print(render_summary_line(payload))
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
