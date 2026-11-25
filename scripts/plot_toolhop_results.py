"""Generate clean publication figures for ToolHop Baseline vs Baseline+EGAB."""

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
    p_off = data["paired_official"]
    p_st = data["paired_strict_final"]

    plt.rcParams.update({
        "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "SimHei"],
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "figure.dpi": 180,
    })

    # Figure 1: Main Accuracy & Evidence-Use Comparison
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))

    # Panel A: Official vs Strict Final Answer Accuracy
    metrics = ["Official Score\n(ACL 2025)", "Strict Final Answer\n(No Tool Shortcut)"]
    b_vals = [100 * b["official_rate"], 100 * b["strict_final_rate"]]
    e_vals = [100 * e["official_rate"], 100 * e["strict_final_rate"]]
    x = np.arange(len(metrics))
    w = 0.34
    bars_b = axes[0].bar(x - w / 2, b_vals, w, label="Baseline (Free)", color="#64748b", edgecolor="#334155")
    bars_e = axes[0].bar(x + w / 2, e_vals, w, label="Baseline + EGAB", color="#2563eb", edgecolor="#1e3a8a")
    for bar, cnt, tot in zip(bars_b, [b["official_correct"], b["strict_final_correct"]], [b["n"], b["n"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.2, f"{bar.get_height():.1f}%\n({cnt}/{tot})", ha="center", va="bottom", fontsize=8.5, color="#334155")
    for bar, cnt, tot in zip(bars_e, [e["official_correct"], e["strict_final_correct"]], [e["n"], e["n"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.2, f"{bar.get_height():.1f}%\n({cnt}/{tot})", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1e3a8a")
    axes[0].set_ylim(0, max(max(e_vals) + 12, 30))
    axes[0].set_xticks(x)
    axes[0].set_xticklabels(metrics, fontsize=9)
    axes[0].set_ylabel("Accuracy (%)", fontsize=9.5)
    axes[0].set_title(f"A. Task Success (N = {data['n_paired']})\nMcNemar p = {p_off['mcnemar_exact_p']:.2e}", fontsize=10, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[0].grid(axis="y", linestyle="--", alpha=0.35)
    axes[0].spines["top"].set_visible(False)
    axes[0].spines["right"].set_visible(False)

    # Panel B: Paired Query Transitions (Wins vs Losses)
    cats = ["EGAB Wins\n(Fail -> Pass)", "EGAB Losses\n(Pass -> Fail)", "Both Pass", "Both Fail"]
    off_cnts = [p_off["wins"], p_off["losses"], p_off["both_pass"], p_off["both_fail"]]
    st_cnts = [p_st["wins"], p_st["losses"], p_st["both_pass"], p_st["both_fail"]]
    # Plot Wins vs Losses zoomed + text summary
    wl_x = np.arange(2)
    b1 = axes[1].bar(wl_x - w / 2, [p_off["wins"], p_off["losses"]], w, label="Official Metric", color=["#16a34a", "#dc2626"])
    b2 = axes[1].bar(wl_x + w / 2, [p_st["wins"], p_st["losses"]], w, label="Strict Final", color=["#86efac", "#fca5a5"], edgecolor=["#15803d", "#b91c1c"])
    for bar in list(b1) + list(b2):
        axes[1].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.8, f"{int(bar.get_height())}", ha="center", va="bottom", fontsize=9, fontweight="bold")
    axes[1].set_ylim(0, max(p_off["wins"], p_st["wins"], p_off["losses"], p_st["losses"]) * 1.28 + 3)
    axes[1].set_xticks(wl_x)
    axes[1].set_xticklabels(["EGAB Gains\n(+ Net Wins)", "Regressions\n(- Losses)"], fontsize=9)
    axes[1].set_ylabel("Number of Queries", fontsize=9.5)
    axes[1].set_title("B. Paired Outcome Changes\n(Same Query, Same Seed)", fontsize=10, fontweight="bold")
    axes[1].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[1].grid(axis="y", linestyle="--", alpha=0.35)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)

    # Panel C: Process Metrics (Tool Use & Verifiable Evidence Grounding)
    proc_labels = ["Distinct Tools\n/ Query", "Verified Hops\nReusing Evidence", "Mean Tool\nCalls / Query"]
    b_proc = [b["mean_distinct_tools"], b["matched_prev_value_calls"] / b["n"], b["mean_tool_calls"]]
    e_proc = [e["mean_distinct_tools"], e["matched_prev_value_calls"] / e["n"], e["mean_tool_calls"]]
    px = np.arange(len(proc_labels))
    pb1 = axes[2].bar(px - w / 2, b_proc, w, label="Baseline (Free)", color="#64748b")
    pb2 = axes[2].bar(px + w / 2, e_proc, w, label="Baseline + EGAB", color="#2563eb")
    for bar in list(pb1) + list(pb2):
        axes[2].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.12, f"{bar.get_height():.2f}", ha="center", va="bottom", fontsize=8.5)
    axes[2].set_ylim(0, max(max(b_proc), max(e_proc)) * 1.22 + 0.5)
    axes[2].set_xticks(px)
    axes[2].set_xticklabels(proc_labels, fontsize=8.8)
    axes[2].set_ylabel("Mean Count per Query", fontsize=9.5)
    axes[2].set_title("C. Multi-Hop Evidence Behavior\n(Same Turn Budget = 9)", fontsize=10, fontweight="bold")
    axes[2].legend(frameon=False, fontsize=8.5, loc="upper left")
    axes[2].grid(axis="y", linestyle="--", alpha=0.35)
    axes[2].spines["top"].set_visible(False)
    axes[2].spines["right"].set_visible(False)

    fig.suptitle("ToolHop (ACL 2025) — Qwen2.5-7B-Instruct: Free Baseline vs Baseline + EGAB", fontsize=11.5, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "fig1_toolhop_main.png", bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Breakdown by Answer Type
    by_type = data.get("by_answer_type", {})
    types = [k for k in sorted(by_type) if by_type[k]["n"] >= 3]
    if types:
        fig, ax = plt.subplots(figsize=(8.2, 4.2))
        tx = np.arange(len(types))
        b_rates = [100 * by_type[t]["baseline_official"] / by_type[t]["n"] for t in types]
        e_rates = [100 * by_type[t]["egab_official"] / by_type[t]["n"] for t in types]
        tb1 = ax.bar(tx - w / 2, b_rates, w, label="Baseline (Free)", color="#64748b")
        tb2 = ax.bar(tx + w / 2, e_rates, w, label="Baseline + EGAB", color="#2563eb")
        for bar, t in zip(tb1, types):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%", ha="center", va="bottom", fontsize=8.5)
        for bar, t in zip(tb2, types):
            ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1e3a8a")
        ax.set_ylim(0, max(max(b_rates), max(e_rates)) + 14)
        ax.set_xticks(tx)
        ax.set_xticklabels([f"{t}\n(n={by_type[t]['n']})" for t in types], fontsize=9)
        ax.set_ylabel("Official Accuracy (%)", fontsize=9.5)
        ax.set_title("ToolHop Breakdown by Answer Type (Baseline vs Baseline + EGAB)", fontsize=10.5, fontweight="bold")
        ax.legend(frameon=False, fontsize=9)
        ax.grid(axis="y", linestyle="--", alpha=0.35)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        fig.tight_layout()
        fig.savefig(out_dir / "fig2_toolhop_by_type.png", bbox_inches="tight")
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
