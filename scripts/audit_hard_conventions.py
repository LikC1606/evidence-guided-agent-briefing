#!/usr/bin/env python3
"""Are the never-passed sub-steps a *capability* wall or an *unstated convention*?

For every recorded trajectory, the step's code is re-executed together with the rest of that
trajectory's prefix (the same context the driver gave it). Its return value is then compared with
the hidden expected value as an *object*: shape, dtype, value range, and whether the two are the
same values in a different order, a transpose, a reversal, or a uniform origin shift. A step whose
best-ever attempt differs from the target only by such a convention is under-specified by the
prompt: no method knowledge can pick it, because the convention exists only in the hidden target.
"""
from __future__ import annotations
import ast
import glob
import json
import os
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from scicode_h5 import process_hdf5_to_tuple  # noqa: E402
from scicode_cmp import are_dicts_close, cmp_tuple_or_list  # noqa: E402

H5 = "/run/determined/workdir/data/egabnn/scicode_assets/test_data.h5"
PROB = "/run/determined/workdir/data/egabnn/scicode_assets/problems_test.jsonl"
NEVER = ["57.5", "60.4", "66.1", "66.6", "68.3", "68.5", "68.8",
         "69.2", "69.3", "69.5", "69.7", "73.6", "73.7", "73.8", "73.9"]


def _install_shim():
    """Upstream tests import ``scicode.compare.cmp``; the worker installs this shim too."""
    import types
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


_install_shim()


def model_values(test_code, ns):
    """Every non-`target` argument of the first target comparison, evaluated in `ns`."""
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
            return []
    vals = []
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
                    vals.append(eval(compile(ast.Expression(body=a), "<m>", "eval"), env))
                except Exception:
                    pass
    return vals


def _cmp(a, b):
    try:
        return cmp_tuple_or_list(a, b)
    except Exception:
        return False


def _bin(r):
    for lo, lab in ((1e-9, "<1e-9"), (1e-6, "~1e-6"), (1e-3, "~1e-3"), (1e-2, "~1e-2"),
                    (1e-1, "~1e-1"), (1.0, "~1e0"), (1e1, "~1e1"), (1e2, "~1e2")):
        if r <= lo:
            return lab
    return ">1e2"


def _mag(x):
    return np.abs(np.asarray(x, dtype=complex))


def verdict(mv, tv, depth=0):
    """Structural/conventional relationship between the model's value and the expected one."""
    if isinstance(tv, dict):
        if not isinstance(mv, dict):
            return f"type {type(mv).__name__} vs dict"
        try:
            ok = are_dicts_close(mv, tv)
        except Exception:
            ok = False
        if ok:
            return "identical (comparator accepts)"
        miss = [k for k in tv if k not in mv]
        if miss:
            return f"missing keys {miss[:4]}"
        return "dict values differ" + "; " + " | ".join(
            f"{k}: {verdict(mv[k], tv[k], depth + 1)}" for k in list(tv)[:2])
    if isinstance(tv, (tuple, list)) and not isinstance(tv, str):
        if not isinstance(mv, (tuple, list)) or isinstance(mv, str):
            return f"type {type(mv).__name__} vs {type(tv).__name__} len {len(tv)}"
        if len(mv) != len(tv):
            return f"container length {len(mv)} vs expected {len(tv)}"
        return "; ".join(f"[{i+1}] {verdict(mv[i], tv[i], depth + 1)}" for i in range(len(tv)))
    try:
        ma, ta = np.asarray(mv), np.asarray(tv)
    except Exception:
        return "uncomparable"
    if ma.shape != ta.shape:
        extra = " (same size, different shape)" if ma.size == ta.size else ""
        return f"shape {ma.shape} vs expected {ta.shape}{extra}"
    if ma.dtype.kind in "OUS" or ta.dtype.kind in "OUS":
        return "identical" if _cmp(mv, tv) else "non-numeric, values differ"
    if _cmp(mv, tv):
        return "identical (but comparator rejected: dtype/tolerance?)"
    mf, tf = ma.astype(complex), ta.astype(complex)
    if np.allclose(mf, tf, rtol=1e-6, atol=1e-12):
        return "identical values"
    flat_m, flat_t = mf.reshape(-1), tf.reshape(-1)
    if flat_m.size == flat_t.size and np.allclose(np.sort_complex(flat_m), np.sort_complex(flat_t),
                                                  rtol=1e-6, atol=1e-12):
        return "SAME VALUES, DIFFERENT ORDER"
    if mf.ndim >= 2 and not np.iscomplexobj(ma):
        for perm in [(1, 0), (2, 1, 0)]:
            try:
                if mf.ndim == len(perm) and np.allclose(mf.transpose(perm), tf,
                                                        rtol=1e-6, atol=1e-12):
                    return f"TRANSPOSED (axes {perm})"
            except Exception:
                pass
    if flat_m.size == flat_t.size and np.allclose(flat_m[::-1], flat_t, rtol=1e-6, atol=1e-12):
        return "REVERSED ORDER"
    d = mf - tf
    tscale = float(np.max(np.abs(tf))) if tf.size else 0.0
    if mf.size == 1:                      # scalar comparison: "constant difference" is vacuous
        rel = float(np.abs(d.reshape(-1)[0]) / max(abs(flat_t[0]), 1e-300)) if flat_t.size else np.inf
        return f"scalar, relative error {_bin(rel)}"
    if (mf.size >= 3 and np.allclose(d, d.reshape(-1)[0], rtol=1e-9, atol=1e-15)
            and tscale > 0):
        return (f"CONSTANT additive difference, {abs(d.reshape(-1)[0]) / tscale:.3g} x the "
                f"expected magnitude (reference/zero-point or a missing constant term)")
    if mf.size >= 3 and tscale > 0 and np.ptp(np.abs(mf)) < 1e-8 * tscale:
        return f"your array is numerically FLAT (|yours|max={float(np.max(np.abs(mf))):.3g})"
    if flat_m.size == flat_t.size and np.allclose(_mag(flat_m), _mag(flat_t), rtol=1e-6, atol=1e-12):
        return "same MAGNITUDES, different phase/sign"
    try:
        ratio = flat_m / flat_t
        if flat_t.size and np.all(np.isfinite(ratio)) and np.allclose(
                ratio, ratio[0], rtol=1e-8, atol=1e-15):
            return "CONSTANT multiplicative factor (unit or normalization convention)"
    except Exception:
        pass
    with np.errstate(all="ignore"):
        r = np.abs(d) / np.maximum(np.abs(tf), 1e-12)
    frac = float(np.mean(r > 1e-2)) if np.all(np.isfinite(r)) else 1.0
    return f"different values ({frac*100:.0f}% of elements off by >1%)"


def main() -> None:
    steps = {}
    for line in open(PROB):
        r = json.loads(line)
        for s in r["sub_steps"]:
            steps[s["step_number"]] = (r, s)
    # best (prefix, code) per hard step, over every recorded trajectory
    best: dict[str, tuple] = {}
    for f in sorted(glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True)):
        try:
            rows = [json.loads(l) for l in open(f)]
        except Exception:
            continue
        tag = "/".join(os.path.relpath(f, ROOT / "plan").split("/")[1:-1])
        for r in rows:
            prefix: list[str] = []
            for s in r.get("steps", []):
                code_last = ""
                for a in s.get("attempts", []):
                    if a.get("code"):
                        code_last = a["code"]
                    if s["step_number"] in NEVER and a.get("code") and len(a["code"]) > 30:
                        score = a.get("passed", 0)
                        if s["step_number"] not in best or score > best[s["step_number"]][0][0]:
                            best[s["step_number"]] = ((score, a.get("completion_tokens", 0)),
                                                      a["code"], list(prefix), a.get("model"), tag)
                prefix.append(code_last)
    print(f"{'step':>6s} {'best':>5s}  convention verdict (best-ever attempt vs hidden target)")
    tally = {"convention": [], "capability": [], "partial": [], "unknown": []}
    for k in NEVER:
        if k not in best:
            print(f"{k:>6s}    -   no recorded attempt")
            continue
        (score, _tok), code, prefix, model, tag = best[k]
        prob, step = steps[k]
        deps = prob.get("required_dependencies") or ""
        ns = {"np": np, "numpy": np}
        executed = False
        for label, pre in (("with prefix", prefix), ("no prefix", [])):
            ns2 = {"np": np, "numpy": np}
            try:
                exec(compile(deps, "<deps>", "exec"), ns2)
                for i, pc in enumerate(pre):
                    if i < int(k.split(".")[1]) - 1 and pc:
                        exec(compile(pc, f"<prefix-{i+1}>", "exec"), ns2)
                exec(compile(code, "<cand>", "exec"), ns2)
                ns, executed = ns2, True
                break
            except Exception:
                continue
        if not executed:
            print(f"{k:>6s} {score:>3d}/?  cannot execute")
            continue
        try:
            targets = process_hdf5_to_tuple(k, len(step["test_cases"]), H5)
        except Exception as exc:
            print(f"{k:>6s} {score:>3d}/?  no target: {exc}")
            continue
        parts = []
        for i, test in enumerate(step["test_cases"]):
            vals = model_values(test, ns)
            if not vals:
                parts.append(f"c{i+1}: (setup needs missing context)")
                continue
            parts.append(f"c{i+1}: {verdict(vals[0], targets[i])}")
        line = f"{k:>6s} {score:>3d}/?  " + "  ||  ".join(parts)
        print(line)
        joined = " ".join(parts).lower()
        if any(w in joined for w in ("order", "transpose", "offset", "reversed", "missing keys",
                                     "container length", "shape ", "phase", "magnitude")):
            tally["convention"].append(k)
        elif all(w in joined for w in ()) or "different values" in joined:
            tally["capability"].append(k)
        if any(w in joined for w in ("different values",)) and any(
                w in joined for w in ("order", "offset", "missing keys", "shape ")):
            tally.setdefault("both", []).append(k)


    print("\nTALLY")
    for key in ("convention", "capability", "both"):
        if tally.get(key):
            print(f"  {key:<11s} {len(tally[key]):2d}: {' '.join(tally[key])}")


if __name__ == "__main__":
    main()
