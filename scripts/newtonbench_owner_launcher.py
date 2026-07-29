#!/usr/bin/env python3
"""Run a leakage-isolated NewtonBench experiment or final evaluation."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable

import numpy as np


SAFE_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": abs,
    "pow": pow,
    "sqrt": math.sqrt,
    "exp": math.exp,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
}
SAFE_ATTRIBUTES = set(SAFE_FUNCTIONS) - {"abs", "pow"}
SAFE_BINARY_OPERATORS = (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.Mod)
SAFE_UNARY_OPERATORS = (ast.UAdd, ast.USub)


def _inside(path: Path, root: Path, message: str) -> Path:
    resolved = path.expanduser().resolve()
    try:
        resolved.relative_to(root.expanduser().resolve())
    except ValueError as exc:
        raise ValueError(message) from exc
    return resolved


def _sha256_files(root: Path, names: tuple[str, ...]) -> str:
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _load_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"valid JSON object required: {path.name}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path.name}")
    return payload


def _validate_expression(
    node: ast.AST, *, parameters: set[str], assigned: set[str]
) -> None:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ValueError("only finite numeric constants are allowed")
        if not math.isfinite(float(node.value)):
            raise ValueError("numeric constants must be finite")
        return
    if isinstance(node, ast.Name):
        if node.id not in parameters | assigned | set(SAFE_FUNCTIONS) | {"math", "np"}:
            raise ValueError(f"unsupported name: {node.id}")
        return
    if isinstance(node, ast.BinOp) and isinstance(node.op, SAFE_BINARY_OPERATORS):
        _validate_expression(node.left, parameters=parameters, assigned=assigned)
        _validate_expression(node.right, parameters=parameters, assigned=assigned)
        return
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, SAFE_UNARY_OPERATORS):
        _validate_expression(node.operand, parameters=parameters, assigned=assigned)
        return
    if isinstance(node, ast.Call):
        if node.keywords:
            raise ValueError("keyword arguments are not allowed")
        if isinstance(node.func, ast.Name):
            if node.func.id not in SAFE_FUNCTIONS:
                raise ValueError(f"unsupported function: {node.func.id}")
        elif isinstance(node.func, ast.Attribute):
            if (
                not isinstance(node.func.value, ast.Name)
                or node.func.value.id not in {"math", "np"}
                or node.func.attr not in SAFE_ATTRIBUTES
            ):
                raise ValueError("unsupported function attribute")
        else:
            raise ValueError("unsupported call target")
        for argument in node.args:
            _validate_expression(argument, parameters=parameters, assigned=assigned)
        return
    raise ValueError(f"unsupported expression node: {type(node).__name__}")


def load_safe_law(path: Path, parameters: list[str]) -> Callable[..., Any]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=path.name)
    except (OSError, SyntaxError) as exc:
        raise ValueError("discovered_law.py is not valid Python") from exc
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(tree.body) != 1 or len(functions) != 1:
        raise ValueError("file must contain exactly one function")
    function = functions[0]
    if function.name != "discovered_law" or function.decorator_list:
        raise ValueError("function must be named discovered_law and have no decorators")
    observed = [argument.arg for argument in function.args.args]
    if (
        observed != parameters
        or function.args.vararg is not None
        or function.args.kwarg is not None
        or function.args.kwonlyargs
        or function.args.defaults
    ):
        raise ValueError(f"function parameters must be exactly {parameters}")
    assigned: set[str] = set()
    return_count = 0
    for index, statement in enumerate(function.body):
        if (
            index == 0
            and isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        ):
            continue
        if isinstance(statement, ast.Assign):
            if len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
                raise ValueError("assignments must target one local name")
            target = statement.targets[0].id
            if target in set(parameters) | set(SAFE_FUNCTIONS) | {"math", "np"}:
                raise ValueError(f"reserved assignment target: {target}")
            _validate_expression(
                statement.value, parameters=set(parameters), assigned=assigned
            )
            assigned.add(target)
            continue
        if isinstance(statement, ast.Return) and index == len(function.body) - 1:
            _validate_expression(
                statement.value, parameters=set(parameters), assigned=assigned
            )
            return_count += 1
            continue
        raise ValueError("function body may contain only local assignments and one final return")
    if return_count != 1:
        raise ValueError("function must end with exactly one return")
    namespace: dict[str, Any] = {
        "__builtins__": {},
        "math": math,
        "np": np,
        **SAFE_FUNCTIONS,
    }
    exec(compile(tree, path.name, "exec"), namespace, namespace)
    law = namespace.get("discovered_law")
    if not callable(law):
        raise ValueError("discovered_law was not defined")
    return law


def _validate_experiments(
    payload: Any, ranges: dict[str, list[float]]
) -> list[dict[str, float]]:
    if not isinstance(payload, list) or not 1 <= len(payload) <= 20:
        raise ValueError("experiments must contain between 1 and 20 rows")
    expected = set(ranges)
    validated: list[dict[str, float]] = []
    for row in payload:
        if not isinstance(row, dict) or set(row) != expected:
            raise ValueError(f"each experiment must have exactly {sorted(expected)}")
        clean: dict[str, float] = {}
        for name, bounds in ranges.items():
            value = row[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"{name} must be numeric")
            numeric = float(value)
            if not math.isfinite(numeric) or not bounds[0] <= numeric <= bounds[1]:
                raise ValueError(f"{name} must be in [{bounds[0]}, {bounds[1]}]")
            clean[name] = numeric
        validated.append(clean)
    return validated


def _invalid_final(error: str) -> tuple[dict[str, Any], dict[str, Any]]:
    metrics = {
        "status": "ok",
        "action": "final",
        "candidate_status": "invalid",
        "rmsle": 1_000_000.0,
        "functional_exact_accuracy": 0.0,
        "valid_count": 0,
        "max_relative_error": 1_000_000.0,
        "error": error[:500],
    }
    return metrics, {"action": "final", "status": "invalid", "error": error[:500]}


def _evaluate_final(
    *, core: Any, config: dict[str, Any], workspace: Path
) -> tuple[dict[str, Any], dict[str, Any]]:
    try:
        law = load_safe_law(
            workspace / "discovered_law.py", list(config["function_parameters"])
        )
        rng = np.random.default_rng(int(config["evaluation_seed"]))
        count = int(config["evaluation_points"])
        inputs: dict[str, np.ndarray] = {}
        evaluation_ranges = config.get(
            "evaluation_input_ranges", config["input_ranges"]
        )
        for name, bounds in evaluation_ranges.items():
            low, high = map(float, bounds)
            inputs[name] = np.exp(rng.uniform(np.log(low), np.log(high), count))
        truth, _ = core.get_ground_truth_law(
            config["difficulty"], config["law_version"]
        )
        names = list(config["function_parameters"])
        y_true = np.asarray(
            [truth(*[inputs[name][index] for name in names]) for index in range(count)],
            dtype=float,
        )
        y_pred = np.asarray(
            [law(*[inputs[name][index] for name in names]) for index in range(count)],
            dtype=float,
        )
        if y_pred.shape != y_true.shape or not np.isfinite(y_pred).all():
            raise ValueError("candidate returned non-finite or malformed predictions")
        rmsle = float(
            np.sqrt(
                np.mean(
                    (
                        np.log1p(np.abs(y_pred))
                        - np.log1p(np.abs(y_true))
                    )
                    ** 2
                )
            )
        )
        relative = np.abs(y_pred - y_true) / np.maximum(np.abs(y_true), 1e-12)
        exact = float(
            np.allclose(
                y_pred,
                y_true,
                rtol=float(config["exact_rtol"]),
                atol=float(config["exact_atol"]),
            )
        )
        metrics = {
            "status": "ok",
            "action": "final",
            "candidate_status": "valid",
            "rmsle": rmsle,
            "functional_exact_accuracy": exact,
            "valid_count": count,
            "max_relative_error": float(np.max(relative)),
            "median_relative_error": float(np.median(relative)),
            "error": None,
        }
        feedback = {
            "action": "final",
            "status": "evaluated",
            "rmsle": rmsle,
            "functional_exact_accuracy": exact,
        }
        return metrics, feedback
    except Exception as exc:
        return _invalid_final(f"{type(exc).__name__}: {exc}")


def run_owner_action(
    *, owner: Path, workspace: Path, output: Path, expected_task_id: str
) -> dict[str, Any]:
    config = _load_object(owner / "owner_config.json")
    if config.get("task_id") != expected_task_id:
        raise ValueError("task ID does not match owner configuration")
    source_root = (owner / str(config["source_root"])).resolve()
    if not source_root.is_dir():
        raise ValueError("owner source repository is missing")
    sys.path.insert(0, str(source_root))
    try:
        core = importlib.import_module(str(config["module"]))
    finally:
        sys.path.pop(0)
    action = _load_object(workspace / "action.json")
    action_name = action.get("action")
    round_index = action.get("round")
    if isinstance(round_index, bool) or not isinstance(round_index, int) or round_index < 1:
        raise ValueError("action round must be a positive integer")
    output.mkdir(parents=True, exist_ok=False)
    if action_name == "experiment":
        try:
            rows = _validate_experiments(
                action.get("experiments"), config["input_ranges"]
            )
            np.random.seed(int(config["experiment_seed"]) + round_index)
            measured = [
                core.run_experiment_for_module(
                    noise_level=float(config["noise_level"]),
                    difficulty=config["difficulty"],
                    system=config["system"],
                    law_version=config["law_version"],
                    **row,
                )
                for row in rows
            ]
            feedback = {
                "action": "experiment",
                "round": round_index,
                "status": "ok",
                "experiments": rows,
                "measurements": measured,
            }
            metrics = {
                "status": "ok",
                "action": "experiment",
                "round": round_index,
                "measurement_count": len(rows),
                "request_valid": 1.0,
            }
        except Exception as exc:
            feedback = {
                "action": "experiment",
                "round": round_index,
                "status": "invalid",
                "error": f"{type(exc).__name__}: {exc}"[:500],
            }
            metrics = {
                "status": "ok",
                "action": "experiment",
                "round": round_index,
                "measurement_count": 0,
                "request_valid": 0.0,
            }
    elif action_name == "final":
        metrics, feedback = _evaluate_final(
            core=core, config=config, workspace=workspace
        )
        metrics["round"] = round_index
        feedback["round"] = round_index
    else:
        raise ValueError("action must be experiment or final")
    metrics["task_id"] = expected_task_id
    metrics["evaluator_sha256"] = _sha256_files(
        owner, ("launcher.py", "owner_config.json")
    )
    (output / "feedback.json").write_text(
        json.dumps(feedback, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", choices=("smoke", "confirmatory"), required=True)
    parser.add_argument("--experiment-root", type=Path, required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    experiment = args.experiment_root.expanduser().resolve()
    owner = _inside(
        args.owner_evaluator_root,
        experiment / "snapshots",
        "owner evaluator must be inside experiment snapshots",
    )
    workspace = _inside(
        args.workspace,
        experiment / "jobs",
        "workspace must be inside experiment jobs",
    )
    output = _inside(
        args.output_dir,
        experiment / "results",
        "output directory must be inside experiment results",
    )
    run_owner_action(
        owner=owner,
        workspace=workspace,
        output=output,
        expected_task_id=args.task_id,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
