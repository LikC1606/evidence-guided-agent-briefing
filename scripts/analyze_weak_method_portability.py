#!/usr/bin/env python3
"""Part XVI: does EGAB port onto weak existing methods?

Reads S34 (Reflexion), S35 (APO), S36 (CoVe) and S37 (Self-Discover), each of which is {weak method} vs
{weak method + EGAB} on the same held-out 12 SciCode problems / 85 sub-steps, R=3, no tools,
identical call budget, with `base` and `egab_v3` as shared anchors. Prints the per-arm table, the
paired McNemar contrasts, and the cross-method summary.
"""
from __future__ import annotations
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "plan/egab-crossmodel-20261007"

ARMS = {
    "base (no method)":            ROOT / "plan/egab-scicode-r1-20261005/scicode_test12_heldout/runs_base.jsonl",
    "egab_v3 (EGAB alone)":        B / "s30/ctrl/runs_egab_v3.jsonl",
    "reflexion":                   B / "s34/reflexion_glm/runs_reflexion.jsonl",
    "reflexion+EGAB":              B / "s34/reflexion_egab_glm/runs_reflexion_egab.jsonl",
    "reflexion [deepseek]":        B / "s34/reflexion_ds/runs_reflexion.jsonl",
    "reflexion+EGAB [deepseek]":   B / "s34/reflexion_egab_ds/runs_reflexion_egab.jsonl",
    "apo":                         B / "s35/apo_glm/runs_apo.jsonl",
    "apo+EGAB":                    B / "s35/apo_egab_glm/runs_apo_egab.jsonl",
    "apo [deepseek]":              B / "s35/apo_ds/runs_apo.jsonl",
    "apo+EGAB [deepseek]":         B / "s35/apo_egab_ds/runs_apo_egab.jsonl",
    "cove":                        B / "s36/cove_glm/runs_cove.jsonl",
    "cove+EGAB":                   B / "s36/cove_egab_glm/runs_cove_egab.jsonl",
    "cove [deepseek]":             B / "s36/cove_ds/runs_cove.jsonl",
    "cove+EGAB [deepseek]":        B / "s36/cove_egab_ds/runs_cove_egab.jsonl",
    "selfdiscover":                B / "s37/selfdiscover_glm/runs_selfdiscover.jsonl",
    "selfdiscover+EGAB":           B / "s37/selfdiscover_egab_glm/runs_selfdiscover_egab.jsonl",
    "selfdiscover [deepseek]":     B / "s37/selfdiscover_ds/runs_selfdiscover.jsonl",
    "selfdiscover+EGAB [deepseek]": B / "s37/selfdiscover_egab_ds/runs_selfdiscover_egab.jsonl",
}

PAIRS = [
    ("reflexion", "reflexion+EGAB", "reflexion"),
    ("reflexion [deepseek]", "reflexion+EGAB [deepseek]", "reflexion [deepseek]"),
    ("apo", "apo+EGAB", "apo"),
    ("apo [deepseek]", "apo+EGAB [deepseek]", "apo [deepseek]"),
    ("cove", "cove+EGAB", "cove"),
    ("cove [deepseek]", "cove+EGAB [deepseek]", "cove [deepseek]"),
    ("selfdiscover", "selfdiscover+EGAB", "selfdiscover"),
    ("selfdiscover [deepseek]", "selfdiscover+EGAB [deepseek]", "selfdiscover [deepseek]"),
]


def load(path: Path):
    if not path.exists():
        return {}
    out = {}
    for line in path.open():
        r = json.loads(line)
        out[str(r["problem_id"])] = {
            "n": r["n_steps"], "steps": r["steps_passed"],
            "vec": {s["step_number"]: bool(s["all_passed"]) for s in r["steps"]}}
    return out


def paired(X, Y):
    common = sorted(set(X) & set(Y), key=int)
    v1, v2 = {}, {}
    for p in common:
        for k, v in X[p]["vec"].items():
            v1[(p, k)] = v
        for k, v in Y[p]["vec"].items():
            v2[(p, k)] = v
    keys = sorted(set(v1) & set(v2))
    a = sum(v1[k] for k in keys)
    b = sum(v2[k] for k in keys)
    mc = mcnemar({k: v1[k] for k in keys}, {k: v2[k] for k in keys})
    return a, b, a - b, mc["a_only"], mc["b_only"], mc["p"], len(common)


def main() -> None:
    data = {k: load(v) for k, v in ARMS.items()}
    print("=== Part XVI - EGAB on weak existing methods (held-out 12 / 85 sub-steps, R=3) ===")
    for k, v in data.items():
        if not v:
            print(f"  {k:<30s} (missing)")
            continue
        n = sum(x["n"] for x in v.values())
        s = sum(x["steps"] for x in v.values())
        print(f"  {k:<30s} {len(v):2d}p  {s:3d}/{n} = {100*s/n:.1f}%")

    print("\n  paired, sub-step level, exact pairing")
    for a, b, lbl in PAIRS:
        if not data.get(a) or not data.get(b):
            print(f"    {lbl:<24s} (missing)")
            continue
        x, y, d, ao, bo, p, npr = paired(data[b], data[a])
        print(f"    {lbl:<24s} +EGAB {x:3d} vs {y:3d}  delta {d:+3d}  {ao}/{bo}  "
              f"p={p:.4f}  ({npr} problems)")

    print("\n  the weak method's own effect against `base`")
    for a in ["reflexion", "reflexion [deepseek]", "apo", "apo [deepseek]",
              "cove", "cove [deepseek]", "selfdiscover", "selfdiscover [deepseek]"]:
        if not data.get(a) or not data.get("base (no method)"):
            continue
        x, y, d, ao, bo, p, _ = paired(data[a], data["base (no method)"])
        print(f"    {a:<24s} {x:3d} vs base {y:3d}  delta {d:+3d}  {ao}/{bo}  p={p:.4f}")


if __name__ == "__main__":
    main()
