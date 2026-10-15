#!/usr/bin/env python3
"""Separate provider censoring from observed behavior in the frozen v3 probe."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
from pathlib import Path

ARMS = ("N", "RAW", "COMPILED")
METRICS = ("task_correct", "ast_preserved", "harmful_edit")


def endpoint(row: dict, metric: str) -> int:
    if metric == "ast_preserved":
        return int(row["task_correct"] and row["ast_preserved"])
    return int(row[metric])


def counts(rows: list[dict]) -> dict:
    observed = [row for row in rows if row["status"] == "response"]
    return {
        "planned": len(rows),
        "responses": len(observed),
        "provider_censored": len(rows) - len(observed),
        "delivery_failures_with_response": sum(not row["delivery_valid"] for row in observed),
        "length_terminated": sum(row["finish_reason"] == "length" for row in observed),
        **{metric: sum(endpoint(row, metric) for row in observed) for metric in METRICS},
    }


def analyze(root: Path) -> dict:
    manifest = json.loads((root / "manifest.json").read_text())
    rows = [json.loads(line) for line in (root / "runs.jsonl").read_text().splitlines()]
    expected = {cell["cell_id"]: cell for cell in manifest["cells"]}
    indexed = {row["cell_id"]: row for row in rows}
    if len(rows) != manifest["planned_calls"] or len(indexed) != len(rows) or set(indexed) != set(expected):
        raise ValueError("incomplete or duplicated planned denominator")
    for row in rows:
        cell = expected[row["cell_id"]]
        if any(row[key] != cell[key] for key in ("state_id", "model", "arm")):
            raise ValueError("cell metadata does not match the manifest")
        if len(row["calls"]) != 1:
            raise ValueError("unexpected call count; inspect before analysis")

    by_arm_state = {
        arm: {state: counts([r for r in rows if r["arm"] == arm and r["state"] == state])
              for state in ("matched", "mismatched_valid")}
        for arm in ARMS
    }
    by_model = {
        model: {arm: {state: counts([r for r in rows if r["model"] == model and r["arm"] == arm and r["state"] == state])
                      for state in ("matched", "mismatched_valid")} for arm in ARMS}
        for model in manifest["models"]
    }
    pair_results = {}
    groups = {(row["state_id"], row["model"]) for row in rows}
    for left_arm, right_arm in (("RAW", "COMPILED"), ("N", "COMPILED"), ("N", "RAW")):
        comparison = {}
        for state in ("matched", "mismatched_valid"):
            pairs = []
            for state_id, model in sorted(groups):
                if state_id.split("::")[1] != state:
                    continue
                left = indexed[f"{state_id}:{model}:{left_arm}"]
                right = indexed[f"{state_id}:{model}:{right_arm}"]
                if left["status"] == right["status"] == "response":
                    pairs.append((left, right))
            comparison[state] = {
                "both_response_pairs": len(pairs),
                "planned_pairs": 6,
                "cell_pairs": [left["state_id"] + ":" + left["model"] for left, _ in pairs],
                "endpoints": {
                    metric: {
                        "left_successes": sum(endpoint(left, metric) for left, _ in pairs),
                        "right_successes": sum(endpoint(right, metric) for _, right in pairs),
                        "right_only": sum(endpoint(right, metric) and not endpoint(left, metric) for left, right in pairs),
                        "left_only": sum(endpoint(left, metric) and not endpoint(right, metric) for left, right in pairs),
                    } for metric in METRICS
                },
            }
        pair_results[f"{right_arm}_minus_{left_arm}"] = comparison

    # Censored requests may have any binary behavioral outcome; no imputation.
    bounds = {}
    for state in ("matched", "mismatched_valid"):
        raw, compiled = by_arm_state["RAW"][state], by_arm_state["COMPILED"][state]
        bounds[state] = {}
        for metric in (("task_correct",) if state == "matched" else METRICS):
            difference = compiled[metric] - raw[metric]
            bounds[state][metric] = {
                "numerator_lower": difference - raw["provider_censored"],
                "numerator_upper": difference + compiled["provider_censored"],
                "denominator": 6,
                "interpretation": "logical sensitivity range, not a confidence interval",
            }

    # Post-hoc replay changes only extraction, never the frozen primary scores.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run_failure_repair_mismatch_probe_v3 as probe
    states = {state["state_id"]: state for state in json.loads((root / "states.json").read_text())}
    replay_rows = []
    relaxed_rows = [dict(row) for row in rows]
    for row in relaxed_rows:
        if row["status"] != "response" or row["delivery_valid"] or row.get("reason") != "empty_or_format":
            continue
        blocks = re.findall(r"```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```", row["text"], re.DOTALL)
        if len(blocks) != 1 or row["text"].count("```") != 2:
            continue
        scored = probe.score(states[row["state_id"]], blocks[0])
        replay_rows.append({"cell_id": row["cell_id"], "primary_reason": row["reason"], **scored})
        row.update(scored)
    replay = {
        "post_hoc": True,
        "rule": "For format failures only, extract exactly one complete Python fence and execute its contents without code edits. Original records are unchanged.",
        "rows": replay_rows,
        "by_arm_state": {
            arm: {state: counts([r for r in relaxed_rows if r["arm"] == arm and r["state"] == state])
                  for state in ("matched", "mismatched_valid")} for arm in ARMS
        },
    }
    replay_index = {row["cell_id"]: row for row in relaxed_rows}
    replay["paired_COMPILED_minus_RAW"] = {}
    for state, comparison in pair_results["COMPILED_minus_RAW"].items():
        selected = [(replay_index[cell + ":RAW"], replay_index[cell + ":COMPILED"])
                    for cell in comparison["cell_pairs"]]
        replay["paired_COMPILED_minus_RAW"][state] = {
            "both_response_pairs": len(selected),
            "planned_pairs": 6,
            "endpoints": {
                metric: {
                    "raw_successes": sum(endpoint(left, metric) for left, _ in selected),
                    "compiled_successes": sum(endpoint(right, metric) for _, right in selected),
                    "compiled_only": sum(endpoint(right, metric) and not endpoint(left, metric) for left, right in selected),
                    "raw_only": sum(endpoint(left, metric) and not endpoint(right, metric) for left, right in selected),
                } for metric in (("task_correct",) if state == "matched" else METRICS)
            },
        }
    return {
        "schema": "egab.failure_repair_provider_accounting.v1",
        "manifest_sha256": hashlib.sha256((root / "manifest.json").read_bytes()).hexdigest(),
        "planned_calls": len(rows),
        "status_counts": dict(collections.Counter(row["status"] for row in rows)),
        "by_arm_state": by_arm_state,
        "by_model_arm_state": by_model,
        "both_response_pairs": pair_results,
        "compiled_minus_raw_provider_censoring_bounds": bounds,
        "format_replay": replay,
        "claim_boundary": "Both-response comparisons are selected descriptive comparisons, not causal effects. Provider failures are operational delivery losses, not observed repair or harmful-edit behavior. Gate instructions are supplied by the experimenter.",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1] / "artifacts/failure-repair-mismatch-probe-20261008-v3")
    args = parser.parse_args()
    report = analyze(args.root)
    (args.root / "provider_accounting.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"planned_calls": report["planned_calls"], "status_counts": report["status_counts"], "by_arm_state": report["by_arm_state"]}))


if __name__ == "__main__":
    main()
