#!/usr/bin/env python3
"""Verify shared-prefix rollouts and summarize the additive ECC experiment."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

import ecc_matched_stage as common
from ecc_matched_stage_results import compact_episode, sign_flip
import ecc_semantic_migration as trial


def collect(root: Path) -> dict:
    freeze, identity = trial.load_frozen(root)
    gold = common.read_json(root / "gold-local.json")
    trial.require(set(gold) == {t["id"] for t in freeze["tasks"]}, "Unexpected gold inventory")
    guard, ecc = trial.ARMS
    pairs = []
    missing = []
    expected = set()
    for model in freeze["models"]:
        for task in freeze["tasks"]:
            key = trial.task_key(task)
            path = root / "pairs" / model / f"{key}.json"
            expected.add(path)
            if not path.exists():
                missing.append(str(path.relative_to(root)))
                continue
            pair = common.read_json(path)
            trial.require(
                (pair["freeze_sha256"], pair["id"], pair["database"], pair["condition"], pair["model"])
                == (identity, task["id"], task["database"], task["condition"], model), f"Pair identity differs: {path}",
            )
            target = gold[task["id"]]
            database = freeze["databases"][task["db_key"]]
            prompt_hash = hashlib.sha256(trial.prompt(task, database).encode()).hexdigest()
            arms = pair["arms"]
            traces = {arm: arms[arm]["trace"] for arm in trial.ARMS}
            metrics = {}
            for arm in trial.ARMS:
                trial.require(arms[arm]["arm"] == arm, f"Wrong arm in {path}")
                metrics[arm] = compact_episode(arms[arm], target, prompt_hash)
                rejections = [e for e in traces[arm] if e["decision"] == "answer_rejected"]
                ecc_rejections = [e for e in rejections if e["codes"] != ["EXECUTION_GUARD"]]
                if arm == guard:
                    trial.require(not ecc_rejections, "The guard arm withheld answers under ECC")
                matching = [e for e in ecc_rejections if common.terminal_match(e["content"], target)]
                metrics[arm].update(
                    ecc_answer_rejections=len(ecc_rejections),
                    ecc_gold_rejections=len(matching),
                )
            first, calls = pair["first_difference"], pair["shared_calls"]
            if first is None:
                trial.require(
                    calls == len(traces[guard]) and traces[guard] == traces[ecc],
                    f"Unrecorded policy difference: {path}",
                )
                prefix = traces[guard]
            else:
                trial.require(
                    first["call"] == calls and 0 < calls <= min(len(t) for t in traces.values())
                    and first[guard] != first[ecc],
                    f"Invalid fork record: {path}",
                )
                prefix = traces[guard][:calls - 1]
                trial.require(prefix == traces[ecc][:calls - 1], f"Prefix differs between policies: {path}")
                events = [traces[arm][calls - 1] for arm in trial.ARMS]
                for field in ("call", "reply", "usage", "finish", "action", "content"):
                    trial.require(events[0][field] == events[1][field], f"Fork actor action differs: {path}")
                for arm, event in zip(trial.ARMS, events):
                    trial.require(all(event[k] == v for k, v in first[arm].items()), f"Wrong fork decision: {path}")
                trial.require(
                    (events[0]["decision"], events[1]["decision"])
                    in {("submitted", "answer_rejected"), ("environment_sql", "query_intercepted")},
                    f"Unrecognized additive intervention: {path}",
                )
            shared_sql = sum(e["decision"] == "environment_sql" for e in prefix)
            trial.require(shared_sql == pair["shared_sql"], f"Wrong shared SQL cost: {path}")
            pairs.append({
                "id": task["id"], "database": task["database"], "cohort": task["cohort"],
                "condition": task["condition"], "model": model, "receipt_sha256": common.digest(path),
                "shared_calls": calls, "shared_sql": shared_sql,
                "shared_tokens": sum(e["usage"]["total_tokens"] for e in traces[guard][:calls]),
                "first_difference": first[ecc]["decision"] if first else None,
                "first_codes": (first[ecc].get("codes") or [first[ecc]["code"]]) if first else [],
                "arms": metrics,
            })
    actual = set((root / "pairs").glob("*/*--*.json"))
    trial.require(not missing, f"{len(missing)} incomplete pairs: {', '.join(missing)}")
    trial.require(actual == expected, "Unexpected pair inventory")
    current = [db for key, db in freeze["databases"].items() if key != "smoke"]
    historical = {t["database"]: freeze["databases"][t["db_key"]]["historical_schema"] for t in freeze["tasks"]}
    return {
        "freeze_sha256": identity,
        "distinct_tasks": len(gold),
        "task_conditions": len(freeze["tasks"]),
        "warmup": {
            "current_metadata_receipts": sum(len(d["metadata_cache"]) for d in current),
            "current_metadata_queries": 2 * sum(len(d["metadata_cache"]) for d in current),
            "historical_metadata_queries": 2 * sum(1 + len(s.splitlines()) for s in historical.values()),
        },
        "pairs": pairs,
    }


def summary(pairs: list[dict]) -> dict:
    guard, ecc = trial.ARMS
    correct = {arm: Counter() for arm in trial.ARMS}
    deltas = {}
    first = Counter()
    codes = Counter()
    outcomes = Counter()
    withheld = Counter()
    shared = Counter()
    for pair in pairs:
        is_fork = pair["first_difference"]
        first[is_fork or "none"] += 1
        codes.update(pair["first_codes"])
        a, b = (pair["arms"][arm] for arm in trial.ARMS)
        delta = int(b["correct"]) - int(a["correct"])
        outcomes[{1: "wins", 0: "ties", -1: "losses"}[delta]] += 1
        db = deltas.setdefault(pair["database"], [0, 0])
        db[0] += delta
        db[1] += 1
        shared.update({k: pair[k] for k in ("shared_calls", "shared_sql", "shared_tokens")})
        if b["ecc_gold_rejections"]:
            withheld["episodes"] += 1
            withheld["final_correct" if b["correct"] else "final_incorrect"] += 1
        for arm in trial.ARMS:
            correct[arm].update(pair["arms"][arm])
    delta_pp = 100 * (outcomes["wins"] - outcomes["losses"]) / len(pairs)
    return {
        "paired_evaluations": len(pairs),
        "database_count": len(deltas),
        "database_deltas": deltas,
        "accuracy_delta_pp": delta_pp,
        "database_sign_flip_p": sign_flip([delta for delta, _ in deltas.values()]),
        "outcomes": {k: outcomes[k] for k in ("wins", "losses", "ties")},
        "first_difference": dict(first),
        "first_ecc_codes": dict(codes),
        "withheld_gold": {k: withheld[k] for k in ("episodes", "final_correct", "final_incorrect")},
        "arms": {arm: dict(totals) for arm, totals in correct.items()},
        "shared": dict(shared),
        "physical_online": {
            "actor_calls": correct[guard]["actor_calls"] + correct[ecc]["actor_calls"] - shared["shared_calls"],
            "environment_queries": correct[guard]["environment_queries"] + correct[ecc]["environment_queries"] - shared["shared_sql"],
            "total_tokens": correct[guard]["total_tokens"] + correct[ecc]["total_tokens"] - shared["shared_tokens"],
        },
    }


def full_summary(data: dict) -> dict:
    pairs = data["pairs"]
    groups = {}
    for condition in ("post_migration", "scaled", "unchanged"):
        cohort = [p for p in pairs if p["condition"] == condition]
        groups[condition] = {
            **summary(cohort),
            "by_model": {m: summary([p for p in cohort if p["model"] == m]) for m in trial.MODELS},
        }
    return {
        **{key: value for key, value in data.items() if key != "pairs"},
        "paired_evaluations": len(pairs),
        "policy_episodes": 2 * len(pairs),
        "groups": groups,
        "currency_gap_change_pp": groups["scaled"]["accuracy_delta_pp"] - groups["unchanged"]["accuracy_delta_pp"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run-dir", type=Path)
    source.add_argument("--inputs", type=Path)
    parser.add_argument("--write-inputs", type=Path)
    result = parser.add_mutually_exclusive_group()
    result.add_argument("--output", type=Path)
    result.add_argument("--check", type=Path)
    args = parser.parse_args()
    data = collect(args.run_dir) if args.run_dir else common.read_json(args.inputs)
    if args.write_inputs:
        common.write_json(args.write_inputs, data)
    totals = full_summary(data)
    if args.output:
        common.write_json(args.output, totals)
    if args.check:
        trial.require(totals == common.read_json(args.check), "Tracked summary differs from recomputation")
    print(json.dumps(totals, ensure_ascii=False))


if __name__ == "__main__":
    main()
