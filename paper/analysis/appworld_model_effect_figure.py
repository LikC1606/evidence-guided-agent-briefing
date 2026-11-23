#!/usr/bin/env python3
"""Plot the held-out effect of full receipts over a pagination instruction."""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from appworld_aggregate_pairs import summarize


CHECKPOINTS = (
    ("qwen3.5-27b", "Qwen3.5-27B"),
    ("gemma-4-31b-it", "Gemma 4 31B IT"),
    ("qwen3.5-9b", "Qwen3.5-9B"),
    ("qwen3.5-4b", "Qwen3.5-4B"),
    ("qwen3.5-2b", "Qwen3.5-2B"),
    ("qwen3-8b", "Qwen3-8B"),
    ("qwen3-4b-instruct-2507", "Qwen3-4B Instruct"),
    ("qwen2.5-7b-instruct", "Qwen2.5-7B Instruct"),
    ("gemma-4-e4b-it", "Gemma 4 E4B IT"),
    ("ministral-3-8b-instruct-2512", "Ministral 3 8B Instruct"),
)
SPLITS = (("test_normal", "Test Normal"), ("test_challenge", "Test Challenge"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paired", type=Path, help="Directory with anonymous paired summaries")
    parser.add_argument("out", type=Path, help="Output PDF or PNG")
    args = parser.parse_args()

    effects = {}
    for path in sorted(args.paired.glob("*-instruction-test-*.json")):
        report = summarize(json.loads(path.read_bytes()))
        key = report["model"], report["split"]
        if report["control"] != "commit-page-check" or key in effects:
            raise ValueError(f"Expected one explicit-instruction contrast for {key}")
        effects[key] = report["tgc"]
    if set(effects) != {(model, split) for model, _ in CHECKPOINTS for split, _ in SPLITS}:
        raise ValueError("Expected both full test splits for all ten checkpoints")

    plt.rcParams.update({"font.size": 9, "pdf.fonttype": 42, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.spines.left": False})
    figure, axes = plt.subplots(1, 2, sharex=True, sharey=True, figsize=(7.0, 3.05), layout="constrained")
    rows = list(range(len(CHECKPOINTS)))
    for axis, (split, label) in zip(axes, SPLITS, strict=True):
        scores = [effects[model, split] for model, _ in CHECKPOINTS]
        points = [score["delta_pp"] for score in scores]
        intervals = [score["frozen_ci95_pp"] for score in scores]
        axis.axvline(0, color="#70757a", linestyle="--", linewidth=0.9)
        axis.axhline(1.5, color="#d1d5db", linewidth=0.7)
        axis.errorbar(
            points, rows,
            xerr=[[point - lo for point, (lo, _) in zip(points, intervals, strict=True)],
                  [hi - point for point, (_, hi) in zip(points, intervals, strict=True)]],
            fmt="o", markersize=3.4, linewidth=1.2, capsize=2.1, color="#245b85",
        )
        axis.set_title(f"{label} ({scores[0]['pairs']} tasks)", loc="left", weight="bold")
        axis.set_xlim(-6, 16)
        axis.set_xticks([-5, 0, 5, 10, 15])
        axis.tick_params(axis="y", length=0)
    axes[0].set_yticks(rows, [label for _, label in CHECKPOINTS])
    axes[0].set_ylim(len(rows) - 0.5, -0.65)
    figure.supxlabel("Change in task goal completion (percentage points)")
    figure.savefig(args.out, dpi=300)


if __name__ == "__main__":
    main()
