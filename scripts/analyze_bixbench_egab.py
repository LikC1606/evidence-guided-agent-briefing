"""Audit and analyze paired BixBench Baseline vs Baseline+EGAB results."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bixbench_tasks as bt  # noqa: E402
from benchmark_bixbench_egab import BIXBENCH_DIR, verify_bixbench  # noqa: E402


def exact_mcnemar_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0**n)
    return min(1.0, 2.0 * tail)


def analyze_dir(run_dir: Path) -> dict[str, Any]:
    truth = {
        r["question_id"]: r
        for r in (json.loads(l) for l in (BIXBENCH_DIR / "BixBench.jsonl").open(encoding="utf-8") if l.strip())
    }
    b_rows = {r["question_id"]: r for r in (json.loads(l) for l in (run_dir / "baseline.jsonl").open(encoding="utf-8") if l.strip())}
    e_rows = {r["question_id"]: r for r in (json.loads(l) for l in (run_dir / "baseline-egab.jsonl").open(encoding="utf-8") if l.strip())}
    # Re-verify using latest strict verifier against official BixBench metadata
    for rmap in (b_rows, e_rows):
        for qid, row in rmap.items():
            if qid in truth:
                parsed = bt.parse_answer("", row.get("final_text", "")) if row.get("final_text") else row.get("parsed_answer")
                row["parsed_answer"] = parsed
                row["correct"] = bool(verify_bixbench(truth[qid], parsed))
    paired_ids = sorted(set(b_rows) & set(e_rows))
    assert paired_ids, "No paired BixBench question IDs found"

    def arm_stats(rmap: dict[str, dict[str, Any]]) -> dict[str, Any]:
        rows = [rmap[qid] for qid in paired_ids]
        n = len(rows)
        ok = sum(1 for r in rows if r["correct"])
        return {
            "n": n,
            "correct": ok,
            "rate": round(ok / n, 4),
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "no_python_success": sum(1 for r in rows if r.get("python_successes", 0) == 0),
            "no_parsed_answer": sum(1 for r in rows if r.get("parsed_answer") is None),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 2),
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 2),
            "mean_python_runs": round(sum(r["python_runs"] for r in rows) / n, 2),
            "mean_python_successes": round(sum(r["python_successes"] for r in rows) / n, 2),
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1),
            "advisories_emitted": sum((r.get("adviser_stats") or {}).get("advisories_emitted", 0) for r in rows),
            "reviews_used": sum((r.get("adviser_stats") or {}).get("reviews_used", 0) for r in rows),
        }

    wins, losses, both_pass, both_fail = [], [], 0, 0
    for qid in paired_ids:
        bv, ev = bool(b_rows[qid]["correct"]), bool(e_rows[qid]["correct"])
        if ev and not bv:
            wins.append(qid)
        elif bv and not ev:
            losses.append(qid)
        elif bv and ev:
            both_pass += 1
        else:
            both_fail += 1

    by_eval_mode = {}
    for mode in sorted({b_rows[qid]["eval_mode"] for qid in paired_ids}):
        mids = [qid for qid in paired_ids if b_rows[qid]["eval_mode"] == mode]
        b_ok = sum(1 for qid in mids if b_rows[qid]["correct"])
        e_ok = sum(1 for qid in mids if e_rows[qid]["correct"])
        m_wins = sum(1 for qid in mids if e_rows[qid]["correct"] and not b_rows[qid]["correct"])
        m_losses = sum(1 for qid in mids if b_rows[qid]["correct"] and not e_rows[qid]["correct"])
        by_eval_mode[mode] = {
            "n": len(mids),
            "baseline_correct": b_ok,
            "baseline_rate": round(b_ok / len(mids), 4),
            "egab_correct": e_ok,
            "egab_rate": round(e_ok / len(mids), 4),
            "wins": m_wins,
            "losses": m_losses,
            "mcnemar_exact_p": exact_mcnemar_p(m_wins, m_losses),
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
            "win_ids": wins,
            "loss_ids": losses,
        },
        "by_eval_mode": by_eval_mode,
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
