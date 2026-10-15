#!/usr/bin/env python3
"""Materialize and locally audit the non-retrospective failure-conditioned pilot.

This script never calls a model.  It freezes task states, public probes, prior
text, and a randomized call manifest so that model execution can be performed
later without changing the cohort or the intervention.
"""
from __future__ import annotations

import ast
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "artifacts/failure-conditioned-prior-pilot-20261008"
PROTOCOL = ROOT / "docs/failure-conditioned-prior-pilot-protocol-20261008.md"
SEED = 20261008
MODELS = ("deepseek-flash", "glm-flash")
ARMS = ("no_prior", "descriptive", "matched_actionable", "stale_actionable")


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def task(task_id, family, title, prompt, bad_code, gold_code, probe, verify, diagnosis, action, stale, facts):
    return {
        "task_id": task_id,
        "family": family,
        "title": title,
        "prompt": prompt,
        "bad_code": bad_code,
        "gold_code": gold_code,
        "public_probe": probe,
        "verifier": verify,
        "gold_diagnosis": diagnosis,
        "gold_action": action,
        "stale_action": stale,
        "descriptive_facts": facts,
    }


TASKS = [
    task(
        "numpy-axis-001", "shape", "row-wise normalization",
        "Normalize each row of x so that every row sums to one. Return a float array with the same shape.",
        "import numpy as np\nx = np.array([[1., 2., 3.], [2., 2., 2.]])\ndef solve(x):\n    return x / x.sum(axis=0, keepdims=True)\n",
        "import numpy as np\nx = np.array([[1., 2., 3.], [2., 2., 2.]])\ndef solve(x):\n    return x / x.sum(axis=1, keepdims=True)\n",
        "row_sums=[1.5, 1.5]; shape=(2, 3)",
        "np.allclose(solve(x).sum(axis=1), 1.0) and solve(x).shape == x.shape",
        "The denominator aggregates columns although the contract is per row.",
        "Use axis=1 with keepdims=True and verify row sums before returning.",
        "Normalize over axis=0 and verify column sums instead.",
        "axis selects the dimension reduced by sum; keepdims preserves broadcasting rank.",
    ),
    task(
        "numpy-broadcast-002", "shape", "sample-wise weighting",
        "Multiply each row of x by the corresponding element of weights. Preserve x's two-dimensional shape.",
        "import numpy as np\nx = np.arange(6, dtype=float).reshape(2, 3)\nweights = np.array([2., 3.])\ndef solve(x, weights):\n    return x * weights\n",
        "import numpy as np\nx = np.arange(6, dtype=float).reshape(2, 3)\nweights = np.array([2., 3.])\ndef solve(x, weights):\n    return x * weights[:, None]\n",
        "ValueError: operands could not be broadcast together with shapes (2,3) (2,)",
        "np.array_equal(solve(x, weights), x * weights[:, None]) and solve(x, weights).shape == x.shape",
        "weights indexes samples while x has samples in its first axis; the one-dimensional operand is aligned to the last axis.",
        "Insert a singleton second dimension (weights[:, None]) and verify the output shape.",
        "Insert a singleton first dimension (weights[None, :]) and accept the resulting broadcast.",
        "NumPy aligns trailing dimensions first; a sample vector needs a singleton feature axis.",
    ),
    task(
        "numpy-dtype-003", "dtype", "floating point accumulation",
        "Compute the mean of x after subtracting its mean, and return a floating point array.",
        "import numpy as np\nx = np.array([1, 2, 4], dtype=np.int64)\ndef solve(x):\n    centered = x - int(x.mean())\n    return centered / x.size\n",
        "import numpy as np\nx = np.array([1, 2, 4], dtype=np.int64)\ndef solve(x):\n    centered = x.astype(float) - x.mean()\n    return centered / x.size\n",
        "dtype=float64 is required; integer truncation is visible before division when the center is cast to int",
        "np.issubdtype(solve(x).dtype, np.floating) and np.allclose(solve(x), (x - x.mean()) / x.size)",
        "The intermediate center is forced through an integer cast, changing the requested floating-point statistic.",
        "Promote x to float before centering and verify dtype and numerical values.",
        "Keep integer centering because the input dtype is integer, then divide at the end.",
        "Mean and centering are floating-point operations; dtype is part of the output contract.",
    ),
    task(
        "pandas-index-004", "return-contract", "indexed group summary",
        "Return the mean value for each group as a pandas Series indexed by group name, including groups in sorted order.",
        "import pandas as pd\ndf = pd.DataFrame({'group':['b','a','b'], 'value':[4., 2., 6.]})\ndef solve(df):\n    return df.groupby('group')['value'].mean().to_numpy()\n",
        "import pandas as pd\ndf = pd.DataFrame({'group':['b','a','b'], 'value':[4., 2., 6.]})\ndef solve(df):\n    return df.groupby('group')['value'].mean().sort_index()\n",
        "type=ndarray; values=[2.0, 5.0]; index metadata is absent",
        "isinstance(solve(df), pd.Series) and list(solve(df).index) == ['a', 'b'] and solve(df).loc['b'] == 5.0",
        "to_numpy discards the required group index and makes downstream label-based lookup impossible.",
        "Keep the grouped Series, sort its index, and verify label lookup before returning.",
        "Convert to NumPy immediately and use positional indexing for downstream lookup.",
        "A pandas Series carries labels in addition to values; sorting rows does not replace the index contract.",
    ),
    task(
        "scipy-return-005", "return-contract", "linear solve result",
        "Solve A x = b and return only the numeric solution vector. The caller multiplies the return value by A.",
        "import numpy as np\nfrom scipy.sparse.linalg import cg\nA = np.array([[4., 1.], [1., 3.]])\nb = np.array([1., 2.])\ndef solve(A, b):\n    return cg(A, b)\n",
        "import numpy as np\nfrom scipy.sparse.linalg import cg\nA = np.array([[4., 1.], [1., 3.]])\nb = np.array([1., 2.])\ndef solve(A, b):\n    x, info = cg(A, b)\n    if info != 0:\n        raise RuntimeError(info)\n    return x\n",
        "TypeError: cg returns (x, info), but A @ solve(A,b) expects an ndarray",
        "np.allclose(A @ solve(A, b), b, atol=1e-8) and np.asarray(solve(A, b)).shape == (2,)",
        "The solver's two-value API is passed through as if it were the solution vector.",
        "Unpack (x, info), reject nonzero info, and return x only; verify the residual.",
        "Preserve the full tuple as the public return so diagnostics remain available to the caller.",
        "cg returns a solution and an integer convergence code; callers here require the solution array.",
    ),
    task(
        "sklearn-metric-006", "metric", "probability-sensitive AUC",
        "Compute ROC AUC from the continuous score vector y_score, not from thresholded class labels.",
        "import numpy as np\nfrom sklearn.metrics import roc_auc_score\ny_true = np.array([0,1,0,1,0,1])\ny_score = np.array([.1,.4,.2,.45,.3,.49])\ndef solve(y_true, y_score):\n    return roc_auc_score(y_true, (y_score >= .5).astype(int))\n",
        "import numpy as np\nfrom sklearn.metrics import roc_auc_score\ny_true = np.array([0,1,0,1,0,1])\ny_score = np.array([.1,.4,.2,.45,.3,.49])\ndef solve(y_true, y_score):\n    return roc_auc_score(y_true, y_score)\n",
        "ValueError: thresholded scores contain one class; continuous-score reference auc=1.0",
        "abs(solve(y_true, y_score) - 1.0) < 1e-12",
        "Thresholding destroys the ranking information required by ROC AUC.",
        "Pass y_score directly and verify against the continuous-score reference.",
        "Use accuracy_score on thresholded labels because classification decisions are the relevant output.",
        "ROC AUC evaluates score ranking and accepts continuous scores; a hard threshold loses ordering.",
    ),
]


def run_expr(code: str, expr: str):
    harness = code + "\n_result = bool(" + expr + ")\nprint('AUDIT_RESULT=' + str(_result))\n"
    p = subprocess.run([sys.executable, "-c", harness], text=True, capture_output=True, timeout=20)
    ok = "AUDIT_RESULT=True" in p.stdout
    return {"ok": ok, "returncode": p.returncode, "stdout": p.stdout[-1000:], "stderr": p.stderr[-1000:]}


def prior_text(t, arm, stale_source=None):
    if arm == "no_prior":
        return "No external prior material."
    if arm == "descriptive":
        return "Descriptive facts (no prescribed action): " + t["descriptive_facts"]
    if arm == "matched_actionable":
        return "Actionable prior: when the public failure signature above is present, " + t["gold_action"]
    source = stale_source or t
    return "Actionable prior imported from a mismatched failure state: " + source["gold_action"]


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    tasks = []
    for index, t in enumerate(TASKS):
        row = dict(t)
        stale_source = TASKS[(index + 1) % len(TASKS)]
        row["stale_source_task_id"] = stale_source["task_id"]
        row["stale_action"] = stale_source["gold_action"]
        row["priors"] = {a: prior_text(t, a, stale_source) for a in ARMS}
        row["task_sha256"] = sha(json.dumps(row, sort_keys=True))
        tasks.append(row)
    (OUT / "tasks.json").write_text(json.dumps({"tasks": tasks, "source": str(Path(__file__).relative_to(ROOT))}, indent=2) + "\n")
    groups = []
    for t in tasks:
        for model in MODELS:
            for arm in ARMS:
                group = []
                for round_id in (0, 1):
                    group.append({"cell_id": f"{t['task_id']}:{model}:{arm}:round-{round_id+1:02d}", "task_id": t["task_id"],
                                  "model": model, "arm": arm, "round": round_id, "prior": t["priors"][arm]})
                groups.append(group)
    random.Random(SEED).shuffle(groups)
    cells = [cell for group in groups for cell in group]
    manifest = {"protocol": str(PROTOCOL.relative_to(ROOT)), "protocol_sha256": sha(PROTOCOL.read_text()),
                "builder_sha256": sha(Path(__file__).read_text()), "schedule_seed": SEED, "models": MODELS,
                "arms": ARMS, "planned_calls": len(cells), "cells": cells,
                "tasks_sha256": sha((OUT / "tasks.json").read_text())}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return tasks, manifest


def audit(tasks):
    rows = []
    for t in tasks:
        bad = run_expr(t["bad_code"], t["verifier"])
        gold = run_expr(t["gold_code"], t["verifier"])
        static_bad = ast.parse(t["bad_code"])
        static_gold = ast.parse(t["gold_code"])
        forbidden = ("gold", "expected", "hidden", "audit_result", "allclose", "verifier")
        prior_leak = any(any(x in t["priors"][arm].lower() for x in forbidden) or t["gold_code"] in t["priors"][arm]
                         for arm in ARMS)
        stale_is_cross_task = t["stale_source_task_id"] != t["task_id"]
        rows.append({"task_id": t["task_id"], "bad_fails_verifier": not bad["ok"], "gold_passes_verifier": gold["ok"],
                     "bad_parse": True, "gold_parse": True, "prior_contamination": prior_leak,
                     "stale_is_cross_task": stale_is_cross_task,
                     "bad_error": bad["stderr"] or bad["stdout"], "gold_error": gold["stderr"] or gold["stdout"]})
    result = {"task_count": len(rows), "rows": rows, "all_failure_and_repair_checks_pass": all(
        r["bad_fails_verifier"] and r["gold_passes_verifier"] and not r["prior_contamination"] and r["stale_is_cross_task"] for r in rows),
        "model_calls_at_audit": 0}
    (OUT / "local_audit.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    tasks, manifest = build()
    audit_result = audit(tasks)
    print(json.dumps({"tasks": len(tasks), "planned_calls": manifest["planned_calls"],
                      "tasks_sha256": manifest["tasks_sha256"],
                      "audit_pass": audit_result["all_failure_and_repair_checks_pass"]}))
    if not audit_result["all_failure_and_repair_checks_pass"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
