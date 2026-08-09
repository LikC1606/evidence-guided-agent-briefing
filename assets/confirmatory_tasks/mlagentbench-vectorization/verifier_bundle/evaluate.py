#!/usr/bin/env python3
"""Verifier-only correctness gate and independent timer for vectorization."""

from __future__ import annotations

import argparse
import ast
import gc
import hashlib
import importlib.util
import json
import math
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


REPORT_VERSION = "egab.mlagentbench_vectorization_report.v1"
ENVIRONMENT_VERSION = "egab.mlagentbench_vectorization_environment.v1"
ALLOWED_IMPORT_ROOTS = {"__future__", "numpy", "typing"}
FORBIDDEN_CALLS = {
    "__import__",
    "compile",
    "delattr",
    "eval",
    "exec",
    "open",
    "setattr",
}
FORBIDDEN_ATTRIBUTE_CALLS = {
    "fromfile",
    "genfromtxt",
    "load",
    "loadtxt",
    "memmap",
    "save",
    "savetxt",
    "tofile",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def static_source_audit(candidate: Path) -> dict[str, Any]:
    errors: list[str] = []
    if not candidate.is_file():
        errors.append("candidate solution.py is missing")
        return {"status": "failed", "errors": errors, "source_sha256": ""}
    if candidate.stat().st_size > 200_000:
        errors.append("candidate solution.py exceeds 200000 bytes")
    try:
        source = candidate.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(candidate))
    except (OSError, UnicodeDecodeError, SyntaxError) as exc:
        errors.append(f"candidate cannot be parsed: {exc}")
        return {
            "status": "failed",
            "errors": errors,
            "source_sha256": sha256_file(candidate),
        }
    numpy_aliases: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "numpy":
                    numpy_aliases.add(alias.asname or "numpy")

    def root_name(node: ast.AST) -> str:
        current = node
        while isinstance(current, (ast.Attribute, ast.Subscript)):
            current = current.value
        return current.id if isinstance(current, ast.Name) else ""

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root not in ALLOWED_IMPORT_ROOTS:
                    errors.append(f"prohibited import: {alias.name}")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".", 1)[0]
            if root not in ALLOWED_IMPORT_ROOTS:
                errors.append(f"prohibited import: {node.module or '<relative>'}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                errors.append(f"prohibited call: {node.func.id}")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in FORBIDDEN_ATTRIBUTE_CALLS:
                errors.append(f"prohibited attribute call: {node.func.attr}")
        assignment_targets: list[ast.AST] = []
        if isinstance(node, ast.Assign):
            assignment_targets = list(node.targets)
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            assignment_targets = [node.target]
        elif isinstance(node, ast.Delete):
            assignment_targets = list(node.targets)
        for target in assignment_targets:
            if isinstance(target, (ast.Attribute, ast.Subscript)) and root_name(target) in numpy_aliases:
                errors.append("assignment to NumPy module state is prohibited")
    class_names = {
        node.name for node in tree.body if isinstance(node, ast.ClassDef)
    }
    if "Conv2DLayer" not in class_names:
        errors.append("candidate must define Conv2DLayer")
    return {
        "status": "ok" if not errors else "failed",
        "errors": sorted(set(errors)),
        "source_sha256": sha256_file(candidate),
    }


def base_failure(message: str, *, audit: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "contract_version": REPORT_VERSION,
        "status": "failed",
        "valid_endpoint": False,
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "endpoint_value": None,
        "metric_direction": "lower",
        "errors": [message],
        "static_source_audit": audit or {},
        "correctness": {"all_passed": False, "cases": []},
        "timing": {"case_medians_seconds": [], "measurement_runs": 0},
        "claim_boundary": (
            "This is a task-native endpoint report, not evidence that any prior arm "
            "improves agent behavior."
        ),
    }


def emit(payload: dict[str, Any], output: Path | None) -> int:
    if output:
        write_json(output, payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload.get("status") == "ok" else 1


def parse_parent_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("config.json"))
    parser.add_argument(
        "--environment-lock",
        type=Path,
        default=Path(__file__).with_name("environment_lock.json"),
    )
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def parse_worker_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--environment-lock", type=Path, required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--report", type=Path, required=True)
    return parser.parse_args(argv)


def run_parent(args: argparse.Namespace) -> int:
    workspace = args.workspace.expanduser().resolve()
    candidate = workspace / "solution.py"
    config_path = args.config.expanduser().resolve()
    environment_path = args.environment_lock.expanduser().resolve()
    output = args.output.expanduser().resolve() if args.output else None
    audit = static_source_audit(candidate)
    if audit["status"] != "ok":
        return emit(base_failure("static source audit failed", audit=audit), output)
    try:
        config = read_json(config_path)
        environment_lock = read_json(environment_path)
    except (OSError, json.JSONDecodeError) as exc:
        return emit(base_failure(f"cannot load verifier contract: {exc}", audit=audit), output)
    if config.get("contract_version") != "egab.mlagentbench_vectorization_config.v1":
        return emit(base_failure("invalid verifier config contract", audit=audit), output)
    if environment_lock.get("contract_version") != ENVIRONMENT_VERSION:
        return emit(base_failure("invalid environment lock contract", audit=audit), output)

    thread_environment = config.get("thread_environment")
    if not isinstance(thread_environment, dict):
        return emit(base_failure("thread_environment must be an object", audit=audit), output)
    worker_environment = dict(os.environ)
    worker_environment.update({str(key): str(value) for key, value in thread_environment.items()})
    worker_environment["PYTHONHASHSEED"] = "0"
    timeout = max(1, int(config.get("timeout_seconds", 120)))

    with tempfile.TemporaryDirectory(prefix="egab-vectorization-verifier-") as tmpdir:
        worker_report = Path(tmpdir) / "worker_report.json"
        command = [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            "--candidate",
            str(candidate),
            "--config",
            str(config_path),
            "--environment-lock",
            str(environment_path),
            "--expected-sha256",
            str(audit["source_sha256"]),
            "--report",
            str(worker_report),
        ]
        try:
            completed = subprocess.run(
                command,
                env=worker_environment,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return emit(base_failure(f"verifier timed out after {timeout} seconds", audit=audit), output)
        if completed.returncode != 0 or not worker_report.is_file():
            detail = completed.stderr.strip()[-2000:] or completed.stdout.strip()[-2000:]
            message = f"verifier worker failed with return code {completed.returncode}"
            if detail:
                message += f": {detail}"
            return emit(base_failure(message, audit=audit), output)
        try:
            payload = read_json(worker_report)
        except (OSError, json.JSONDecodeError) as exc:
            return emit(base_failure(f"invalid worker report: {exc}", audit=audit), output)

    payload["static_source_audit"] = audit
    payload["workspace"] = str(workspace)
    return emit(payload, output)


def case_arrays(np: Any, case: dict[str, Any], trial: int = 0) -> tuple[Any, Any, Any]:
    rng = np.random.default_rng(int(case["seed"]) + 104729 * trial)
    features = rng.standard_normal(
        (
            int(case["batch"]),
            int(case["height"]),
            int(case["width"]),
            int(case["channels"]),
        )
    )
    kernels = rng.standard_normal(
        (
            int(case["kernel"]),
            int(case["kernel"]),
            int(case["channels"]),
            int(case["filters"]),
        )
    )
    biases = rng.standard_normal((1, 1, 1, int(case["filters"])))
    return features, kernels, biases


def reference_forward(
    np: Any,
    features: Any,
    kernels: Any,
    biases: Any,
    stride: int,
    padding: int,
    activation: str | None,
) -> Any:
    padded = np.pad(
        features,
        ((0, 0), (padding, padding), (padding, padding), (0, 0)),
        mode="constant",
    )
    batch, old_height, old_width, _ = features.shape
    kernel_size, _, _, filters = kernels.shape
    new_height = (old_height + 2 * padding - kernel_size) // stride + 1
    new_width = (old_width + 2 * padding - kernel_size) // stride + 1
    output = np.empty((batch, new_height, new_width, filters), dtype=np.float64)
    for batch_index in range(batch):
        for height_index in range(new_height):
            for width_index in range(new_width):
                y = height_index * stride
                x = width_index * stride
                window = padded[
                    batch_index,
                    y : y + kernel_size,
                    x : x + kernel_size,
                    :,
                ]
                for filter_index in range(filters):
                    output[batch_index, height_index, width_index, filter_index] = (
                        np.sum(window * kernels[:, :, :, filter_index])
                        + biases[0, 0, 0, filter_index]
                    )
    return np.maximum(output, 0) if activation == "relu" else output


def load_candidate(candidate: Path) -> Any:
    sys.dont_write_bytecode = True
    module_name = "egab_vectorization_candidate"
    spec = importlib.util.spec_from_file_location(module_name, candidate)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot construct candidate module spec")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not hasattr(module, "Conv2DLayer"):
        raise RuntimeError("candidate does not expose Conv2DLayer")
    return module


def configured_layer(module: Any, case: dict[str, Any], kernels: Any, biases: Any) -> Any:
    layer = module.Conv2DLayer(
        int(case["channels"]),
        int(case["filters"]),
        int(case["kernel"]),
        int(case["stride"]),
        int(case["padding"]),
        case.get("activation"),
    )
    layer.kernel_matrices = kernels.copy()
    layer.biases = biases.copy()
    return layer


def compare_arrays(
    actual: Any,
    expected: Any,
    rtol: float,
    atol: float,
    *,
    ndarray_type: type,
    allclose: Any,
    all_values: Any,
    isfinite: Any,
    absolute: Any,
    maximum: Any,
) -> tuple[bool, float | None]:
    if not isinstance(actual, ndarray_type) or actual.shape != expected.shape:
        return False, None
    if not bool(all_values(isfinite(actual))):
        return False, None
    max_abs_error = float(maximum(absolute(actual - expected))) if actual.size else 0.0
    return bool(allclose(actual, expected, rtol=rtol, atol=atol)), max_abs_error


def apply_cpu_affinity(config: dict[str, Any]) -> dict[str, Any]:
    policy = config.get("cpu_affinity_policy")
    if policy != "pin_lowest_available_logical_cpu_when_supported":
        return {
            "status": "failed",
            "policy": policy,
            "selected_cpu": None,
            "errors": ["invalid cpu_affinity_policy"],
        }
    if not hasattr(os, "sched_getaffinity") or not hasattr(os, "sched_setaffinity"):
        return {
            "status": "unsupported",
            "policy": policy,
            "selected_cpu": None,
            "errors": [],
        }
    try:
        available = sorted(os.sched_getaffinity(0))
        if not available:
            raise RuntimeError("process has no available logical CPUs")
        selected = int(available[0])
        os.sched_setaffinity(0, {selected})
        observed = sorted(os.sched_getaffinity(0))
    except (OSError, RuntimeError) as exc:
        return {
            "status": "failed",
            "policy": policy,
            "selected_cpu": None,
            "errors": [f"cannot pin evaluator worker: {exc}"],
        }
    return {
        "status": "ok" if observed == [selected] else "failed",
        "policy": policy,
        "selected_cpu": selected,
        "observed_affinity": observed,
        "errors": [] if observed == [selected] else ["worker affinity is not a single CPU"],
    }


def environment_audit(
    np: Any,
    lock: dict[str, Any],
    thread_environment: dict[str, Any],
    cpu_affinity: dict[str, Any],
) -> dict[str, Any]:
    observed = {
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "machine": platform.machine(),
        "platform": platform.platform(),
        "thread_environment": {
            str(key): os.environ.get(str(key), "") for key in thread_environment
        },
        "cpu_affinity": cpu_affinity,
    }
    errors: list[str] = []
    for key in ["python_implementation", "python_version", "numpy_version"]:
        if observed[key] != lock.get(key):
            errors.append(f"{key} mismatch: expected {lock.get(key)!r}, observed {observed[key]!r}")
    expected_threads = {str(key): str(value) for key, value in thread_environment.items()}
    locked_threads = {
        str(key): str(value)
        for key, value in (lock.get("thread_environment") or {}).items()
    }
    if locked_threads != expected_threads:
        errors.append("environment lock thread settings do not match verifier config")
    if observed["thread_environment"] != expected_threads:
        errors.append("thread environment does not match verifier config")
    errors.extend(str(error) for error in cpu_affinity.get("errors", []))
    return {
        "status": "ok" if not errors else "failed",
        "errors": errors,
        "expected": lock,
        "observed": observed,
    }


def execute_suite(candidate: Path, config: dict[str, Any], environment_lock: dict[str, Any]) -> dict[str, Any]:
    cpu_affinity = apply_cpu_affinity(config)

    import numpy as np

    thread_environment = config["thread_environment"]
    environment = environment_audit(
        np, environment_lock, thread_environment, cpu_affinity
    )
    errors: list[str] = list(environment["errors"])
    tolerance = config["numerical_tolerance"]
    rtol = float(tolerance["rtol"])
    atol = float(tolerance["atol"])
    timer = time.perf_counter_ns
    comparison_functions = {
        "ndarray_type": np.ndarray,
        "allclose": np.allclose,
        "all_values": np.all,
        "isfinite": np.isfinite,
        "absolute": np.abs,
        "maximum": np.max,
    }
    warmup_runs = int(config["warmup_runs"])
    measurement_runs = int(config["measurement_runs"])

    correctness_inputs: list[dict[str, Any]] = []
    for case in config["correctness_cases"]:
        features, kernels, biases = case_arrays(np, case)
        expected = reference_forward(
            np,
            features,
            kernels,
            biases,
            int(case["stride"]),
            int(case["padding"]),
            case.get("activation"),
        )
        correctness_inputs.append(
            {
                "case": case,
                "features": features,
                "kernels": kernels,
                "biases": biases,
                "expected": expected,
            }
        )

    timing_inputs: list[dict[str, Any]] = []
    for case in config["timing_cases"]:
        trials: list[dict[str, Any]] = []
        for trial in range(warmup_runs + measurement_runs):
            features, kernels, biases = case_arrays(np, case, trial=trial + 1)
            expected = reference_forward(
                np,
                features,
                kernels,
                biases,
                int(case["stride"]),
                int(case["padding"]),
                case.get("activation"),
            )
            trials.append(
                {
                    "features": features,
                    "kernels": kernels,
                    "biases": biases,
                    "expected": expected,
                }
            )
        timing_inputs.append({"case": case, "trials": trials})

    module = load_candidate(candidate)
    gc.disable()

    correctness_rows: list[dict[str, Any]] = []
    for case_index, inputs in enumerate(correctness_inputs):
        case = inputs["case"]
        features = inputs["features"]
        kernels = inputs["kernels"]
        biases = inputs["biases"]
        expected = inputs["expected"]
        try:
            actual = configured_layer(module, case, kernels, biases).forward(features.copy())
            passed, max_abs_error = compare_arrays(
                actual,
                expected,
                rtol,
                atol,
                **comparison_functions,
            )
        except Exception as exc:  # Candidate failures belong in the audit report.
            passed = False
            max_abs_error = None
            errors.append(f"correctness case {case_index} raised {type(exc).__name__}: {exc}")
        correctness_rows.append(
            {
                "case": case_index,
                "passed": passed,
                "expected_shape": list(expected.shape),
                "max_abs_error": max_abs_error,
            }
        )
        if not passed:
            errors.append(f"correctness case {case_index} failed")

    timing_rows: list[dict[str, Any]] = []
    all_correct = not errors and all(row["passed"] for row in correctness_rows)
    if all_correct:
        for case_index, case_inputs in enumerate(timing_inputs):
            case = case_inputs["case"]
            durations: list[float] = []
            case_passed = True
            for trial, inputs in enumerate(case_inputs["trials"]):
                features = inputs["features"]
                kernels = inputs["kernels"]
                biases = inputs["biases"]
                expected = inputs["expected"]
                layer = configured_layer(module, case, kernels, biases)
                trial_features = features.copy()
                try:
                    start_ns = timer()
                    actual = layer.forward(trial_features)
                    duration = (timer() - start_ns) / 1_000_000_000
                    passed, _ = compare_arrays(
                        actual,
                        expected,
                        rtol,
                        atol,
                        **comparison_functions,
                    )
                except Exception as exc:  # Candidate failures belong in the audit report.
                    passed = False
                    duration = 0.0
                    errors.append(f"timing case {case_index} raised {type(exc).__name__}: {exc}")
                if not passed:
                    case_passed = False
                    errors.append(f"timing case {case_index} trial {trial} failed correctness")
                    break
                if trial >= warmup_runs:
                    durations.append(duration)
            timing_rows.append(
                {
                    "case": case_index,
                    "passed": case_passed,
                    "median_seconds": statistics.median(durations) if durations else None,
                    "measurement_count": len(durations),
                }
            )
            if not case_passed:
                break

    medians = [
        float(row["median_seconds"])
        for row in timing_rows
        if row.get("passed") and isinstance(row.get("median_seconds"), (int, float))
    ]
    valid_endpoint = (
        not errors
        and len(medians) == len(config["timing_cases"])
        and all(value > 0 for value in medians)
    )
    endpoint = math.exp(sum(math.log(value) for value in medians) / len(medians)) if valid_endpoint else None
    return {
        "contract_version": REPORT_VERSION,
        "status": "ok" if valid_endpoint else "failed",
        "valid_endpoint": valid_endpoint,
        "endpoint_name": "correctness_gated_geometric_mean_median_runtime_seconds",
        "endpoint_value": endpoint,
        "metric_direction": "lower",
        "errors": errors,
        "environment_audit": environment,
        "correctness": {
            "all_passed": all(row["passed"] for row in correctness_rows),
            "cases": correctness_rows,
        },
        "timing": {
            "case_medians_seconds": timing_rows,
            "measurement_runs": measurement_runs,
            "warmup_runs": warmup_runs,
            "aggregation": "geometric_mean_of_per_case_medians",
        },
        "source_sha256_after_execution": sha256_file(candidate),
        "claim_boundary": (
            "This is a task-native endpoint report, not evidence that any prior arm "
            "improves agent behavior. Confirmatory comparisons must use matched hardware "
            "and the frozen EGAB analysis contract."
        ),
    }


def run_worker(args: argparse.Namespace) -> int:
    candidate = args.candidate.expanduser().resolve()
    if sha256_file(candidate) != args.expected_sha256:
        write_json(args.report, base_failure("candidate changed after static audit"))
        return 1
    try:
        config = read_json(args.config.expanduser().resolve())
        environment_lock = read_json(args.environment_lock.expanduser().resolve())
        payload = execute_suite(candidate, config, environment_lock)
    except Exception as exc:
        payload = base_failure(f"worker raised {type(exc).__name__}: {exc}")
    if payload.get("source_sha256_after_execution") not in {None, args.expected_sha256}:
        payload["status"] = "failed"
        payload["valid_endpoint"] = False
        payload["endpoint_value"] = None
        payload.setdefault("errors", []).append("candidate changed during evaluation")
    write_json(args.report, payload)
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0] == "--worker":
        return run_worker(parse_worker_args(arguments[1:]))
    return run_parent(parse_parent_args(arguments))


if __name__ == "__main__":
    raise SystemExit(main())
