#!/usr/bin/env python3
"""Zero-call task-level sensitivity analysis for the frozen DeepSeek transfer.

The script reads the existing retrospective diagnostics only.  It treats the
12 target datasets as the task-level units, reports paired task contrasts, and
uses a deterministic bootstrap over those tasks plus leave-one-task-out ranges.
It does not refit models, open endpoints, or call a model service.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def by_policy(payload: dict[str, Any], name: str) -> dict[str, Any]:
    for row in payload["decomposition"]:
        if row["policy"] == name:
            return row
    raise KeyError(name)


def task_values(payload: dict[str, Any], policy: str) -> dict[str, float]:
    return {row["dataset"]: float(row["final_nmae"]) for row in by_policy(payload, policy)["by_dataset"]}


def summarize(values: list[float], seed: int, draws: int) -> dict[str, Any]:
    mean = sum(values) / len(values)
    rng = random.Random(seed)
    means = []
    for _ in range(draws):
        sample = [values[rng.randrange(len(values))] for _ in values]
        means.append(sum(sample) / len(sample))
    means.sort()
    return {
        "n_tasks": len(values),
        "mean": mean,
        "median": sorted(values)[len(values) // 2],
        "bootstrap_seed": seed,
        "bootstrap_draws": draws,
        "bootstrap_95_low": means[int(0.025 * draws)],
        "bootstrap_95_high": means[int(0.975 * draws) - 1],
        "leave_one_out_min": min((sum(values) - x) / (len(values) - 1) for x in values),
        "leave_one_out_max": max((sum(values) - x) / (len(values) - 1) for x in values),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=Path("paper/analysis/results/prior_tabular_search_diagnostics.json"))
    parser.add_argument("--output", type=Path, default=Path("paper/analysis/results/prior_tabular_task_sensitivity.json"))
    args = parser.parse_args()
    payload = read(args.input)
    n = task_values(payload, "DeepSeek N")
    f = task_values(payload, "DeepSeek F")
    fixed = task_values(payload, "Fixed forest, svr")
    tasks = sorted(n)
    if set(n) != set(f) or set(n) != set(fixed) or len(tasks) != 12:
        raise ValueError("expected identical 12-task DeepSeek and fixed-policy records")
    contrasts = {
        "F_minus_N": {task: n[task] - f[task] for task in tasks},
        "fixed_minus_F": {task: f[task] - fixed[task] for task in tasks},
    }
    # Positive values favor the left policy because lower normalized MAE is better.
    summary = {name: summarize(list(values.values()), 20261007 + i, 10000)
               for i, (name, values) in enumerate(contrasts.items())}
    out = {
        "status": "passed_zero_calls_zero_fits_zero_candidate_execution",
        "unit": "target_dataset",
        "task_count": len(tasks),
        "interpretation": "Descriptive task-level sensitivity; no population effect or significance test.",
        "tasks": tasks,
        "contrasts_positive_favors": "left policy under lower-is-better normalized MAE",
        "contrasts": contrasts,
        "summary": summary,
        "source": str(args.input),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"], indent=2))


if __name__ == "__main__":
    main()
