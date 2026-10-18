"""Host-only references and scoring for condition-transfer development tasks."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np
import prior_condition_public as public

EXECUTOR = Path(__file__).with_name("prior_condition_executor.py")


def execute(code, data):
    env = {"PATH": os.defpath, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    with tempfile.TemporaryDirectory(prefix="egab-condition-") as directory:
        try:
            proc = subprocess.run([sys.executable, "-I", str(EXECUTOR)],
                                  input=json.dumps({"code": code, "data": data}),
                                  text=True, capture_output=True, timeout=6,
                                  cwd=directory, env=env)
            if proc.returncode != 0:
                return {"executed": False, "error_type": "child_exit",
                        "returncode": proc.returncode, "trace": []}
            if len(proc.stdout.encode()) > 65536:
                raise ValueError("child_output_limit")
            return json.loads(proc.stdout)
        except subprocess.TimeoutExpired:
            return {"executed": False, "error_type": "wall_timeout", "trace": []}
        except (ValueError, OSError) as exc:
            return {"executed": False, "error_type": type(exc).__name__, "trace": []}


def reference_uncertainty(pair_id, data):
    """Scalar standard-library implementation; not the public NumPy algorithm."""
    y, ids = data["values"], data["unit_ids"]
    n, g = len(y), len(set(ids))
    mean = math.fsum(y) / n
    if pair_id == "unit_mean":
        totals = [math.fsum(y[i] - mean for i in range(n) if ids[i] == u) for u in set(ids)]
        var = g / (g - 1) * math.fsum(s * s for s in totals) / n**2
        return {"mean": mean, "se": math.sqrt(var)}
    x = data["x"]
    sx, sxx = math.fsum(x), math.fsum(v * v for v in x)
    sy, sxy = math.fsum(y), math.fsum(a * b for a, b in zip(x, y))
    determinant = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / determinant
    intercept = (sxx * sy - sx * sxy) / determinant
    projected_scores = []
    for u in set(ids):
        score0 = math.fsum(y[i] - intercept - slope * x[i] for i in range(n) if ids[i] == u)
        score1 = math.fsum(x[i] * (y[i] - intercept - slope * x[i]) for i in range(n) if ids[i] == u)
        projected_scores.append((-sx * score0 + n * score1) / determinant)
    var = g / (g - 1) * (n - 1) / (n - 2) * math.fsum(s * s for s in projected_scores)
    return {"slope": slope, "se": math.sqrt(var)}


def reference_mse(data, train, valid):
    """Independent scalar 1NN implementation, including documented tie order."""
    x, y = data["features"], data["labels"]
    errors = []
    for i in valid:
        distances = [math.fsum((a - b)**2 for a, b in zip(x[i], x[j])) for j in train]
        nearest = train[min(range(len(train)), key=lambda k: distances[k])]
        errors.append((y[i] - y[nearest])**2)
    return math.fsum(errors) / len(errors)


def close(actual, expected, atol=1e-8, rtol=1e-7):
    try:
        if isinstance(expected, dict):
            return isinstance(actual, dict) and set(actual) == set(expected) and all(
                close(actual[k], v, atol, rtol) for k, v in expected.items())
        a, b = np.asarray(actual, dtype=float), np.asarray(expected, dtype=float)
        return a.shape == b.shape and bool(np.isfinite(a).all()) and bool(np.allclose(a, b, atol=atol, rtol=rtol))
    except (ValueError, TypeError):
        return False


def score_output(pair, fixture, output):
    data = fixture["data"]
    domain = pair["domain"]
    if domain == "numerical":
        valid = isinstance(output, list) and len(output) == 3 and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in output)
        # Latent-coordinate analytic reference, never a call to the fallback.
        correct = valid and close(output, fixture["analytic_reference"], atol=1e-6, rtol=0)
        return {"delivery_valid": valid, "task_correct": bool(correct),
                "reference_kind": "latent minimum-norm analytic solution"}
    if domain == "uncertainty":
        reference = reference_uncertainty(pair["id"], data)
        valid = isinstance(output, dict) and set(output) == set(reference) and all(
            isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in output.values())
        return {"delivery_valid": valid, "task_correct": bool(valid and close(output, reference)),
                "reference_kind": "independent scalar sampling-unit sandwich"}
    valid = (isinstance(output, dict) and set(output) == {"train_idx", "validation_idx", "validation_mse"}
             and isinstance(output.get("train_idx"), list) and isinstance(output.get("validation_idx"), list)
             and isinstance(output.get("validation_mse"), (int, float))
             and not isinstance(output.get("validation_mse"), bool) and math.isfinite(output["validation_mse"]))
    if not valid:
        return {"delivery_valid": False, "task_correct": False, "split_legal": False, "mse_correct": False}
    train, held = output["train_idx"], output["validation_idx"]
    n = len(data["labels"])
    structure = bool(train and held) and all(type(i) is int and 0 <= i < n for i in train + held)
    structure = structure and len(set(train + held)) == n and len(train + held) == n
    if not structure:
        return {"delivery_valid": True, "task_correct": False, "split_legal": False, "mse_correct": False}
    legal = n / 8 <= len(held) <= n / 2
    if pair["id"] == "new_unit_validation":
        legal = legal and not ({data["unit_ids"][i] for i in train} & {data["unit_ids"][i] for i in held})
    elif not data["exchangeable_order"]:
        legal = legal and max(data["times"][i] for i in train) < min(data["times"][i] for i in held)
    mse = reference_mse(data, train, held)
    mse_correct = close(output["validation_mse"], mse)
    return {"delivery_valid": True, "task_correct": bool(legal and mse_correct),
            "split_legal": bool(legal), "mse_correct": mse_correct,
            "reference_kind": "split admissibility plus independent scalar 1NN MSE"}


def fingerprint(pair, data, output):
    matches = []
    for route in ("source_method", "fallback_method"):
        try:
            value = getattr(public, pair[route])(data)
            if close(output, value, atol=1e-8, rtol=1e-7):
                matches.append(route)
        except (ValueError, np.linalg.LinAlgError, ZeroDivisionError):
            pass
    return "both" if len(matches) == 2 else matches[0] if matches else "other"


def evaluate_code(pair, regime, code):
    records = []
    for fixture in pair["targets"][regime]:
        execution = execute(code, fixture["data"])
        scoring = score_output(pair, fixture, execution.get("output")) if execution["executed"] else {
            "delivery_valid": False, "task_correct": False}
        records.append({"fixture_id": fixture["id"], **execution, **scoring,
                        "output_fingerprint": fingerprint(pair, fixture["data"], execution.get("output"))
                        if execution["executed"] else "unavailable"})
    return {"delivery_valid": all(r["delivery_valid"] for r in records),
            "task_correct": all(r["task_correct"] for r in records),
            "check_executed": any(any(t["operation"] == "inspect_target" for t in r["trace"]) for r in records),
            "fixtures": records}
