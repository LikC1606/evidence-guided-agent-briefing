#!/usr/bin/env python3
"""Aggregate the exploratory two-model DS-1000 prior-material pilot.

The runner appends JSONL records and can retain a record after an API error.
Those records remain auditable, but are excluded from complete-case contrasts
so a token ceiling is not scored as a model failure.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


ARMS = (
    "base", "prior", "free_text", "feedback", "free_text_feedback",
    "egab", "egab_v2", "free_text_v2",
)
MODELS = ("deepseek", "glm-flash")
CONTRASTS = (
    ("prose_content_vs_base", "free_text", "base"),
    ("structured_content_vs_base", "prior", "base"),
    ("prose_content_with_feedback", "free_text_feedback", "feedback"),
    ("structured_content_with_feedback", "egab", "feedback"),
    ("feedback_without_prior", "feedback", "base"),
    ("feedback_with_prose", "free_text_feedback", "free_text"),
    ("feedback_with_structure", "egab", "prior"),
    ("v2_structure_vs_prose", "egab_v2", "free_text_v2"),
)


def load_rows(root: Path, model: str, ids: set[int]) -> dict[tuple[str, int], dict]:
    rows: dict[tuple[str, int], dict] = {}
    for arm in ARMS:
        path = root / f"ds1000-pilot-{model}" / f"runs_{arm}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            qid = int(row["problem_id"])
            if qid in ids:
                rows[(arm, qid)] = row
    return rows


def has_api_error(row: dict) -> bool:
    return any("error" in attempt for attempt in row.get("attempts", []))


def usable(row: dict | None) -> bool:
    return bool(row and row.get("attempts") and not has_api_error(row))


def mean(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def arm_summary(rows: dict[tuple[str, int], dict], libraries: dict[int, str], model: str) -> list[dict]:
    out = []
    for arm in ARMS:
        selected = [row for (a, _), row in rows.items() if a == arm]
        complete = [row for row in selected if usable(row)]
        recoveries = [row for row in complete if not row["pass_at_1"] and row["pass_at_budget"]]
        out.append({
            "model": model,
            "arm": arm,
            "n_selected": len(selected),
            "n_complete": len(complete),
            "n_api_error": sum(has_api_error(row) for row in selected),
            "pass_at_1": f"{sum(bool(row['pass_at_1']) for row in complete)}/{len(complete)}" if complete else "NA",
            "pass_at_budget": f"{sum(bool(row['pass_at_budget']) for row in complete)}/{len(complete)}" if complete else "NA",
            "pass_at_1_rate": mean([float(bool(row["pass_at_1"])) for row in complete]),
            "pass_at_budget_rate": mean([float(bool(row["pass_at_budget"])) for row in complete]),
            "recoveries": len(recoveries),
            "mean_rounds": mean([float(row["rounds_used"]) for row in complete]),
        })
    return out


def contrast_rows(rows_by_model: dict[str, dict[tuple[str, int], dict]], ids: set[int], libraries: dict[int, str]) -> list[dict]:
    out = []
    for model in rows_by_model:
        rows = rows_by_model[model]
        for label, left, right in CONTRASTS:
            paired = [
                (qid, rows[(left, qid)], rows[(right, qid)])
                for qid in sorted(ids)
                if (left, qid) in rows and (right, qid) in rows
                and usable(rows[(left, qid)]) and usable(rows[(right, qid)])
            ]
            for metric in ("pass_at_1", "pass_at_budget"):
                diffs = [int(bool(l[metric])) - int(bool(r[metric])) for _, l, r in paired]
                out.append({
                    "model": model,
                    "contrast": label,
                    "left": left,
                    "right": right,
                    "metric": metric,
                    "n_pairs": len(diffs),
                    "left_successes": sum(bool(l[metric]) for _, l, _ in paired),
                    "right_successes": sum(bool(r[metric]) for _, _, r in paired),
                    "delta_successes": sum(diffs),
                    "delta_rate": mean([float(d) for d in diffs]),
                    "left_only": sum(d == 1 for d in diffs),
                    "right_only": sum(d == -1 for d in diffs),
                    "ties": sum(d == 0 for d in diffs),
                })
    # Difference-in-differences across models, using only pairs complete in both.
    for label, left, right in CONTRASTS:
        for metric in ("pass_at_1", "pass_at_budget"):
            values = {}
            common_ids = [
                qid for qid in sorted(ids)
                if all(
                    (left, qid) in rows_by_model[model]
                    and (right, qid) in rows_by_model[model]
                    and usable(rows_by_model[model][(left, qid)])
                    and usable(rows_by_model[model][(right, qid)])
                    for model in MODELS
                )
            ]
            for model in MODELS:
                rows = rows_by_model[model]
                diffs = [
                    int(bool(rows[(left, qid)][metric])) - int(bool(rows[(right, qid)][metric]))
                    for qid in common_ids
                ]
                values[model] = mean([float(x) for x in diffs])
            if all(values[m] is not None for m in MODELS):
                out.append({
                    "model": "glm-flash_minus_deepseek",
                    "contrast": label,
                    "left": left,
                    "right": right,
                    "metric": metric,
                    "n_pairs": len(common_ids),
                    "left_successes": "",
                    "right_successes": "",
                    "delta_successes": "",
                    "delta_rate": round(values["glm-flash"] - values["deepseek"], 4),
                    "left_only": "",
                    "right_only": "",
                    "ties": "",
                })
    return out


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def task_matrix(rows_by_model: dict[str, dict[tuple[str, int], dict]], ids: set[int], libraries: dict[int, str]) -> list[dict]:
    out = []
    for model, rows in rows_by_model.items():
        for arm in ARMS:
            for qid in sorted(ids):
                row = rows.get((arm, qid))
                out.append({
                    "model": model,
                    "problem_id": qid,
                    "library": libraries.get(qid, ""),
                    "arm": arm,
                    "status": "missing" if row is None else ("api_error" if has_api_error(row) else "complete"),
                    "pass_at_1": "" if not usable(row) else int(bool(row["pass_at_1"])),
                    "pass_at_budget": "" if not usable(row) else int(bool(row["pass_at_budget"])),
                    "rounds_used": "" if not usable(row) else row["rounds_used"],
                })
    return out


def render_md(arm_rows: list[dict], contrast_rows_: list[dict], ids: list[int], root: Path) -> str:
    lines = [
        "# Exploratory Real-Agent Prior-Material Pilot",
        "",
        "This is a non-confirmatory two-model pilot on the frozen DS-1000 task IDs "
        f"`{', '.join(map(str, ids))}`. The selected tasks are Pandas/Numpy/Scipy/Sklearn "
        "only; task 118 was replaced by task 284 because Pandas 3.0 cannot execute "
        "the original setup (`delim_whitespace`).",
        "",
        "Rows with an API/token-ceiling error are retained in the JSONL audit trail but "
        "excluded from complete-case rates and paired contrasts.",
        "",
        "## Arm summaries",
        "",
        "| model | arm | selected | complete | API errors | pass@1 | pass@budget | recoveries | mean rounds |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in arm_rows:
        lines.append(
            f"| {row['model']} | {row['arm']} | {row['n_selected']} | {row['n_complete']} | "
            f"{row['n_api_error']} | {row['pass_at_1']} | {row['pass_at_budget']} | "
            f"{row['recoveries']} | {row['mean_rounds'] if row['mean_rounds'] is not None else 'NA'} |"
        )
    lines += ["", "## Paired contrasts", "", "| model | contrast | metric | pairs | left | right | delta rate | left-only | right-only | ties |", "|---|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in contrast_rows_:
        if row["model"] == "glm-flash_minus_deepseek":
            continue
        lines.append(
            f"| {row['model']} | {row['contrast']} | {row['metric']} | {row['n_pairs']} | "
            f"{row['left_successes']} | {row['right_successes']} | {row['delta_rate']} | "
            f"{row['left_only']} | {row['right_only']} | {row['ties']} |"
        )
    lines += ["", "## Model interaction (difference-in-differences)", "", "| contrast | metric | GLM minus DeepSeek delta rate |", "|---|---|---:|"]
    for row in contrast_rows_:
        if row["model"] == "glm-flash_minus_deepseek":
            lines.append(f"| {row['contrast']} | {row['metric']} | {row['delta_rate']} |")
    lines += [
        "",
        "## Interpretation guardrails",
        "",
        "The pilot has eight paired tasks and is intended to diagnose mechanisms, not estimate a benchmark-wide effect. "
        "The contrasts are descriptive paired differences; no venue, model, or dataset generalization is claimed. "
        "The main quantities for the paper are route benefit (pass@1), recovery benefit (budget minus pass@1), "
        "and structure conditional on matched content (EGAB versus prose controls).",
        "",
        f"Raw JSONL roots: `{root}/ds1000-pilot-deepseek` and `{root}/ds1000-pilot-glm-flash`.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("/tmp"))
    parser.add_argument("--ids", type=Path, default=Path("paper/analysis/model_replication_cpu_task_ids.json"))
    parser.add_argument("--out", type=Path, default=Path("paper/analysis/results"))
    args = parser.parse_args()
    ids_list = [int(x) for x in json.loads(args.ids.read_text())]
    ids = set(ids_list)
    libraries = {}
    dataset = Path("/tmp/ds1000.jsonl")
    for line in dataset.read_text().splitlines():
        row = json.loads(line)
        qid = int(row["metadata"]["problem_id"])
        if qid in ids:
            libraries[qid] = row["metadata"]["library"]
    rows_by_model = {
        model: load_rows(args.root, model, ids)
        for model in MODELS
    }
    # Attach model at load time without changing raw records.
    for model, rows in rows_by_model.items():
        for row in rows.values():
            row["_model"] = model
    arm_rows = []
    for model, rows in rows_by_model.items():
        arm_rows.extend(arm_summary(rows, libraries, model))
    contrast = contrast_rows(rows_by_model, ids, libraries)
    matrix = task_matrix(rows_by_model, ids, libraries)
    args.out.mkdir(parents=True, exist_ok=True)
    write_csv(args.out / "real_agent_pilot_arm_summary.csv", arm_rows)
    write_csv(args.out / "real_agent_pilot_contrasts.csv", contrast)
    write_csv(args.out / "real_agent_pilot_task_matrix.csv", matrix)
    (args.out / "real_agent_pilot.md").write_text(
        render_md(arm_rows, contrast, ids_list, args.root), encoding="utf-8"
    )
    print(render_md(arm_rows, contrast, ids_list, args.root))


if __name__ == "__main__":
    main()
