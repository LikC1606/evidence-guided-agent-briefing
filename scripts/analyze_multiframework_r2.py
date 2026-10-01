#!/usr/bin/env python3
"""Aggregate the round-2 multi-framework EGAB runs into one honest report."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "plan/egab-multiframework-r2-20260929"


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text().splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def sign_test(wins: int, losses: int) -> float:
    """Two-sided exact binomial sign test p-value."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(0, min(wins, losses) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def paired(records: dict[str, dict], arm: str, base_arm: str, key: str) -> dict:
    wins = losses = ties = 0
    for qid, by_arm in records.items():
        if arm not in by_arm or base_arm not in by_arm:
            continue
        a = bool(by_arm[arm].get(key))
        b = bool(by_arm[base_arm].get(key))
        if a and not b:
            wins += 1
        elif b and not a:
            losses += 1
        else:
            ties += 1
    return {"wins": wins, "losses": losses, "ties": ties, "p": round(sign_test(wins, losses), 4)}


def summarise(rows: list[dict], arm: str, fields: dict[str, str]) -> dict:
    out: dict[str, object] = {"n": 0}
    for label in fields.values():
        out[label] = 0
    for row in rows:
        if row.get("arm") != arm:
            continue
        out["n"] = int(out["n"]) + 1
        for source, label in fields.items():
            out[label] = int(out[label]) + int(bool(row.get(source)))
    n = int(out["n"]) or 1
    for label in fields.values():
        out[f"{label}_rate"] = round(int(out[label]) / n, 4)
    return out


def collect(framework: str, arms: list[str], fields: dict[str, str], id_field: str,
            exclude_ids: set[str] | None = None) -> dict:
    exclude_ids = exclude_ids or set()
    per_arm: dict[str, list[dict]] = {}
    records: dict[str, dict] = defaultdict(dict)
    for arm in arms:
        rows = [r for r in read_jsonl(PLAN / framework / f"runs_{arm}.jsonl")
                if r.get(id_field) not in exclude_ids]
        per_arm[arm] = rows
        for row in rows:
            records[str(row[id_field])][arm] = row
    summary = {arm: summarise(rows, arm, fields) for arm, rows in per_arm.items()}
    comparisons = {}
    for arm in arms:
        if arm == arms[0]:
            continue
        comparisons[arm] = {
            label: paired(records, arm, arms[0], source)
            for source, label in fields.items()
        }
    return {"summary": summary, "comparisons_vs_" + arms[0]: comparisons,
            "excluded": sorted(exclude_ids)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out", default=str(PLAN / "analysis.json"))
    ap.add_argument("--md-out", default=str(PLAN / "analysis.md"))
    args = ap.parse_args()

    def ds_records():
        rows = {arm: read_jsonl(PLAN / "ds1000" / f"runs_{arm}.jsonl")
                for arm in ["base", "free_text", "free_text_feedback", "prior",
                            "feedback", "egab", "egab_v2", "free_text_v2"]}
        rec = defaultdict(dict)
        for arm, rr in rows.items():
            for r in rr:
                if r.get("problem_id") in {726, 885, 284, 612}:
                    continue
                rec[str(r["problem_id"])][arm] = r
        return rec

    report = {
        "ds1000": collect(
            "ds1000", ["base", "free_text", "free_text_feedback", "prior", "feedback", "egab",
                   "egab_v2", "free_text_v2"],
            {"pass_at_1": "pass_at_1", "pass_at_budget": "pass_at_budget"}, "problem_id",
            # Four problems (p726 Scipy, p885 Sklearn, p284 Pandas, p612
            # Matplotlib) repeatedly hit backend read timeouts in at least one
            # arm and could not be completed on the full budget; excluded
            # symmetrically so every arm shares one error-free problem set.
            exclude_ids={726, 885, 284, 612}),
        "scibench": collect(
            "scibench", ["base", "prior", "feedback", "egab"],
            {"pass_at_1": "pass_at_1", "incumbent_correct": "pass_at_budget"}, "problemid"),
        "bixbench": collect(
            "bixbench", ["native", "free_text", "egab"],
            {"last_correct": "last_correct", "incumbent_correct": "incumbent_correct",
             "ran_any": "ran_any"}, "question_id",
            exclude_ids={"bix-26-q1", "bix-49-q1"}),
    }
    # Structure-vs-content contrasts: is the EGAB *rendering* doing anything, or
    # is it the evidence itself? Each pair holds the information fixed and varies
    # only the presentation (structured brief vs the same brief as prose).
    ds = collect(
        "ds1000", ["base", "free_text", "free_text_feedback", "prior", "feedback", "egab",
                   "egab_v2", "free_text_v2"],
        {"pass_at_1": "pass_at_1", "pass_at_budget": "pass_at_budget"}, "problem_id",
        exclude_ids={726, 885, 284, 612})
    structures = {
        "egab_v2_vs_free_text_v2 (EGAB-2 protocol vs prose, with feedback)":
            ("egab_v2", "free_text_v2"),
        "egab_v2_vs_free_text_feedback (EGAB-2 vs round-2 prose control)":
            ("egab_v2", "free_text_feedback"),
        "egab_v2_vs_egab (EGAB-2 vs round-2 structured)": ("egab_v2", "egab"),
        "egab_vs_free_text_feedback (structure, with feedback)":
            ("egab", "free_text_feedback"),
        "prior_vs_free_text (structure, no feedback)": ("prior", "free_text"),
        "egab_vs_feedback (brief, on top of feedback)": ("egab", "feedback"),
        "free_text_feedback_vs_free_text (feedback, on top of prose)":
            ("free_text_feedback", "free_text"),
    }
    ds["structure_vs_content"] = {
        name: {metric: paired(ds_records(), a, b, metric)
               for metric in ("pass_at_1", "pass_at_budget")}
        for name, (a, b) in structures.items()
    }
    report["ds1000"] = ds
    Path(args.json_out).write_text(json.dumps(report, indent=2))

    lines = ["# Round-2 multi-framework EGAB analysis", ""]
    for framework, data in report.items():
        lines.append(f"## {framework}")
        lines.append("")
        lines.append("| arm | n | " + " | ".join(
            f"{k}" for k in next(iter(data['summary'].values())) if k != "n") + " |")
        lines.append("|---|---|" + "---|" * (len(next(iter(data['summary'].values()))) - 1))
        for arm, stats in data["summary"].items():
            cells = " | ".join(f"{v}" for k, v in stats.items() if k != "n")
            lines.append(f"| {arm} | {stats['n']} | {cells} |")
        lines.append("")
        for arm, comparisons in data["comparisons_vs_" + list(data["summary"])[0]].items():
            for metric, c in comparisons.items():
                lines.append(f"- {arm} vs baseline on {metric}: {c['wins']}W/{c['losses']}L/"
                             f"{c['ties']}T, p={c['p']}")
        lines.append("")
    Path(args.md_out).write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
