#!/usr/bin/env python3
"""Reproducible non-confirmatory analyses for the prior-material paper.

The script has three deliberately separate outputs:
1. literature coding counts;
2. re-analysis of the frozen EGAB round-2 aggregate;
3. a transparent synthetic sensitivity simulation.

The simulation is a mechanism sanity check, not a system evaluation. Its
assumptions are emitted with the results so its claims cannot be confused with
benchmark evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def write_csv(path: Path, rows: list[dict[str, object]], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def wilson_interval(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if total == 0:
        return float("nan"), float("nan")
    p = successes / total
    denominator = 1.0 + z * z / total
    centre = (p + z * z / (2.0 * total)) / denominator
    radius = z * math.sqrt((p * (1.0 - p) / total) + (z * z / (4.0 * total * total))) / denominator
    return centre - radius, centre + radius


def exact_sign_pvalue(wins: int, losses: int) -> float:
    non_ties = wins + losses
    if non_ties == 0:
        return 1.0
    tail = sum(math.comb(non_ties, k) for k in range(0, min(wins, losses) + 1))
    return min(1.0, 2.0 * tail / (2 ** non_ties))


def literature_analysis(source: Path, out: Path) -> str:
    rows = read_csv(source)
    classes = Counter(row["class"] for row in rows)
    roles = Counter(row["role"] for row in rows)
    mechanisms = Counter(row["mechanism"] for row in rows)
    failures = Counter(row["failure"] for row in rows)
    lines = [
        "# Literature Coding Analysis",
        "",
        f"Coded sources: **{len(rows)}**.",
        "",
        "## Evidence class",
        "",
        "| class | count |",
        "|---|---:|",
    ]
    lines.extend(f"| {key} | {value} |" for key, value in sorted(classes.items()))
    lines.extend(["", "## Prior role", "", "| role | count |", "|---|---:|"])
    lines.extend(f"| {key} | {value} |" for key, value in sorted(roles.items()))
    lines.extend(["", "## Mechanism coverage", "", "| mechanism | count |", "|---|---:|"])
    lines.extend(f"| {key} | {value} |" for key, value in sorted(mechanisms.items()))
    lines.extend(["", "## Failure coverage", "", "| failure | count |", "|---|---:|"])
    lines.extend(f"| {key} | {value} |" for key, value in sorted(failures.items()))
    lines.extend([
        "",
        "## Reading",
        "",
        "The coding is a structured synthesis, not a meta-analysis of effect sizes.",
        "Direct Agent papers concentrate on retrieval, action, feedback, context,",
        "and verification. Adjacent human papers disproportionately expose reliance",
        "and verification risks. The asymmetry supports treating anchoring and",
        "verification burden as explicit hypotheses rather than assuming that all",
        "prior mechanisms have equal evidence strength.",
    ])
    return "\n".join(lines) + "\n"


def benchmark_analysis(source: Path, out: Path) -> str:
    data = json.loads(source.read_text(encoding="utf-8"))
    summary = data["ds1000"]["summary"]
    base = summary["base"]
    rows: list[dict[str, object]] = []
    for arm, values in summary.items():
        rows.append({
            "benchmark": "DS-1000",
            "arm": arm,
            "n": values["n"],
            "pass_at_1": values["pass_at_1"],
            "pass_at_budget": values["pass_at_budget"],
            "delta_pass_at_1_vs_base": round(values["pass_at_1"] - base["pass_at_1"], 6),
            "delta_pass_at_budget_vs_base": round(values["pass_at_budget"] - base["pass_at_budget"], 6),
        })
    bix = data["bixbench"]["summary"]
    for arm, values in bix.items():
        rows.append({
            "benchmark": "BixBench",
            "arm": arm,
            "n": values["n"],
            "pass_at_1": values["last_correct"],
            "pass_at_budget": values["incumbent_correct"],
            "delta_pass_at_1_vs_base": values["last_correct"] - bix["native"]["last_correct"],
            "delta_pass_at_budget_vs_base": values["incumbent_correct"] - bix["native"]["incumbent_correct"],
        })
    fields = [
        "benchmark", "arm", "n", "pass_at_1", "pass_at_budget",
        "delta_pass_at_1_vs_base", "delta_pass_at_budget_vs_base",
    ]
    write_csv(out / "benchmark_reanalysis.csv", rows, fields)

    stats_rows: list[dict[str, object]] = []
    for benchmark, arms, metric in [
        ("DS-1000", summary, "pass_at_budget"),
        ("BixBench", bix, "incumbent_correct"),
    ]:
        control = "base" if benchmark == "DS-1000" else "native"
        for arm, values in arms.items():
            successes = int(values[metric])
            total = int(values["n"])
            low, high = wilson_interval(successes, total)
            comparison = None
            if arm != control:
                comparison = data[benchmark.lower().replace("-", "")]["comparisons_vs_" + ("base" if benchmark == "DS-1000" else "native")][arm][metric]
            stats_rows.append({
                "benchmark": benchmark,
                "arm": arm,
                "endpoint": metric,
                "successes": successes,
                "n": total,
                "rate": round(successes / total, 6) if total else None,
                "wilson_low": round(low, 6) if total else None,
                "wilson_high": round(high, 6) if total else None,
                "wins_vs_control": comparison["wins"] if comparison else None,
                "losses_vs_control": comparison["losses"] if comparison else None,
                "exact_sign_p": round(exact_sign_pvalue(comparison["wins"], comparison["losses"]), 6) if comparison else None,
            })
    stats_fields = list(stats_rows[0])
    write_csv(out / "benchmark_statistics.csv", stats_rows, stats_fields)

    by_arm = {row["arm"]: row for row in rows if row["benchmark"] == "DS-1000"}
    structure_v1 = by_arm["egab"]["pass_at_budget"] - by_arm["free_text_feedback"]["pass_at_budget"]
    structure_v2 = by_arm["egab_v2"]["pass_at_budget"] - by_arm["free_text_v2"]["pass_at_budget"]
    content_v1 = by_arm["free_text_feedback"]["pass_at_budget"] - by_arm["base"]["pass_at_budget"]
    content_v2 = by_arm["free_text_v2"]["pass_at_budget"] - by_arm["base"]["pass_at_budget"]
    lines = [
        "# Existing-Result Reanalysis",
        "",
        "This analysis reads the frozen aggregate `analysis.json`; it does not rerun",
        "the Agent or alter any endpoint.",
        "",
        "| contrast | pass@budget delta |",
        "|---|---:|",
        f"| v1 content-bearing prose control vs base | {content_v1:+d} |",
        f"| v2 content-bearing prose control vs base | {content_v2:+d} |",
        f"| v1 structured EGAB vs matched prose | {structure_v1:+d} |",
        f"| v2 structured EGAB-2 vs matched prose | {structure_v2:+d} |",
        "",
        "## Boundary observations",
        "",
        f"- DS-1000 base solves {base['pass_at_budget']}/{base['n']} problems at budget; the remaining headroom is {base['n'] - base['pass_at_budget']} problems.",
        f"- BixBench native, prose, and EGAB each solve 1/8 questions at the incumbent endpoint.",
        "- SciBench is screened separately in the repository and is not included in the aggregate endpoint table because its full run was not executed.",
        "",
        "## Interpretation",
        "",
        "The reanalysis supports a content-versus-structure reading of the local",
        "results: evidence-bearing prose improves over base in DS-1000, while the",
        "matched structured controls do not show an additional budget advantage.",
        "The BixBench result is consistent with a capability-floor boundary. These",
        "are development observations, not pooled causal estimates across tasks.",
        "",
        "Wilson intervals and paired exact sign-test values are provided in",
        "`benchmark_statistics.csv`; the intervals are descriptive and the paired",
        "tests inherit the small task counts and frozen exclusions of the source.",
    ]
    return "\n".join(lines) + "\n"


def task_heterogeneity_analysis(repo: Path, out: Path) -> str:
    """Decompose frozen DS-1000 results into first-shot and recovery effects."""
    plan = repo / "plan/egab-multiframework-r2-20260929/ds1000"
    arms = [
        "base", "free_text", "free_text_feedback", "prior", "feedback",
        "egab", "egab_v2", "free_text_v2",
    ]
    excluded = {726, 885, 284, 612}
    by_arm: dict[str, dict[str, dict]] = {}
    for arm in arms:
        rows = [row for row in read_jsonl(plan / f"runs_{arm}.jsonl")
                if row.get("problem_id") not in excluded]
        by_arm[arm] = {str(row["problem_id"]): row for row in rows}
    ids = sorted(set.intersection(*(set(rows) for rows in by_arm.values())), key=int)
    libraries = sorted({by_arm["base"][qid]["library"] for qid in ids})

    summary_rows: list[dict[str, object]] = []
    for arm in arms:
        for library in ["ALL", *libraries]:
            qids = ids if library == "ALL" else [
                qid for qid in ids if by_arm["base"][qid]["library"] == library
            ]
            first = sum(bool(by_arm[arm][qid]["pass_at_1"]) for qid in qids)
            budget = sum(bool(by_arm[arm][qid]["pass_at_budget"]) for qid in qids)
            recoveries = sum(
                not by_arm[arm][qid]["pass_at_1"] and by_arm[arm][qid]["pass_at_budget"]
                for qid in qids
            )
            summary_rows.append({
                "arm": arm,
                "library": library,
                "n": len(qids),
                "pass_at_1": first,
                "pass_at_budget": budget,
                "recoveries": recoveries,
                "mean_rounds": round(
                    sum(by_arm[arm][qid]["rounds_used"] for qid in qids) / len(qids), 4
                ),
            })
    write_csv(
        out / "task_heterogeneity.csv",
        summary_rows,
        ["arm", "library", "n", "pass_at_1", "pass_at_budget", "recoveries", "mean_rounds"],
    )

    base_failures = [qid for qid in ids if not by_arm["base"][qid]["pass_at_budget"]]
    repair_rows: list[dict[str, object]] = []
    for arm in arms[1:]:
        repaired = [qid for qid in base_failures if by_arm[arm][qid]["pass_at_budget"]]
        regressed = [
            qid for qid in ids
            if by_arm["base"][qid]["pass_at_budget"] and not by_arm[arm][qid]["pass_at_budget"]
        ]
        repair_rows.append({
            "arm": arm,
            "base_failures": len(base_failures),
            "repaired": len(repaired),
            "regressed_base_successes": len(regressed),
            "repaired_ids": ",".join(repaired),
            "regressed_ids": ",".join(regressed),
        })
    write_csv(
        out / "task_headroom_repairs.csv",
        repair_rows,
        ["arm", "base_failures", "repaired", "regressed_base_successes", "repaired_ids", "regressed_ids"],
    )

    def paired(a: str, b: str, key: str) -> tuple[int, int, int]:
        wins = losses = ties = 0
        for qid in ids:
            a_value = bool(by_arm[a][qid][key])
            b_value = bool(by_arm[b][qid][key])
            if a_value and not b_value:
                wins += 1
            elif b_value and not a_value:
                losses += 1
            else:
                ties += 1
        return wins, losses, ties

    contrasts = [
        ("prose_content_vs_base", "free_text", "base"),
        ("structured_content_vs_base", "prior", "base"),
        ("prose_content_vs_feedback", "free_text_feedback", "feedback"),
        ("structured_content_vs_feedback", "egab", "feedback"),
        ("feedback_no_content", "feedback", "base"),
        ("feedback_with_prose", "free_text_feedback", "free_text"),
        ("feedback_with_structure", "egab", "prior"),
    ]
    contrast_rows: list[dict[str, object]] = []
    for name, a, b in contrasts:
        for key in ["pass_at_1", "pass_at_budget"]:
            wins, losses, ties = paired(a, b, key)
            a_successes = sum(bool(by_arm[a][qid][key]) for qid in ids)
            b_successes = sum(bool(by_arm[b][qid][key]) for qid in ids)
            contrast_rows.append({
                "contrast": name,
                "arm_a": a,
                "arm_b": b,
                "metric": key,
                "arm_a_successes": a_successes,
                "arm_b_successes": b_successes,
                "delta_successes": a_successes - b_successes,
                "wins": wins,
                "losses": losses,
                "ties": ties,
            })
    write_csv(
        out / "factorial_contrasts.csv",
        contrast_rows,
        ["contrast", "arm_a", "arm_b", "metric", "arm_a_successes", "arm_b_successes",
         "delta_successes", "wins", "losses", "ties"],
    )

    overall = {row["arm"]: row for row in summary_rows if row["library"] == "ALL"}
    base_recoveries = int(overall["base"]["recoveries"])
    lines = [
        "# Task-Level DS-1000 Decomposition",
        "",
        "This analysis reads the frozen per-problem JSONL files after the same four",
        "symmetric exclusions used by the aggregate report. It separates first-shot",
        "success from later recovery within the fixed three-round budget.",
        "",
        "## Aggregate process decomposition",
        "",
        "| arm | pass@1 | pass@budget | retry recoveries | mean rounds |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in arms:
        row = overall[arm]
        lines.append(
            f"| {arm} | {row['pass_at_1']}/{row['n']} | {row['pass_at_budget']}/{row['n']} | "
            f"{row['recoveries']} | {row['mean_rounds']:.2f} |"
        )
    lines.extend([
        "",
        f"The base arm recovers {base_recoveries} tasks after its first shot. "
        "The feedback-only arm has a lower first-shot count than base but more "
        "later recoveries, separating route selection from error correction. "
        "The structured and prose arms have similar endpoint recovery patterns, "
        "so endpoint gains cannot be attributed to rendering alone.",
        "",
        "## Library stratification",
        "",
        "| library | n | base | free_text_feedback | feedback | egab | egab_v2 | free_text_v2 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for library in libraries:
        rows = {row["arm"]: row for row in summary_rows if row["library"] == library}
        n = rows["base"]["n"]
        cells = [f"{rows[arm]['pass_at_budget']}/{n}" for arm in
                 ["base", "free_text_feedback", "feedback", "egab", "egab_v2", "free_text_v2"]]
        lines.append(f"| {library} | {n} | " + " | ".join(cells) + " |")
    base_failures_by_library = Counter(by_arm["base"][qid]["library"] for qid in base_failures)
    failure_text = ", ".join(
        f"{library} {count}" for library, count in sorted(base_failures_by_library.items())
    )
    lines.extend([
        "",
        f"Base failures at budget are concentrated in {failure_text}; seven of the "
        "eight failures are in Numpy or Pytorch. The pooled treatment movement is "
        "therefore a headroom-weighted result rather than a uniform library effect.",
        "",
        "## Base-failure repairs",
        "",
        f"The base arm fails on {len(base_failures)} retained tasks: "
        + ", ".join(f"{qid} ({by_arm['base'][qid]['library']})" for qid in base_failures) + ".",
        "",
        "| arm | repaired base failures | regressions among base successes |",
        "|---|---:|---:|",
    ])
    for row in repair_rows:
        lines.append(f"| {row['arm']} | {row['repaired']} | {row['regressed_base_successes']} |")
    lines.extend([
        "",
        "These counts identify where the aggregate headroom is located; they do not "
        "establish that a particular library caused the treatment difference. The "
        "library cells contain only 11 or 12 tasks each.",
        "",
        "## Factorial contrasts",
        "",
        "The following paired contrasts isolate content and feedback while holding "
        "the other channel fixed. Values are wins/losses/ties for arm A against "
        "arm B, followed by the aggregate success-count delta.",
        "",
        "| contrast | pass@1 W/L/T | pass@budget W/L/T | budget delta |",
        "|---|---:|---:|---:|",
    ])
    contrast_by_name = {}
    for row in contrast_rows:
        contrast_by_name.setdefault(row["contrast"], {})[row["metric"]] = row
    for name, _, _ in contrasts:
        first = contrast_by_name[name]["pass_at_1"]
        budget = contrast_by_name[name]["pass_at_budget"]
        lines.append(
            f"| {name} | {first['wins']}/{first['losses']}/{first['ties']} | "
            f"{budget['wins']}/{budget['losses']}/{budget['ties']} | "
            f"{budget['delta_successes']:+d} |"
        )
    lines.extend([
        "",
        "At budget, adding content without feedback gives +4 (prose) or +5 "
        "(structured) successes over base, while adding the same content on top "
        "of feedback gives only +1. This is consistent with feedback substituting "
        "for part of the prior's endpoint benefit; the first-shot contrasts are "
        "larger and should be analyzed as route-selection effects.",
    ])
    return "\n".join(lines) + "\n"


def prior_component_analysis(repo: Path, out: Path) -> str:
    """Describe the material changes bundled into the two EGAB brief versions."""
    v1_text = (repo / "scripts/run_ds1000_egab.py").read_text(encoding="utf-8")
    v2_text = (repo / "scripts/ds1000_protocol_v2.py").read_text(encoding="utf-8")

    def counts(text: str) -> dict[str, int]:
        lines = text.splitlines()
        return {
            "method_units": text.count("### Method Unit") - text.count('# Each unit: "### Method Unit'),
            "apply_when": sum(line.startswith("- Apply when:") for line in lines),
            "do": sum(line.startswith("- Do:") for line in lines),
            "check": sum(line.startswith("- Check:") for line in lines),
        }

    v1 = counts(v1_text)
    v2 = counts(v2_text)
    plan = repo / "plan/egab-multiframework-r2-20260929/ds1000"
    excluded = {726, 885, 284, 612}
    arms = ["egab", "egab_v2", "free_text_feedback", "free_text_v2"]
    by_arm = {}
    for arm in arms:
        rows = [row for row in read_jsonl(plan / f"runs_{arm}.jsonl")
                if row.get("problem_id") not in excluded]
        by_arm[arm] = {str(row["problem_id"]): row for row in rows}
    ids = sorted(set.intersection(*(set(rows) for rows in by_arm.values())), key=int)

    def paired(a: str, b: str, key: str) -> tuple[int, int, int, int]:
        wins = losses = ties = 0
        for qid in ids:
            a_value = bool(by_arm[a][qid][key])
            b_value = bool(by_arm[b][qid][key])
            if a_value and not b_value:
                wins += 1
            elif b_value and not a_value:
                losses += 1
            else:
                ties += 1
        a_total = sum(bool(by_arm[a][qid][key]) for qid in ids)
        b_total = sum(bool(by_arm[b][qid][key]) for qid in ids)
        return wins, losses, ties, a_total - b_total

    comparisons = [
        ("EGAB-2 vs EGAB", "egab_v2", "egab"),
        ("v2 prose vs v1 prose", "free_text_v2", "free_text_feedback"),
        ("EGAB-2 vs v2 prose", "egab_v2", "free_text_v2"),
    ]
    lines = [
        "# Prior Component Analysis",
        "",
        "This analysis compares the source brief definitions and the frozen paired",
        "DS-1000 outcomes. EGAB-2 is a bundled intervention: it adds content units",
        "and explicit routing/check scaffolding at the same time.",
        "",
        "## Brief definition counts",
        "",
        "| version | method units | Apply when | Do | Check | routing table | mandatory self-check |",
        "|---|---:|---:|---:|---:|---|---|",
        f"| v1 structured/prose source | {v1['method_units']} | {v1['apply_when']} | {v1['do']} | {v1['check']} | no | no |",
        f"| v2 structured/prose source | {v2['method_units']} | {v2['apply_when']} | {v2['do']} | {v2['check']} | yes | yes |",
        "",
        "The counts are six libraries times four units in v1 and six libraries times",
        "six units in v2. The v2 prose arm receives the same sentences flattened, so",
        "its contrast with v1 prose reflects enriched material plus any procedural",
        "effects of the added sentences, while the v2 structured-versus-prose contrast",
        "holds the enriched sentences approximately constant.",
        "",
        "## Frozen endpoint comparisons",
        "",
        "| comparison | pass@1 W/L/T; delta | pass@budget W/L/T; delta |",
        "|---|---:|---:|",
    ]
    for label, a, b in comparisons:
        first = paired(a, b, "pass_at_1")
        budget = paired(a, b, "pass_at_budget")
        lines.append(
            f"| {label} | {first[0]}/{first[1]}/{first[2]}; {first[3]:+d} | "
            f"{budget[0]}/{budget[1]}/{budget[2]}; {budget[3]:+d} |"
        )
    lines.extend([
        "",
        "The v2 prose control is two budget successes above the v1 prose control,",
        "while EGAB-2 is one success above EGAB. Within v2, the structured arm loses",
        "one budget success to its matched prose control. This pattern is compatible",
        "with a small content-enrichment effect and no additional final-score gain",
        "from the routing/check presentation, but the v2-versus-v1 comparison cannot",
        "identify content and structure separately.",
    ])
    return "\n".join(lines) + "\n"


def run_batch(rng: np.random.Generator, initial_correct: float, feedback: float,
              anchoring: float, use_prior: bool, episodes: int,
              budget: int = 5) -> tuple[float, float, float, float]:
    """Simulate a cell with vectorized episodes and return four means."""
    route_correct = rng.random(episodes) < initial_correct
    prior_route = np.full(episodes, use_prior, dtype=bool)
    finished = np.zeros(episodes, dtype=bool)
    success = np.zeros(episodes, dtype=float)
    steps = np.full(episodes, budget, dtype=float)
    harmful = np.zeros(episodes, dtype=float)
    for step in range(1, budget + 1):
        active = ~finished
        success_probability = np.where(route_correct, 0.72, 0.08)
        succeeded = active & (rng.random(episodes) < success_probability)
        success[succeeded] = 1.0
        steps[succeeded] = step
        finished |= succeeded

        failed = active & ~succeeded
        detect = failed & prior_route & (rng.random(episodes) < feedback)
        anchored = failed & prior_route & ~detect & (rng.random(episodes) < anchoring)
        reroute = failed & ~anchored & ~detect
        prior_route[detect | reroute] = False
        route_correct[detect | reroute] = rng.random(episodes)[detect | reroute] < 0.45
        harmful[failed & prior_route & ~route_correct] = 1.0
    return float(success.mean()), float(steps.mean()), float(harmful.mean()), float(success.sum())


def simulation(out: Path, seed: int = 20261002, episodes: int = 20000) -> str:
    rng = np.random.default_rng(seed)
    fits = [0.2, 0.4, 0.6, 0.8, 0.95]
    feedbacks = [0.0, 0.3, 0.6, 0.9]
    anchors = [0.0, 0.25, 0.5, 0.8]
    context_costs = [0.0, 0.15, 0.30]
    rows: list[dict[str, object]] = []
    baseline_initial = 0.45
    for fit in fits:
        for feedback in feedbacks:
            for anchoring in anchors:
                for context_cost in context_costs:
                    prior_initial = context_cost * baseline_initial + (1.0 - context_cost) * fit
                    prior_success, prior_steps, harmful_rate, prior_success_count = run_batch(
                        rng, prior_initial, feedback, anchoring, True, episodes
                    )
                    base_success, base_steps, _, base_success_count = run_batch(
                        rng, baseline_initial, feedback, 0.0, False, episodes
                    )
                    utility_prior = prior_success - 0.025 * prior_steps - 0.02 * context_cost
                    utility_base = base_success - 0.025 * base_steps
                    rows.append({
                        "fit": fit,
                        "feedback": feedback,
                        "anchoring": anchoring,
                        "context_cost": context_cost,
                        "prior_success_rate": prior_success,
                        "base_success_rate": base_success,
                        "success_delta": prior_success - base_success,
                        "utility_delta": utility_prior - utility_base,
                        "prior_mean_steps": prior_steps,
                        "base_mean_steps": base_steps,
                        "harmful_following_rate": harmful_rate,
                    })
    fields = list(rows[0])
    write_csv(out / "mechanism_simulation.csv", rows, fields)

    fixed = [row for row in rows if row["context_cost"] == 0.15 and row["anchoring"] == 0.5]
    threshold_lines = []
    for feedback in feedbacks:
        subset = [row for row in fixed if row["feedback"] == feedback and row["utility_delta"] > 0]
        threshold_lines.append(
            f"| {feedback:.2f} | " + (f"{min(row['fit'] for row in subset):.2f}" if subset else "none") + " |"
        )
    best = max(rows, key=lambda row: row["utility_delta"])
    worst = min(rows, key=lambda row: row["utility_delta"])
    lines = [
        "# Mechanism Sensitivity Simulation",
        "",
        f"Seed: `{seed}`; episodes per cell: `{episodes}`; cells: `{len(rows)}`.",
        "",
        "## Model assumptions",
        "",
        "- The task has one useful route and multiple less useful routes.",
        "- A native Agent starts with probability 0.45 of selecting the useful route.",
        "- Prior fit controls the probability of selecting the useful route initially.",
        "- Objective feedback detects a wrong prior with probability `feedback`.",
        "- `anchoring` is the probability of repeating a wrong prior route after a failed attempt.",
        "- Context cost shrinks the prior's initial advantage and adds a small utility cost.",
        "- Success probability is 0.72 on the useful route and 0.08 otherwise; budget is five actions.",
        "",
        "These assumptions are a transparent sensitivity model, not an Agent run.",
        "",
        "## Minimum prior fit for positive utility",
        "",
        "The table fixes context cost at 0.15 and anchoring at 0.50.",
        "",
        "| feedback reliability | minimum fit with positive utility delta |",
        "|---:|---:|",
        *threshold_lines,
        "",
        "## Extremes across the grid",
        "",
        f"- Best utility delta: `{best['utility_delta']:.4f}` at fit={best['fit']}, feedback={best['feedback']}, anchoring={best['anchoring']}, context_cost={best['context_cost']}.",
        f"- Worst utility delta: `{worst['utility_delta']:.4f}` at fit={worst['fit']}, feedback={worst['feedback']}, anchoring={worst['anchoring']}, context_cost={worst['context_cost']}.",
        "",
        "## Interpretation",
        "",
        "The simulation produces the qualitative boundary required by the framework:",
        "a low-fit prior can be harmful, higher feedback reliability lowers the fit",
        "needed for positive utility, and anchoring makes wrong priors more costly.",
        "This is an internal-consistency result under the stated assumptions, not",
        "evidence that a real Agent has these parameter values.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    literature = literature_analysis(args.repo / "paper/analysis/literature_coding.csv", args.out)
    benchmark = benchmark_analysis(args.repo / "plan/egab-multiframework-r2-20260929/analysis.json", args.out)
    heterogeneity = task_heterogeneity_analysis(args.repo, args.out)
    components = prior_component_analysis(args.repo, args.out)
    simulation_report = simulation(args.out)
    (args.out / "literature_analysis.md").write_text(literature, encoding="utf-8")
    (args.out / "benchmark_reanalysis.md").write_text(benchmark, encoding="utf-8")
    (args.out / "task_heterogeneity.md").write_text(heterogeneity, encoding="utf-8")
    (args.out / "prior_component_analysis.md").write_text(components, encoding="utf-8")
    (args.out / "mechanism_simulation.md").write_text(simulation_report, encoding="utf-8")
    (args.out / "README.md").write_text(
        "# Analysis Artifacts\n\n"
        "These outputs are non-confirmatory analyses for the prior-material paper.\n"
        "`literature_analysis.md` summarizes the coded evidence matrix;\n"
        "`benchmark_reanalysis.md` reads the frozen EGAB aggregate;\n"
        "`task_heterogeneity.md` decomposes frozen DS-1000 per-task outcomes;\n"
        "`factorial_contrasts.csv` separates content and feedback contrasts;\n"
        "`prior_component_analysis.md` audits v1/v2 material components;\n"
        "`mechanism_simulation.md` reports a synthetic sensitivity model.\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
