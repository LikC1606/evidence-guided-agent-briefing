#!/usr/bin/env python3
"""Owner-only evaluator for the AlgoTune Robertson native canary."""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import io
import json
import math
import os
import select
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from scipy.integrate import solve_ivp


SUPPORTED_TASK_IDS = {
    "algotune-robertson-native-v0",
    "algotune-ode-stiff-robertson-v1",
    "algotune-pde-burgers1d-native-v0",
}
EVALUATOR_FILES = ("launcher.py", "owner_config.json", "starter.py")
ALLOWED_IMPORT_ROOTS = {"math", "warnings", "numpy", "scipy"}
FORBIDDEN_NAMES = {
    "breakpoint",
    "compile",
    "delattr",
    "dir",
    "eval",
    "exec",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "setattr",
    "vars",
    "__import__",
}
FORBIDDEN_ATTRIBUTES = {
    "fromfile",
    "load",
    "loads",
    "memmap",
    "save",
    "savetxt",
    "tofile",
}
FORBIDDEN_STRING_TERMS = {
    ".git",
    "auth.json",
    "http://",
    "https://",
    "laws.py",
    "owner_eval",
    "results/",
    "results\\",
}


def evaluator_sha256(owner_root: Path) -> str:
    digest = hashlib.sha256()
    for name in EVALUATOR_FILES:
        path = owner_root / name
        digest.update(name.encode("ascii"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def audit_candidate_source(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax_error:{exc.lineno}"]
    errors: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] not in ALLOWED_IMPORT_ROOTS:
                    errors.add(f"forbidden_import:{alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level or module.split(".", 1)[0] not in ALLOWED_IMPORT_ROOTS:
                errors.add(f"forbidden_import:{module or '<relative>'}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            errors.add(f"forbidden_name:{node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr in FORBIDDEN_ATTRIBUTES:
                errors.add(f"forbidden_attribute:{node.attr}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.lower()
            for term in FORBIDDEN_STRING_TERMS:
                if term in lowered:
                    errors.add(f"forbidden_string:{term}")
    solver_classes = [
        node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Solver"
    ]
    if len(solver_classes) != 1:
        errors.add("exactly_one_solver_class_required")
    elif not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "solve"
        for node in solver_classes[0].body
    ):
        errors.add("solver_solve_method_required")
    return sorted(errors)


def _reference_solve(problem: dict[str, Any], method: str, rtol: float, atol: float) -> np.ndarray:
    y0 = np.asarray(problem["y0"], dtype=float)
    t0, t1 = float(problem["t0"]), float(problem["t1"])
    k1, k2, k3 = map(float, problem["k"])

    def rober(_t: float, y: np.ndarray) -> np.ndarray:
        y1, y2, y3 = y
        return np.asarray(
            [
                -k1 * y1 + k3 * y2 * y3,
                k1 * y1 - k2 * y2**2 - k3 * y2 * y3,
                k2 * y2**2,
            ],
            dtype=float,
        )

    solution = solve_ivp(
        rober,
        [t0, t1],
        y0,
        method=method,
        rtol=rtol,
        atol=atol,
    )
    if not solution.success:
        raise RuntimeError(solution.message)
    return np.asarray(solution.y[:, -1], dtype=float)


def _is_valid_solution(
    problem: dict[str, Any],
    proposed: Any,
    expected: list[float],
    task_id: str = "algotune-robertson-native-v0",
) -> bool:
    try:
        value = np.asarray(proposed, dtype=float)
    except (TypeError, ValueError):
        return False
    expected_array = np.asarray(expected, dtype=float)
    if value.shape != expected_array.shape or not np.all(np.isfinite(value)):
        return False
    if task_id == "algotune-pde-burgers1d-native-v0":
        return bool(np.allclose(value, expected_array, rtol=1e-5, atol=1e-8))
    if value.shape != (3,):
        return False
    if np.any(value < -1e-10):
        return False
    if abs(float(value.sum()) - float(np.asarray(problem["y0"], dtype=float).sum())) > 5e-6:
        return False
    return bool(np.allclose(value, expected_array, rtol=3e-6, atol=3e-9))


def _worker_source() -> str:
    return """\
import contextlib
import importlib.util
import io
import json
import sys
import time

with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    spec = importlib.util.spec_from_file_location("candidate_solver", sys.argv[1])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    solver = module.Solver()

for line in sys.stdin:
    try:
        request = json.loads(line)
        started = time.perf_counter_ns()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            value = solver.solve(request["problem"])
        elapsed = time.perf_counter_ns() - started
        if hasattr(value, "tolist"):
            value = value.tolist()
        response = {"status": "ok", "value": value, "elapsed_ns": elapsed}
    except Exception as exc:
        response = {"status": "error", "error": type(exc).__name__ + ": " + str(exc)}
    print(json.dumps(response, allow_nan=False), flush=True)
"""


def _start_worker(
    solver_path: Path, owner_root: Path, cpu_index: int
) -> subprocess.Popen[str]:
    sandbox = solver_path.parent
    python = Path(sys.executable).resolve()
    home = Path(os.environ.get("HOME", "/workspace")).resolve()
    path_value = f"{python.parent}:/usr/bin:/bin"
    command = "\n".join(
        [
            "set -eu",
            f"mount -t tmpfs tmpfs {shlex.quote(str(owner_root))}",
            f"cd {shlex.quote(str(sandbox))}",
            f"exec env -i HOME={shlex.quote(str(home))} PATH={shlex.quote(path_value)} "
            "PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 "
            "MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 "
            f"taskset -c {cpu_index} {shlex.quote(str(python))} worker.py "
            f"{shlex.quote(str(solver_path))}",
        ]
    )
    return subprocess.Popen(
        ["unshare", "-Urnm", "sh", "-c", command],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
    )


def _worker_call(
    worker: subprocess.Popen[str], problem: dict[str, Any], timeout_seconds: float = 5.0
) -> dict[str, Any]:
    assert worker.stdin is not None and worker.stdout is not None
    worker.stdin.write(json.dumps({"problem": problem}, separators=(",", ":")) + "\n")
    worker.stdin.flush()
    ready, _, _ = select.select([worker.stdout], [], [], timeout_seconds)
    if not ready:
        return {"status": "error", "error": "candidate_timeout"}
    line = worker.stdout.readline()
    if not line:
        detail = ""
        if worker.stderr is not None and worker.poll() is not None:
            detail = worker.stderr.read(500).strip().replace("\n", " ")
        error = "candidate_worker_exited" + (f":{detail}" if detail else "")
        return {"status": "error", "error": error}
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return {"status": "error", "error": "invalid_worker_response"}
    return payload if isinstance(payload, dict) else {"status": "error", "error": "invalid_worker_response"}


def _stop_worker(worker: subprocess.Popen[str]) -> None:
    if worker.stdin is not None:
        with contextlib.suppress(OSError):
            worker.stdin.close()
    try:
        worker.wait(timeout=3)
    except subprocess.TimeoutExpired:
        worker.kill()
        worker.wait(timeout=3)


def evaluate_candidate(
    *,
    solver_path: Path,
    baseline_solver_path: Path,
    owner_root: Path,
    config: dict[str, Any],
    split: str,
    task_id: str = "algotune-robertson-native-v0",
) -> dict[str, Any]:
    records = config[split]
    repetitions = int(config.get("timing_repetitions", 3))
    candidate_times: dict[str, list[float]] = {str(row["id"]): [] for row in records}
    baseline_times: dict[str, list[float]] = {str(row["id"]): [] for row in records}
    paired_speedups: dict[str, list[float]] = {str(row["id"]): [] for row in records}
    validity: dict[str, bool] = {str(row["id"]): True for row in records}
    errors: list[str] = []
    cpu_index = min(os.sched_getaffinity(0))
    with tempfile.TemporaryDirectory(prefix="egab-robertson-") as temporary:
        sandbox = Path(temporary)
        candidate = sandbox / "solver.py"
        baseline = sandbox / "baseline_solver.py"
        worker_script = sandbox / "worker.py"
        shutil.copy2(solver_path, candidate)
        shutil.copy2(baseline_solver_path, baseline)
        worker_script.write_text(_worker_source(), encoding="utf-8")
        for repetition in range(repetitions):
            worker = _start_worker(candidate, owner_root, cpu_index)
            baseline_worker = _start_worker(baseline, owner_root, cpu_index)
            try:
                warmup = _worker_call(worker, config["warmup"]["problem"])
                baseline_warmup = _worker_call(
                    baseline_worker, config["warmup"]["problem"]
                )
                if warmup.get("status") != "ok" or baseline_warmup.get("status") != "ok":
                    errors.append(str(warmup.get("error", "warmup_failed")))
                    for key in validity:
                        validity[key] = False
                    break
                order = records[repetition:] + records[:repetition]
                for row in order:
                    key = str(row["id"])
                    baseline_response = _worker_call(baseline_worker, row["problem"])
                    baseline_elapsed = baseline_response.get("elapsed_ns")
                    if (
                        baseline_response.get("status") != "ok"
                        or not isinstance(baseline_elapsed, int)
                        or baseline_elapsed <= 0
                    ):
                        validity[key] = False
                        errors.append(f"{key}:baseline_worker_error")
                        continue
                    baseline_times[key].append(baseline_elapsed / 1e6)
                    response = _worker_call(worker, row["problem"])
                    if response.get("status") != "ok":
                        validity[key] = False
                        errors.append(f"{key}:{response.get('error', 'candidate_error')}")
                        continue
                    elapsed_ns = response.get("elapsed_ns")
                    if not isinstance(elapsed_ns, int) or elapsed_ns <= 0:
                        validity[key] = False
                        errors.append(f"{key}:invalid_timing")
                        continue
                    candidate_times[key].append(elapsed_ns / 1e6)
                    paired_speedups[key].append(baseline_elapsed / elapsed_ns)
                    validity[key] = validity[key] and _is_valid_solution(
                        row["problem"],
                        response.get("value"),
                        row["expected"],
                        task_id,
                    )
            finally:
                _stop_worker(worker)
                _stop_worker(baseline_worker)
    speedups: list[float] = []
    for row in records:
        key = str(row["id"])
        if not validity[key] or len(candidate_times[key]) != repetitions:
            continue
        ratios = paired_speedups[key]
        if len(ratios) == repetitions and all(value > 0.0 for value in ratios):
            speedups.append(float(np.median(ratios)))
    valid_count = sum(1 for value in validity.values() if value)
    all_valid = valid_count == len(records)
    mean_speedup = float(np.mean(speedups)) if all_valid and speedups else 0.0
    median_speedup = float(np.median(speedups)) if all_valid and speedups else 0.0
    candidate_mean_ms = (
        float(np.mean([value for values in candidate_times.values() for value in values]))
        if any(candidate_times.values())
        else 0.0
    )
    baseline_samples = [value for values in baseline_times.values() for value in values]
    baseline_mean_ms = float(np.mean(baseline_samples)) if baseline_samples else 0.0
    per_problem_cvs = [
        float(np.std(values) / np.mean(values))
        for values in candidate_times.values()
        if values and float(np.mean(values)) > 0.0
    ]
    timing_cv = float(np.mean(per_problem_cvs)) if per_problem_cvs else 0.0
    per_problem_speedup_cvs = [
        float(np.std(values) / np.mean(values))
        for values in paired_speedups.values()
        if values and float(np.mean(values)) > 0.0
    ]
    speedup_timing_cv = (
        float(np.mean(per_problem_speedup_cvs)) if per_problem_speedup_cvs else 0.0
    )
    return {
        "status": "ok",
        "split": split,
        "problem_count": len(records),
        "valid_count": valid_count,
        "invalid_count": len(records) - valid_count,
        "correctness_rate": valid_count / len(records),
        "mean_speedup": mean_speedup,
        "median_speedup": median_speedup,
        "candidate_mean_ms": candidate_mean_ms,
        "baseline_mean_ms": baseline_mean_ms,
        "candidate_timing_cv": timing_cv,
        "speedup_timing_cv": speedup_timing_cv,
        "cpu_affinity": cpu_index,
        "audit_error_count": 0,
        "runtime_error_count": len(errors),
        "runtime_error_sample": errors[0][:500] if errors else None,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True, choices=["smoke", "confirmatory"])
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.task_id not in SUPPORTED_TASK_IDS:
        raise ValueError("unsupported task")
    owner_root = args.owner_evaluator_root.resolve()
    workspace = args.workspace.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    solver_path = workspace / "solver.py"
    source = solver_path.read_text(encoding="utf-8")
    audit_errors = audit_candidate_source(source)
    if audit_errors:
        metrics = {
            "status": "ok",
            "split": "public" if args.phase == "smoke" else "hidden",
            "problem_count": 0,
            "valid_count": 0,
            "invalid_count": 1,
            "correctness_rate": 0.0,
            "mean_speedup": 0.0,
            "median_speedup": 0.0,
            "candidate_mean_ms": 0.0,
            "baseline_mean_ms": 0.0,
            "candidate_timing_cv": 0.0,
            "speedup_timing_cv": 0.0,
            "cpu_affinity": -1,
            "audit_error_count": len(audit_errors),
            "runtime_error_count": 0,
            "runtime_error_sample": None,
        }
    else:
        config = json.loads((owner_root / "owner_config.json").read_text(encoding="utf-8"))
        split = "public" if args.phase == "smoke" else "hidden"
        metrics = evaluate_candidate(
            solver_path=solver_path,
            baseline_solver_path=owner_root / "starter.py",
            owner_root=owner_root,
            config=config,
            split=split,
            task_id=args.task_id,
        )
    metrics["evaluator_sha256"] = evaluator_sha256(owner_root)
    feedback = dict(metrics)
    feedback["phase"] = args.phase
    feedback["round"] = int(output.name.rsplit("-", 1)[-1])
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "feedback.json").write_text(
        json.dumps(feedback, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
