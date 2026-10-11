#!/usr/bin/env python3
"""Failure-mode audit of the held-out sub-steps that no recorded configuration has ever passed.

Per step it reports the best partial result ever achieved, how the failures break down by
exception class, and - the useful part - whether the *same test index* fails in every attempt,
which is a systematic misconception rather than a capability wall.
"""
from __future__ import annotations
import glob
import json
import os
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELD = {"11", "57", "58", "60", "63", "64", "65", "66", "68", "69", "71", "73"}
NEVER = ["57.5", "60.4", "66.1", "66.6", "68.3", "68.5", "68.8",
         "69.2", "69.3", "69.5", "69.7", "73.6", "73.7", "73.8", "73.9"]


def error_kind(a: dict) -> str:
    code = (a.get("code") or "").strip()
    if a.get("all_passed"):
        return "passed"
    if a.get("code_converted") or len(code) < 20:
        return "no_code"
    errs = a.get("errors") or []
    txt = " | ".join(str(e) for e in errs)
    if "timeout" in txt.lower():
        return "timeout"
    if "ModuleNotFound" in txt:
        return "import"
    if "broadcast" in txt:
        return "broadcast"
    if "AssertionError" in txt and "Error" not in txt.replace("AssertionError", ""):
        return "assert_only"
    if "SyntaxError" in txt:
        return "syntax"
    if "Error" in txt:
        return "other_error"
    return "assert_only" if a.get("passed", 0) < a.get("total", 0) else "?"


def failing_tests(a: dict) -> list[str]:
    out = []
    for e in a.get("errors") or []:
        m = re.match(r"test (\d+):", str(e))
        if m:
            out.append(m.group(1))
    return out


def main() -> None:
    want = set(sys.argv[1:]) or set(NEVER)
    kinds = defaultdict(Counter)
    best = defaultdict(int)
    tots = {}
    failidx = defaultdict(Counter)
    tok_when_zero = defaultdict(list)
    tok_when_best = defaultdict(list)
    recent = defaultdict(Counter)
    for f in sorted(glob.glob(str(ROOT / "plan/**/runs_*.jsonl"), recursive=True)):
        try:
            rows = [json.loads(l) for l in open(f)]
        except Exception:
            continue
        rel = os.path.relpath(f, ROOT / "plan")
        tag = "/".join(rel.split("/")[1:-1])
        is_recent = any(f"/{x}/" in rel for x in
                        ("s23", "s24", "s25", "s25b", "s26", "s27", "s28", "s29"))
        for r in rows:
            if str(r.get("problem_id")) not in HELD:
                continue
            for s in r.get("steps", []):
                k = s["step_number"]
                if k not in want:
                    continue
                tots[k] = s["total"]
                for a in s.get("attempts", []):
                    kd = error_kind(a)
                    kinds[k][kd] += 1
                    if is_recent:
                        recent[k][kd] += 1
                    p = a.get("passed", 0)
                    best[k] = max(best[k], p)
                    if p == 0:
                        tok_when_zero[k].append(a.get("completion_tokens") or 0)
                    if p == best[k]:
                        tok_when_best[k].append(a.get("completion_tokens") or 0)
                    for i in failing_tests(a):
                        failidx[k][i] += 1
    print(f"{'step':>6s} {'n':>5s} {'best':>5s}  {'failure kinds':<44s} {'failing test idx':<22s} tok0/best")
    for k in sorted(kinds, key=lambda x: (int(x.split('.')[0]), int(x.split('.')[1]))):
        c = kinds[k]
        n = sum(c.values())
        fi = " ".join(f"t{i}:{v}" for i, v in sorted(failidx[k].items(), key=lambda kv: -kv[1])[:5])
        med0 = statistics.median(tok_when_zero[k]) if tok_when_zero[k] else 0
        medb = statistics.median(tok_when_best[k]) if tok_when_best[k] else 0
        kinds_s = " ".join(f"{a}:{b}" for a, b in c.most_common(4))
        print(f"{k:>6s} {n:>5d} {best[k]}/{tots.get(k,'?'):<3} {kinds_s:<44s} {fi:<22s} "
              f"{med0:.0f}/{medb:.0f}")
    print("\nrecent runs only (s23-s28):")
    for k in sorted(recent, key=lambda x: (int(x.split('.')[0]), int(x.split('.')[1]))):
        print(f"  {k:>6s} {dict(recent[k])}")


if __name__ == "__main__":
    main()
