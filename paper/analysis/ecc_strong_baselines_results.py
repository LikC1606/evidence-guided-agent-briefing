#!/usr/bin/env python3
"""Recompute the aligned five-policy comparison from frozen receipts."""

from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

import ecc_independent_probe as probe
from ecc_retry_control import ARMS, GUARD, TARGETED, common, require
from ecc_retry_control_results import collect as collect_original, compare


METADATA = "metadata_rewrite"
POLICIES = (*ARMS, probe.ARM, METADATA)
GROUPS = {"money": ("scaled", "unchanged"), "codes": ("remapped", "unchanged")}


def same_value(answer, proposal):
    if answer is None or proposal is None:
        return answer is proposal
    try:
        return Decimal(answer.strip().strip("'\"").replace(",", "")) == Decimal(
            proposal.strip().strip("'\"").replace(",", ""))
    except InvalidOperation:
        return answer.strip().casefold() == proposal.strip().casefold()


def measure(answer, target, proposal, guard_correct, calls, sql, tokens):
    correct = common.terminal_match(answer, target)
    return {
        "correct": correct,
        "wrong": answer is not None and not correct,
        "withheld": answer is None,
        "corrected": not guard_correct and correct,
        "harmed": guard_correct and not correct,
        "unchanged": same_value(answer, proposal),
        "model_calls": calls,
        "environment_queries": sql,
        "total_tokens": tokens,
    }


def collect(probe_root, metadata_root):
    probe_sha = common.digest(probe_root / "freeze.json")
    symbolic = {}
    for row in common.read_json(metadata_root / "scored.json"):
        key = (row["study"], row["model"], row["id"], row["condition"])
        require(key not in symbolic, f"Duplicate metadata result: {key}")
        symbolic[key] = row
    old = {}
    for study, root, freeze, source in probe.inputs(probe_root):
        original = collect_original(root, load_frozen=lambda _: (freeze, source["freeze_sha256"]))
        gold = common.read_json(root / "gold-local.json")
        require(common.digest(root / "gold-local.json") == freeze["artifacts"]["gold-local.json"],
                f"Gold differs from the original freeze: {study}")
        old[study] = (gold, {(row["model"], row["id"], row["condition"]): row
                             for row in original["triplets"]})
    rows = []
    expected = set()
    for model in common.MODELS:
        for study, root, freeze, task, guard, digest in probe.jobs(probe_root, model):
            tid, condition, database = (task[key] for key in ("id", "condition", "database"))
            path = probe.review_path(probe_root, study, model, task)
            expected.add(path)
            reviewed = common.read_json(path)
            require((reviewed["freeze_sha256"], reviewed["guard_sha256"], reviewed["study"], reviewed["model"],
                     reviewed["id"], reviewed["condition"], reviewed["database"])
                    == (probe_sha, digest, study, model, tid, condition, database), f"Review identity differs: {path}")

            engines = common.engine(root / "frozen-engine")
            reply_iter = iter(reviewed["trace"])

            def recorded_reply(_messages):
                item = next(reply_iter)
                return item["reply"], item["usage"], item["finish"]

            replayed = probe.rollout(root, task, freeze["databases"][task["db_key"]], guard,
                                     engines, recorded_reply)
            require(all(reviewed[key] == value for key, value in replayed.items()), f"Review differs on replay: {path}")
            require(next(reply_iter, None) is None, f"Unused recorded replies: {path}")
            proposal = guard["submitted"]
            gold, paired = old[study]
            target = gold[tid]
            original = paired[model, tid, condition]
            original_correct = original["arms"][GUARD]["correct"]
            original_path = probe.trace_path(root, model, task)
            original_trace = common.read_json(original_path)["arms"]
            arms = {}
            for arm in ARMS:
                metrics = original["arms"][arm]
                arms[arm] = measure(original_trace[arm]["submitted"], target, proposal, original_correct,
                                    metrics["actor_calls"], metrics["environment_queries"], metrics["total_tokens"])
            guard_stats = arms[GUARD]
            trace = reviewed["trace"]
            arms[probe.ARM] = measure(
                reviewed["submitted"], target, proposal, original_correct, guard_stats["model_calls"] + len(trace),
                guard_stats["environment_queries"] + sum(e["decision"] == "environment_sql" for e in trace),
                guard_stats["total_tokens"] + sum(e["usage"]["total_tokens"] for e in trace),
            )
            label = "amount" if study == "money" else "code"
            repair = symbolic.pop((label, model, tid, condition))
            require((repair["database"], repair["source_triplet_sha256"], repair["guard_answer"])
                    == (database, original["receipt_sha256"], proposal), f"Metadata prefix differs: {path}")
            require(repair["total_sql"] == (guard_stats["environment_queries"] + repair["extra_sql"])
                    and repair["extra_sql"] == sum(event["status"] == "executed" for event in repair["events"])
                    and repair["actor_calls"] == guard_stats["model_calls"]
                    and repair["actor_tokens"]["total_tokens"] == guard_stats["total_tokens"],
                    f"Metadata cost differs: {path}")
            arms[METADATA] = measure(repair["answer"], target, proposal, original_correct,
                                     guard_stats["model_calls"], repair["total_sql"], guard_stats["total_tokens"])
            for arm in ARMS + (METADATA,):
                expected_correct = repair["correct"]["metadata" if arm == METADATA else arm]
                require(arms[arm]["correct"] == expected_correct, f"Policy score differs: {path} {arm}")
            for arm in POLICIES:
                require(arms[arm]["model_calls"] <= common.CALL_CAP
                        and arms[arm]["environment_queries"] <= common.SQL_CAP, f"Policy exceeded caps: {path} {arm}")
            rows.append({
                "study": study, "id": tid, "condition": condition, "database": database, "model": model,
                "guard_sha256": digest, "review_sha256": common.digest(path), "arms": arms,
                "ecc_triggered": bool(original["fork_codes"]), "probe_termination": reviewed["termination"],
                "probe_executed_sql": any(e["decision"] == "environment_sql" for e in trace),
                "metadata_decision": repair["reason"],
            })
    require(not symbolic and set(probe_root.glob("reviews/*/*/*.json")) == expected,
            "Policy inventories differ")
    return {"probe_freeze_sha256": probe_sha,
            "metadata_freeze_sha256": common.digest(metadata_root / "freeze.json"), "rows": rows}


def summarize(rows):
    totals = {arm: Counter() for arm in POLICIES}
    for row in rows:
        for arm in POLICIES:
            totals[arm].update(row["arms"][arm])
    for metrics in totals.values():
        require(metrics["correct"] + metrics["wrong"] + metrics["withheld"] == len(rows),
                "Inconsistent answer totals")
        for field in ("model_calls", "environment_queries", "total_tokens"):
            metrics[f"extra_{field}"] = metrics[field] - totals[GUARD][field]
    return {
        "n": len(rows),
        "arms": {arm: dict(stats) for arm, stats in totals.items()},
        "probe_episodes_with_extra_sql": sum(row["probe_executed_sql"] for row in rows),
        "versus_targeted": {arm: compare(rows, TARGETED, arm) for arm in (probe.ARM, METADATA)},
        "corrected_ecc_misses": {arm: sum(not row["ecc_triggered"] and row["arms"][arm]["corrected"]
                                         for row in rows) for arm in (probe.ARM, METADATA)},
    }


def analyze(data):
    groups = {}
    for study, conditions in GROUPS.items():
        groups[study] = {}
        for condition in conditions:
            group = [row for row in data["rows"] if row["study"] == study and row["condition"] == condition]
            groups[study][condition] = {
                **summarize(group),
                "by_model": {model: summarize([row for row in group if row["model"] == model])
                             for model in common.MODELS},
            }
    return {
        "probe_freeze_sha256": data["probe_freeze_sha256"],
        "metadata_freeze_sha256": data["metadata_freeze_sha256"],
        "histories": len(data["rows"]),
        "groups": groups,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--probe", type=Path)
    source.add_argument("--inputs", type=Path)
    parser.add_argument("--metadata", type=Path)
    parser.add_argument("--write-inputs", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check", type=Path)
    args = parser.parse_args()
    data = collect(args.probe, args.metadata) if args.probe else common.read_json(args.inputs)
    if args.write_inputs:
        common.write_json(args.write_inputs, data)
    result = analyze(data)
    if args.output:
        common.write_json(args.output, result)
    if args.check:
        require(result == common.read_json(args.check), f"Result differs from {args.check}")
    for study, conditions in result["groups"].items():
        for condition, group in conditions.items():
            print(study, condition, {arm: stats["correct"] for arm, stats in group["arms"].items()}, "/", group["n"])


if __name__ == "__main__":
    main()
