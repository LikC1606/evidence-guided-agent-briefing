#!/usr/bin/env python3
"""Local agentic harness for ReplicationBench (astrophysics paper replication).

The official ReplicationBench harness is Inspect AI + Docker: one agent session per
paper, persistent workspace, an ephemeral python/bash tool pair, a `create` file
tool, and a `submit` tool, graded by the benchmark's own `compare_values` against a
per-task tolerance. Docker is not available here, so this module reproduces the same
agent loop locally:

* the official `Dataloader`, `get_paper_prompt`/`get_system_prompt` prompt builders and
  the official `compare_values` scorer are imported from the release repo unchanged;
* the sandbox is replaced by a local per-run workspace (symlinks to the paper's
  pre-downloaded data) and a subprocess executor with the same ephemerality;
* the model talks to the tools through a small JSON protocol instead of Inspect's
  native tool-calling, because the serving endpoint exposes chat completions only.

Everything else - the prompt, the task/DAG structure, the tolerance grading - is the
official one, so the only deviation is the transport.
"""

from __future__ import annotations

import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

RB_REPO = Path(os.environ.get("RB_REPO", "/tmp/rb"))
RB_ASSETS = Path(os.environ.get("RB_ASSETS", "/run/determined/workdir/data/egabnn/rb_assets"))
PMLB_PY = os.environ.get("RB_PY", "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python")


def _install_inspect_stubs() -> None:
    """The release repo imports inspect_ai at module import time; stub it so the
    official prompt builders and scorer can be imported outside Inspect."""
    names = ["inspect_ai", "inspect_ai.scorer", "inspect_ai.solver", "inspect_ai.util",
             "inspect_ai.dataset", "inspect_ai.model"]
    for n in names:
        sys.modules.setdefault(n, types.ModuleType(n))
    sc = sys.modules["inspect_ai.scorer"]
    for attr in ("Score", "Target", "Value", "SampleScore", "Scorer", "ScoreReducer",
                 "Metric", "SampleMetric"):
        setattr(sc, attr, type(attr, (), {}))
    sc.scorer = lambda f=None, **kw: (f if f is not None else (lambda g: g))
    sc.accuracy = lambda f=None, **kw: (f if f is not None else (lambda g: g))
    sc.stderr = lambda f=None, **kw: (f if f is not None else (lambda g: g))
    sys.modules["inspect_ai.solver"].TaskState = type("TaskState", (), {})
    sys.modules["inspect_ai.util"].sandbox = None


_install_inspect_stubs()
if str(RB_REPO / "src") not in sys.path:
    sys.path.insert(0, str(RB_REPO / "src"))


def load_paper(paper_id: str):
    from dataset.dataloader import Dataloader
    dl = Dataloader(paper_ids=[paper_id], filters={})
    return dl.papers[paper_id]


def load_scorer():
    path = RB_REPO / "src/evaluation/core/scorer.py"
    spec = importlib.util.spec_from_file_location("rb_official_scorer", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.compare_values


def load_prompts():
    from evaluation.core import prompts
    return prompts


def make_workspace(paper_id: str, dest: Path) -> Path:
    """Per-run workspace whose ./data mirrors the paper's pre-downloaded data."""
    data_src = RB_ASSETS / paper_id
    dest.mkdir(parents=True, exist_ok=True)
    data_dst = dest / "data"
    if data_dst.is_symlink() or data_dst.exists():
        return data_dst
    if not data_src.exists():
        raise FileNotFoundError(f"no pre-downloaded data for {paper_id} at {data_src}")
    data_dst.mkdir()
    for root, _dirs, files in os.walk(data_src):
        rel = Path(root).relative_to(data_src)
        (data_dst / rel).mkdir(parents=True, exist_ok=True)
        if rel.parts and rel.parts[0] == ".cache":
            continue
        for f in files:
            if f == ".gitattributes":
                continue
            os.symlink(Path(root) / f, data_dst / rel / f)
    return data_dst


def run_python(code: str, cwd: Path, timeout: int = 600) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".py", dir=cwd, delete=False) as fh:
        fh.write(code)
        path = fh.name
    try:
        proc = subprocess.run([PMLB_PY, path], cwd=str(cwd), capture_output=True,
                              text=True, timeout=timeout)
        out = proc.stdout + ("\n[stderr]\n" + proc.stderr if proc.stderr else "")
    except subprocess.TimeoutExpired:
        out = f"[timeout after {timeout}s]"
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    return out


def run_bash(command: str, cwd: Path, timeout: int = 600) -> str:
    try:
        proc = subprocess.run(["bash", "-lc", command], cwd=str(cwd), capture_output=True,
                              text=True, timeout=timeout)
        out = proc.stdout + ("\n[stderr]\n" + proc.stderr if proc.stderr else "")
    except subprocess.TimeoutExpired:
        out = f"[timeout after {timeout}s]"
    return out


def _bin(value: float) -> str:
    a = abs(value)
    if not math.isfinite(a):
        return "non-finite"
    for lo, lab in ((1e-6, "<1e-6"), (1e-3, "~1e-3"), (1e-2, "~1e-2"), (1e-1, "~1e-1"),
                    (1.0, "~1e0"), (10.0, "~1e1"), (100.0, "~1e2")):
        if a <= lo:
            return lab
    return ">1e2"


def diagnostics(actual, expected, tolerance, path: str = "") -> list[str]:
    """EGAB evidence channel: never the expected value.

    Reports structure (types/shapes/keys/lengths) and, for numeric leaves that miss
    the tolerance, a *binned* relative error plus the error direction. No expected
    number is ever emitted.
    """
    out: list[str] = []
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"{path or '<root>'}: expected a JSON object, got {type(actual).__name__}"]
        missing = [k for k in expected if k not in actual]
        if missing:
            out.append(f"{path or '<root>'}: missing keys {missing}")
        for k in expected:
            if k in actual:
                tol = tolerance.get(k, 0) if isinstance(tolerance, dict) else tolerance
                out += diagnostics(actual[k], expected[k], tol, f"{path}/{k}" if path else k)
        return out
    if isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)):
            return [f"{path}: expected a list of {len(expected)}, got {type(actual).__name__}"]
        if len(actual) != len(expected):
            return [f"{path}: length mismatch - got {len(actual)}, expected {len(expected)}"]
        for i, (a, e) in enumerate(zip(actual, expected)):
            tol = tolerance[i] if isinstance(tolerance, (list, tuple)) and i < len(tolerance) else tolerance
            out += diagnostics(a, e, tol, f"{path}[{i}]")
        return out
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        tol = float(tolerance) if isinstance(tolerance, (int, float)) else 0.0
        if abs(actual - expected) <= tol:
            return out
        denom = max(abs(expected), 1e-12)
        rel = abs(actual - expected) / denom
        direction = "too high" if actual > expected else "too low"
        out.append(f"{path}: outside tolerance (rel. error {_bin(rel)}, your value is {direction})")
        return out
    if actual != expected:
        out.append(f"{path}: value does not match")
    return out


def grade(compare_values, submission: dict, tasks: dict) -> tuple[dict[str, bool], dict[str, list[str]]]:
    results: dict[str, bool] = {}
    issues: dict[str, list[str]] = {}
    for task_id, task in tasks.items():
        actual = submission.get(task_id, None) if isinstance(submission, dict) else None
        try:
            ok, msgs = compare_values(actual, task.expected_output, task.tolerance)
        except Exception as exc:  # malformed submission
            ok, msgs = False, [f"could not grade: {type(exc).__name__}: {exc}"]
        results[task_id] = bool(ok)
        issues[task_id] = list(msgs)
    return results, issues
