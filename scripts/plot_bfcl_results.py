"""Generate clean publication figures for BFCL v4 Multi-Turn Baseline vs Baseline+EGAB."""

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
    by_cat = data["by_category"]

    plt.rcParams.update({
        "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "SimHei"],
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "figure.dpi": 180,
    })

    # Figure 1: Main Overall Accuracy, Paired Wins vs Losses, and Execution Hygiene
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4))
    w = 0.34

    # Panel A: Overall Pass Rate
    x = np.arange(1)
    bar_b = axes[0].bar(x - w / 2, [100 * b["rate"]], w, label="Baseline", color="#64748b", edgecolor="#334155")
    bar_e = axes[0].bar(x + w / 2, [100 * e["rate"]], w, label="Baseline + EGAB", color="#2563eb", edgecolor="#1e3a8a")
    for bar, cnt in zip(bar_b, [b["valid"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{b['n']})", ha="center", va="bottom", fontsize=9, color="#334155")
    for bar, cnt in zip(bar_e, [e["valid"]]):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"{bar.get_height():.1f}%\n({cnt}/{e['n']})", ha="center", va="bottom", fontsize=9, fontweight="bold", color="#1e3a8a")
    axes[0].set_ylim(0, max(100 * e["rate"], 100 * b["rate"]) + 20)
    axes[0].set_xticks([0])
    axes[0].set_xticklabels([f"All BFCL Multi-Turn\n(N = {p['n_paired']})"], fontsize=9.5)
    axes[0].set_ylabel("Task Pass Rate (%)", fontsize=9.5)
    axes[0].set_title(f"A. Overall Pass Rate\nMcNemar exact p = {p['mcnemar_exact_p']:.2e}", fontsize=10, fontweight="bold")
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper left")
    axes[0].grid(axis="y", linestyle="--", alpha=0.35)
    axes[0].spines["top"].set_visible(False)
    axes[0].spines["right"].set_visible(False)

    # Panel B: Paired Outcome Changes
    wl_x = np.arange(2)
    bars_wl = axes[1].bar(wl_x, [p["wins"], p["losses"]], 0.48, color=["#16a34a", "#dc2626"], edgecolor=["#14532d", "#7f1d1d"])
    for bar in bars_wl:
        axes[1].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.5, f"{int(bar.get_height())}", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    axes[1].set_ylim(0, max(p["wins"], p["losses"], 1) * 1.25 + 3)
    axes[1].set_xticks(wl_x)
    axes[1].set_xticklabels(["EGAB Gains\n(Fail -> Pass)", "Regressions\n(Pass -> Fail)"], fontsize=9)
    axes[1].set_ylabel("Number of Tasks", fontsize=9.5)
    net_d = p["wins"] - p["losses"]
    axes[1].set_title(f"B. Paired Changes (Net {net_d:+d})\nBoth Pass={p['both_pass']} | Both Fail={p['both_fail']}", fontsize=10, fontweight="bold")
    axes[1].grid(axis="y", linestyle="--", alpha=0.35)
    axes[1].spines["top"].set_visible(False)
    axes[1].spines["right"].set_visible(False)

    # Panel C: Process Metrics
    proc_labels = ["Tool Calls\n/ Task", "Tool Errors\n/ Task", "Force-Quit\nRate (%)"]
    b_proc = [b["mean_tool_calls"], b["mean_tool_errors"], 100 * b["force_quits"] / b["n"]]
    e_proc = [e["mean_tool_calls"], e["mean_tool_errors"], 100 * e["force_quits"] / e["n"]]
    px = np.arange(len(proc_labels))
    pb1 = axes[2].bar(px - w / 2, b_proc, w, label="Baseline", color="#64748b")
    pb2 = axes[2].bar(px + w / 2, e_proc, w, label="Baseline + EGAB", color="#2563eb")
    for bar in list(pb1) + list(pb2):
        axes[2].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.25, f"{bar.get_height():.2f}", ha="center", va="bottom", fontsize=8.3)
    axes[2].set_ylim(0, max(max(b_proc), max(e_proc)) * 1.25 + 1.5)
    axes[2].set_xticks(px)
    axes[2].set_xticklabels(proc_labels, fontsize=9)
    axes[2].set_ylabel("Mean Value", fontsize=9.5)
    axes[2].set_title("C. Execution Process Metrics\n(Identical 20-Step Turn Limit)", fontsize=10, fontweight="bold")
    axes[2].legend(frameon=False, fontsize=8.5, loc="upper right")
    axes[2].grid(axis="y", linestyle="--", alpha=0.35)
    axes[2].spines["top"].set_visible(False)
    axes[2].spines["right"].set_visible(False)

    meta_path = analysis_json.parent / "summary.json"
    model_lbl = "Qwen2.5-7B-Instruct"
    if meta_path.exists():
        try:
            m = json.loads(meta_path.read_text(encoding="utf-8")).get("meta", {}).get("model")
            if m:
                model_lbl = str(m)
        except Exception:
            pass
    fig.suptitle(f"BFCL v4 Multi-Turn (N={p['n_paired']}) — {model_lbl}: Baseline vs Baseline + EGAB", fontsize=11.5, fontweight="bold", y=1.02)
    fig.tight_layout()
    fig.savefig(out_dir / "fig1_bfcl_main.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # Figure 2: Breakdown by Official BFCL v4 Multi-Turn Category
    cat_order = ["multi_turn_base", "multi_turn_miss_func", "multi_turn_miss_param", "multi_turn_long_context"]
    cat_names = [c.replace("multi_turn_", "") for c in cat_order if c in by_cat]
    present = [c for c in cat_order if c in by_cat]
    b_rates = [100 * by_cat[c]["baseline_rate"] for c in present]
    e_rates = [100 * by_cat[c]["egab_rate"] for c in present]

    fig, ax = plt.subplots(figsize=(9.0, 4.3))
    cx = np.arange(len(present))
    cb = ax.bar(cx - w / 2, b_rates, w, label="Baseline", color="#64748b", edgecolor="#334155")
    ce = ax.bar(cx + w / 2, e_rates, w, label="Baseline + EGAB", color="#2563eb", edgecolor="#1e3a8a")
    for bar, c in zip(cb, present):
        info = by_cat[c]
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.9, f"{bar.get_height():.1f}%\n({info['baseline_valid']}/{info['n']})", ha="center", va="bottom", fontsize=8.5, color="#334155")
    for bar, c in zip(ce, present):
        info = by_cat[c]
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.9, f"{bar.get_height():.1f}%\n({info['egab_valid']}/{info['n']})", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1e3a8a")
    ax.set_ylim(0, max(max(b_rates), max(e_rates)) + 18)
    ax.set_xticks(cx)
    ax.set_xticklabels([f"{n}\n(n={by_cat[c]['n']})" for n, c in zip(cat_names, present)], fontsize=9.5)
    ax.set_ylabel("Pass Rate (%)", fontsize=9.5)
    ax.set_title("BFCL v4 Multi-Turn Breakdown by Challenge Category", fontsize=11, fontweight="bold", pad=18)
    ax.legend(frameon=False, fontsize=9, loc="upper center", bbox_to_anchor=(0.5, 1.05), ncol=2)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_dir / "fig2_bfcl_by_category.png", dpi=180, bbox_inches="tight")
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
