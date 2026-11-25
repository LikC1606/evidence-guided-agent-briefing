"""Generate clean publication figures for SciBench Baseline vs Baseline+EGAB."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def make_figures(analysis_json: Path, out_dir: Path) -> None:
    data = json.loads(analysis_json.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    b = data["arms"]["baseline"]
    e = data["arms"]["baseline-egab"]
    p = data["paired"]
    by_src = data["by_source"]

    plt.rcParams.update({
        "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "SimHei"],
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "figure.dpi": 180,
    })

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.4))
    w = 0.34

    # Panel A: Overall + Wins vs Losses inset
    x = np.arange(1)
    bar_b = axes[0].bar(x - w / 2, [100 * b["rate"]], w, label="Baseline", color="#64748b")
    bar_e = axes[0].bar(x + w / 2, [100 * e["rate"]], w, label="Baseline + EGAB", color="#2563eb")
    for bar, cnt in zip(bar_b, [b["correct"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{b['n']})", ha="center", va="bottom", fontsize=9)
    for bar, cnt in zip(bar_e, [e["correct"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{e['n']})", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1e3a8a")
    axes[0].set_ylim(0, max(100 * b["rate"], 100 * e["rate"]) + 15)
    axes[0].set_xticks([0])
    axes[0].set_xticklabels([f"SciBench Overall (N={p['n_paired']})\nWins={p['wins']} | Losses={p['losses']} | p={p['mcnemar_exact_p']:.2e}"], fontsize=9)
    axes[0].set_ylabel("Accuracy (%)", fontsize=9.5)
    axes[0].set_title("A. Overall Accuracy (1% Rel. Tolerance)", fontsize=10, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper left")
    axes[0].grid(axis="y", linestyle="--", alpha=0.35)
    axes[0].spines["top"].set_visible(False)
    axes[0].spines["right"].set_visible(False)

    # Panel B: Breakdown by Subject Domain
    srcs = sorted(by_src.keys(), key=lambda s: by_src[s]["n"], reverse=True)
    sx = np.arange(len(srcs))
    br = [100 * by_src[s]["baseline_rate"] for s in srcs]
    er = [100 * by_src[s]["egab_rate"] for s in srcs]
    axes[1].bar(sx - w / 2, br, w, label="Baseline", color="#64748b")
    axes[1].bar(sx + w / 2, er, w, label="Baseline + EGAB", color="#2563eb")
    axes[1].set_ylim(0, max(max(br), max(er), 10) + 15)
    axes[1].set_xticks(sx)
    axes[1].set_xticklabels([f"{s}\n(n={by_src[s]['n']})" for s in srcs], fontsize=8)
    axes[1].set_ylabel("Accuracy (%)", fontsize=9.5)
    axes[1].set_title("B. Accuracy Across 10 STEM Subjects", fontsize=10, fontweight="bold")
    axes[1].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[1].grid(axis="y", linestyle="--", alpha=0.35)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)

    fig.suptitle("SciBench — Interactive Python: Baseline vs Baseline + EGAB", fontsize=11.5, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "fig1_scibench_main.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("analysis_json", type=Path)
    ap.add_argument("out_dir", type=Path)
    args = ap.parse_args()
    make_figures(args.analysis_json, args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
