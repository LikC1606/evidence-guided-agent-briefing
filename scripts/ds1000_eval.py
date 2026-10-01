#!/usr/bin/env python3
"""Isolated DS-1000 solution evaluator (runs one candidate in a subprocess).

The DS-1000 ``code_context`` gives us ``generate_test_case`` and ``exec_test``
for every problem, so we can reproduce the official pass/fail check and, in
addition, report per-test partial credit and the failure text that the EGAB
feedback channel needs.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

WORKER = r'''
import json, os, sys, traceback
os.environ.setdefault("MPLBACKEND", "Agg")
payload = json.load(open(sys.argv[1]))
ns = {}
out = {"passed": 0, "total": int(payload["n_tests"]), "errors": [], "first_failure": ""}
try:
    exec(compile(payload["code_context"], "<code_context>", "exec"), ns)
    code = ns["exec_context"].replace("[insert]", payload["solution"])
    for i in range(1, out["total"] + 1):
        test_input, expected = ns["generate_test_case"](i)
        env = {"test_input": test_input}
        try:
            exec(compile(code, "<solution>", "exec"), env)
            if ns["exec_test"](env["result"], expected):
                out["passed"] += 1
            else:
                msg = "test %d: assertion failed" % i
                out["errors"].append(msg)
        except Exception as exc:
            tb = traceback.format_exc().strip().splitlines()
            msg = "test %d: %s: %s" % (i, type(exc).__name__, exc)
            out["errors"].append(msg)
            if not out["first_failure"]:
                out["first_failure"] = "\n".join(tb[-6:])
except Exception as exc:
    out["errors"].append("setup: %s: %s" % (type(exc).__name__, exc))
    tb = traceback.format_exc().strip().splitlines()
    out["first_failure"] = "\n".join(tb[-6:])
json.dump(out, open(sys.argv[2], "w"))
'''


def evaluate_solution(solution: str, problem: dict, *, python: str = sys.executable, timeout: int = 60) -> dict:
    """Return {"passed", "total", "errors", "first_failure", "all_passed"}."""
    with tempfile.TemporaryDirectory(prefix="ds1000eval-") as tmp:
        tmp_path = Path(tmp)
        worker = tmp_path / "worker.py"
        worker.write_text(WORKER)
        payload = tmp_path / "payload.json"
        payload.write_text(json.dumps({
            "code_context": problem["code_context"],
            "solution": solution,
            "n_tests": problem["metadata"]["test_case_cnt"],
        }))
        result = tmp_path / "result.json"
        env = dict(os.environ)
        env.setdefault("MPLBACKEND", "Agg")
        env["PYTHONHASHSEED"] = "0"
        try:
            subprocess.run(
                [python, str(worker), str(payload), str(result)],
                capture_output=True, text=True, timeout=timeout, env=env,
                cwd=str(tmp_path),
            )
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": problem["metadata"]["test_case_cnt"],
                    "errors": [f"timeout after {timeout}s"], "first_failure": "timeout",
                    "all_passed": False}
        if not result.exists():
            return {"passed": 0, "total": problem["metadata"]["test_case_cnt"],
                    "errors": ["worker crashed without result"], "first_failure": "crash",
                    "all_passed": False}
        out = json.loads(result.read_text())
    out["all_passed"] = bool(out["total"]) and out["passed"] == out["total"]
    return out
