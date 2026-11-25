"""Generate clean publication figures for BixBench Baseline vs Baseline+EGAB."""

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
    by_mode = data["by_eval_mode"]

    plt.rcParams.update({
        "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "SimHei"],
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "figure.dpi": 180,
    })

    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))
    w = 0.34

    # Panel A: Overall + Verifier Mode Accuracy
    labels = ["Overall", "Numeric Range\n(range_verifier)", "Exact String\n(str_verifier)"]
    modes = [None, "range_verifier", "str_verifier"]
    b_vals, e_vals, b_cnts, e_cnts, tots = [], [], [], [], []
    for m in modes:
        if m is None:
            b_vals.append(100 * b["rate"])
            e_vals.append(100 * e["rate"])
            b_cnts.append(b["correct"])
            e_cnts.append(e["correct"])
            tots.append(b["n"])
        elif m in by_mode:
            info = by_mode[m]
            b_vals.append(100 * info["baseline_rate"])
            e_vals.append(100 * info["egab_rate"])
            b_cnts.append(info["baseline_correct"])
            e_cnts.append(info["egab_correct"])
            tots.append(info["n"])
    x = np.arange(len(b_vals))
    bars_b = axes[0].bar(x - w / 2, b_vals, w, label="Baseline", color="#64748b", edgecolor="#334155")
    bars_e = axes[0].bar(x + w / 2, e_vals, w, label="Baseline + EGAB", color="#2563eb", edgecolor="#1e3a8a")
    for bar, cnt, tot in zip(bars_b, b_cnts, tots):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{tot})", ha="center", va="bottom", fontsize=8.3, color="#334155")
    for bar, cnt, tot in zip(bars_e, e_cnts, tots):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{tot})", ha="center", va="bottom", fontsize=8.3, fontweight="bold", color="#1e3a8a")
    axes[0].set_ylim(0, max(max(b_vals), max(e_vals)) + 14)
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(labels[:len(b_vals)], fontsize=8.8)
    axes[0].set_ylabel("Accuracy (%)", fontsize=9.5)
    axes[0].set_title(f"A. Objective Accuracy (N={p['n_paired']})\nMcNemar p = {p['mcnemar_exact_p']:.3g}", fontsize=10, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[0].grid(axis="y", linestyle="--", alpha=0.35)
    axes[0].spines["top"].set_visible(False)
    axes[0].spines["right"].set_visible(False)

    # Panel B: Paired Wins vs Losses
    wl_x = np.arange(2)
    bars_wl = axes[1].bar(wl_x, [p["wins"], p["losses"]], 0.48, color=["#16a34a", "#dc2626"], edgecolor=["#14532d", "#7f1d1d"])
    for bar in bars_wl:
        axes[1].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5, f"{int(bar.get_height())}", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    axes[1].set_ylim(0, max(p["wins"], p["losses"], 1) * 1.25 + 2)
    axes[1].set_xticks(wl_x)
    axes[1].set_xticklabels(["EGAB Gains\n(Fail -> Pass)", "Regressions\n(Pass -> Fail)"], fontsize=9)
    axes[1].set_ylabel("Number of Tasks", fontsize=9.5)
    axes[1].set_title(f"B. Paired Changes (Net +{p['wins'] - p['losses']})\nBoth Pass={p['both_pass']} | Both Fail={p['both_fail']}", fontsize=10, fontweight="bold")
    axes[1].grid(axis="y", linestyle="--", alpha=0.35)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)

    # Panel C: Grounded Computation Hygiene
    proc_labels = ["No Python\nExecution (%)", "No Valid\nAnswer (%)", "Mean Python\nSuccesses / Task"]
    b_proc = [100 * b["no_python_success"] / b["n"], 100 * b["no_parsed_answer"] / b["n"], b["mean_python_successes"]]
    e_proc = [100 * e["no_python_success"] / e["n"], 100 * e["no_parsed_answer"] / e["n"], e["mean_python_successes"]]
    px = np.arange(len(proc_labels))
    pb1 = axes[2].bar(px - w / 2, b_proc, w, label="Baseline", color="#64748b")
    pb2 = axes[2].bar(px + w / 2, e_proc, w, label="Baseline + EGAB", color="#2563eb")
    for bar in list(pb1) + list(pb2):
        axes[2].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.4, f"{bar.get_height():.1f}", ha="center", va="bottom", fontsize=8.3)
    axes[2].set_ylim(0, max(max(b_proc), max(e_proc), 5) * 1.25 + 2)
    axes[2].set_xticks(px)
    axes[2].set_xticklabels(proc_labels, fontsize=8.8)
    axes[2].set_ylabel("Rate (%) / Mean Count", fontsize=9.5)
    axes[2].set_title("C. Execution Grounding Discipline\n(Same Capsule Workspace)", fontsize=10, fontweight="bold")
    axes[2].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[2].grid(axis="y", linestyle="--", alpha=0.35)
    axes[2].spines["top"].set_visible(False)
    axes[2].spines["right"].set_visible(False)

    fig.suptitle("FutureHouse/BixBench (Python-Native Objective Tasks) — Baseline vs Baseline + EGAB", fontsize=11.2, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "fig1_bixbench_main.png", dpi=180, bbox_inches="tight")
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
