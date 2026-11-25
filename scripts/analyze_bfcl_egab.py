"""Audit and analyze paired BFCL v4 Multi-Turn Baseline vs Baseline+EGAB results."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def exact_mcnemar_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0**n)
    return min(1.0, 2.0 * tail)


def analyze_dir(run_dir: Path) -> dict[str, Any]:
    b_rows = {r["id"]: r for r in (json.loads(l) for l in (run_dir / "baseline.jsonl").open(encoding="utf-8") if l.strip())}
    e_rows = {r["id"]: r for r in (json.loads(l) for l in (run_dir / "baseline-egab.jsonl").open(encoding="utf-8") if l.strip())}
    paired_ids = sorted(set(b_rows) & set(e_rows))
    assert paired_ids, "No paired BFCL task IDs found"

    def arm_stats(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        rows = [rmap[tid] for tid in paired_ids]
        n = len(rows)
        ok = sum(1 for r in rows if r["valid"])
        return {
            "n": n,
            "valid": ok,
            "rate": round(ok / n, 4),
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "force_quits": sum(1 for r in rows if r.get("force_quit")),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 3),
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 3),
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1),
            "advisories_emitted": sum((r.get("adviser_stats") or {}).get("advisories_emitted", 0) for r in rows),
            "reviews_used": sum((r.get("adviser_stats") or {}).get("reviews_used", 0) for r in rows),
        }

    wins, losses, both_pass, both_fail = [], [], 0, 0
    for tid in paired_ids:
        bv, ev = bool(b_rows[tid]["valid"]), bool(e_rows[tid]["valid"])
        if ev and not bv:
            wins.append(tid)
        elif bv and not ev:
            losses.append(tid)
        elif bv and ev:
            both_pass += 1
        else:
            both_fail += 1

    by_cat = {}
    for cat in sorted({b_rows[tid]["category"] for tid in paired_ids}):
        cids = [tid for tid in paired_ids if b_rows[tid]["category"] == cat]
        b_ok = sum(1 for tid in cids if b_rows[tid]["valid"])
        e_ok = sum(1 for tid in cids if e_rows[tid]["valid"])
        c_wins = sum(1 for tid in cids if e_rows[tid]["valid"] and not b_rows[tid]["valid"])
        c_losses = sum(1 for tid in cids if b_rows[tid]["valid"] and not e_rows[tid]["valid"])
        by_cat[cat] = {
            "n": len(cids),
            "baseline_valid": b_ok,
            "baseline_rate": round(b_ok / len(cids), 4),
            "egab_valid": e_ok,
            "egab_rate": round(e_ok / len(cids), 4),
            "wins": c_wins,
            "losses": c_losses,
            "mcnemar_exact_p": exact_mcnemar_p(c_wins, c_losses),
        }

    return {
        "n_paired": len(paired_ids),
        "arms": {"baseline": arm_stats(b_rows), "baseline-egab": arm_stats(e_rows)},
        "paired": {
            "n_paired": len(paired_ids),
            "wins": len(wins),
            "losses": len(losses),
            "both_pass": both_pass,
            "both_fail": both_fail,
            "delta_pp": round(100.0 * (len(wins) - len(losses)) / len(paired_ids), 2),
            "mcnemar_exact_p": exact_mcnemar_p(len(wins), len(losses)),
            "win_ids_sample": wins[:25],
            "loss_ids_sample": losses[:25],
        },
        "by_category": by_cat,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out-json", type=Path, default=None)
    args = ap.parse_args()
    res = analyze_dir(args.run_dir)
    text = json.dumps(res, indent=2, ensure_ascii=False)
    print(text)
    if args.out_json:
        args.out_json.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
