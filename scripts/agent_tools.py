"""Small, model-independent tools for the standalone EGAB agent.

File tools resolve paths inside the selected workspace. The optional command
tool runs an argv with a restricted environment; it is not an OS sandbox.
"""

from __future__ import annotations

import ast
import codecs
from copy import deepcopy
from dataclasses import dataclass
import json
import math
import operator
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import time
from typing import Any, Callable


_JSON_TYPES = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


class MissingRequiredArguments(ValueError):
    def __init__(self, location, missing):
        self.location = location
        self.missing = missing
        super().__init__(f"{location}: missing required arguments {sorted(missing)}")


def _validate(value: Any, schema: dict, location: str) -> None:
    """Validate the basic JSON Schema types used by tool arguments."""
    kind = schema.get("type")
    kinds = kind if isinstance(kind, list) else [kind] if kind else []
    if any(item not in _JSON_TYPES for item in kinds):
        raise ValueError(f"{location}: unsupported schema type {kind!r}")
    if kinds and not any(_JSON_TYPES[item](value) for item in kinds):
        raise ValueError(f"{location}: expected {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{location}: value must be one of {schema['enum']!r}")
    if "const" in schema and value != schema["const"]:
        raise ValueError(f"{location}: expected {schema['const']!r}")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        missing = set(schema.get("required", [])) - value.keys()
        if missing:
            raise MissingRequiredArguments(location, missing)
        additional = schema.get("additionalProperties", False)
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{location}: object keys must be strings")
            if key in properties:
                _validate(item, properties[key], f"{location}.{key}")
            elif isinstance(additional, dict):
                _validate(item, additional, f"{location}.{key}")
            elif not additional:
                raise ValueError(f"{location}: unknown argument {key!r}")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ValueError(f"{location}: too few items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise ValueError(f"{location}: too many items")
        for index, item in enumerate(value):
            _validate(item, schema.get("items", {}), f"{location}[{index}]")
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise ValueError(f"{location}: string is too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise ValueError(f"{location}: string is too long")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{location}: number must be finite")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{location}: number is below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{location}: number is above maximum")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            raise ValueError(f"{location}: number must exceed minimum")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            raise ValueError(f"{location}: number must be below maximum")


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[dict], Any]
    success_field: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("tool name must be a nonempty string")
        if not isinstance(self.description, str) or not callable(self.handler):
            raise ValueError("tool requires a description and callable handler")
        if not isinstance(self.parameters, dict) or self.parameters.get("type") != "object":
            raise ValueError("tool parameters must have type 'object'")
        if self.success_field is not None and (
            not isinstance(self.success_field, str) or not self.success_field.strip()
        ):
            raise ValueError("success_field must name a boolean field in the tool result")
        try:
            json.dumps(self.parameters, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("tool parameters must be JSON serializable") from error

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": deepcopy(self.parameters)}

    def execute(self, arguments: dict) -> Any:
        _validate(arguments, self.parameters, "arguments")
        try:
            json.dumps(arguments, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("tool arguments must be JSON serializable") from error
        result = self.handler(arguments)
        try:
            json.dumps(result, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError(f"tool {self.name!r} result must be JSON serializable") from error
        return result


def _object(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def _command_environment() -> dict[str, str]:
    names = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "LC_COLLATE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME", "TZ"}
    environment = {name: os.environ[name] for name in names if name in os.environ}
    environment.setdefault("PATH", os.defpath)
    return environment


def _run_command(command: list[str], workspace: Path, timeout: float, limit: int) -> dict:
    if os.name != "posix":
        raise OSError("run_command requires POSIX process groups")
    environment = _command_environment()
    search_path = os.pathsep.join(str(workspace / part) for part in environment["PATH"].split(os.pathsep))
    requested = str(workspace / command[0]) if os.path.dirname(command[0]) else command[0]
    executable = shutil.which(requested, path=search_path)
    if executable is None:
        raise FileNotFoundError(f"command not found: {command[0]}")
    shells = {"sh", "bash", "dash", "zsh", "ksh", "fish", "csh", "tcsh", "pwsh", "powershell", "cmd", "cmd.exe"}
    if Path(executable).resolve().name in shells or Path(command[0]).name in shells:
        raise ValueError("run_command accepts executable argv, not shell interpreters")
    process = subprocess.Popen(
        [executable, *command[1:]], cwd=workspace, env=environment, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False,
        start_new_session=True,
    )
    output: dict[str, list[str]] = {"stdout": [], "stderr": []}
    truncated = {"stdout": False, "stderr": False}
    decoders = {name: codecs.getincrementaldecoder("utf-8")("replace") for name in output}
    captured = 0
    timed_out = False
    deadline = time.monotonic() + timeout

    def capture(name: str, data: bytes, *, final: bool = False) -> None:
        nonlocal captured
        text = decoders[name].decode(data, final=final)
        remaining = limit - captured
        if text and remaining:
            output[name].append(text[:remaining])
        captured += min(len(text), remaining)
        truncated[name] |= len(text) > remaining

    def stop_group() -> None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    try:
        with selectors.DefaultSelector() as selector:
            for name, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):
                os.set_blocking(pipe.fileno(), False)
                selector.register(pipe, selectors.EVENT_READ, name)
            drain_deadline = None
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0 and not timed_out:
                    timed_out = True
                    stop_group()
                    drain_deadline = time.monotonic() + 0.5
                if timed_out and time.monotonic() >= drain_deadline:
                    break
                for key, _ in selector.select(timeout=min(0.05, max(0.0, remaining)) if not timed_out else 0.05):
                    try:
                        data = os.read(key.fileobj.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    if data:
                        capture(key.data, data)
                    else:
                        selector.unregister(key.fileobj)
            if not timed_out:
                try:
                    process.wait(timeout=max(0.0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    stop_group()
            process.wait(timeout=5)
    finally:
        # Reap the direct child and stop ordinary descendants even if they closed
        # their output pipes before the parent exited.
        stop_group()
        process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()
    for name in output:
        capture(name, b"", final=True)
    return {
        "returncode": process.returncode,
        "stdout": "".join(output["stdout"]), "stderr": "".join(output["stderr"]),
        "timed_out": timed_out, "truncated": any(truncated.values()),
        "stdout_truncated": truncated["stdout"], "stderr_truncated": truncated["stderr"],
    }


def workspace_tools(
    workspace: Path | str, *, allow_shell: bool = False,
    command_timeout: float = 30.0, max_output_chars: int = 12000,
) -> list[Tool]:
    """Create local tools; ``allow_shell`` opts into argv commands, not a shell.

    Output text is capped at ``max_output_chars``; command stdout and stderr
    share that cap. Commands have host permissions and are not confined by the
    file tools' path checks.
    """
    root = Path(workspace).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    if isinstance(max_output_chars, bool) or not isinstance(max_output_chars, int) or max_output_chars <= 0:
        raise ValueError("max_output_chars must be a positive integer")
    if isinstance(command_timeout, bool) or not isinstance(command_timeout, (int, float)) or not math.isfinite(command_timeout) or command_timeout <= 0:
        raise ValueError("command_timeout must be finite and positive")
    if not isinstance(allow_shell, bool):
        raise ValueError("allow_shell must be a boolean")

    def resolve(value: str) -> Path:
        path = (root / value).resolve()
        if not path.is_relative_to(root):
            raise ValueError("path must stay inside the workspace")
        return path

    def relative(path: Path) -> str:
        return path.relative_to(root).as_posix()

    def check_regular_file(path: Path) -> None:
        if path.is_dir():
            raise IsADirectoryError(path)
        if path.exists() and not path.is_file():
            raise ValueError("file tools accept regular files only")

    def list_files(arguments: dict) -> dict:
        path = resolve(arguments.get("path", "."))
        entries = []
        result = {"path": relative(path), "entries": entries, "truncated": False}
        # The agent also caps the serialized result. Account for this envelope
        # and list separators so the visible entries stay structured.
        used = len(json.dumps(result, ensure_ascii=False))
        with os.scandir(path) as listing:
            for entry in listing:
                kind = "symlink" if entry.is_symlink() else "directory" if entry.is_dir(follow_symlinks=False) else "file"
                item = {"path": relative(path / entry.name), "type": kind}
                size = len(json.dumps(item, ensure_ascii=False)) + (2 if entries else 0)
                if used + size > max_output_chars:
                    result["truncated"] = True
                    break
                entries.append(item)
                used += size
        entries.sort(key=lambda item: item["path"])
        return result

    def read_file(arguments: dict) -> dict:
        path = resolve(arguments["path"])
        check_regular_file(path)
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            content = stream.read(max_output_chars + 1)
        return {"path": relative(path), "content": content[:max_output_chars], "truncated": len(content) > max_output_chars}

    def write_file(arguments: dict) -> dict:
        path = resolve(arguments["path"])
        check_regular_file(path)
        content = arguments["content"].encode("utf-8")
        if path.exists() and not arguments.get("overwrite", False):
            same = path.stat().st_size == len(content)
            if same:
                with path.open("rb") as existing:
                    for offset in range(0, len(content), 65536):
                        if existing.read(65536) != content[offset:offset + 65536]:
                            same = False
                            break
            if not same:
                raise FileExistsError("file already has different content; set overwrite=true to replace it")
            return {"path": relative(path), "written": False, "size_bytes": len(content)}
        path.parent.mkdir(parents=True, exist_ok=True)
        path = resolve(arguments["path"])
        check_regular_file(path)
        mode = "wb" if arguments.get("overwrite", False) else "xb"
        with path.open(mode) as stream:
            stream.write(content)
        return {"path": relative(path), "written": True, "size_bytes": len(content)}

    path_parameter = {"type": "string", "minLength": 1}
    tools = [
        Tool("list_files", "List entries in a workspace directory.", _object({"path": path_parameter}), list_files),
        Tool("read_file", "Read a workspace text file; long content is truncated.", _object({"path": path_parameter}, ("path",)), read_file),
        Tool("write_file", "Write a workspace UTF-8 file. Replacing different content requires overwrite=true.", _object({"path": path_parameter, "content": {"type": "string"}, "overwrite": {"type": "boolean"}}, ("path", "content")), write_file),
    ]
    if allow_shell:
        tools.append(Tool(
            "run_command", "Run an executable argv in the workspace with a timeout and bounded output; host permissions apply.",
            _object({
                "command": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
                "timeout": {"type": "number", "exclusiveMinimum": 0, "maximum": float(command_timeout)},
            }, ("command",)),
            lambda arguments: _run_command(arguments["command"], root, float(arguments.get("timeout", command_timeout)), max_output_chars),
        ))
    return tools


def _fit_linear(xs: list[float], ys: list[float]) -> dict[str, float]:
    """Ordinary least squares fit y = slope * x + intercept."""
    if len(xs) != len(ys) or len(xs) < 2:
        raise ValueError("fit_linear requires matching sequences of length >= 2")
    x_vals = [float(v) for v in xs]
    y_vals = [float(v) for v in ys]
    mx = sum(x_vals) / len(x_vals)
    my = sum(y_vals) / len(y_vals)
    sxx = sum((x - mx) ** 2 for x in x_vals)
    if sxx <= 0:
        raise ValueError("fit_linear requires at least two distinct x values")
    slope = sum((x - mx) * (y - my) for x, y in zip(x_vals, y_vals)) / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in y_vals)
    ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(x_vals, y_vals))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    return {"slope": slope, "intercept": intercept, "r2": r2, "rmse": math.sqrt(ss_res / len(x_vals))}


def _solve_linear(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting for small dense systems."""
    n = len(matrix)
    if n == 0 or n > 12 or len(rhs) != n or any(len(row) != n for row in matrix):
        raise ValueError("solve_linear requires a nonempty square matrix (n <= 12) matching rhs")
    aug = [[float(v) for v in row] + [float(rhs[i])] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-14:
            raise ValueError("singular linear system")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        div = aug[col][col]
        for j in range(col, n + 1):
            aug[col][j] /= div
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                factor = aug[r][col]
                for j in range(col, n + 1):
                    aug[r][j] -= factor * aug[col][j]
    return [aug[i][n] for i in range(n)]


def _fit_poly2(xs: list[float], ys: list[float]) -> dict[str, Any]:
    """Ordinary least squares quadratic fit y = c0 + c1*x + c2*x^2."""
    if len(xs) != len(ys) or len(xs) < 3:
        raise ValueError("fit_poly2 requires matching sequences of length >= 3")
    x_vals = [float(v) for v in xs]
    y_vals = [float(v) for v in ys]
    sums = [sum(x ** k for x in x_vals) for k in range(5)]
    rhs = [sum((x ** k) * y for x, y in zip(x_vals, y_vals)) for k in range(3)]
    mat = [[sums[i + j] for j in range(3)] for i in range(3)]
    c0, c1, c2 = _solve_linear(mat, rhs)
    preds = [c0 + c1 * x + c2 * x * x for x in x_vals]
    rmse = math.sqrt(sum((y - p) ** 2 for y, p in zip(y_vals, preds)) / len(y_vals))
    return {"c0": c0, "c1": c1, "c2": c2, "rmse": rmse}


def _eval_calc_expression(expression: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    """Safely evaluate one pure mathematical/regression expression without code execution."""
    if not isinstance(expression, str) or not expression.strip() or len(expression) > 2000:
        raise ValueError("expression must be a nonempty string up to 2000 chars")
    tree = ast.parse(expression.strip(), mode="eval")
    nodes = list(ast.walk(tree))
    if len(nodes) > 400:
        raise ValueError("expression exceeds AST complexity limit")

    env: dict[str, Any] = {
        "pi": math.pi, "e": math.e,
        "abs": abs, "min": min, "max": max, "sum": sum, "len": len, "round": round,
        "pow": pow, "sqrt": math.sqrt, "exp": math.exp, "log": math.log,
        "log10": math.log10, "log2": math.log2, "sin": math.sin, "cos": math.cos, "tan": math.tan,
        "fit_linear": _fit_linear, "fit_poly2": _fit_poly2, "solve_linear": _solve_linear,
        "zip": lambda *args: list(zip(*args)), "range": lambda *args: list(range(*args)),
    }
    if variables is not None:
        if not isinstance(variables, dict):
            raise ValueError("variables must be an object")
        for key, val in variables.items():
            if not isinstance(key, str) or not key.isidentifier() or key in env:
                raise ValueError(f"invalid variable name: {key!r}")
            env[key] = val

    bin_ops = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
    }
    un_ops = {ast.UAdd: operator.pos, ast.USub: operator.neg}

    def eval_node(node: ast.AST, scope: dict[str, Any]) -> Any:
        if isinstance(node, ast.Expression):
            return eval_node(node.body, scope)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float, str, bool)):
                return node.value
            raise ValueError("unsupported constant type")
        if isinstance(node, ast.Name):
            if node.id not in scope:
                raise ValueError(f"unknown identifier: {node.id}")
            return scope[node.id]
        if isinstance(node, ast.List):
            return [eval_node(elt, scope) for elt in node.elts]
        if isinstance(node, ast.Tuple):
            return tuple(eval_node(elt, scope) for elt in node.elts)
        if isinstance(node, ast.Dict):
            return {eval_node(k, scope): eval_node(v, scope) for k, v in zip(node.keys, node.values)}
        if isinstance(node, ast.UnaryOp) and type(node.op) in un_ops:
            return un_ops[type(node.op)](eval_node(node.operand, scope))
        if isinstance(node, ast.BinOp):
            left = eval_node(node.left, scope)
            right = eval_node(node.right, scope)
            if isinstance(node.op, ast.Pow):
                if isinstance(right, (int, float)) and abs(right) > 1000:
                    raise ValueError("exponent out of bounds")
                return operator.pow(left, right)
            if type(node.op) in bin_ops:
                return bin_ops[type(node.op)](left, right)
            raise ValueError(f"unsupported binary operator: {type(node.op).__name__}")
        if isinstance(node, ast.Subscript):
            container = eval_node(node.value, scope)
            sl = node.slice
            if isinstance(sl, ast.Slice):
                lo = None if sl.lower is None else eval_node(sl.lower, scope)
                hi = None if sl.upper is None else eval_node(sl.upper, scope)
                st = None if sl.step is None else eval_node(sl.step, scope)
                return container[lo:hi:st]
            return container[eval_node(sl, scope)]
        if isinstance(node, ast.ListComp) and len(node.generators) == 1:
            gen = node.generators[0]
            if gen.is_async or gen.ifs or not isinstance(gen.target, ast.Name):
                raise ValueError("only simple single-variable list comprehensions are allowed")
            seq = list(eval_node(gen.iter, scope))
            if len(seq) > 1000:
                raise ValueError("comprehension sequence too large")
            out = []
            for item in seq:
                inner = {**scope, gen.target.id: item}
                out.append(eval_node(node.elt, inner))
            return out
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "math":
            if node.attr.startswith("_") or node.attr not in env:
                raise ValueError(f"unsupported math attribute: {node.attr}")
            return env[node.attr]
        if isinstance(node, ast.Call):
            fn = eval_node(node.func, scope)
            if fn not in env.values() or not callable(fn):
                raise ValueError("only built-in math/fitting functions may be called")
            if node.keywords:
                raise ValueError("keyword arguments are not supported")
            args = [eval_node(a, scope) for a in node.args]
            return fn(*args)
        raise ValueError(f"disallowed syntax: {type(node).__name__}")

    value = eval_node(tree, env)

    def sanitize(v: Any) -> Any:
        if isinstance(v, bool) or isinstance(v, str) or isinstance(v, int) or v is None:
            return v
        if isinstance(v, float):
            if not math.isfinite(v):
                raise ValueError("result is not finite")
            return round(v, 10) if abs(v) >= 1e-12 else v
        if isinstance(v, (list, tuple)):
            return [sanitize(item) for item in v]
        if isinstance(v, dict):
            return {str(k): sanitize(val) for k, val in v.items()}
        raise ValueError("unsupported result type")

    return {"result": sanitize(value)}


def calculator_tool(name: str = "python_calc") -> Tool:
    """Create a deterministic math & regression utility tool safe for all benchmark arms."""
    return Tool(
        name,
        "Evaluate pure mathematical expressions, unit conversions, and fits using math functions "
        "(exp, log, log10, sqrt, sin, cos), fit_linear(xs, ys), fit_poly2(xs, ys), solve_linear(A, b), "
        "sum, min, max, len, and simple list comprehensions `[f(x) for x in xs]`.",
        _object(
            {
                "expression": {"type": "string", "description": "Math expression, e.g. 'fit_linear([1,2,4],[2.1,3.9,8.1])'."},
                "variables": {
                    "type": "object",
                    "additionalProperties": True,
                    "description": "Optional dictionary of named numeric arrays or scalars.",
                },
            },
            ("expression",),
        ),
        lambda args: _eval_calc_expression(args["expression"], args.get("variables")),
    )
