#!/usr/bin/env python3
"""Compare the committed DS-1000 run with its independent re-run.

Both runs use the same three seeds and therefore the same 72 sampled problems
(four of which are excluded symmetrically because they repeatedly hit backend
read timeouts). Treating the two runs as two independent draws per problem gives
136 paired observations per arm, which is what the pooled contrasts use.
"""

from __future__ import annotations

import argparse
import json
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "plan/egab-multiframework-r2-20260929"
RUNS = {"original": PLAN / "ds1000", "re-run": PLAN / "ds1000_repro"}
ARMS = ["base", "free_text", "prior", "feedback", "free_text_feedback", "egab",
        "free_text_v2", "egab_v2"]
# Four problems fail identically in every arm/run (backend read timeouts) and are
# excluded in section 2; p475 and p813 additionally could not be completed within
# the retry budget for every arm in the re-run, so they are excluded symmetrically
# here as well. Every arm is therefore measured on the same 66 problems.
EXCLUDE = {726, 885, 284, 612, 475, 813}
CONTRASTS = [
    ("egab_v2", "free_text_v2", "structure: EGAB-2 protocol vs matched prose"),
    ("egab", "free_text_feedback", "structure: round-2 EGAB vs round-2 prose"),
    ("prior", "free_text", "structure: round-2 structured vs prose, no feedback"),
    ("free_text_v2", "free_text", "content: enriched prose vs round-2 prose"),
    ("egab_v2", "egab", "content: EGAB-2 vs round-2 EGAB"),
    ("egab_v2", "free_text_feedback", "EGAB-2 vs the round-2 prose control"),
    ("free_text_feedback", "base", "round-2 prose control vs base"),
    ("egab", "base", "round-2 EGAB vs base"),
    ("egab_v2", "base", "EGAB-2 vs base"),
    ("free_text_v2", "base", "enriched prose vs base"),
]
METRICS = ["pass_at_1", "pass_at_budget"]


def load(directory: Path) -> dict:
    out = {}
    for arm in ARMS:
        rows = [json.loads(l) for l in (directory / f"runs_{arm}.jsonl").read_text().splitlines() if l.strip()]
        out[arm] = {r["problem_id"]: r for r in rows if r["problem_id"] not in EXCLUDE}
    return out


def sign_test(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    return round(min(1.0, 2 * sum(comb(n, k) for k in range(0, min(wins, losses) + 1)) / 2 ** n), 4)


def paired(runs: list[dict], arm: str, base_arm: str, metric: str) -> dict:
    wins = losses = ties = 0
    for data in runs:                      # data = {arm: {problem_id: row}}
        for qid in data[arm]:
            if qid not in data[base_arm]:
                continue
            a = bool(data[arm][qid].get(metric))
            b = bool(data[base_arm][qid].get(metric))
            if a and not b:
                wins += 1
            elif b and not a:
                losses += 1
            else:
                ties += 1
    return {"wins": wins, "losses": losses, "ties": ties, "p": sign_test(wins, losses)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json-out", default=str(PLAN / "replication.json"))
    ap.add_argument("--md-out", default=str(PLAN / "replication.md"))
    args = ap.parse_args()

    runs = {name: load(path) for name, path in RUNS.items()}
    report = {"arms": ARMS, "excluded_problems": sorted(EXCLUDE), "runs": {}, "pooled": {}}
    for name, data in runs.items():
        report["runs"][name] = {
            arm: {m: int(sum(bool(v.get(m)) for v in data[arm].values())) for m in METRICS}
            | {"n": len(data[arm])}
            for arm in ARMS
        }
        report["runs"][name]["contrasts"] = {
            f"{a} vs {b}": {m: paired([data], a, b, m) for m in METRICS}
            for a, b, _ in CONTRASTS
        }
    report["pooled"] = {
        f"{a} vs {b}": {"note": note, **{m: paired(list(runs.values()), a, b, m) for m in METRICS}}
        for a, b, note in CONTRASTS
    }
    report["agreement"] = {
        arm: sum(1 for q in runs["original"][arm]
                 if bool(runs["original"][arm][q]["pass_at_budget"])
                 == bool(runs["re-run"][arm][q]["pass_at_budget"]))
        for arm in ARMS
    }
    Path(args.json_out).write_text(json.dumps(report, indent=2))

    lines = ["# DS-1000 replication: committed run vs independent re-run", ""]
    lines.append(f"Same three seeds and the same 72 sampled problems; {len(EXCLUDE)} problems "
                 "are excluded symmetrically because they repeatedly hit backend read timeouts "
                 "in at least one arm. Two runs give "
                 f"{2 * (72 - len(EXCLUDE))} paired observations per arm for the pooled contrasts.")
    lines.append("")
    lines.append("| arm | original pass@1 | original pass@budget | re-run pass@1 | re-run pass@budget |")
    lines.append("|---|---|---|---|---|")
    for arm in ARMS:
        o = report["runs"]["original"][arm]
        r = report["runs"]["re-run"][arm]
        lines.append(f"| {arm} | {o['pass_at_1']}/{o['n']} | {o['pass_at_budget']}/{o['n']} "
                     f"| {r['pass_at_1']}/{r['n']} | {r['pass_at_budget']}/{r['n']} |")
    lines.append("")
    lines.append(f"## Pooled paired contrasts ({2 * (72 - len(EXCLUDE))} paired observations, exact sign test)")
    lines.append("")
    lines.append("| contrast | pass@1 | pass@budget |")
    lines.append("|---|---|---|")
    for key, value in report["pooled"].items():
        p1 = value["pass_at_1"]
        pb = value["pass_at_budget"]
        v = value
        lines.append(f"| {v['note']}: {key} | {p1['wins']}W/{p1['losses']}L/{p1['ties']}T p={p1['p']} "
                     f"| {pb['wins']}W/{pb['losses']}L/{pb['ties']}T p={pb['p']} |")
    lines.append("")
    n = 72 - len(EXCLUDE)
    lines.append(f"pass@budget agreement between runs: "
                 + ", ".join(f"{a} {v}/{n}" for a, v in report["agreement"].items()))
    Path(args.md_out).write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
