#!/usr/bin/env python3
"""Public examples and separate numerical scoring for open prior-fit tasks."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile

REGIMES = {
    "weighted_variance": ("case_weights", "frequency_weights"),
    "importance_sampling": ("exact_ratio", "relative_ratio"),
    "cluster_uncertainty": ("independent_rows", "independent_clusters"),
    "competing_risks": ("observed_incidence", "net_risk"),
}


def reference(family: str, regime: str, data: dict) -> float:
    if family == "weighted_variance":
        xs, ws = data["values"], data["weights"]
        total = math.fsum(ws)
        mean = math.fsum(w * x for w, x in zip(ws, xs)) / total
        q = math.fsum(w * (x - mean) ** 2 for w, x in zip(ws, xs))
        denom = total - (math.fsum(w * w for w in ws) / total if regime == "case_weights" else 1)
        return q / denom
    if family == "importance_sampling":
        xs, ws = data["values"], data["weights"]
        return math.fsum(w * x for w, x in zip(ws, xs)) / (len(xs) if regime == "exact_ratio" else math.fsum(ws))
    if family == "cluster_uncertainty":
        xs = data["values"]
        n = len(xs)
        mean = math.fsum(xs) / n
        if regime == "independent_rows":
            return math.sqrt(math.fsum((x - mean) ** 2 for x in xs) / (n * (n - 1)))
        sums = {}
        for x, group in zip(xs, data["groups"]):
            sums[group] = sums.get(group, 0.0) + x - mean
        g = len(sums)
        return math.sqrt(g / (g - 1) * math.fsum(u * u for u in sums.values()) / (n * n))
    if family == "competing_risks":
        survival, incidence = 1.0, 0.0
        for row in data["intervals"]:
            cause = row["cause"] / row["at_risk"]
            if regime == "observed_incidence":
                incidence += survival * cause
                survival *= 1 - (row["cause"] + row["competing"]) / row["at_risk"]
            else:
                survival *= 1 - cause
        return incidence if regime == "observed_incidence" else 1 - survival
    raise ValueError(family)


def build_checks(family: str, regime: str) -> dict:
    rng = random.Random(20261006 + list(REGIMES).index(family) * 31)
    if family == "weighted_variance":
        public = [dict(values=[0, 2], weights=[1, 1]), dict(values=[1, 4, 10], weights=[2, 1, 3])]
        hidden = [dict(values=[rng.uniform(-12, 15) for _ in range(n)],
                       weights=[rng.choice([0.6, 1.4, 2.1, 3.6]) if regime == "case_weights" else rng.randint(1, 6) for _ in range(n)])
                  for n in (4, 5, 7, 9, 6, 8, 10, 11)]
    elif family == "importance_sampling":
        public = [dict(values=[1, 3], weights=[1, 1]), dict(values=[2, 6], weights=[0.5, 1])]
        hidden = [dict(values=[rng.uniform(-4, 7) for _ in range(n)],
                       weights=[rng.uniform(0.15, 3.4) for _ in range(n)]) for n in (3, 4, 5, 7, 6, 8, 9, 10)]
    elif family == "cluster_uncertainty":
        public = [dict(values=[1, 3, 5, 7], groups=["a", "a", "b", "b"]),
                  dict(values=[1, 2, 8, 9, 10], groups=["a", "a", "b", "b", "b"])]
        hidden = []
        for n in (7, 8, 9, 11, 6, 10, 12, 13):
            xs = [rng.uniform(-4, 11) for _ in range(n)]
            groups = ["a", "b", "c"] + [rng.choice(["a", "b", "c"]) for _ in range(n - 3)]
            hidden.append(dict(values=xs, groups=groups))
    elif family == "competing_risks":
        public = [dict(intervals=[dict(at_risk=10, cause=2, competing=0), dict(at_risk=8, cause=1, competing=0)]),
                  dict(intervals=[dict(at_risk=100, cause=10, competing=30), dict(at_risk=60, cause=6, competing=12), dict(at_risk=40, cause=4, competing=8)])]
        hidden = []
        for length in (2, 3, 4, 5, 3, 4, 6, 7):
            risk = rng.randint(80, 160)
            intervals = []
            for _ in range(length):
                cause, competing = rng.randint(1, max(1, risk // 8)), rng.randint(1, max(1, risk // 6))
                intervals.append(dict(at_risk=risk, cause=cause, competing=competing))
                risk -= cause + competing + rng.randint(0, max(1, risk // 20))
            hidden.append(dict(intervals=intervals))
    else:
        raise ValueError(family)
    other = next(r for r in REGIMES[family] if r != regime)
    pack = lambda items: [dict(data=d, expected=reference(family, regime, d), rival=reference(family, other, d)) for d in items]
    return dict(public=pack(public), hidden=pack(hidden))


# This child receives inputs and candidate code, never reference answers.
RUNNER = r'''
import contextlib, io, json, math, resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (5, 5))
resource.setrlimit(resource.RLIMIT_AS, (512*1024*1024, 512*1024*1024))
resource.setrlimit(resource.RLIMIT_FSIZE, (1024*1024, 1024*1024))
payload = json.load(sys.stdin)
ns = {"__name__": "candidate"}
outputs = []
try:
    with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        exec(compile(payload["code"], "candidate.py", "exec"), ns)
    fn = ns.get("analyze")
    if not callable(fn):
        raise TypeError("analyze(data) is missing or not callable")
    for data in payload["inputs"]:
        try:
            with open("/dev/null", "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                value = fn(data)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise TypeError("return one finite scalar number")
            outputs.append({"value": float(value)})
        except BaseException as exc:
            outputs.append({"error": type(exc).__name__ + ": " + str(exc)[:160]})
except BaseException as exc:
    outputs = [{"error": type(exc).__name__ + ": " + str(exc)[:160]} for _ in payload["inputs"]]
print(json.dumps(outputs, allow_nan=False))
'''


def evaluate(code: str, checks: dict) -> dict:
    cases = checks["public"] + checks["hidden"]
    payload = json.dumps(dict(code=code, inputs=[c["data"] for c in cases]))
    outputs = []
    execution_error = None
    with tempfile.TemporaryDirectory(prefix="egab-open-prior-") as tmp:
        with (Path(tmp) / "stdout").open("w+") as out, (Path(tmp) / "stderr").open("w+") as err:
            try:
                result = subprocess.run([sys.executable, "-I", "-S", "-c", RUNNER], input=payload,
                    text=True, cwd=tmp, stdout=out, stderr=err, timeout=10,
                    env={"PATH": os.defpath, "LANG": "C.UTF-8", "PYTHONHASHSEED": "0"})
                out.seek(0)
                err.seek(0)
                if result.returncode == 0:
                    outputs = json.loads(out.read(20000))
                else:
                    execution_error = f"process return code {result.returncode}: " + err.read(1000)
            except (subprocess.TimeoutExpired, ValueError, OSError) as exc:
                execution_error = type(exc).__name__ + ": " + str(exc)[:200]
    if not isinstance(outputs, list) or len(outputs) != len(cases):
        execution_error = execution_error or "invalid execution output"
        outputs = [dict(error=execution_error) for _ in cases]
    rows = []
    for observed, case in zip(outputs, cases):
        value = observed.get("value") if isinstance(observed, dict) else None
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        rows.append(dict(observed=value, error=observed.get("error") if isinstance(observed, dict) else "invalid record",
                         correct=valid and math.isclose(value, case["expected"], rel_tol=1e-8, abs_tol=1e-8),
                         rival_match=valid and math.isclose(value, case["rival"], rel_tol=1e-8, abs_tol=1e-8)))
    public, hidden = rows[:len(checks["public"])], rows[len(checks["public"]):]
    correct = all(r["correct"] for r in hidden)
    rival = all(r["rival_match"] for r in hidden)
    fingerprint = "target" if correct and not rival else "rival" if rival and not correct else "ambiguous" if correct else "other"
    return dict(public=public, hidden=hidden, public_pass=all(r["correct"] for r in public),
                hidden_pass=correct, behavior_fingerprint=fingerprint, execution_error=execution_error,
                code_sha256=hashlib.sha256(code.encode()).hexdigest())


def public_feedback(evaluation: dict, checks: dict) -> str:
    lines = ["The host executed your function on the visible examples:"]
    for index, (result, case) in enumerate(zip(evaluation["public"], checks["public"]), 1):
        observed = result["error"] or repr(result["observed"])
        lines.append(f"Example {index}: expected {case['expected']!r}, observed {observed}; pass={result['correct']}")
    return "\n".join(lines)


def reference_code(family: str, regime: str) -> str:
    if family == "weighted_variance":
        denominator = "W-sum(w*w for w in ws)/W" if regime == "case_weights" else "W-1"
        return f"def analyze(data):\n    xs,ws=data['values'],data['weights']\n    W=sum(ws)\n    m=sum(w*x for w,x in zip(ws,xs))/W\n    return sum(w*(x-m)**2 for w,x in zip(ws,xs))/({denominator})\n"
    if family == "importance_sampling":
        denominator = "len(xs)" if regime == "exact_ratio" else "sum(ws)"
        return f"def analyze(data):\n    xs,ws=data['values'],data['weights']\n    return sum(w*x for w,x in zip(ws,xs))/({denominator})\n"
    if family == "cluster_uncertainty":
        body = "    return (sum((x-m)**2 for x in xs)/(n*(n-1)))**0.5\n"
        if regime == "independent_clusters":
            body = "    U={}\n    for x,g in zip(xs,data['groups']):\n        U[g]=U.get(g,0)+x-m\n    G=len(U)\n    return (G/(G-1)*sum(u*u for u in U.values())/n**2)**0.5\n"
        return "def analyze(data):\n    xs=data['values']\n    n=len(xs)\n    m=sum(xs)/n\n" + body
    if regime == "net_risk":
        return "def analyze(data):\n    S=1\n    for r in data['intervals']:\n        S*=1-r['cause']/r['at_risk']\n    return 1-S\n"
    return "def analyze(data):\n    S,F=1,0\n    for r in data['intervals']:\n        F+=S*r['cause']/r['at_risk']\n        S*=1-(r['cause']+r['competing'])/r['at_risk']\n    return F\n"


def self_check() -> dict:
    # Analytic anchors independent of the executable scoring implementation.
    weighted = dict(values=[0, 2], weights=[2, 2])
    assert math.isclose(reference("weighted_variance", "case_weights", weighted), 2)
    assert math.isclose(reference("weighted_variance", "frequency_weights", weighted), 4 / 3)
    importance = dict(values=[2, 6], weights=[0.5, 1])
    assert math.isclose(reference("importance_sampling", "exact_ratio", importance), 3.5)
    assert math.isclose(reference("importance_sampling", "relative_ratio", importance), 14 / 3)
    cluster = dict(values=[1, 3, 5, 7], groups=["a", "a", "b", "b"])
    assert math.isclose(reference("cluster_uncertainty", "independent_rows", cluster), math.sqrt(5 / 3))
    assert math.isclose(reference("cluster_uncertainty", "independent_clusters", cluster), 2)
    events = build_checks("competing_risks", "observed_incidence")["public"][1]["data"]
    assert math.isclose(reference("competing_risks", "observed_incidence", events), 0.202)
    assert math.isclose(reference("competing_risks", "net_risk", events), 0.271)
    for family, regimes in REGIMES.items():
        for regime in regimes:
            checks = build_checks(family, regime)
            expected = evaluate(reference_code(family, regime), checks)
            rival = evaluate(reference_code(family, next(r for r in regimes if r != regime)), checks)
            assert expected["public_pass"] and expected["hidden_pass"] and expected["behavior_fingerprint"] == "target"
            assert not rival["hidden_pass"] and rival["behavior_fingerprint"] == "rival"
    broken = evaluate("def analyze(data):\n    raise ValueError('example failure')\n", build_checks("weighted_variance", "case_weights"))
    assert not broken["public_pass"] and not broken["hidden_pass"]
    return dict(analytic_anchors=8, target_rival_execution_pairs=8, invalid_candidate_check="passed")


if __name__ == "__main__":
    print(json.dumps(self_check()))
