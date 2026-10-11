#!/usr/bin/env python3
"""Isolated SciCode step evaluator (one candidate function per subprocess).

Mirrors the official harness: the candidate code is executed in the same process
as the step's test cases, and a test passes when it runs to completion without an
assertion error. Unlike the official harness we report per-test partial credit
(the feedback channel needs it).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

WORKER = r'''
import ast, json, os, sys, traceback, types
sys.path.insert(0, os.environ["SCICODE_SCRIPTS"])
import numpy as np
import scipy as sp
from scicode_h5 import process_hdf5_to_tuple
from scicode_cmp import are_dicts_close, cmp_tuple_or_list


def _install_scicode_compare():
    """Publish the upstream ``scicode.compare.cmp`` helpers that some test cases
    import. Without them those tests raise ModuleNotFoundError for every
    candidate, which is an unsatisfiable check rather than a wrong answer."""
    root = types.ModuleType("scicode")
    root.__path__ = []
    compare = types.ModuleType("scicode.compare")
    compare.__path__ = []
    cmp_mod = types.ModuleType("scicode.compare.cmp")
    cmp_mod.cmp_tuple_or_list = cmp_tuple_or_list
    cmp_mod.are_dicts_close = are_dicts_close
    compare.cmp = cmp_mod
    root.compare = compare
    sys.modules.setdefault("scicode", root)
    sys.modules.setdefault("scicode.compare", compare)
    sys.modules.setdefault("scicode.compare.cmp", cmp_mod)


_install_scicode_compare()


def _summarize(v):
    if isinstance(v, np.ndarray):
        flat = v.reshape(-1)[:5]
        return ("ndarray shape=%s dtype=%s values[:5]=%s"
                % (v.shape, v.dtype, np.array2string(flat, precision=6)))
    if isinstance(v, (bool, int, float, complex, np.number)):
        return "%s value=%r" % (type(v).__name__, v)
    if isinstance(v, (list, tuple)):
        if not v:
            return "%s empty" % type(v).__name__
        return "%s len=%d first=%s" % (type(v).__name__, len(v), _summarize(v[0]))
    if isinstance(v, dict):
        return "dict keys=%s" % list(v.keys())[:6]
    return "%s: %s" % (type(v).__name__, str(v)[:120])


def _relerr_class(a, b):
    try:
        a = np.asarray(a, dtype=float).reshape(-1)
        b = np.asarray(b, dtype=float).reshape(-1)
    except Exception:
        return None
    if a.shape != b.shape or a.size == 0:
        return None
    denom = np.maximum(np.abs(b), 1e-12)
    rel = np.abs(a - b) / denom
    r = float(np.median(rel))
    if not np.isfinite(r):
        return "non-finite"
    for lo, lab in ((1e-6, "<1e-6"), (1e-3, "~1e-3"), (1e-2, "~1e-2"),
                    (1e-1, "~1e-1"), (1.0, "~1e0"), (10.0, "~1e1"), (100.0, "~1e2")):
        if r <= lo:
            return lab
    return ">1e2"


def _bin(r):
    for lo, lab in ((1e-6, "<1e-6"), (1e-3, "~1e-3"), (1e-2, "~1e-2"),
                    (1e-1, "~1e-1"), (1.0, "~1e0"), (10.0, "~1e1"), (100.0, "~1e2")):
        if r <= lo:
            return lab
    return ">1e2"


def _worst(model_val, target_val, rel_cut=1e-2):
    """Un-aggregated mismatch: worst-element magnitude and how many elements disagree.

    ``_mismatch`` reports the *median* relative error, which reads as a match when
    only one element of a short tuple is wrong - and the hidden check has still
    failed. These are the same numbers without the median, kept structured so an
    arm can render them (the values themselves are still never emitted).
    """
    try:
        a = np.asarray(model_val, dtype=float).reshape(-1)
        b = np.asarray(target_val, dtype=float).reshape(-1)
    except Exception:
        return None
    if a.shape != b.shape or a.size == 0:
        return None
    with np.errstate(all="ignore"):
        rel = np.abs(a - b) / np.maximum(np.abs(b), 1e-12)
    if not np.all(np.isfinite(rel)):
        return {"worst_rel": "non-finite", "n_disagree": int(a.size), "n": int(a.size)}
    return {"worst_rel": _bin(float(rel.max())),
            "n_disagree": int(np.sum(rel > rel_cut)), "n": int(a.size)}


def _mismatch(model_val, target_val):
    """Coarse, aggregated description of how the model's value differs.

    The expected *value* is never emitted; only non-numeric structure (shape,
    dtype) and a binned order-of-magnitude relative error are reported.
    """
    sa, sb = getattr(model_val, "shape", None), getattr(target_val, "shape", None)
    if sa is not None and sb is not None:
        if tuple(sa) != tuple(sb):
            return "shapes differ: yours %s vs expected %s" % (tuple(sa), tuple(sb))
        da, db = getattr(model_val, "dtype", None), getattr(target_val, "dtype", None)
        if da is not None and db is not None and np.issubdtype(da, np.complexfloating) != np.issubdtype(db, np.complexfloating):
            return "dtype class differs: yours %s vs expected %s" % (da, db)
        cls = _relerr_class(model_val, target_val)
        return ("relative error " + cls) if cls else "values differ"
    if isinstance(model_val, dict) and isinstance(target_val, dict):
        missing = [k for k in target_val if k not in model_val]
        extra = [k for k in model_val if k not in target_val]
        parts = []
        if missing:
            parts.append("missing keys %s" % missing[:5])
        if extra:
            parts.append("unexpected keys %s" % extra[:5])
        return "; ".join(parts) if parts else "values differ"
    cls = _relerr_class(model_val, target_val)
    return ("relative error " + cls) if cls else "values differ"


def _key_kind(key):
    if isinstance(key, str):
        try:
            float(key)
            return "numeric strings"
        except ValueError:
            return "strings"
    if isinstance(key, tuple):
        return f"tuples of {len(key)}"
    return f"{type(key).__name__}"


def _struct_diff(model_val, target_val, label="", depth=0, maxdepth=3):
    """Structural (never numeric) difference between the model's value and the expected one.

    ``_mismatch`` only compares shapes when *both* sides are bare ndarrays, so the commonest
    SciCode comparison - ``cmp_tuple_or_list((positions, L, n), target)``, where both sides are
    tuples - degrades to the useless string "values differ" even when the model's array is 8 rows
    long and the expected one is 10. This walks the containers positionally and reports, per
    element, only the kind of disagreement that is a *contract* fact: shape, dtype class, keys,
    container length, type. It never emits a value.
    """
    out: list[str] = []
    if depth > maxdepth:
        return out
    if isinstance(target_val, dict):
        if not isinstance(model_val, dict):
            return [f"{label}type differs: yours {type(model_val).__name__} vs expected dict"]
        missing = [k for k in target_val if k not in model_val]
        extra = [k for k in model_val if k not in target_val]
        # Only the *kind* of key is reported: for some steps the keys themselves are the
        # quantities being computed, so printing them would hand over the answer.
        if missing:
            out.append(f"{label}{len(missing)} expected key(s) are absent "
                       f"(theirs are {_key_kind(missing[0])})")
        if extra:
            out.append(f"{label}{len(extra)} of your key(s) are not in the expected mapping "
                       f"(yours are {_key_kind(extra[0])})")
        for k in list(target_val)[:4]:
            if k in model_val:
                out += _struct_diff(model_val[k], target_val[k], f"{label}{k}: ", depth + 1, maxdepth)
        return out
    if isinstance(target_val, (list, tuple)):
        if not isinstance(model_val, (list, tuple)):
            return [f"{label}type differs: yours {type(model_val).__name__} "
                    f"vs expected {type(target_val).__name__} of length {len(target_val)}"]
        if len(model_val) != len(target_val):
            out.append(f"{label}container length {len(model_val)} vs expected {len(target_val)}")
        for i in range(min(len(model_val), len(target_val))):
            out += _struct_diff(model_val[i], target_val[i], f"{label}[{i + 1}] ", depth + 1, maxdepth)
        return out
    sa, sb = getattr(model_val, "shape", None), getattr(target_val, "shape", None)
    if sa is not None or sb is not None:
        if tuple(sa or ()) != tuple(sb or ()):
            out.append("%sshapes differ: yours %s vs expected %s"
                       % (label, tuple(sa) if sa is not None else type(model_val).__name__,
                          tuple(sb) if sb is not None else type(target_val).__name__))
            return out
        da, db = getattr(model_val, "dtype", None), getattr(target_val, "dtype", None)
        if (da is not None and db is not None
                and np.issubdtype(da, np.complexfloating) != np.issubdtype(db, np.complexfloating)):
            out.append(f"{label}dtype class differs: yours {da} vs expected {db}")
        return out
    if (type(model_val) is not type(target_val)
            and not isinstance(model_val, (int, float, complex, np.number))):
        out.append(f"{label}type differs: yours {type(model_val).__name__} "
                   f"vs expected {type(target_val).__name__}")
    return out


def _localize(model_val, target_val, rel_cut=1e-2):
    """Where the model's value disagrees, without ever emitting the target.

    Returns a short string: index of the largest relative discrepancy and the
    fraction of elements that differ by more than ``rel_cut``. Values never appear.
    """
    try:
        a = np.asarray(model_val, dtype=complex)
        b = np.asarray(target_val, dtype=complex)
    except Exception:
        return ""
    if a.shape != b.shape or a.size == 0:
        return ""
    with np.errstate(all="ignore"):
        denom = np.maximum(np.abs(b), 1e-12)
        rel = np.abs(a - b) / denom
    if not np.all(np.isfinite(rel)):
        frac = 1.0
        worst = "n/a"
    else:
        flat = int(np.argmax(rel))
        worst = tuple(int(x) for x in np.unravel_index(flat, rel.shape)) if rel.ndim > 1 else (flat,)
        frac = float(np.mean(rel > rel_cut))
    if np.iscomplexobj(a) or np.iscomplexobj(b):
        n_bad = int(np.sum(~np.isclose(a, b, rtol=rel_cut, atol=0.0)))
    else:
        n_bad = int(np.sum(np.abs(a - b) > rel_cut * np.maximum(np.abs(b), 1e-12)))
    return ("largest relative discrepancy at index %s; %d/%d elements differ by more than "
            "%g%%" % (worst, n_bad, a.size, rel_cut * 100))


def _localization_for(test_code, ns, target):
    """Localization string for the first target comparison the failing test makes."""
    try:
        tree = ast.parse(test_code)
    except Exception:
        return ""
    env = dict(ns)
    setup = [n for n in tree.body if not isinstance(n, ast.Assert)]
    if setup:
        try:
            mod = ast.Module(body=setup, type_ignores=[])
            ast.fix_missing_locations(mod)
            exec(compile(mod, "<setup>", "exec"), env)
        except Exception:
            pass
    for node in tree.body:
        if not isinstance(node, ast.Assert):
            continue
        for call in ast.walk(node.test):
            if not isinstance(call, ast.Call):
                continue
            if not any(isinstance(a, ast.Name) and a.id == "target" for a in call.args):
                continue
            for a in call.args:
                if isinstance(a, ast.Name) and a.id == "target":
                    continue
                try:
                    val = eval(compile(ast.Expression(body=a), "<m>", "eval"), env)
                except Exception:
                    continue
                msg = _localize(val, target)
                if msg:
                    return msg
    return ""


def _worst_for(test_code, ns, target):
    """Worst-element mismatch for the first target comparison the failing test makes."""
    try:
        tree = ast.parse(test_code)
    except Exception:
        return None
    env = dict(ns)
    setup = [n for n in tree.body if not isinstance(n, ast.Assert)]
    if setup:
        try:
            mod = ast.Module(body=setup, type_ignores=[])
            ast.fix_missing_locations(mod)
            exec(compile(mod, "<setup>", "exec"), env)
        except Exception:
            pass
    for node in tree.body:
        if not isinstance(node, ast.Assert):
            continue
        for call in ast.walk(node.test):
            if not isinstance(call, ast.Call):
                continue
            for a in call.args:
                if isinstance(a, ast.Name) and a.id == "target":
                    continue
                try:
                    val = eval(compile(ast.Expression(body=a), "<m>", "eval"), env)
                except Exception:
                    continue
                worst = _worst(val, target)
                if worst:
                    return worst
    return None


def _struct_diff_checked(test_code, ns, target):
    """Same walk as _model_outputs but returning only the structural diff lines."""
    try:
        tree = ast.parse(test_code)
    except Exception:
        return []
    env = dict(ns)
    setup = [n for n in tree.body if not isinstance(n, ast.Assert)]
    if setup:
        try:
            mod = ast.Module(body=setup, type_ignores=[])
            ast.fix_missing_locations(mod)
            exec(compile(mod, "<setup>", "exec"), env)
        except Exception:
            pass
    for node in tree.body:
        if not isinstance(node, ast.Assert):
            continue
        for call in ast.walk(node.test):
            if not isinstance(call, ast.Call):
                continue
            if not any(isinstance(a, ast.Name) and a.id == "target" for a in call.args):
                continue
            for a in call.args:
                if isinstance(a, ast.Name) and a.id == "target":
                    continue
                try:
                    val = eval(compile(ast.Expression(body=a), "<m>", "eval"), env)
                except Exception:
                    continue
                return _struct_diff(val, target)
    return []


def _model_outputs(test_code, ns, target=None, struct=False):
    """Evaluate the model's own outputs for the calls the failing assert makes.

    Only the candidate's *own* return values are reported; the hidden ``target``
    is never evaluated or included.
    """
    try:
        tree = ast.parse(test_code)
    except Exception:
        return []
    env = dict(ns)
    setup = [n for n in tree.body if not isinstance(n, ast.Assert)]
    if setup:
        try:
            mod = ast.Module(body=setup, type_ignores=[])
            ast.fix_missing_locations(mod)
            exec(compile(mod, "<setup>", "exec"), env)
        except Exception:
            pass
    outs = []
    for node in tree.body:
        if not isinstance(node, ast.Assert):
            continue
        for call in ast.walk(node.test):
            if not isinstance(call, ast.Call):
                continue
            if not any(isinstance(a, ast.Name) and a.id == "target" for a in call.args):
                continue
            for a in call.args:
                if isinstance(a, ast.Name) and a.id == "target":
                    continue
                try:
                    val = eval(compile(ast.Expression(body=a), "<m>", "eval"), env)
                    outs.append(_summarize(val))
                    if target is not None and call.args:
                        if struct:
                            diffs = _struct_diff(val, target)
                            outs.append("structural diff vs expected: "
                                        + ("; ".join(diffs) if diffs
                                           else "same structure, values differ"))
                        else:
                            outs.append("diff vs expected: " + _mismatch(val, target))
                except Exception as exc:
                    outs.append("<could not evaluate: %s: %s>" % (type(exc).__name__, str(exc)[:80]))
    deduped = []
    for o in outs:
        if o not in deduped:
            deduped.append(o)
    return deduped


payload = json.load(open(sys.argv[1]))
out = {"passed": 0, "total": len(payload["test_cases"]), "errors": [],
       "first_failure": "", "failed": [], "passed_evidence": []}
ns = {"np": np, "sp": sp, "numpy": np, "scipy": sp}
try:
    exec(compile(payload["code"], "<solution>", "exec"), ns)
except Exception as exc:
    tb = traceback.format_exc().strip().splitlines()
    out["errors"].append("import/setup: %s: %s" % (type(exc).__name__, exc))
    out["first_failure"] = "\n".join(tb[-6:])
    json.dump(out, open(sys.argv[2], "w"))
    raise SystemExit
try:
    targets = process_hdf5_to_tuple(payload["step_id"], len(payload["test_cases"]), payload["h5"])
except Exception as exc:
    out["errors"].append("targets: %s: %s" % (type(exc).__name__, exc))
    json.dump(out, open(sys.argv[2], "w"))
    raise SystemExit
for index, test in enumerate(payload["test_cases"]):
    env = dict(ns)
    env["target"] = targets[index]
    try:
        exec(compile(test, "<test-%d>" % index, "exec"), env)
        out["passed"] += 1
        if len(out["passed_evidence"]) < 3:
            out["passed_evidence"].append({"index": index + 1,
                                           "outputs": _model_outputs(test, ns, target=None)})
    except Exception as exc:
        tb = traceback.format_exc().strip().splitlines()
        message = "%s: %s" % (type(exc).__name__, str(exc)[:200])
        out["errors"].append("test %d: %s" % (index + 1, message))
        item = {"index": index + 1,
                "error": message,
                "outputs": _model_outputs(test, ns, target=targets[index],
                                          struct=payload.get("struct_diag", False)),
                "localization": _localization_for(test, ns, targets[index]),
                "worst": _worst_for(test, ns, targets[index])}
        if payload.get("struct_diag", False):
            item["struct"] = _struct_diff_checked(test, ns, targets[index])
        out["failed"].append(item)
        if not out["first_failure"]:
            out["first_failure"] = "\n".join(tb[-6:])
json.dump(out, open(sys.argv[2], "w"))
'''


def evaluate_step(code: str, step: dict, h5py_file: str, *, python: str = sys.executable,
                  timeout: int = 180, struct_diag: bool = False) -> dict:
    """Return {"passed", "total", "errors", "first_failure", "all_passed"}."""
    tests = step["test_cases"]
    with tempfile.TemporaryDirectory(prefix="scicodeeval-") as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "worker.py").write_text(WORKER)
        payload = tmp_path / "payload.json"
        payload.write_text(json.dumps({
            "code": code,
            "step_id": str(step["step_number"]),
            "test_cases": tests,
            "h5": h5py_file,
            "struct_diag": bool(struct_diag),
        }))
        result = tmp_path / "result.json"
        env = dict(os.environ)
        env["SCICODE_SCRIPTS"] = str(ROOT / "scripts")
        env["MPLBACKEND"] = "Agg"
        env["PYTHONHASHSEED"] = "0"
        try:
            subprocess.run([python, str(tmp_path / "worker.py"), str(payload), str(result)],
                           capture_output=True, text=True, timeout=timeout, env=env, cwd=str(tmp_path))
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": len(tests), "errors": [f"timeout after {timeout}s"],
                    "first_failure": "timeout", "failed": [], "all_passed": False}
        if not result.exists():
            return {"passed": 0, "total": len(tests), "errors": ["worker crashed"],
                    "first_failure": "crash", "failed": [], "all_passed": False}
        out = json.loads(result.read_text())
    out["all_passed"] = bool(out["total"]) and out["passed"] == out["total"]
    return out
