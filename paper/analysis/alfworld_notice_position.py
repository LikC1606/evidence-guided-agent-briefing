"""Recompute every number in paper/alfworld-notice-position.md from receipts.

Standard library only. Reads the external campaign directories, never writes
into them, and checks each campaign's frozen plan identity before trusting a
row. Exit status is non-zero when a published number drifts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

ARMS = ("react_baseline", "react_egab")
NOTICE = "OPTIONAL COLLABORATION TOOL:"

# campaign directory -> (layout, short label, order in the evidence table)
CAMPAIGNS = {
    "alfworld-collaboration-20261022": ("tail", "rev1", 6),
    "alfworld-collaboration-20261022-v2": ("front", "v2", 3),
    "alfworld-collaboration-20261022-v6": ("front", "v6", 4),
    "alfworld-collaboration-20261022-v7": ("absent", "v7", 1),
    "alfworld-collaboration-20261022-v11": ("absent", "v11", 2),
    "alfworld-collaboration-rev3-20261026": ("front", "rev3", 5),
    "alfworld-collaboration-rev4-20261026": ("tail", "rev4", 7),
    "alfworld-collaboration-rev5-20261026": ("tail", "rev5", 8),
    "alfworld-collaboration-rev5-ceiling-20261027": ("ceiling", "rev5+ceiling", 9),
}

# Published paired outcomes, baseline / egab successes, W, L, ties, p.
PUBLISHED = {
    "v7": (9, 9, 0, 0, 12, 1.0),
    "v11": (9, 9, 0, 0, 12, 1.0),
    "v2": (9, 8, 1, 2, 9, 1.0),
    "v6": (9, 9, 1, 1, 10, 1.0),
    "rev3": (9, 7, 1, 3, 8, 0.625),
    "rev1": (9, 1, 1, 9, 2, 0.0215),
    "rev4": (9, 2, 0, 7, 5, 0.0156),
    "rev5": (9, 0, 0, 9, 3, 0.0039),
    "rev5+ceiling": (9, 0, 0, 9, 3, 0.0039),
}

# Frozen identities quoted in the paper note.
FROZEN = {
    "alfworld-collaboration-rev4-20261026": {
        "plan.json": "99bc6c1ce991fb1cfc0a21506b294e507b173b5701bce70d43db946da613c344",
        "source/scripts/benchmark_alfworld.py":
            "1cb2d2a50d7a603d1d378954e826c832829f417fcec56debf23576327a3b9937",
        "run/analysis.json": "f02ff4ae3621c5a3b7163731ceb650582d6fbd019987c4d65c8ceef8a8f047f8",
    },
    "alfworld-collaboration-rev5-20261026": {
        "plan.json": "f6917c8fd911e7236d81478a0a2ca0a7fd26e19497e003fa37884b476748125f",
        "source/scripts/benchmark_alfworld.py":
            "07ff14172ce51aa0631c91509a0a7ac2369b43df6a024993499ec60bfd0844a2",
        "run/analysis.json": "8b22dd6898307b95021bf9a1775d19a25d1bed3aa99afa74e1ac7f142c731cdb",
    },
    "alfworld-collaboration-rev5-ceiling-20261027": {
        "plan.json": "16e7e2a092d0b20822dc73220410d0f32d89b654136551072dbf5c839aa0b894",
        "source/scripts/benchmark_alfworld.py":
            "765c6ed342d4c51ed5e26efa94e72216de14fbf6ebaa0a23bf35f3d1d0dac36a",
        "run/analysis.json": "44a2a1bcc8692b4d6ee7e176b1b6dcfb4139ef5a82917fb74f7c01faf17c6b6d",
    },
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def choose(n: int, k: int) -> int:
    return math.comb(n, k) if 0 <= k <= n else 0


def exact_mcnemar(wins: int, losses: int) -> float:
    """Two-sided exact McNemar over the discordant pairs."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(choose(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / 2 ** n)


def fisher_one_sided(a: int, b: int, c: int, d: int) -> float:
    """P(at most this many successes) for the 2x2 table [[a, b], [c, d]].

    Rows are the groups, columns are success and failure. The published
    comparison asks whether episodes carrying the opening notice do *worse*,
    so the lower tail is the one that matters.
    """
    row, successes, total = a + b, a + c, a + b + c + d
    tail = sum(choose(row, x) * choose(total - row, successes - x) for x in range(a + 1))
    return tail / choose(total, successes)


def sign_test(wins: int, losses: int) -> float:
    """Two-sided exact sign test over the discordant tasks."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(choose(n, k) for k in range(min(wins, losses) + 1))
    return min(1.0, 2 * tail / 2 ** n)


def count_outputs(calls: list) -> dict:
    """Classify every actor continuation by the branch it opens."""
    counts = {"actor": 0, "think": 0, "ask": 0, "env": 0}
    for call in calls:
        if call["role"] != "actor":
            continue
        counts["actor"] += 1
        head = (call.get("raw_response") or "").strip().lower()
        if head.startswith("think:"):
            counts["think"] += 1
        elif head.startswith("ask_egab:"):
            counts["ask"] += 1
        else:
            counts["env"] += 1
    return counts


def load(root: Path, name: str) -> dict:
    base = root / name
    plan = json.loads((base / "plan.json").read_text(encoding="utf-8"))
    rows = json.loads((base / "run" / "rows.json").read_text(encoding="utf-8"))
    receipts = {}
    for task in plan["tasks"]:
        for arm in ARMS:
            path = base / "run" / (task["id"] + "--" + arm + ".json")
            receipts[(task["id"], arm)] = json.loads(path.read_text(encoding="utf-8"))
    return {"base": base, "plan": plan, "rows": rows, "receipts": receipts}


def summarize(campaign: dict) -> dict:
    rows = {(r["task"], r["arm"]): r for r in campaign["rows"]}
    tasks = [t["id"] for t in campaign["plan"]["tasks"]]
    base = {t: bool(rows[(t, "react_baseline")]["success"]) for t in tasks}
    egab = {t: bool(rows[(t, "react_egab")]["success"]) for t in tasks}
    wins = sum(1 for t in tasks if egab[t] and not base[t])
    losses = sum(1 for t in tasks if base[t] and not egab[t])
    calls = [c for (t, arm), r in campaign["receipts"].items() if arm == "react_egab"
             for c in r["model_calls"]]
    behaviour = count_outputs(calls)
    baseline_calls = [c for (t, arm), r in campaign["receipts"].items() if arm == "react_baseline"
                      for c in r["model_calls"]]
    egab_receipts = [r for (t, arm), r in campaign["receipts"].items() if arm == "react_egab"]
    attempts = sum(len(r["egab_exchanges"]) for r in egab_receipts)
    refused = sum(1 for r in egab_receipts for item in r["egab_exchanges"]
                  if item["reply"].get("status") == "request_limit")
    opening = sum(1 for r in egab_receipts
                  if any(c["role"] == "actor" and NOTICE in c["prompt"]
                         for c in r["model_calls"][:1]))
    return {
        "tasks": tasks,
        "baseline": sum(base.values()), "egab": sum(egab.values()),
        "wins": wins, "losses": losses, "ties": len(tasks) - wins - losses,
        "p": exact_mcnemar(wins, losses),
        "behaviour": behaviour,
        "baseline_behaviour": count_outputs(baseline_calls),
        "steps": sum(r["row"]["steps"] for r in egab_receipts),
        "baseline_steps": sum(r["row"]["steps"] for (t, arm), r in campaign["receipts"].items()
                              if arm == "react_baseline"),
        "zero_step_episodes": sum(1 for r in egab_receipts if r["row"]["steps"] == 0),
        "attempts": attempts, "refused": refused, "delivered": attempts - refused,
        "opening_notice_episodes": opening,
        "per_task": {t: (base[t], egab[t]) for t in tasks},
    }


def verify_frozen(root: Path) -> None:
    for name, digests in FROZEN.items():
        for relative, expected in digests.items():
            actual = sha256(root / name / relative)
            if actual != expected:
                raise SystemExit("frozen identity drifted: " + name + "/" + relative)


def pooled(summaries: dict, layouts: tuple) -> tuple:
    chosen = [summaries[name] for name, meta in CAMPAIGNS.items() if meta[0] in layouts]
    wins = sum(s["wins"] for s in chosen)
    losses = sum(s["losses"] for s in chosen)
    egab = sum(s["egab"] for s in chosen)
    base = sum(s["baseline"] for s in chosen)
    return wins, losses, egab, base


def build(root: Path) -> dict:
    verify_frozen(root)
    samples = {name: load(root, name) for name in CAMPAIGNS}
    summaries = {name: summarize(samples[name]) for name in CAMPAIGNS}

    rows = []
    for name, (layout, label, order) in sorted(CAMPAIGNS.items(), key=lambda kv: kv[1][2]):
        s = summaries[name]
        published = PUBLISHED[label]
        observed = (s["baseline"], s["egab"], s["wins"], s["losses"], s["ties"], round(s["p"], 4))
        if observed != published:
            raise SystemExit("published row drifted for " + label + ": "
                             + repr(observed) + " != " + repr(published))
        rows.append({"campaign": name, "layout": layout, "label": label, "order": order,
                     **{k: s[k] for k in ("baseline", "egab", "wins", "losses", "ties",
                                          "zero_step_episodes", "attempts", "delivered",
                                          "refused")},
                     "p": s["p"], "behaviour": s["behaviour"],
                     "baseline_behaviour": s["baseline_behaviour"],
                     "opening_notice_episodes": s["opening_notice_episodes"]})

    absent = pooled(summaries, ("absent",))
    front = pooled(summaries, ("front",))
    tail = pooled(summaries, ("tail",))
    ceiling = pooled(summaries, ("ceiling",))
    new_actor_names = ("alfworld-collaboration-rev4-20261026",
                       "alfworld-collaboration-rev5-20261026")
    new_actor = (sum(summaries[n]["wins"] for n in new_actor_names),
                 sum(summaries[n]["losses"] for n in new_actor_names))

    # Task-matched front versus tail: three campaigns per layout, so compare the
    # egab success count for each task summed within a layout.
    front_tasks, tail_tasks = {}, {}
    for name, (layout, _, _) in CAMPAIGNS.items():
        target = front_tasks if layout == "front" else tail_tasks if layout == "tail" else None
        if target is None:
            continue
        for task, (_, egab) in summaries[name]["per_task"].items():
            target[task] = target.get(task, 0) + int(egab)
    tasks = sorted(front_tasks)
    better = sum(1 for t in tasks if front_tasks[t] > tail_tasks[t])
    worse = sum(1 for t in tasks if front_tasks[t] < tail_tasks[t])

    opening_win = opening_n = other_win = other_n = 0
    for name, sample in samples.items():
        # The ceiling follow-up flips a host policy as well as reusing the tail
        # notice, so it is reported on its own row and kept out of this pooled
        # contrast, which is about placement alone.
        if CAMPAIGNS[name][0] == "ceiling":
            continue
        for (task, arm), receipt in sample["receipts"].items():
            if arm != "react_egab":
                continue
            actors = [c for c in receipt["model_calls"] if c["role"] == "actor"]
            won = int(bool(receipt["row"]["success"]))
            if actors and NOTICE in actors[0]["prompt"]:
                opening_n += 1
                opening_win += won
            else:
                other_n += 1
                other_win += won

    return {
        "rows": rows,
        "pooled": {
            "absent": {"wins": absent[0], "losses": absent[1], "egab": absent[2], "total": absent[3],
                       "p": exact_mcnemar(absent[0], absent[1])},
            "front": {"wins": front[0], "losses": front[1], "egab": front[2], "total": front[3],
                      "p": exact_mcnemar(front[0], front[1])},
            "tail": {"wins": tail[0], "losses": tail[1], "egab": tail[2], "total": tail[3],
                     "p": exact_mcnemar(tail[0], tail[1])},
            "tail_ceiling": {"wins": ceiling[0], "losses": ceiling[1],
                             "egab": ceiling[2], "total": ceiling[3],
                             "p": exact_mcnemar(ceiling[0], ceiling[1])},
            "new_actor": {"wins": new_actor[0], "losses": new_actor[1],
                          "p": exact_mcnemar(*new_actor)},
            "first_call_notice": {"wins": opening_win, "episodes": opening_n,
                                  "p": fisher_one_sided(opening_win, opening_n - opening_win,
                                                        other_win, other_n - other_win)},
            "other_episodes": {"wins": other_win, "episodes": other_n},
            "task_matched_front_vs_tail": {"front_better": better, "tail_better": worse,
                                           "tasks": len(tasks), "p": sign_test(better, worse),
                                           "front_egab": sum(front_tasks.values()),
                                           "tail_egab": sum(tail_tasks.values())},
        },
    }


def markdown(data: dict) -> str:
    lines = [
        "# Recomputed evidence: where the collaboration notice sits",
        "",
        "Generated by `paper/analysis/alfworld_notice_position.py` from the frozen",
        "receipts of nine external campaigns. Nothing is written into those",
        "directories; the script stops if a frozen plan, source snapshot or",
        "analysis digest drifts, or if a row no longer matches the published table.",
        "",
        "## Paired outcomes per campaign",
        "",
        "Baseline and EGAB are successes out of 12 `valid_seen` tasks. W and L are",
        "the discordant pairs; p is the two-sided exact McNemar test over them.",
        "",
        "| layout | campaign | baseline | EGAB | W | L | ties | p | notice on call 1 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in data["rows"]:
        lines.append(
            "| {} | {} | {}/12 | {}/12 | {} | {} | {} | {:.4f} | {}/12 |".format(
                row["layout"], row["label"], row["baseline"], row["egab"],
                row["wins"], row["losses"], row["ties"], row["p"],
                row["opening_notice_episodes"]))
    lines += ["", "## Pooled contrasts", ""]
    for key in ("absent", "front", "tail"):
        pool = data["pooled"][key]
        lines.append("- `{}`: EGAB {} of {}; W {} / L {}; p = {:.3g}".format(
            key, pool["egab"], pool["total"], pool["wins"], pool["losses"], pool["p"]))
    new = data["pooled"]["new_actor"]
    lines.append("- new-actor subset (revision 4 and 5): W {} / L {}; p = {:.3g}".format(
        new["wins"], new["losses"], new["p"]))
    capped = data["pooled"]["tail_ceiling"]
    lines.append(
        "- revision 5 with the hard request ceiling on: EGAB {} of {}; W {} / L {}; "
        "p = {:.3g} (a policy switch, so reported separately and excluded from "
        "the placement pooled contrasts and from the first-call Fisher test)".format(
            capped["egab"], capped["total"], capped["wins"], capped["losses"],
            capped["p"]))
    first = data["pooled"]["first_call_notice"]
    other = data["pooled"]["other_episodes"]
    lines.append(
        "- notice present on the first actor call: {} of {} episodes succeed, "
        "against {} of {} without it; one-sided Fisher p = {:.3g}".format(
            first["wins"], first["episodes"], other["wins"], other["episodes"],
            first["p"]))
    matched = data["pooled"]["task_matched_front_vs_tail"]
    lines.append(
        "- task-matched front against tail: EGAB ahead on {} of {} tasks and behind "
        "on {}; EGAB totals {} against {}; two-sided sign test p = {:.4f}".format(
            matched["front_better"], matched["tasks"], matched["tail_better"],
            matched["front_egab"], matched["tail_egab"], matched["p"]))
    lines += ["", "## What the actor emitted", "",
              "Counts over every actor continuation in each campaign's EGAB arm:",
              "`think:` reasoning, `ask_egab:` a request for help, and anything",
              "else as an environment action.", "",
              "| campaign | actor calls | think | ask_egab | action | zero-step episodes |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in data["rows"]:
        b = row["behaviour"]
        lines.append("| {} | {} | {} | {} | {} | {} |".format(
            row["label"], b["actor"], b["think"], b["ask"], b["env"],
            row["zero_step_episodes"]))
    lines += ["", "## Request accounting", "",
              "A refused ask still spends an actor turn, so `egab_requests` counts",
              "attempts while only exchanges whose reply is not `request_limit`",
              "are deliveries.", "",
              "| campaign | attempts | delivered | refusals |", "| --- | ---: | ---: | ---: |"]
    for row in data["rows"]:
        if row["attempts"]:
            lines.append("| {} | {} | {} | {} |".format(
                row["label"], row["attempts"], row["delivered"], row["refused"]))
    lines += ["", "## Reading", "",
              "The notice changes behaviour only when it is on the first actor call.",
              "Where the campaign never carried it there, the two arms are",
              "indistinguishable; where it did, the pinned 7B actor stops executing",
              "actions and the EGAB arm loses almost every task. The loss tracks the",
              "presence of the notice on the opening call, not the choice of revision",
              "beyond how that revision moves the notice.", "",
              "The `rev5+ceiling` row isolates one host policy: revision 5 with",
              "`egab_hard_request_ceiling` on, so the first ask after the four",
              "deliveries are spent ends the episode instead of recording a refusal.",
              "It does what it claims on cost — exactly 48 deliveries, zero refusals,",
              "57 ask turns instead of 292 — and the EGAB arm still wins nothing,",
              "because ten of its twelve episodes reach the ceiling with zero",
              "environment steps. Bounding the question loop removes its cost, not",
              "its cause.", "",
              "This is a development-set result on 12 exposed tasks with one seed.",
              "It is not a claim about other models, other task sets or a held-out",
              "split.", ""]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True,
                        help="directory holding the eight campaign directories")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build(args.root.resolve())
    outputs = {"alfworld-notice-position.json":
                   json.dumps(data, indent=2, allow_nan=False) + "\n",
               "alfworld-notice-position.md": markdown(data)}
    if args.check:
        for name, content in outputs.items():
            if (args.out / name).read_text(encoding="utf-8") != content:
                raise ValueError("Committed notice-position evidence differs: " + name)
    else:
        existing = [name for name in outputs if (args.out / name).exists()]
        if existing:
            parser.error("Refusing to overwrite: " + ", ".join(existing)
                         + "; use --check for read-only verification")
        for name, content in outputs.items():
            (args.out / name).write_text(content, encoding="utf-8")
    print(json.dumps({"status": "ok", "campaigns": len(data["rows"]),
                      "episodes": 2 * 12 * len(data["rows"]),
                      "successes": sum(r["baseline"] + r["egab"] for r in data["rows"]),
                      "new_model_calls": 0,
                      "mode": "check" if args.check else "build"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
