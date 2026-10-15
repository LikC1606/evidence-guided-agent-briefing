"""Corrected child executor: restores pure builtins allowed by the task contract.

Process isolation and a restricted Python interface prevent accidental reference
access. This is not a security sandbox against adversarial Python programs.
"""
import ast
import builtins
import contextlib
import io
import json
from pathlib import Path
import resource
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prior_condition_public as public

NAMES = (
    "inspect_target", "normal_equations", "svd_least_squares",
    "row_mean_uncertainty", "unit_mean_uncertainty",
    "row_slope_uncertainty", "unit_slope_uncertainty",
    "row_validation", "unit_validation", "forward_validation",
)
IMPORTS = {"numpy", "math", "statistics", "collections", "itertools"}


def legal_tree(code):
    tree = ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            if any(m.split(".")[0] not in IMPORTS for m in modules):
                raise ValueError("Import outside the declared interface")
        if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
            raise ValueError("Dunder introspection outside the declared interface")
    return tree


def allowed_import(name, *args, **kwargs):
    if name.split(".")[0] not in IMPORTS:
        raise ImportError(name)
    return builtins.__import__(name, *args, **kwargs)


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    resource.setrlimit(resource.RLIMIT_AS, (1024**3, 1024**3))
    resource.setrlimit(resource.RLIMIT_FSIZE, (128 * 1024, 128 * 1024))
    payload = json.load(sys.stdin)
    traces = []
    safe_names = (
        "abs", "all", "any", "bool", "dict", "enumerate", "Exception", "float",
        "int", "isinstance", "len", "list", "map", "max", "min", "range", "repr",
        "round", "set", "slice", "sorted", "str", "sum", "tuple", "ValueError",
        "TypeError", "RuntimeError", "zip", "print", "__build_class__",
    )
    # The complete target contract permits ordinary pure Python algorithms.
    # Original omission of hash/type/etc. was an execution bug, not model error.
    safe_names += (
        "ArithmeticError", "AssertionError", "AttributeError", "BaseException",
        "BufferError", "EOFError", "ImportError", "IndexError", "KeyError",
        "LookupError", "MemoryError", "NameError", "NotImplementedError",
        "OSError", "OverflowError", "StopIteration", "SyntaxError",
        "UnboundLocalError", "ZeroDivisionError", "ascii", "bin", "bytearray",
        "bytes", "callable", "chr", "classmethod", "complex", "divmod",
        "filter", "format", "frozenset", "hash", "hex", "issubclass", "iter",
        "memoryview", "next", "object", "oct", "ord", "pow", "property",
        "reversed", "staticmethod", "super", "type",
    )
    namespace = {"__builtins__": {n: getattr(builtins, n) for n in safe_names},
                 "__name__": "submitted_program"}
    namespace["__builtins__"]["__import__"] = allowed_import

    def traced(name):
        operation = getattr(public, name)
        def invoke(data):
            entry = {"operation": name}
            traces.append(entry)
            if len(traces) > 100:
                raise ValueError("Public-operation call limit exceeded")
            try:
                value = operation(data)
                if name == "inspect_target":
                    entry["observation"] = value
                return value
            except Exception as exc:
                entry["error_type"] = type(exc).__name__
                raise
        return invoke

    namespace.update({name: traced(name) for name in NAMES})
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(legal_tree(payload["code"]), "<submitted>", "exec"), namespace)
            result = namespace["analyze"](payload["data"])
        # The interface requires plain JSON values; no NumPy coercion by the host.
        encoded = json.dumps({"executed": True, "output": result, "trace": traces}, allow_nan=False)
        if len(encoded.encode()) > 65536:
            raise ValueError("Output size limit exceeded")
        print(encoded)
    except Exception as exc:
        print(json.dumps({"executed": False, "error_type": type(exc).__name__,
                          "error": str(exc)[:300], "trace": traces}))


if __name__ == "__main__":
    main()
