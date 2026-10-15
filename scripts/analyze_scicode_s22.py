#!/usr/bin/env python3
"""S22: does forcing the code channel (prose -> code conversion) recover the
sub-steps that previously burned their whole completion budget on prose?"""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze_scicode import mcnemar  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
MODELS = ["glm-flash", "deepseek", "Qwen"]
REL = {"egab_spec_code": "plan/egab-crossmodel-20261007/s22",
       "egab_code": "plan/egab-crossmodel-20261007/s22",
       "egab_spec": "plan/egab-crossmodel-20261007/s21",
       "spec": "plan/egab-crossmodel-20261007/s21",
       "egab_v3": "plan/egab-crossmodel-20261007/s20",
       "feedback_diag": "plan/egab-crossmodel-20261007/heldout_merged_{m}",
       "base": "plan/egab-crossmodel-20261007/heldout_merged_{m}"}


def runs(arm: str, m: str) -> list[dict]:
    rel = REL.get(arm)
    if rel is None:
        return []
    f = ROOT / (rel.format(m=m) if "{m}" in rel else f"{rel}/{m}") / f"runs_{arm}.jsonl"
    if not f.exists():
        return []
    return [json.loads(l) for l in f.open()]


def cells(arm: str, m: str) -> dict:
    out = {}
    for r in runs(arm, m):
        for s in r["steps"]:
            out[(m, str(r["problem_id"]), str(s["step_number"]))] = bool(s["all_passed"])
    return out


def main() -> None:
    U = {a: {k: v for m in MODELS for k, v in cells(a, m).items()} for a in REL}
    print("=== step pass (held-out, R=3) ===")
    for a, u in U.items():
        if u:
            print(f"  {a:16s} {sum(u.values()):3d}/{len(u)} ({100*sum(u.values())/len(u):4.1f}%)")
    print("\n=== per model ===")
    for m in MODELS:
        print(f"  {m:9s} " + "  ".join(
            f"{a}={sum(v for k, v in U[a].items() if k[0]==m)}/85"
            for a in ("base", "feedback_diag", "egab_v3", "spec", "egab_spec", "egab_spec_code")))
    print("\n=== paired contrasts (egab_spec_code vs ...) ===")
    for a2 in ("egab_spec", "feedback_diag", "base", "egab_v3"):
        x, y = U["egab_spec_code"], U[a2]
        if not x or not y:
            print(f"  egab_spec_code vs {a2}: (no data)"); continue
        keys = sorted(set(x) & set(y))
        xk = {k: x[k] for k in keys}; yk = {k: y[k] for k in keys}
        mc = mcnemar(xk, yk)
        print(f"  egab_spec_code vs {a2:14s}: {sum(xk.values()):3d} vs {sum(yk.values()):3d} (n={len(keys)})"
              f"  delta {sum(xk.values())-sum(yk.values()):+4d}  {mc['a_only']}/{mc['b_only']}  p={mc['p']:.4f}")

    # conversion telemetry: how often the guard fired and whether it produced code
    print("\n=== code-channel telemetry (egab_spec_code) ===")
    conv = tot = conv_comp = 0
    for m in MODELS:
        for r in runs("egab_spec_code", m):
            for s in r["steps"]:
                for a in s["attempts"]:
                    if "code" not in a:
                        continue
                    tot += 1
                    if a.get("code_converted"):
                        conv += 1
                        try:
                            compile(a["code"], "<c>", "exec"); conv_comp += 1
                        except SyntaxError:
                            pass
    print(f"  attempts={tot}  conversions_fired={conv}  of which compile={conv_comp}")


if __name__ == "__main__":
    main()
