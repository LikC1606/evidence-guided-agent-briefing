"""Audit and analyze paired ToolHop Baseline vs Baseline+EGAB results."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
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


def _dup_calls_count(row: dict[str, Any]) -> int:
    seen: set[tuple[str, str]] = set()
    dups = 0
    for m in row.get("messages", []):
        if m.get("role") == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                fn = tc["function"]["name"]
                try:
                    args = json.dumps(json.loads(tc["function"]["arguments"]), sort_keys=True)
                except Exception:
                    args = str(tc["function"]["arguments"])
                sig = (fn, args)
                if sig in seen:
                    dups += 1
                else:
                    seen.add(sig)
    return dups


def _distinct_tools_count(row: dict[str, Any]) -> int:
    used = set()
    for m in row.get("messages", []):
        if m.get("role") == "assistant" and m.get("tool_calls"):
            for tc in m["tool_calls"]:
                used.add(tc["function"]["name"])
    return len(used)


def analyze_dir(run_dir: Path) -> dict[str, Any]:
    b_path = run_dir / "baseline.jsonl"
    e_path = run_dir / "baseline-egab.jsonl"
    b_rows = {r["id"]: r for r in (json.loads(line) for line in b_path.open(encoding="utf-8") if line.strip())}
    e_rows = {r["id"]: r for r in (json.loads(line) for line in e_path.open(encoding="utf-8") if line.strip())}
    paired_ids = sorted(set(b_rows) & set(e_rows))
    assert paired_ids, "No paired query IDs found"

    def arm_stats(rows_map: dict[Any, dict[str, Any]]) -> dict[str, Any]:
        rows = [rows_map[qid] for qid in paired_ids]
        n = len(rows)
        off = sum(r["grade"]["official_correct"] for r in rows)
        st = sum(r["grade"]["strict_final_correct"] for r in rows)
        vh = sum(r["evidence_use"]["verifiable_next_calls"] for r in rows)
        mh = sum(r["evidence_use"]["matched_prev_value_calls"] for r in rows)
        dups = sum(_dup_calls_count(r) for r in rows)
        dist = sum(_distinct_tools_count(r) for r in rows)
        adv = sum((r.get("adviser_stats") or {}).get("advisories_emitted", 0) for r in rows)
        rev = sum((r.get("adviser_stats") or {}).get("reviews_used", 0) for r in rows)
        return {
            "n": n,
            "official_correct": off,
            "official_rate": round(off / n, 4),
            "strict_final_correct": st,
            "strict_final_rate": round(st / n, 4),
            "tool_shortcut_only": sum(r["grade"]["tool_shortcut_only"] for r in rows),
            "model_errors": sum(1 for r in rows if r.get("model_error")),
            "mean_turns": round(sum(r["turn"] + 1 for r in rows) / n, 3),
            "mean_tool_calls": round(sum(r["tool_calls"] for r in rows) / n, 3),
            "mean_distinct_tools": round(dist / n, 3),
            "mean_tool_errors": round(sum(r["tool_errors"] for r in rows) / n, 3),
            "duplicate_calls": dups,
            "mean_tokens": round(sum(r["total_tokens"] for r in rows) / n, 1),
            "verifiable_next_calls": vh,
            "matched_prev_value_calls": mh,
            "evidence_reuse_rate": round(mh / vh, 4) if vh else 0.0,
            "advisories_emitted": adv,
            "reviews_used": rev,
        }

    def paired_stats(metric_key: str) -> dict[str, Any]:
        wins, losses, both_pass, both_fail = [], [], 0, 0
        for qid in paired_ids:
            bv = b_rows[qid]["grade"][metric_key]
            ev = e_rows[qid]["grade"][metric_key]
            if ev and not bv:
                wins.append(qid)
            elif bv and not ev:
                losses.append(qid)
            elif bv and ev:
                both_pass += 1
            else:
                both_fail += 1
        n = len(paired_ids)
        return {
            "n_paired": n,
            "wins": len(wins),
            "losses": len(losses),
            "both_pass": both_pass,
            "both_fail": both_fail,
            "delta_pp": round(100.0 * (len(wins) - len(losses)) / n, 2),
            "mcnemar_exact_p": exact_mcnemar_p(len(wins), len(losses)),
            "win_ids_sample": wins[:20],
            "loss_ids_sample": losses[:20],
        }

    by_type = {}
    for atype in sorted({b_rows[q].get("answer_type", "") for q in paired_ids}):
        qids = [q for q in paired_ids if b_rows[q].get("answer_type", "") == atype]
        b_off = sum(b_rows[q]["grade"]["official_correct"] for q in qids)
        e_off = sum(e_rows[q]["grade"]["official_correct"] for q in qids)
        b_st = sum(b_rows[q]["grade"]["strict_final_correct"] for q in qids)
        e_st = sum(e_rows[q]["grade"]["strict_final_correct"] for q in qids)
        by_type[atype] = {
            "n": len(qids),
            "baseline_official": b_off,
            "egab_official": e_off,
            "baseline_strict": b_st,
            "egab_strict": e_st,
        }

    return {
        "n_paired": len(paired_ids),
        "arms": {
            "baseline": arm_stats(b_rows),
            "baseline-egab": arm_stats(e_rows),
        },
        "paired_official": paired_stats("official_correct"),
        "paired_strict_final": paired_stats("strict_final_correct"),
        "by_answer_type": by_type,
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
