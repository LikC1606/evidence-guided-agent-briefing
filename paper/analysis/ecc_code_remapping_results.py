#!/usr/bin/env python3
"""Grade code-remapping triplets and report evidence-check reach."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

import ecc_code_remapping as study
import ecc_retry_control_results as scoring
from ecc_retry_control import ARMS, GENERIC, GUARD, TARGETED, common, require, semantic


def check_inputs(root: Path) -> tuple[dict, str]:
    freeze, identity = study.load_frozen(root)
    pairs = {}
    for task in freeze["tasks"]:
        variants = pairs.setdefault(task["id"], {})
        require(task["condition"] not in variants, "Duplicate task condition")
        variants[task["condition"]] = task
    for key, variants in pairs.items():
        require(set(variants) == set(study.CONDITIONS), f"Missing paired condition: {key}")
        before, after = (variants[condition] for condition in reversed(study.CONDITIONS))
        left, right = (freeze["databases"][task["db_key"]] for task in (before, after))
        require(semantic.prompt(before, left) == semantic.prompt(after, right), f"Prompt differs: {key}")
        require(left["metadata_cache"] == right["metadata_cache"], f"Metadata admission differs: {key}")
    return freeze, identity


def collect(root: Path) -> dict:
    freeze, identity = check_inputs(root)
    data = scoring.collect(root, load_frozen=lambda _: (freeze, identity))
    data["warmup"] = freeze["warmup"]
    diagnostics = common.read_json(root / "task-diagnostics.json")
    for row in data["triplets"]:
        path = root / "triplets" / row["model"] / f"{semantic.task_key(row)}.json"
        guard = common.read_json(path)["arms"][GUARD]
        table = study.DATABASES[row["database"]].dictionary
        has_dictionary = re.compile(r"\b" + re.escape(table) + r"\b", re.I)
        row["guard_read_dictionary"] = any(
            event["decision"] == "environment_sql" and has_dictionary.search(event["content"])
            and "\n\nERROR:" not in event["observation"]
            for event in guard["trace"]
        )
        row["guard_matches_old_sql"] = common.terminal_match(
            guard["submitted"], diagnostics[row["id"]][row["condition"]]["stale"]
        )
    return data


def summarize(rows: list[dict]) -> dict:
    wrong = [row for row in rows if not row["arms"][GUARD]["correct"]]
    reviewed_wrong = [row for row in wrong if row["fork_codes"]]
    reviewed_correct = sum(bool(row["fork_codes"]) and row["arms"][GUARD]["correct"] for row in rows)
    return {
        **scoring.summarize(rows),
        "coverage": {
            "wrong_guard": len(wrong),
            "reviewed_wrong_guard": len(reviewed_wrong),
            "correct_guard": len(rows) - len(wrong),
            "reviewed_correct_guard": reviewed_correct,
            "recovered_from_wrong_review": {
                arm: sum(row["arms"][arm]["correct"] for row in reviewed_wrong)
                for arm in (GENERIC, TARGETED)
            },
        },
        "guard_trace": {
            "episodes_with_dictionary_query": sum(row["guard_read_dictionary"] for row in rows),
            "unreviewed_errors_matching_old_sql": sum(
                row["guard_matches_old_sql"] and not row["fork_codes"] for row in wrong
            ),
        },
    }


def analysis(data: dict) -> dict:
    rows = data["triplets"]
    groups = {}
    for condition in study.CONDITIONS:
        selected = [row for row in rows if row["condition"] == condition]
        groups[condition] = {
            **summarize(selected),
            "by_model": {model: summarize([row for row in selected if row["model"] == model])
                         for model in common.MODELS},
            "by_database": {name: summarize([row for row in selected if row["database"] == name])
                            for name in data["databases"]},
        }
    return {
        **{key: val for key, val in data.items() if key != "triplets"},
        "triplets": len(rows),
        "policy_episodes": len(rows) * len(ARMS),
        "primary": groups["remapped"]["comparisons"]["targeted_vs_generic"],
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
