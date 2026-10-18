#!/usr/bin/env python3
"""Replicate-stratified summary for Stage-2 and Stage-3 runs."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
MODELS = ("deepseek", "glm-flash")
CONTRASTS = (
    ("matched_vs_base", "prior", "base"),
    ("mismatched_vs_base", "mismatched_prior", "base"),
    ("matched_vs_mismatched", "prior", "mismatched_prior"),
    ("feedback_matched_vs_feedback", "egab", "feedback"),
    ("feedback_matched_vs_mismatched", "egab", "mismatched_feedback"),
)


def bad(row: dict) -> bool:
    return any("error" in a for a in row.get("attempts", []))


def ok(row: dict | None) -> bool:
    return bool(row and row.get("attempts") and not bad(row))


def load(root: Path, model: str, ids: set[int]) -> dict[tuple[str, int], dict]:
    out = {}
    for arm in ARMS:
        p = root / f"ds1000-stage{root.name.split('-')[-1]}-{model}" / f"runs_{arm}.jsonl"
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                qid = int(row["problem_id"])
                if qid in ids:
                    out[(arm, qid)] = row
    return out


def load_exp(root: Path, stage: int, model: str, ids: set[int]) -> dict[tuple[str, int], dict]:
    out = {}
    for arm in ARMS:
        p = root / f"ds1000-stage{stage}-{model}" / f"runs_{arm}.jsonl"
        if not p.exists():
            continue
        for line in p.read_text().splitlines():
            if line.strip():
                row = json.loads(line)
                qid = int(row["problem_id"])
                if qid in ids:
                    out[(arm, qid)] = row
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("/tmp"))
    ap.add_argument("--cohort", type=Path, default=Path("paper/analysis/stage2_cpu_cohort.json"))
    ap.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    ids = set(map(int, json.loads(args.cohort.read_text())["selected_ids"]))
    rows = {(stage, model): load_exp(args.root, stage, model, ids)
            for stage in (2, 3) for model in MODELS}
    arms = []
    for (stage, model), data in rows.items():
        for arm in ARMS:
            selected = [r for (a, _), r in data.items() if a == arm]
            complete = [r for r in selected if ok(r)]
            arms.append({
                "stage": stage, "model": model, "arm": arm,
                "selected": len(selected), "complete": len(complete),
                "api_errors": sum(bad(r) for r in selected),
                "pass_at_1": sum(bool(r["pass_at_1"]) for r in complete),
                "pass_at_budget": sum(bool(r["pass_at_budget"]) for r in complete),
                "recoveries": sum(not r["pass_at_1"] and r["pass_at_budget"] for r in complete),
                "mean_completion_tokens": round(sum(sum(a.get("completion_tokens", 0) for a in r["attempts"] if "error" not in a) for r in complete) / len(complete), 2) if complete else None,
            })
    contrasts = []
    for (stage, model), data in rows.items():
        for label, left, right in CONTRASTS:
            pairs = [(data[(left, q)], data[(right, q)]) for q in sorted(ids)
                     if (left, q) in data and (right, q) in data and ok(data[(left, q)]) and ok(data[(right, q)])]
            for metric in ("pass_at_1", "pass_at_budget"):
                ds = [int(bool(l[metric])) - int(bool(r[metric])) for l, r in pairs]
                contrasts.append({
                    "stage": stage, "model": model, "contrast": label, "metric": metric,
                    "n_pairs": len(ds), "delta": sum(ds),
                    "delta_rate": round(sum(ds) / len(ds), 4) if ds else None,
                    "left_only": sum(x == 1 for x in ds), "right_only": sum(x == -1 for x in ds),
                    "ties": sum(x == 0 for x in ds),
                })
    stability = []
    for model in MODELS:
        for label, left, right in CONTRASTS:
            for metric in ("pass_at_1", "pass_at_budget"):
                values = []
                for q in sorted(ids):
                    task_values = []
                    for stage in (2, 3):
                        data = rows[(stage, model)]
                        if (left, q) in data and (right, q) in data and ok(data[(left, q)]) and ok(data[(right, q)]):
                            task_values.append(int(bool(data[(left, q)][metric])) - int(bool(data[(right, q)][metric])))
                    if len(task_values) == 2:
                        values.append(task_values[0] == task_values[1])
                stability.append({"model": model, "contrast": label, "metric": metric,
                                  "n_tasks_with_two_replicates": len(values),
                                  "same_direction": sum(values),
                                  "stability_rate": round(sum(values) / len(values), 4) if values else None})
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "stage2_replicates_arm_summary.csv", arms)
    write_csv(args.out / "stage2_replicates_contrasts.csv", contrasts)
    write_csv(args.out / "stage2_replicates_stability.csv", stability)
    lines = ["# Stage-2/Stage-3 Replicate Stability", "",
             "Both stages use the same 16-task cohort and six-arm protocol. Replicates are summarized separately; task is the inferential unit.", "",
             "| stage | model | arm | complete/selected | API errors | pass@1 | budget | recoveries | completion tokens |", "|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    for r in arms:
        lines.append(f"| {r['stage']} | {r['model']} | {r['arm']} | {r['complete']}/{r['selected']} | {r['api_errors']} | {r['pass_at_1']} | {r['pass_at_budget']} | {r['recoveries']} | {r['mean_completion_tokens']} |")
    lines += ["", "| model | contrast | metric | Stage-2 delta | Stage-3 delta |", "|---|---|---:|---:|---:|"]
    by = {(r["stage"], r["model"], r["contrast"], r["metric"]): r for r in contrasts}
    for model in MODELS:
        for label, _, _ in CONTRASTS:
            for metric in ("pass_at_1", "pass_at_budget"):
                a, b = by.get((2, model, label, metric)), by.get((3, model, label, metric))
                lines.append(f"| {model} | {label} | {metric} | {a['delta_rate'] if a else 'NA'} | {b['delta_rate'] if b else 'NA'} |")
    lines += ["", "| model | contrast | metric | tasks with two complete repeats | same direction | stability |", "|---|---|---|---:|---:|---:|"]
    for r in stability:
        lines.append(f"| {r['model']} | {r['contrast']} | {r['metric']} | {r['n_tasks_with_two_replicates']} | {r['same_direction']} | {r['stability_rate']} |")
    lines += ["", "The replicate analysis is exploratory and does not turn two runs on one cohort into independent benchmark samples.", ""]
    (args.out / "stage2_replicates.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
