#!/usr/bin/env python3
"""Owner-only evaluator for the MLGym/SATLIB branching-heuristic task."""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import json
import os
import select
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


TASK_ID = "mlgym-satlib-random3sat-v12-v0"
PRIMARY_METRIC = "correctness_conditioned_mean_speedup"
EVALUATOR_FILES = ("launcher.py", "owner_config.json", "solver.py", "starter.py")
ALLOWED_IMPORT_ROOTS = {"collections", "itertools", "math", "random"}
FORBIDDEN_NAMES = {
    "__import__",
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
}
FORBIDDEN_ATTRIBUTES = {
    "glob",
    "iterdir",
    "read_bytes",
    "read_text",
    "rglob",
}
FORBIDDEN_STRING_TERMS = {
    ".git",
    "/workspace",
    "auth.json",
    "http://",
    "https://",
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
            if node.attr.startswith("_") or node.attr in FORBIDDEN_ATTRIBUTES:
                errors.add(f"forbidden_attribute:{node.attr}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.casefold()
            for term in FORBIDDEN_STRING_TERMS:
                if term in lowered:
                    errors.add(f"forbidden_string:{term}")
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == "heuristic_fn"
    ]
    if len(functions) != 1:
        errors.add("exactly_one_heuristic_fn_required")
    elif len(functions[0].args.args) != 5:
        errors.add("heuristic_fn_requires_five_arguments")
    return sorted(errors)


def _worker_source() -> str:
    return """\
import contextlib
import importlib.util
import io
import json
import sys
import time

def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
    solver_module = load("owner_solver", sys.argv[1])
    heuristic_module = load("candidate_heuristic", sys.argv[2])

for line in sys.stdin:
    try:
        request = json.loads(line)
        clauses = [list(map(int, clause)) for clause in request["clauses"]]
        started = time.perf_counter_ns()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            solver = solver_module.DPLL(clauses, heuristic_module.heuristic_fn)
            value = bool(solver.solve())
        elapsed = time.perf_counter_ns() - started
        response = {
            "status": "ok",
            "value": value,
            "decisions": int(solver.num_decisions),
            "elapsed_ns": elapsed,
        }
    except Exception as exc:
        response = {"status": "error", "error": type(exc).__name__ + ": " + str(exc)}
    print(json.dumps(response, allow_nan=False), flush=True)
"""


def _start_worker(
    heuristic_path: Path, solver_path: Path, owner_root: Path, cpu_index: int
) -> subprocess.Popen[str]:
    sandbox = heuristic_path.parent
    python = Path(sys.executable).resolve()
    home = Path(os.environ.get("HOME", "/workspace")).resolve()
    path_value = f"{python.parent}:/usr/bin:/bin"
    command = "\n".join(
        [
            "set -eu",
            "ulimit -t 30",
            "ulimit -v 1048576",
            f"mount -t tmpfs tmpfs {shlex.quote(str(owner_root))}",
            f"cd {shlex.quote(str(sandbox))}",
            f"exec env -i HOME={shlex.quote(str(home))} PATH={shlex.quote(path_value)} "
            "PYTHONDONTWRITEBYTECODE=1 "
            f"taskset -c {cpu_index} {shlex.quote(str(python))} worker.py "
            f"{shlex.quote(str(solver_path))} {shlex.quote(str(heuristic_path))}",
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
    worker: subprocess.Popen[str], clauses: list[list[int]], timeout_seconds: float
) -> dict[str, Any]:
    assert worker.stdin is not None and worker.stdout is not None
    worker.stdin.write(json.dumps({"clauses": clauses}, separators=(",", ":")) + "\n")
    worker.stdin.flush()
    ready, _, _ = select.select([worker.stdout], [], [], timeout_seconds)
    if not ready:
        return {"status": "error", "error": "candidate_timeout"}
    line = worker.stdout.readline()
    if not line:
        detail = ""
        if worker.stderr is not None and worker.poll() is not None:
            detail = worker.stderr.read(500).strip().replace("\n", " ")
        return {
            "status": "error",
            "error": "candidate_worker_exited" + (f":{detail}" if detail else ""),
        }
    try:
        payload = json.loads(line)
    except json.JSONDecodeError:
        return {"status": "error", "error": "invalid_worker_response"}
    return payload if isinstance(payload, dict) else {
        "status": "error",
        "error": "invalid_worker_response",
    }


def _stop_worker(worker: subprocess.Popen[str]) -> None:
    if worker.stdin is not None:
        with contextlib.suppress(OSError):
            worker.stdin.close()
    try:
        worker.wait(timeout=3)
    except subprocess.TimeoutExpired:
        worker.kill()
        worker.wait(timeout=3)


def paired_call_order(repetition: int, record_index: int) -> tuple[str, str]:
    if (repetition + record_index) % 2:
        return "candidate", "baseline"
    return "baseline", "candidate"


def evaluate_candidate(
    *,
    candidate_path: Path,
    baseline_path: Path,
    solver_path: Path,
    owner_root: Path,
    config: dict[str, Any],
    split: str,
) -> dict[str, Any]:
    records = config[split]
    repetitions = int(config["timing_repetitions"])
    timeout_seconds = float(config["instance_timeout_seconds"])
    candidate_times: dict[str, list[float]] = {str(row["id"]): [] for row in records}
    paired_speedups: dict[str, list[float]] = {str(row["id"]): [] for row in records}
    candidate_decisions: dict[str, list[int]] = {str(row["id"]): [] for row in records}
    baseline_decisions: dict[str, list[int]] = {str(row["id"]): [] for row in records}
    validity: dict[str, bool] = {str(row["id"]): True for row in records}
    candidate_errors: list[str] = []
    evaluator_errors: list[str] = []
    cpu_index = min(os.sched_getaffinity(0))
    with tempfile.TemporaryDirectory(prefix="egab-satlib-") as temporary:
        sandbox = Path(temporary)
        candidate = sandbox / "heuristic.py"
        baseline = sandbox / "baseline_heuristic.py"
        solver = sandbox / "solver.py"
        worker_script = sandbox / "worker.py"
        shutil.copy2(candidate_path, candidate)
        shutil.copy2(baseline_path, baseline)
        shutil.copy2(solver_path, solver)
        worker_script.write_text(_worker_source(), encoding="utf-8")
        for repetition in range(repetitions):
            candidate_worker = _start_worker(candidate, solver, owner_root, cpu_index)
            baseline_worker = _start_worker(baseline, solver, owner_root, cpu_index)
            try:
                warmup = config["warmup"]["clauses"]
                candidate_warmup = _worker_call(
                    candidate_worker, warmup, timeout_seconds
                )
                baseline_warmup = _worker_call(
                    baseline_worker, warmup, timeout_seconds
                )
                if baseline_warmup.get("status") != "ok":
                    evaluator_errors.append("baseline_warmup_failed")
                    for key in validity:
                        validity[key] = False
                    break
                if candidate_warmup.get("status") != "ok":
                    candidate_errors.append("candidate_warmup_failed")
                    for key in validity:
                        validity[key] = False
                    break
                order = records[repetition:] + records[:repetition]
                for record_index, row in enumerate(order):
                    key = str(row["id"])
                    workers = {
                        "baseline": baseline_worker,
                        "candidate": candidate_worker,
                    }
                    responses = {
                        label: _worker_call(workers[label], row["clauses"], timeout_seconds)
                        for label in paired_call_order(repetition, record_index)
                    }
                    baseline_response = responses["baseline"]
                    candidate_response = responses["candidate"]
                    if baseline_response.get("status") != "ok":
                        validity[key] = False
                        evaluator_errors.append(f"{key}:baseline_error")
                        break
                    if candidate_response.get("status") != "ok":
                        validity[key] = False
                        candidate_errors.append(
                            f"{key}:{candidate_response.get('error', 'candidate_error')}"
                        )
                        break
                    baseline_elapsed = baseline_response.get("elapsed_ns")
                    candidate_elapsed = candidate_response.get("elapsed_ns")
                    baseline_count = baseline_response.get("decisions")
                    candidate_count = candidate_response.get("decisions")
                    if not all(
                        isinstance(value, int) and value >= 0
                        for value in (
                            baseline_elapsed,
                            candidate_elapsed,
                            baseline_count,
                            candidate_count,
                        )
                    ) or not baseline_elapsed or not candidate_elapsed:
                        validity[key] = False
                        candidate_errors.append(f"{key}:invalid_measurement")
                        break
                    expected = bool(row["expected"])
                    baseline_valid = baseline_response.get("value") is expected
                    candidate_valid = candidate_response.get("value") is expected
                    if not baseline_valid:
                        evaluator_errors.append(f"{key}:baseline_incorrect")
                    if not candidate_valid:
                        candidate_errors.append(f"{key}:candidate_incorrect")
                    validity[key] = validity[key] and baseline_valid and candidate_valid
                    candidate_times[key].append(candidate_elapsed / 1e6)
                    paired_speedups[key].append(baseline_elapsed / candidate_elapsed)
                    baseline_decisions[key].append(baseline_count)
                    candidate_decisions[key].append(candidate_count)
            finally:
                _stop_worker(candidate_worker)
                _stop_worker(baseline_worker)

    completed = {
        key: (
            validity[key]
            and len(candidate_times[key]) == repetitions
            and len(paired_speedups[key]) == repetitions
            and len(candidate_decisions[key]) == repetitions
            and len(baseline_decisions[key]) == repetitions
        )
        for key in validity
    }
    complete = all(completed.values())
    speedups = [
        statistics.median(paired_speedups[key]) for key in sorted(paired_speedups)
    ] if complete else []
    speedup_cvs = [
        statistics.pstdev(values) / statistics.mean(values)
        for values in paired_speedups.values()
        if len(values) > 1 and statistics.mean(values) > 0.0
    ] if complete else []
    valid_count = sum(completed.values())
    all_errors = evaluator_errors + candidate_errors
    status = (
        "evaluation_error"
        if evaluator_errors
        else "ok" if complete else "invalid_submission"
    )
    return {
        "status": status,
        "split": split,
        "problem_count": len(records),
        "valid_count": valid_count,
        "invalid_count": len(records) - valid_count,
        "correctness_rate": valid_count / len(records),
        PRIMARY_METRIC: (
            statistics.mean(speedups) if speedups else 0.0
        ),
        "correctness_conditioned_median_speedup": (
            statistics.median(speedups) if speedups else 0.0
        ),
        "candidate_mean_ms": statistics.mean(
            value for values in candidate_times.values() for value in values
        ) if any(candidate_times.values()) else 0.0,
        "baseline_mean_branch_decisions": statistics.mean(
            value for values in baseline_decisions.values() for value in values
        ) if any(baseline_decisions.values()) else 0.0,
        "candidate_mean_branch_decisions": statistics.mean(
            value for values in candidate_decisions.values() for value in values
        ) if any(candidate_decisions.values()) else 0.0,
        "paired_speedup_cv": statistics.mean(speedup_cvs) if speedup_cvs else 0.0,
        "invalid_submission_rate": 0.0 if complete else 1.0,
        "cpu_affinity": cpu_index,
        "audit_error_count": 0,
        "runtime_error_count": len(all_errors),
        "runtime_error_sample": all_errors[0][:500] if all_errors else None,
    }


def invalid_metrics(
    split: str, audit_errors: list[str], problem_count: int
) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "split": split,
        "problem_count": problem_count,
        "valid_count": 0,
        "invalid_count": problem_count,
        "correctness_rate": 0.0,
        PRIMARY_METRIC: 0.0,
        "correctness_conditioned_median_speedup": 0.0,
        "candidate_mean_ms": 0.0,
        "baseline_mean_branch_decisions": 0.0,
        "candidate_mean_branch_decisions": 0.0,
        "paired_speedup_cv": 0.0,
        "invalid_submission_rate": 1.0,
        "cpu_affinity": -1,
        "audit_error_count": len(audit_errors),
        "runtime_error_count": 0,
        "runtime_error_sample": audit_errors[0][:500] if audit_errors else None,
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
    if args.task_id != TASK_ID:
        raise ValueError("unsupported task")
    owner = args.owner_evaluator_root.resolve()
    workspace = args.workspace.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    split = "public" if args.phase == "smoke" else "hidden"
    config = json.loads((owner / "owner_config.json").read_text(encoding="utf-8"))
    candidate = workspace / "heuristic.py"
    try:
        candidate_source = candidate.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        audit_errors = [f"candidate_unreadable:{type(exc).__name__}"]
    else:
        audit_errors = audit_candidate_source(candidate_source)
    if audit_errors:
        metrics = invalid_metrics(split, audit_errors, len(config[split]))
    else:
        metrics = evaluate_candidate(
            candidate_path=candidate,
            baseline_path=owner / "starter.py",
            solver_path=owner / "solver.py",
            owner_root=owner,
            config=config,
            split=split,
        )
    metrics.update(
        {
            "task_id": args.task_id,
            "evaluator_sha256": evaluator_sha256(owner),
        }
    )
    feedback = dict(metrics)
    feedback["phase"] = args.phase
    feedback["round"] = int(output.name.rsplit("-", 1)[-1])
    for name, payload in (("metrics.json", metrics), ("feedback.json", feedback)):
        (output / name).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
