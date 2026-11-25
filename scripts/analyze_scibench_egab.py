"""Audit and analyze paired SciBench Baseline vs Baseline+EGAB results."""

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
    assert paired_ids, "No paired SciBench IDs found"

    def arm_stats(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        rows = [rmap[pid] for pid in paired_ids]
        n = len(rows)
        ok = sum(1 for r in rows if r["correct"])
        return {
            "n": n,
            "correct": ok,
            "rate": round(ok / n, 4),
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "no_python_success": sum(1 for r in rows if r.get("python_successes", 0) == 0),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 2),
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 2),
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1),
            "advisories_emitted": sum((r.get("adviser_stats") or {}).get("advisories_emitted", 0) for r in rows),
            "reviews_used": sum((r.get("adviser_stats") or {}).get("reviews_used", 0) for r in rows),
        }

    wins, losses, both_pass, both_fail = [], [], 0, 0
    for pid in paired_ids:
        bv, ev = bool(b_rows[pid]["correct"]), bool(e_rows[pid]["correct"])
        if ev and not bv:
            wins.append(pid)
        elif bv and not ev:
            losses.append(pid)
        elif bv and ev:
            both_pass += 1
        else:
            both_fail += 1

    by_source = {}
    for src in sorted({b_rows[pid]["source"] for pid in paired_ids}):
        sids = [pid for pid in paired_ids if b_rows[pid]["source"] == src]
        b_ok = sum(1 for pid in sids if b_rows[pid]["correct"])
        e_ok = sum(1 for pid in sids if e_rows[pid]["correct"])
        s_wins = sum(1 for pid in sids if e_rows[pid]["correct"] and not b_rows[pid]["correct"])
        s_losses = sum(1 for pid in sids if b_rows[pid]["correct"] and not e_rows[pid]["correct"])
        by_source[src] = {
            "n": len(sids),
            "baseline_correct": b_ok,
            "baseline_rate": round(b_ok / len(sids), 4),
            "egab_correct": e_ok,
            "egab_rate": round(e_ok / len(sids), 4),
            "wins": s_wins,
            "losses": s_losses,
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
        "by_source": by_source,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--out-json", type=Path, default=None)
    args = ap.parse_args()
    res = analyze_dir(args.run_dir)
    if args.out_json:
        args.out_json.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
