#!/usr/bin/env python3
"""Aggregate the frozen Stage-2 matched/mismatched-prior pilot."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
MODELS = ("deepseek", "glm-flash")
CONTRASTS = (
    ("matched_prior_vs_base", "prior", "base"),
    ("mismatched_prior_vs_base", "mismatched_prior", "base"),
    ("matched_feedback_prior_vs_feedback", "egab", "feedback"),
    ("mismatched_feedback_prior_vs_feedback", "mismatched_feedback", "feedback"),
    ("matched_vs_mismatched_no_feedback", "prior", "mismatched_prior"),
    ("matched_vs_mismatched_feedback", "egab", "mismatched_feedback"),
)


def error(row: dict) -> bool:
    return any("error" in a for a in row.get("attempts", []))


def usable(row: dict | None) -> bool:
    return bool(row and row.get("attempts") and not error(row))


def mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def load(root: Path, model: str, ids: set[int]) -> dict[tuple[str, int], dict]:
    out = {}
    for arm in ARMS:
        p = root / f"ds1000-stage2-{model}" / f"runs_{arm}.jsonl"
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                if int(row["problem_id"]) in ids:
                    out[(arm, int(row["problem_id"]))] = row
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("/tmp"))
    ap.add_argument("--cohort", type=Path, default=Path("paper/analysis/stage2_cpu_cohort.json"))
    ap.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    cohort = json.loads(args.cohort.read_text())
    ids = set(map(int, cohort["selected_ids"]))
    libs = {}
    for line in args.dataset.read_text().splitlines():
        row = json.loads(line)
        qid = int(row["metadata"]["problem_id"])
        if qid in ids:
            libs[qid] = row["metadata"]["library"]
    all_rows = {m: load(args.root, m, ids) for m in MODELS}
    arm_rows = []
    for model, rows in all_rows.items():
        for arm in ARMS:
            selected = [r for (a, _), r in rows.items() if a == arm]
            complete = [r for r in selected if usable(r)]
            arm_rows.append({
                "model": model, "arm": arm, "selected": len(selected),
                "complete": len(complete), "api_error_records": sum(error(r) for r in selected),
                "pass_at_1": sum(bool(r["pass_at_1"]) for r in complete),
                "pass_at_budget": sum(bool(r["pass_at_budget"]) for r in complete),
                "pass_at_1_rate": mean([float(bool(r["pass_at_1"])) for r in complete]),
                "pass_at_budget_rate": mean([float(bool(r["pass_at_budget"])) for r in complete]),
                "recoveries": sum(not r["pass_at_1"] and r["pass_at_budget"] for r in complete),
                "mean_rounds": mean([float(r["rounds_used"]) for r in complete]),
                "mean_completion_tokens": mean([sum(a.get("completion_tokens", 0) for a in r["attempts"] if "error" not in a) for r in complete]),
                "mean_prompt_tokens": mean([sum(a.get("prompt_tokens", 0) for a in r["attempts"] if "error" not in a) for r in complete]),
            })
    contrasts = []
    for model, rows in all_rows.items():
        for label, left, right in CONTRASTS:
            pairs = [(qid, rows[(left, qid)], rows[(right, qid)]) for qid in sorted(ids)
                     if (left, qid) in rows and (right, qid) in rows
                     and usable(rows[(left, qid)]) and usable(rows[(right, qid)])]
            for metric in ("pass_at_1", "pass_at_budget"):
                diffs = [int(bool(l[metric])) - int(bool(r[metric])) for _, l, r in pairs]
                contrasts.append({
                    "model": model, "contrast": label, "metric": metric, "n_pairs": len(diffs),
                    "left_successes": sum(bool(l[metric]) for _, l, _ in pairs),
                    "right_successes": sum(bool(r[metric]) for _, _, r in pairs),
                    "delta": sum(diffs), "delta_rate": mean([float(x) for x in diffs]),
                    "left_only": sum(x == 1 for x in diffs), "right_only": sum(x == -1 for x in diffs),
                    "ties": sum(x == 0 for x in diffs),
                })
    task_rows = []
    for model, rows in all_rows.items():
        for qid in sorted(ids):
            for arm in ARMS:
                r = rows.get((arm, qid))
                task_rows.append({
                    "model": model, "problem_id": qid, "library": libs.get(qid, ""), "arm": arm,
                    "status": "missing" if r is None else ("api_error" if error(r) else "complete"),
                    "pass_at_1": "" if not usable(r) else int(bool(r["pass_at_1"])),
                    "pass_at_budget": "" if not usable(r) else int(bool(r["pass_at_budget"])),
                })
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "stage2_mismatched_arm_summary.csv", arm_rows)
    write_csv(args.out / "stage2_mismatched_contrasts.csv", contrasts)
    write_csv(args.out / "stage2_mismatched_task_matrix.csv", task_rows)
    lines = [
        "# Stage-2 Matched versus Mismatched Prior Pilot", "",
        "Outcome-blind frozen cohort: " + ", ".join(map(str, sorted(ids))) + ".",
        "Rows with API/token-ceiling errors are retained in the task matrix and excluded from complete-case contrasts.", "",
        "| model | arm | complete/selected | API errors | pass@1 | budget | recoveries | completion tokens |", "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for r in arm_rows:
        lines.append(f"| {r['model']} | {r['arm']} | {r['complete']}/{r['selected']} | {r['api_error_records']} | {r['pass_at_1']}/{r['complete']} | {r['pass_at_budget']}/{r['complete']} | {r['recoveries']} | {r['mean_completion_tokens']} |")
    lines += ["", "| model | contrast | metric | pairs | left | right | delta rate | left-only | right-only |", "|---|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in contrasts:
        lines.append(f"| {r['model']} | {r['contrast']} | {r['metric']} | {r['n_pairs']} | {r['left_successes']} | {r['right_successes']} | {r['delta_rate']} | {r['left_only']} | {r['right_only']} |")
    lines += ["", "This is an exploratory mechanism study. The cohort was selected without model outcomes; the 16-task block is insufficient for benchmark-wide inference.", ""]
    (args.out / "stage2_mismatched_pilot.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
