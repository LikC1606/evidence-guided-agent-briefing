#!/usr/bin/env python3
"""Export paper figures from completed Stage-4 aggregate tables."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
LABELS = ("No material", "Matched material", "Wrong-library material",
          "Feedback", "Matched + feedback", "Wrong-library + feedback")
COLORS = ("#353535", "#26734d", "#b0413e", "#60717d", "#238eaa", "#c68532")
MODELS = ("deepseek", "glm-flash")
TITLES = ("DeepSeek", "GLM-Flash")


def table(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def save(fig, folder, name):
    fig.savefig(folder / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(folder / f"{name}.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=Path("paper/analysis/results"))
    args = ap.parse_args()
    summaries = table(args.results / "stage4_arm_summary.csv")
    if any(int(r["records"]) != int(r["expected"]) for r in summaries):
        raise ValueError("refuse final paper figures for unfinished experiment")
    curves = table(args.results / "stage4_budget_curves.csv")
    contrasts = table(args.results / "stage4_contrasts.csv")
    folder = args.results / "stage4_figures"
    folder.mkdir(exist_ok=True)
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 4.2), sharey=True)
    for ax, model, title in zip(axes, MODELS, TITLES):
        for arm, label, color in zip(ARMS, LABELS, COLORS):
            rows = sorted((r for r in curves if r["model"] == model and r["arm"] == arm),
                          key=lambda r: int(r["budget"]))
            xs = [int(r["budget"]) for r in rows]
            lo = [float(r["lower_rate"]) for r in rows]
            hi = [float(r["upper_rate"]) for r in rows]
            ax.plot(xs, lo, marker="o", color=color, linestyle="--" if "feedback" in arm or arm == "egab" else "-",
                    linewidth=1.7, label=label)
            if hi != lo:
                ax.fill_between(xs, lo, hi, color=color, alpha=0.12)
        ax.set(title=title, xlabel="Maximum generation rounds", xticks=[1, 2, 3], ylim=(0, 1))
        ax.yaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="y", color="#dddddd", linewidth=0.6)
    axes[0].set_ylabel("Cumulative all-tests success")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, bbox_to_anchor=(0.5, -0.08), frameon=False)
    fig.suptitle("48 tasks per model; shaded ranges bound unobserved service outcomes", fontsize=10)
    fig.tight_layout(rect=(0, 0.06, 1, 0.94))
    save(fig, folder, "stage4_budget_success")

    selected = ("matched_vs_base", "mismatched_vs_base", "matched_vs_mismatched",
                "feedback_matched_vs_feedback", "feedback_mismatched_vs_feedback", "feedback_matched_vs_mismatched")
    names = ("Matched - none", "Wrong-library - none", "Matched - wrong-library",
             "Matched + FB - FB", "Wrong-library + FB - FB", "Matched + FB - wrong-library + FB")
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), sharey=True)
    for ax, model, title in zip(axes, MODELS, TITLES):
        for budget, offset, color, label in ((1, -0.14, "#505050", "Round 1"), (3, 0.14, "#238eaa", "Round 3")):
            for index, contrast in enumerate(selected):
                row = next(r for r in contrasts if r["model"] == model and r["contrast"] == contrast and int(r["budget"]) == budget)
                if not row["paired_delta"]:
                    continue
                mean, lo, hi = [float(row[k]) for k in ("paired_delta", "bootstrap_low", "bootstrap_high")]
                ax.hlines(index + offset, lo, hi, color=color, linewidth=1.5)
                ax.plot(mean, index + offset, "o", color=color, label=label if index == 0 else None)
        ax.axvline(0, color="#999999", linewidth=0.8)
        ax.set(title=title, xlabel="Paired success-rate difference", yticks=range(len(names)), yticklabels=names,
               xlim=(-0.5, 0.5))
        ax.xaxis.set_major_formatter(PercentFormatter(1))
        ax.grid(axis="x", color="#eeeeee", linewidth=0.6)
        ax.legend(frameon=False, loc="lower right")
    axes[0].invert_yaxis()
    fig.suptitle("95% perturbation-family bootstrap intervals; exploratory contrasts", fontsize=10)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    save(fig, folder, "stage4_paired_contrasts")
    manifest_path = args.results / "stage4_analysis_manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        manifest["figure_export"] = {
            "matplotlib_version": matplotlib.__version__,
            "sha256": {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in [Path(__file__), *sorted(folder.glob("stage4_*.*"))]},
        }
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"exported PDF/PNG figures to {folder}")


if __name__ == "__main__":
    main()
