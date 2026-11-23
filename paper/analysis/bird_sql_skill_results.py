#!/usr/bin/env python3
"""Compare complete skill and plain-prompt runs on frozen BIRD questions."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from ecc_bird_full_results import COSTS, QUESTIONS, cluster_signflip
from ecc_matched_stage import digest, read_json, write_json


def load_scores(root: Path) -> tuple[dict, list[dict]]:
    summary = read_json(root / "bird-ex-summary.json")
    scored_path = root / "bird-ex-scored.json"
    if (not summary["complete"] or summary["scored_rows_sha256"] != digest(scored_path)
            or summary["rollout_freeze_sha256"] != digest(root / "freeze.json")):
        raise ValueError(f"Invalid complete score archive at {root}")
    rows = read_json(scored_path)
    if [row["question_id"] for row in rows] != list(range(QUESTIONS)):
        raise ValueError(f"Invalid question inventory at {root}")
    return summary, rows


def measure(rows: list[dict], arm: str) -> dict:
    correct_by_level = Counter()
    counts_by_level = Counter()
    costs = {key: 0 for key in COSTS}
    for row in rows:
        level, outcome = row["difficulty"], row["arms"][arm]
        counts_by_level[level] += 1
        correct_by_level[level] += outcome["correct"]
        for key in costs:
            costs[key] += outcome[key]
    costs["total_tokens"] = costs["prompt_tokens"] + costs["completion_tokens"]
    total_correct = sum(correct_by_level.values())
    return {"correct": total_correct, "execution_accuracy_pct": 100 * total_correct / len(rows),
            "difficulty": {key: [correct_by_level[key], count] for key, count in counts_by_level.items()},
            "cost": costs}


def pair(base_rows: list[dict], base_arm: str, skill_rows: list[dict], skill_arm: str) -> dict:
    counts = Counter()
    by_database = Counter()
    for base, skill in zip(base_rows, skill_rows, strict=True):
        if any(base[key] != skill[key] for key in ("question_id", "db_id", "difficulty")):
            raise ValueError("The compared rows must belong to the same BIRD item")
        delta = skill["arms"][skill_arm]["correct"] - base["arms"][base_arm]["correct"]
        counts[delta] += 1
        by_database[base["db_id"]] += delta
    return {"wins": counts[1], "losses": counts[-1], "ties": counts[0],
            "delta_pp": 100 * (counts[1] - counts[-1]) / len(base_rows),
            "database_net_correct": dict(sorted(by_database.items())),
            "db_signflip_p": cluster_signflip(by_database)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("baseline", "skill-run", "out"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--incumbent", type=Path, help="Compare with a previous skill run on the same frozen baseline")
    args = parser.parse_args()
    baseline_summary, base_rows = load_scores(args.baseline)
    skill_summary, skill_rows = load_scores(args.skill_run)
    skill_freeze = read_json(args.skill_run / "freeze.json")
    independent = "independent_probe"
    provenance = ("dataset_sha256", "database_sha256", "sqlite", "official_evaluator",
                  "timeout_seconds_per_sql_pair", "model")
    if (baseline_summary["rollout_freeze_sha256"] != skill_freeze["baseline_freeze_sha256"]
            or any(baseline_summary[key] != skill_summary[key] for key in provenance)):
        raise ValueError("The paired runs use different benchmark or model settings")
    report = {
        "n": len(base_rows),
        "baseline_score_sha256": baseline_summary["scored_rows_sha256"],
        "skill_score_sha256": skill_summary["scored_rows_sha256"],
        "skill_sha256": skill_freeze["files"]["SKILL.md"],
        "policies": {
            "plain": measure(base_rows, "guard"),
            "plain_with_independent": measure(base_rows, independent),
            "skill": measure(skill_rows, "guard"),
            "skill_with_independent": measure(skill_rows, independent),
        },
        "paired": {
            "skill_vs_plain": pair(base_rows, "guard", skill_rows, "guard"),
            "skill_vs_plain_with_independent": pair(base_rows, independent, skill_rows, "guard"),
            "skill_with_independent_vs_plain_with_independent": pair(base_rows, independent, skill_rows, independent),
        },
    }
    if args.incumbent is not None:
        incumbent_summary, incumbent_rows = load_scores(args.incumbent)
        incumbent_freeze = read_json(args.incumbent / "freeze.json")
        if (incumbent_freeze["baseline_freeze_sha256"] != baseline_summary["rollout_freeze_sha256"]
                or any(incumbent_summary[key] != skill_summary[key] for key in provenance)):
            raise ValueError("The incumbent uses different benchmark or model settings")
        report["incumbent_score_sha256"] = incumbent_summary["scored_rows_sha256"]
        report["policies"].update({
            "incumbent": measure(incumbent_rows, "guard"),
            "incumbent_with_independent": measure(incumbent_rows, independent),
        })
        report["paired"].update({
            "skill_vs_incumbent": pair(incumbent_rows, "guard", skill_rows, "guard"),
            "skill_with_independent_vs_incumbent_with_independent": pair(
                incumbent_rows, independent, skill_rows, independent),
        })
    write_json(args.out, report)
    for name, result in report["policies"].items():
        print(f"{name}: {result['correct']}/{report['n']} ({result['execution_accuracy_pct']:.2f}% EX)")


if __name__ == "__main__":
    main()
