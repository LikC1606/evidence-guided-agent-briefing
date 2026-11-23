#!/usr/bin/env python3
"""Recompute the three-arm feedback comparison from receipts or compact inputs."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import ecc_retry_control as trial
from ecc_matched_stage_results import compact_episode, sign_flip
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic


def collect(root: Path, *, load_frozen=trial.load_frozen) -> dict:
    freeze, identity = load_frozen(root)
    gold = common.read_json(root / "gold-local.json")
    require(set(gold) == {task["id"] for task in freeze["tasks"]}, "Gold inventory differs from freeze")
    rows, expected = [], set()
    for model in freeze["models"]:
        for task in freeze["tasks"]:
            key = semantic.task_key(task)
            path = root / "triplets" / model / f"{key}.json"
            expected.add(path)
            row = common.read_json(path)
            require(
                (row["freeze_sha256"], row["id"], row["database"], row["condition"], row["model"])
                == (identity, task["id"], task["database"], task["condition"], model),
                f"Triplet identity differs: {path}",
            )
            target = gold[task["id"]]
            db = freeze["databases"][task["db_key"]]
            prompt_hash = hashlib.sha256(semantic.prompt(task, db).encode()).hexdigest()
            metrics, traces = {}, {}
            for arm in ARMS:
                episode = row["arms"][arm]
                require(episode["arm"] == arm and episode["forward_interventions"] == 0, f"Incorrect arm: {path}")
                metrics[arm] = compact_episode(episode, target, prompt_hash)
                traces[arm] = episode["trace"]
                reviews = [e for e in traces[arm] if e["decision"] == "answer_rejected"
                           and e["codes"] != ["EXECUTION_GUARD"]]
                require(not reviews if arm == GUARD else all(
                    (e["feedback"] == trial.GENERIC_FEEDBACK) == (arm == GENERIC) for e in reviews
                ), f"Wrong review feedback: {path}")
                metrics[arm]["review_rejections"] = len(reviews)
                metrics[arm]["gold_review_rejections"] = sum(common.terminal_match(e["content"], target) for e in reviews)
            first, calls = row["first_difference"], row["shared_calls"]
            require(0 < calls <= min(len(trace) for trace in traces.values()), f"Wrong shared call count: {path}")
            if first is None:
                require(calls == len(traces[GUARD]) and traces[GUARD] == traces[GENERIC] == traces[TARGETED],
                        f"Unrecorded divergence: {path}")
                prefix, codes = traces[GUARD], []
            else:
                prefix = traces[GUARD][:calls - 1]
                require(first["call"] == calls == len(traces[GUARD]) and all(
                    traces[arm][:calls - 1] == prefix for arm in ARMS
                ), f"Wrong shared prefix: {path}")
                events = {arm: traces[arm][calls - 1] for arm in ARMS}
                for arm, event in events.items():
                    require(all(event[key] == events[GUARD][key]
                                for key in ("call", "action", "content", "reply", "usage", "finish")),
                            f"Actor action differs at fork: {path}")
                    require(all(event[key] == val for key, val in first["plans"][arm].items()),
                            f"Recorded fork differs: {path}")
                require(events[GUARD]["decision"] == "submitted" and all(
                    events[arm]["decision"] == "answer_rejected" for arm in (GENERIC, TARGETED)
                ), f"Wrong forking decision: {path}")
                codes = events[TARGETED]["codes"]
                require(codes and codes != ["EXECUTION_GUARD"] and codes == events[GENERIC]["codes"],
                        f"Review triggers differ at fork: {path}")
            shared_sql = sum(e["decision"] == "environment_sql" for e in prefix)
            require(shared_sql == row["shared_sql"], f"Wrong shared SQL accounting: {path}")
            rows.append({
                "id": task["id"], "database": task["database"], "condition": task["condition"], "model": model,
                "receipt_sha256": common.digest(path), "fork_codes": codes,
                "shared": {"actor_calls": calls, "environment_queries": shared_sql,
                           "total_tokens": sum(e["usage"]["total_tokens"] for e in traces[GUARD][:calls])},
                "arms": metrics,
            })
    require(set((root / "triplets").glob("*/*--*.json")) == expected, "Unexpected triplet inventory")
    sources = {task["database"]: freeze["databases"][task["db_key"]] for task in freeze["tasks"]}
    current_receipts = sum(len(record["metadata_cache"]) for name, record in freeze["databases"].items()
                           if name != "smoke")
    return {
        "freeze_sha256": identity, "databases": sorted(sources), "distinct_tasks": len(gold),
        "task_conditions": len(freeze["tasks"]),
        "warmup": {"historical_metadata_queries": 2 * sum(
            1 + len(db["historical_schema"].splitlines()) for db in sources.values()),
                   "current_metadata_queries": 2 * current_receipts, "current_metadata_receipts": current_receipts},
        "triplets": rows,
    }


def compare(rows: list[dict], control: str, treatment: str) -> dict:
    outcomes: Counter = Counter()
    per_db: dict = {}
    for row in rows:
        delta = int(row["arms"][treatment]["correct"]) - int(row["arms"][control]["correct"])
        outcomes[delta] += 1
        cluster = per_db.setdefault(row["database"], [0, 0])
        cluster[0] += delta
        cluster[1] += 1
    return {
        "accuracy_delta_pp": 100 * (outcomes[1] - outcomes[-1]) / len(rows),
        "exact_database_p": sign_flip([delta for delta, _ in per_db.values()]),
        "wins": outcomes[1], "losses": outcomes[-1], "ties": outcomes[0],
        "database_deltas": per_db,
    }


def summarize(rows: list[dict]) -> dict:
    totals = {arm: Counter() for arm in ARMS}
    withheld = {arm: Counter(episodes=0, final_correct=0) for arm in (GENERIC, TARGETED)}
    physical: Counter = Counter()
    forked: Counter = Counter()
    codes: Counter = Counter()
    for row in rows:
        if row["fork_codes"]:
            forked["episodes"] += 1
            forked["guard_correct"] += row["arms"][GUARD]["correct"]
            codes.update(row["fork_codes"])
        for arm in ARMS:
            result = row["arms"][arm]
            totals[arm].update(result)
            if arm in withheld and result["gold_review_rejections"]:
                withheld[arm]["episodes"] += 1
                withheld[arm]["final_correct"] += result["correct"]
        for measure, shared in row["shared"].items():
            physical[measure] += sum(row["arms"][arm][measure] for arm in ARMS) - (len(ARMS) - 1) * shared
    return {
        "triplets": len(rows), "arms": {arm: dict(totals[arm]) for arm in ARMS},
        "forked": {key: forked[key] for key in ("episodes", "guard_correct")}, "fork_codes": dict(codes),
        "withheld_gold": {arm: dict(counts) for arm, counts in withheld.items()},
        "physical_online": dict(physical),
        "comparisons": {
            "targeted_vs_generic": compare(rows, GENERIC, TARGETED),
            "generic_vs_guard": compare(rows, GUARD, GENERIC),
            "targeted_vs_guard": compare(rows, GUARD, TARGETED),
        },
    }


def analysis(data: dict) -> dict:
    groups = {}
    rows = data["triplets"]
    for condition in trial.CONDITIONS:
        selected = [row for row in rows if row["condition"] == condition]
        groups[condition] = {
            **summarize(selected),
            "by_model": {m: summarize([row for row in selected if row["model"] == m]) for m in common.MODELS},
        }
    primary = groups["scaled"]["comparisons"]["targeted_vs_generic"]
    unchanged = groups["unchanged"]["comparisons"]["targeted_vs_generic"]
    return {
        **{key: val for key, val in data.items() if key != "triplets"},
        "triplets": len(rows), "policy_episodes": len(rows) * len(ARMS),
        "primary": primary, "targeted_generic_gap_change_pp": primary["accuracy_delta_pp"] - unchanged["accuracy_delta_pp"],
        "groups": groups,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run-dir", type=Path)
    source.add_argument("--inputs", type=Path)
    parser.add_argument("--write-inputs", type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--output", type=Path)
    output.add_argument("--check", type=Path)
    args = parser.parse_args()
    data = collect(args.run_dir) if args.run_dir else common.read_json(args.inputs)
    if args.write_inputs:
        common.write_json(args.write_inputs, data)
    result = analysis(data)
    if args.check:
        require(result == common.read_json(args.check), f"Result differs from {args.check}")
    if args.output:
        common.write_json(args.output, result)
    print(json.dumps({"triplets": result["triplets"], "primary": result["primary"]}))


if __name__ == "__main__":
    main()
