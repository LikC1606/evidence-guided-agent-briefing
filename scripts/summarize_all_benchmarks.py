"""Aggregate and plot cross-benchmark Baseline vs Baseline+EGAB results."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def exact_mcnemar_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / (2.0**n)
    return min(1.0, 2.0 * tail)


def _extract_entry(label: str, path: Path, *, toolhop_strict: bool = False) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    b = data["arms"]["baseline"]
    e = data["arms"]["baseline-egab"]
    if "paired_official" in data:
        p = data["paired_strict_final"] if toolhop_strict else data["paired_official"]
        b_ok = b["strict_final_correct"] if toolhop_strict else b["official_correct"]
        e_ok = e["strict_final_correct"] if toolhop_strict else e["official_correct"]
        b_rate = b["strict_final_rate"] if toolhop_strict else b["official_rate"]
        e_rate = e["strict_final_rate"] if toolhop_strict else e["official_rate"]
    else:
        p = data["paired"]
        b_ok = b.get("valid", b.get("correct", 0))
        e_ok = e.get("valid", e.get("correct", 0))
        b_rate = b["rate"]
        e_rate = e["rate"]
    return {
        "label": label,
        "n": p["n_paired"],
        "baseline_ok": b_ok,
        "egab_ok": e_ok,
        "baseline_rate": round(100.0 * b_rate, 2),
        "egab_rate": round(100.0 * e_rate, 2),
        "delta_pp": round(100.0 * (e_rate - b_rate), 2),
        "rel_gain_pct": round(100.0 * (e_rate - b_rate) / max(b_rate, 1e-9), 1),
        "wins": p["wins"],
        "losses": p["losses"],
        "mcnemar_p": p["mcnemar_exact_p"],
        "mean_tokens_base": b.get("mean_tokens", 0.0),
        "mean_tokens_egab": e.get("mean_tokens", 0.0),
    }


def make_summary(entries_spec: list[tuple[str, Path, bool]], out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [_extract_entry(label, path, toolhop_strict=strict) for label, path, strict in entries_spec if path.exists()]
    tot_n = sum(r["n"] for r in rows)
    tot_wins = sum(r["wins"] for r in rows)
    tot_losses = sum(r["losses"] for r in rows)
    tot_b_ok = sum(r["baseline_ok"] for r in rows)
    tot_e_ok = sum(r["egab_ok"] for r in rows)
    pooled = {
        "n_total": tot_n,
        "baseline_ok": tot_b_ok,
        "egab_ok": tot_e_ok,
        "baseline_rate_pct": round(100.0 * tot_b_ok / max(tot_n, 1), 2),
        "egab_rate_pct": round(100.0 * tot_e_ok / max(tot_n, 1), 2),
        "wins": tot_wins,
        "losses": tot_losses,
        "pooled_mcnemar_p": exact_mcnemar_p(tot_wins, tot_losses),
    }
    summary = {"benchmarks": rows, "pooled": pooled}
    (out_dir / "cross_benchmark_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if rows:
        plt.rcParams.update({
            "font.sans-serif": ["DejaVu Sans", "Noto Sans CJK SC", "SimHei"],
            "axes.edgecolor": "#cbd5e1",
            "axes.linewidth": 0.9,
            "figure.dpi": 180,
        })
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.2, 5.1), gridspec_kw={"width_ratios": [1.55, 1.0]})
        x = np.arange(len(rows))
        w = 0.36
        b_rates = [r["baseline_rate"] for r in rows]
        e_rates = [r["egab_rate"] for r in rows]
        bars_b = ax1.bar(x - w / 2, b_rates, w, label="Baseline", color="#64748b", edgecolor="#334155")
        bars_e = ax1.bar(x + w / 2, e_rates, w, label="Baseline + EGAB", color="#2563eb", edgecolor="#1e3a8a")
        for bar, r in zip(bars_b, rows):
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.7, f"{r['baseline_rate']:.1f}%\n({r['baseline_ok']}/{r['n']})", ha="center", va="bottom", fontsize=7.0, color="#334155")
        for bar, r in zip(bars_e, rows):
            delta_s = f"+{r['delta_pp']:.1f}pp" if r["delta_pp"] >= 0 else f"{r['delta_pp']:.1f}pp"
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.7, f"{r['egab_rate']:.1f}%\n({delta_s})", ha="center", va="bottom", fontsize=7.0, fontweight="bold", color="#1e3a8a")
        ax1.set_ylim(0, max(max(b_rates), max(e_rates)) + 12)
        ax1.set_xticks(x)
        ax1.set_xticklabels([f"{r['label'].replace(' ', chr(10), 1)}\n(p={r['mcnemar_p']:.1e})" for r in rows], fontsize=8.4)
        ax1.set_ylabel("Task Pass Rate (%)", fontsize=9.5)
        ax1.set_title("A. Multi-Benchmark Accuracy (Baseline vs Baseline + EGAB)", fontsize=10.2, fontweight="bold", pad=16)
        ax1.legend(frameon=False, fontsize=8.5, loc="upper left")
        ax1.grid(axis="y", linestyle="--", alpha=0.35)
        ax1.spines["top"].set_visible(False)
        ax1.spines["right"].set_visible(False)

        wins_arr = [r["wins"] for r in rows]
        losses_arr = [-r["losses"] for r in rows]
        ax2.barh(x, wins_arr, 0.48, color="#16a34a", label="EGAB Gains (Fail -> Pass)")
        ax2.barh(x, losses_arr, 0.48, color="#dc2626", label="Regressions (Pass -> Fail)")
        ax2.axvline(0, color="#334155", linewidth=0.9)
        for yi, r in zip(x, rows):
            ax2.text(r["wins"] + 2.0, yi, f"+{r['wins']}", va="center", ha="left", fontsize=8.5, fontweight="bold", color="#15803d")
            ax2.text(-r["losses"] - 2.0, yi, f"-{r['losses']}", va="center", ha="right", fontsize=8.5, fontweight="bold", color="#b91c1c")
        max_abs = max(max(wins_arr, default=5), max((r["losses"] for r in rows), default=5))
        ax2.set_xlim(-max_abs * 1.35 - 12, max_abs * 1.30 + 12)
        ax2.set_yticks(x)
        ax2.set_yticklabels([r["label"] for r in rows], fontsize=8.5)
        ax2.invert_yaxis()
        ax2.set_xlabel("Paired Outcome Transitions", fontsize=9.5)
        ax2.set_title(f"B. Paired Wins vs Losses (Total: +{tot_wins} / -{tot_losses})", fontsize=10.2, fontweight="bold", pad=22)
        ax2.legend(frameon=False, fontsize=8.2, loc="lower center", bbox_to_anchor=(0.5, 1.00), ncol=2)
        ax2.grid(axis="x", linestyle="--", alpha=0.35)
        ax2.spines["top"].set_visible(False)
        ax2.spines["right"].set_visible(False)

        fig.suptitle("EGAB Across Independent Third-Party Benchmarks", fontsize=11.8, fontweight="bold", y=1.03)
        fig.tight_layout()
        fig.savefig(out_dir / "fig_cross_benchmark_summary.png", dpi=180, bbox_inches="tight")
        plt.close(fig)
    return summary


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--item", action="append", nargs=3, metavar=("LABEL", "JSON_PATH", "MODE"), required=True,
                    help="MODE is 'default' or 'toolhop_strict'")
    args = ap.parse_args()
    specs = [(lbl, Path(p), m == "toolhop_strict") for lbl, p, m in args.item]
    res = make_summary(specs, args.out_dir)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
