"""Point to the value of a trailing expression on a silent successful script."""
import ast
import json
from pathlib import PurePath
import re

DECODER = json.JSONDecoder()


def output_note(code, raw, ref):
    try:
        receipt, _ = DECODER.raw_decode(raw)
    except (ValueError, TypeError):
        return None
    return silent_python_note(code, receipt, ref)


def command_output_note(argv, receipt, ref):
    """Adapt the standalone workspace's native argv and execution receipt."""
    if (len(argv) >= 3 and argv[1] == "-c"
            and re.fullmatch(r"python(?:3(?:\.\d+)?)?", PurePath(argv[0]).name)):
        return silent_python_note(argv[2], receipt, ref)
    return None


def silent_python_note(code, receipt, ref):
    if (not isinstance(receipt, dict) or type(receipt.get("returncode")) is not int
            or receipt["returncode"] != 0 or receipt.get("timed_out")
            or receipt.get("stdout_truncated") or not isinstance(receipt.get("stdout"), str)
            or receipt["stdout"].strip() or not isinstance(code, str)):
        return None
    try:
        statements = ast.parse(code).body
    except (ValueError, SyntaxError, RecursionError):
        return None
    if not statements or not isinstance(statements[-1], ast.Expr):
        return None
    expression = statements[-1].value
    if (isinstance(expression, ast.Constant) or
            isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name)
            and expression.func.id == "print"):
        return None
    source = ast.get_source_segment(code, expression)
    if not source or len(source) > 120 or "\n" in source:
        return None
    return (f"[EGAB] {ref} exited successfully with empty stdout. The final expression "
            f"`{source}` had no explicit output. If you need its value, add an explicit "
            "display of the relevant value or a small sample to the script.")
