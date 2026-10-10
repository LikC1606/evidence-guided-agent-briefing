#!/usr/bin/env python3
"""How precisely does the EGAB brief extract the knowledge a problem needs?

Compares the v1 router (`scicode_protocol.route_units`, substring counts over the
problem-level text, defaulting to numerical_linear_algebra on a zero score) with
the v2 router (`scicode_route_v2.route_problem_v2`, word-boundary distinct-term
scoring over problem + current-step text, with abstention) against hand labels of
the knowledge domain each held-out sub-problem actually requires.

Usage: python scripts/eval_scicode_routing.py [--split test]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scicode_protocol as P  # noqa: E402
import scicode_route_v2 as R2  # noqa: E402

ASSETS = Path("/run/determined/workdir/data/egabnn/scicode_assets")

# The knowledge each held-out problem actually needs (hand-labelled from the problem text).
HELD = {"11": "quantum_info", "57": "numerical_ode_pde", "58": "astro_physics",
        "60": "stat_mech_md", "63": "finance_mc", "64": "stat_mech_md",
        "65": "quantum_info", "66": "molecular_potential", "68": "qm_monte_carlo",
        "69": "many_body_response", "71": "quantum_info", "73": "diffraction_crystallography"}

# v1 domain name -> v2-equivalent labels it can stand in for.
V1_EQUIV = {"quantum": {"quantum_info"}, "stat_mech_md": {"stat_mech_md"},
            "solid_state": {"electronic_structure", "diffraction_crystallography"},
            "bio_chem": set(), "numerical_linear_algebra": {"numerical_linear_algebra"}}


def v1_domains(problem: dict) -> list[str]:
    text = ((problem.get("problem_name") or "") + " " +
            (problem.get("problem_description_main") or "") + " " +
            (problem.get("problem_io") or "")).lower()
    scored = [(sum(text.count(k) for k in keys), name) for name, keys in P._ROUTES]
    best = max(s[0] for s in scored)
    if best == 0:
        return ["numerical_linear_algebra (default)"]
    return [n for s, n in scored if s == best]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    args = ap.parse_args()
    probs = sorted((json.loads(l) for l in open(ASSETS / f"problems_{args.split}.jsonl")),
                   key=lambda p: int(p["problem_id"]))
    hit1 = hit2 = n = 0
    rows = []
    for p in probs:
        pid = p["problem_id"]
        if pid not in HELD:
            continue
        want = HELD[pid]
        n += 1
        v1 = v1_domains(p)
        v1_ok = any(want in V1_EQUIV.get(d.split()[0], set()) for d in v1)
        v2 = R2.route_problem_v2(p, 0, max_domains=2)   # route on problem + first step
        v2_first = R2.route_problem_v2(p, 0, max_domains=1)
        hit1 += int(v2_first and v2_first[0] == want)
        hit2 += int(want in v2)
        rows.append((pid, p["problem_name"][:30], want, ",".join(v1), "Y" if v1_ok else "n",
                     ",".join(v2) or "(abstain)", "Y" if want in v2 else "n"))
    print(f"{'id':>3} {'problem':30s} {'needs':24s} {'v1 route':30s} ok  {'v2 route':34s} ok")
    for r in rows:
        print(f"{r[0]:>3} {r[1]:30s} {r[2]:24s} {r[3]:30s} {r[4]:2s}  {r[5]:34s} {r[6]:2s}")
    print(f"\nv2 precision@1: {hit1}/{n} ({100*hit1/n:.0f}%)   v2 top-2 recall: {hit2}/{n} ({100*hit2/n:.0f}%)")
    print(f"v1 'would the label be in the brief' (mapped): "
          f"{sum(1 for r in rows if r[4]=='Y')}/{n}")


if __name__ == "__main__":
    main()
