#!/usr/bin/env python3
"""Render the evidence tables and cost curves for the review allocation draft."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


DATASETS = {
    "bird_plain": "BIRD Dev, plain",
    "bird_lookup": "BIRD Dev, lookup",
    "spider_plain": "Spider Test, plain",
    "spider_lookup": "Spider Test, lookup",
    "spider_dev_qwen": "Spider Dev, Qwen / Qwen",
    "spider_dev_cross": "Spider Dev, Qwen / Gemma",
    "spider_dev_gemma": "Spider Dev, Gemma / Gemma",
}
POLICIES = {
    "uniform": "Uniform",
    "sql_length": "SQL length",
    "ecc": "ECC trigger",
    "empty_zero": "Empty or zero",
    "degenerate_receipt": "Empty, zero, or NULL",
    "draft_error": "Draft error",
    "draft_error_no_receipt": "Draft error, no receipt",
    "signed_gain": "Signed gain",
    "signed_gain_no_receipt": "Signed gain, no receipt",
    "draft_error_oracle": "Draft error oracle",
    "fix_oracle": "Fix oracle",
}
STYLES = {
    "uniform": ("#737780", "--", "o"),
    "ecc": ("#7959a4", ":", "s"),
    "empty_zero": ("#c45524", "--", "^"),
    "degenerate_receipt": ("#087f79", "-", "D"),
    "draft_error": ("#3f73b4", "-.", "v"),
    "signed_gain": ("#202b63", "-", "P"),
}


def rows(datasets, endpoint):
    output = [
        ["Questions", *(f"{s['n']:,}" for s in datasets.values())],
        ["Draft correct", *(f"{s['never']['correct']:,.0f}" for s in datasets.values())],
        ["Review-all correct", *(f"{s['always']['correct']:,.0f}" for s in datasets.values())],
        ["Extra call cap" if endpoint == "matched_calls" else "Review-start quota",
         *(f"{s[endpoint]['budget']:,}" for s in datasets.values())],
        [],
    ]
    for name, label in POLICIES.items():
        values = [s[endpoint]["policies"].get(name) for s in datasets.values()]
        output.append([label, *(f"{v['net']:.1f}" if v else "--" for v in values)])
    return output


def tabular(columns, header, body):
    format_row = lambda fields: " & ".join(fields) + r" \\" if fields else r"\midrule"
    lines = [r"\begin{tabular}{@{}" + columns + "@{}}", r"\toprule", *header, r"\midrule"]
    return "\n".join(lines + [format_row(row) for row in body] + [r"\bottomrule", r"\end{tabular}", ""])


def tex_policy_table(datasets, endpoint):
    dev = [label for name, label in (
        ("spider_dev_qwen", "Q/Q"), ("spider_dev_cross", "Q/G"), ("spider_dev_gemma", "G/G"),
    ) if name in datasets]
    extra = (rf" & \multicolumn{{{len(dev)}}}{{c}}{{Spider Dev}}" if dev else "")
    header = [
        r" & \multicolumn{2}{c}{BIRD Dev (Gemma)} & \multicolumn{2}{c}{Spider Test (Gemma)}" + extra + r" \\",
        " & ".join(["Policy", "Plain", "Lookup", "Plain", "Lookup", *dev]) + r" \\",
    ]
    body = rows(datasets, endpoint)
    if endpoint == "matched_starts":
        body += [[], ["Extra model calls", *("" for _ in datasets)]]
        for policy in ("uniform", "empty_zero", "degenerate_receipt", "draft_error", "signed_gain"):
            costs = [row[endpoint]["policies"][policy]["model_calls"] for row in datasets.values()]
            body.append([POLICIES[policy], *(f"{cost:,.1f}" for cost in costs)])
    return tabular("l" + "r" * len(datasets), header, body).replace("or NULL", r"or \texttt{NULL}")


def tex_cost_table(datasets):
    body = []
    for name, row in datasets.items():
        line = [DATASETS[name]]
        for policy in ("degenerate_only", "always"):
            cost = row[policy]
            line += [f"{cost['fixes']:.0f} / {cost['regressions']:.0f}",
                     f"{cost['model_calls']:,.0f}", f"{cost['total_tokens']/1e6:.2f}"]
        body.append(line)
        flagged = row["degenerate_only"]["starts"]
        wrong = sum(row["strata"].get(label, {}).get("wrong_drafts", 0)
                    for label in ("empty", "zero", "null"))
        line.insert(1, f"{wrong} / {flagged:.0f}")
    return tabular("lrrrrrrr", [
        r" & \multicolumn{4}{c}{Review only flagged drafts} & \multicolumn{3}{c}{Review all} \\",
        r"\cmidrule(lr){2-5}\cmidrule(l){6-8}",
        r"Condition & Wrong / flagged & Fixes / breaks & Calls & Tokens (M) & Fixes / breaks & Calls & Tokens (M) \\",
    ], body)


def plot(datasets, out):
    # The separate Spider Dev comparison table shows all three model combinations.
    keys = ("bird_plain", "bird_lookup", "spider_plain", "spider_lookup")
    plt.rcParams.update({"pdf.fonttype": 42, "font.family": "DejaVu Sans"})
    fig = plt.figure(figsize=(8.6, 4.9), layout="constrained")
    grid = fig.add_gridspec(3, 2, height_ratios=[1, 1, 0.35])
    axes = [fig.add_subplot(grid[i, j]) for i in range(2) for j in range(2)]
    legend = {}
    for ax, name in zip(axes, keys, strict=True):
        row = datasets[name]
        n = row["n"]
        for policy, (color, style, marker) in STYLES.items():
            points = [cap["policies"][policy] for cap in row["frontier"] if policy in cap["policies"]]
            if not points:
                continue
            line, = ax.plot([point["total_tokens"] / n for point in points],
                            [100 * point["net"] / n for point in points], c=color, ls=style, linewidth=1.7)
            legend.setdefault(POLICIES[policy], line)
            main = row["matched_calls"]["policies"][policy]
            ax.scatter(main["total_tokens"] / n, 100 * main["net"] / n, marker=marker, s=22, c=color, zorder=4)
        for label, key, marker, color in (
            ("Review all", "always", "*", "#242831"),
            ("Review only flagged drafts", "degenerate_only", "X", "#087f79"),
        ):
            point = row[key]
            artist = ax.scatter(point["total_tokens"] / n, 100 * point["net"] / n,
                                marker=marker, s=52, c=color, zorder=5, linewidths=0.5, edgecolors="white")
            legend.setdefault(label, artist)
        ax.set_title(DATASETS[name], fontsize=11.5, loc="left")
        ax.grid(axis="y", color="#e1e6eb", linewidth=0.6)
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=9)
    legend_panel = fig.add_subplot(grid[2, :])
    legend_panel.axis("off")
    legend_panel.text(0.5, 0.85, "Additional model tokens per question", ha="center", fontsize=11)
    legend_panel.legend(list(legend.values()), list(legend), loc="lower center", frameon=False,
                        fontsize=8.5, ncols=4)
    fig.supylabel("Net execution accuracy (percentage points)", fontsize=11)
    fig.savefig(out, metadata={"CreationDate": None})
    plt.close(fig)


def macros(report):
    cases = report["datasets"]
    bird, spider = (cases[name]["matched_calls"] for name in ("bird_plain", "spider_plain"))

    def net(table, policy):
        return table["policies"][policy]["net"]

    def paired(table, control):
        return table["paired"][f"degenerate_receipt_vs_{control}"]

    def ci(compare):
        return r"\([%.2f, %.2f]\)" % tuple(compare["db_bootstrap_95_pct"])

    bird_ecc = paired(bird, "ecc")
    commands = {
        "PrimaryBirdUniform": f"{paired(bird, 'uniform')['delta_pp']:.2f}",
        "PrimarySpiderUniform": f"{paired(spider, 'uniform')['delta_pp']:.2f}",
        "PrimaryBirdECC": f"{bird_ecc['delta_pp']:.2f}",
        "BirdECCCI": ci(bird_ecc),
        "BirdECCP": f"{bird_ecc['exact_db_signflip_p']:.4f}",
        "BirdNullDelta": f"{paired(bird, 'empty_zero')['delta_pp']:.2f}",
        "BirdGateNet": f"{net(bird, 'degenerate_receipt'):.1f}",
        "BirdUniformNet": f"{net(bird, 'uniform'):.1f}",
        "BirdECCNet": f"{net(bird, 'ecc'):.1f}",
        "SpiderGateNet": f"{net(spider, 'degenerate_receipt'):.1f}",
        "SpiderUniformNet": f"{net(spider, 'uniform'):.1f}",
        "SpiderLookupNet": f"{net(cases['spider_lookup']['matched_calls'], 'degenerate_receipt'):.1f}",
        "SpiderFixOverlap": str(report["prompt_comparison"]["spider"]["repaired_by_plain_review_and_already_correct_with_lookup"]),
        **dict.fromkeys(("FreshAbstract", "FreshIntro", "FreshSetup", "FreshTraining", "FreshResults",
                         "FreshLimitations", "CrossResults", "BassSection", "BassAppendix"), ""),
    }
    if fresh := cases.get("spider_dev_qwen"):
        cap = fresh["matched_calls"]
        compare = paired(cap, "uniform")
        sign = compare["delta_pp"]
        commands.update(
            FreshIntro="We also run a new paired evaluation on the complete Spider development split with "
                       "Qwen3.5-27B using the same review instruction.",
            FreshSetup="The transfer run uses all 1,034 Spider Dev questions on the 20 original databases "
                       "with Qwen3.5-27B and plain prompts.",
            FreshTraining="For the new Qwen rollout, we fix the receipt rule, generation and review prompts, "
                          "and the call budget before grading the proposals.",
            FreshAbstract="The rule yields no reliable improvement on a new Qwen3.5-27B rollout "
                          "over the complete Spider Dev split.",
            FreshResults=r"\paragraph{Transfer on Spider Dev.} "
                         f"On the new Qwen3.5-27B rollout, the rule gains {net(cap, 'degenerate_receipt'):.1f} "
                         f"correct answers at the {cap['budget']} call limit. Uniform selection gains "
                         f"{net(cap, 'uniform'):.1f} ({sign:+.2f} points, 95\\% database bootstrap interval "
                         f"{ci(compare)}). Reviewing every eligible proposal repairs {fresh['always']['fixes']:.0f} "
                         f"drafts and breaks {fresh['always']['regressions']:.0f}.",
            FreshLimitations="The Spider Dev transfer check uses a frozen receipt rule. Comparisons "
                             "motivated by its outcome are follow-up experiments.",
        )
    if cross := cases.get("spider_dev_cross"):
        qwen = cases["spider_dev_qwen"]
        picked = cross["degenerate_only"]
        flagged_wrong = sum(cross["strata"].get(label, {}).get("wrong_drafts", 0)
                            for label in ("empty", "zero", "null"))
        commands.update(
            FreshSetup=commands["FreshSetup"] + " We also replay exactly those drafts with Gemma as "
                       "reviewer, preserving the query cache and draft costs.",
            FreshAbstract="On the complete Spider Dev split, uniform allocation performs at least as well "
                          "as the receipt rule on Qwen3.5-27B drafts with either a Qwen or a Gemma reviewer.",
            CrossResults=(f"Replacing the reviewer with Gemma on the same Qwen drafts raises review-all "
                          f"correctness from {qwen['always']['correct']:.0f} to {cross['always']['correct']:.0f}. "
                          f"Gemma makes {cross['always']['fixes']:.0f} repairs and "
                          f"{cross['always']['regressions']:.0f} regressions, with "
                          f"{cross['always']['model_calls']:,.0f} calls. Among the {picked['starts']:.0f} flagged "
                          f"drafts only {flagged_wrong} are wrong initially. Gemma fixes "
                          f"{picked['fixes']:.0f} and breaks {picked['regressions']:.0f}. "
                          "The better reviewer recovers errors outside the flagged group."),
        )
    if gemma := cases.get("spider_dev_gemma"):
        picked = gemma["degenerate_only"]
        flagged_wrong = sum(gemma["strata"].get(label, {}).get("wrong_drafts", 0)
                            for label in ("empty", "zero", "null"))
        cap = gemma["matched_calls"]
        interval = ci(paired(cap, "uniform"))
        commands["FreshSetup"] += (" A separate rollout uses Gemma for both stages on the same Dev split "
                                   "under the same instructions and caps.")
        commands["CrossResults"] += (
            f" With Gemma also generating the drafts on this split, {flagged_wrong} of "
            f"{picked['starts']:.0f} flagged proposals are initially wrong. The same reviewer fixes "
            f"{picked['fixes']:.0f} and breaks {picked['regressions']:.0f} in this group. "
            f"At {cap['budget']} calls its receipt priority gains {net(cap, 'degenerate_receipt'):.1f} "
            f"answers and uniform order gains {net(cap, 'uniform'):.1f} "
            f"(95\\% database bootstrap interval {interval} points for the difference)."
        )
    if rubric := report.get("rubric"):
        row = cases["bird_plain"]
        cost = rubric["cost"]
        fixed = bird["policies"]["rubric"]
        calls = cost["model_calls"] + fixed["model_calls"]
        tokens = cost["total_tokens"] + fixed["total_tokens"]
        starts = row["matched_starts"]["policies"]["rubric"]
        limited = bird["policies"]["limited_rubric"]
        judge_calls = row["limited_rubric_judge_cost"]["model_calls"]
        commands.update(
            BassSection=r"\paragraph{Semantic rubric as a ranking baseline.} "
                        r"We adapt the five-criterion verifier from \citet{zheng-etal-2026-bass} "
                        "to score each eligible BIRD draft. Lower scores go to the same reviewer first. "
                        f"At {bird['budget']} review calls, the rubric gains {fixed['net']:.1f} net answers "
                        f"and the receipt rule gains {net(bird, 'degenerate_receipt'):.1f}. "
                        f"Scoring adds {cost['model_calls']:,} calls, bringing the post-draft total to "
                        f"{calls:,.0f} calls and {tokens/1e6:.2f} million tokens. "
                        f"Reviewing every eligible draft takes {row['always']['model_calls']:,.0f} calls and "
                        f"{row['always']['total_tokens']/1e6:.2f} million tokens. "
                        f"The rubric gives a perfect score to {rubric['score_histogram']['1.0']:,} "
                        f"of {cost['model_calls']:,} drafts. Scoring a sample of flagged drafts and "
                        f"charging its {judge_calls:.0f} scoring calls to the same total cap yields "
                        f"{limited['net']:.1f} net answers.",
            BassAppendix=r"\section{Semantic Rubric Baseline} "
                         "We give the same Gemma model the question, supplied evidence, schema, column "
                         "descriptions, and one executable SQL draft. It scores schema grounding, intent, "
                         "predicates, aggregation and sorting, and joins and composition on a 0--2 scale. "
                         "We prioritize lower totals and order tied scores uniformly. Cost includes "
                         "every scoring call. "
                         f"At the review-start quota the rubric gains {starts['net']:.1f} answers, using "
                         f"{starts['model_calls']:,.1f} review calls plus {cost['model_calls']:,} scoring calls. "
                         "The budgeted variant scores a uniform sample of flagged drafts in each database, "
                         "capped at one quarter of the database's call allowance. It prioritizes measured "
                         "low scores among flagged drafts. Review spends the calls left after scoring. "
                         "Unscored drafts use receipt-based priority.",
        )
    return "\n".join(r"\newcommand{\%s}{%s}" % (name, value) for name, value in commands.items()) + "\n"


def markdown(payload):
    datasets = payload["datasets"]
    lines = [
        "# Budgeted review on full BIRD and Spider splits", "",
        "Each policy shares the first executable SQL and the independent reviewer. The policy rows "
        "give net gains in correct answers at one extra model call per four eligible drafts. "
        "The budget is apportioned by database and ties average 512 seeded orders.", "",
        "| Policy | " + " | ".join(DATASETS[name] for name in datasets) + " |",
        "| --- |" + " ---: |" * len(datasets),
    ]
    lines += ["| " + " | ".join(row) + " |" for row in rows(datasets, "matched_calls") if row]
    lines += [
        "", "## Reviewing only the flagged receipts", "",
        "| Condition | Flagged drafts | Wrong among flagged | Fixes | Regressions | Additional calls | Additional tokens |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name, row in datasets.items():
        selected = row["degenerate_only"]
        wrong = sum(row["strata"].get(label, {}).get("wrong_drafts", 0)
                    for label in ("empty", "zero", "null"))
        values = [selected["starts"], wrong, *(selected[key] for key in (
            "fixes", "regressions", "model_calls", "total_tokens"))]
        lines.append("| " + DATASETS[name] + " | " + " | ".join(f"{v:,.0f}" for v in values) + " |")
    if rubric := payload.get("rubric"):
        score = datasets["bird_plain"]["matched_calls"]["policies"]["rubric"]
        limited = datasets["bird_plain"]["matched_calls"]["policies"]["limited_rubric"]
        cost = rubric["cost"]
        lines += ["", "## Semantic rubric", "",
                  f"The BASS rubric adaptation gains {score['net']:.2f} correct answers at "
                  f"{score['model_calls']:,.0f} review calls. The scoring pass consumes "
                  f"{cost['model_calls']:,} calls and {cost['total_tokens']:,} tokens, for a combined "
                  f"post-draft cost of {score['total_tokens'] + cost['total_tokens']:,.0f} tokens. "
                  f"Scoring a bounded subset of flagged drafts inside the same total cap gains "
                  f"{limited['net']:.2f} correct answers."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=True)
    datasets = report["datasets"]
    files = {
        "results.tex": macros(report),
        "main-table.tex": tex_policy_table(datasets, "matched_calls"),
        "starts-table.tex": tex_policy_table(datasets, "matched_starts"),
        "cost-table.tex": tex_cost_table(datasets),
        "results.md": markdown(report),
    }
    for name, content in files.items():
        (args.out / name).write_text(content, encoding="utf-8")
    plot(datasets, args.out / "frontier.pdf")


if __name__ == "__main__":
    main()
