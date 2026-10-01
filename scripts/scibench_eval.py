#!/usr/bin/env python3
"""Isolated SciBench answer evaluator.

SciBench problems are self-contained science questions with a gold numeric
answer (``answer_number``) in a stated unit. The agent writes a Python program;
we execute it, take the value it prints as ``ANSWER: <value>`` (falling back to
the last number in the model text) and compare it with the gold value using the
benchmark's relative tolerance.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

TOLERANCE = 1e-2
NUMBER = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def extract_program(text: str) -> str | None:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len).strip()
    return None


def _to_float(token: str) -> float | None:
    try:
        return float(token.replace(",", "").replace("$", "").strip())
    except ValueError:
        return None


def parse_answer(text: str) -> float | None:
    matches = re.findall(r"ANSWER\s*[:=]\s*([^\n]+)", text, re.IGNORECASE)
    if matches:
        numbers = NUMBER.findall(matches[-1])
        if numbers:
            return _to_float(numbers[-1])
    numbers = NUMBER.findall(text)
    return _to_float(numbers[-1]) if numbers else None


def run_program(program: str, *, python: str = sys.executable, timeout: int = 120) -> dict:
    with tempfile.TemporaryDirectory(prefix="scibench-") as tmp:
        script = Path(tmp) / "solution.py"
        script.write_text(program)
        env = dict(os.environ)
        env["PYTHONHASHSEED"] = "0"
        try:
            proc = subprocess.run([python, str(script)], capture_output=True, text=True,
                                  timeout=timeout, env=env, cwd=tmp)
        except subprocess.TimeoutExpired:
            return {"ok": False, "stdout": "", "stderr": f"timeout after {timeout}s", "returncode": -1}
    return {"ok": proc.returncode == 0, "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-2000:], "returncode": proc.returncode}


def score(predicted: float | None, gold: float | None) -> bool:
    if predicted is None or gold is None:
        return False
    if gold == 0:
        return abs(predicted) < TOLERANCE
    return abs(predicted - gold) / abs(gold) <= TOLERANCE
