#!/usr/bin/env python3
"""Recompute the AppWorld runtime tables from anonymous aggregate evidence."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import quantiles
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "paper/analysis"))
from appworld_aggregate_pairs import METRICS, PATTERN_FIELDS, SPLITS, score_patterns


SPLITS = SPLITS | {
    "dev": (57, "9fa976589300ea8905708257144d801d1604b06d85fb0181e381df8a3ba85001")
}
MODELS = ("qwen3.5-4b", "qwen3.5-9b")
EQUIVALENCE = (
    "identical_trajectories", "identical_native_request_logs", "identical_final_states",
)
HITS = (
    "reused_api_docs", "reused_observed_pages", "reused_observed_details",
    "reused_write_rejections", "reused_supervisor_reads",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def summarize_pair(case):
    model, split = case["model"], case["split"]
    tasks, digest = SPLITS[split]
    require(model in MODELS and case["split_sha256"] == digest
            and case["native_grades_audited"] == 2 * tasks, "Incomplete whole-split pair")

    histogram = {}
    for row in case["scenario_patterns"]:
        pattern = tuple(row[key] for key in PATTERN_FIELDS)
        frequency = row["scenarios"]
        require(
            pattern not in histogram and all(type(value) is int and value >= 0 for value in pattern)
            and sum(pattern) == 3 and type(frequency) is int and frequency > 0,
            "Invalid anonymous scenario pattern",
        )
        histogram[pattern] = frequency
    require(3 * sum(histogram.values()) == tasks, "Wrong number of paired scenarios")

    summary = {}
    for metric in METRICS:
        result = score_patterns(histogram, metric)
        expected = case["paired"][metric]
        require(all(result[key] == expected[key]
                    for key in ("pairs", "scenario_clusters", "wins", "losses", "ties"))
                and math.isclose(result["delta_pp"], expected["delta_pp"], abs_tol=1e-10)
                and all(result[f"{role}_successes"] == case["arms"][role][metric]["successes"]
                        and result["pairs"] == case["arms"][role][metric]["count"]
                        for role in ("control", "treatment")),
                f"Recomputed {metric} differs from the archived comparison")
        samples = [100 * delta / result["pairs"]
                   for delta, count in case["bootstrap_delta_counts"][metric]
                   for _ in range(count)]
        require(len(samples) == case["paired"]["bootstrap_samples"], "Wrong number of bootstrap draws")
        limits = quantiles(samples, n=40, method="inclusive")
        interval = [limits[0], limits[-1]]
        require(interval == expected["ci95_pp"], f"Recomputed {metric} bootstrap interval differs")
        result["frozen_ci95_pp"] = interval
        summary[metric] = result
    fields = (
        "study", "model", "split", "arms", "triggered", "first_review_agreement",
        "control_events", "treatment_events", "dev_first_checkpoint_followup",
    )
    return {key: case[key] for key in fields if key in case} | summary


def cache_totals(cases):
    before = sum(case["counts"]["native_dispatches_before"] for case in cases)
    after = sum(case["counts"]["native_dispatches_after"] for case in cases)
    return {
        "episodes": sum(case["scores"]["tgc"]["count"] for case in cases),
        "native_dispatches_before": before,
        "native_dispatches_after": after,
        "avoided_native_dispatches": before - after,
        "relative_reduction_pct": 100 * (before - after) / before,
    }


def summarize(evidence):
    require(evidence["format"] == "appworld-runtime-v1", "Unrecognized evidence version")
    live = {}
    cases = evidence["live"]
    for case in cases:
        key = case["study"], case["model"], case["split"]
        require(key not in live, "Duplicate live comparison")
        live[key] = summarize_pair(case)
    tests = ("test_normal", "test_challenge")
    expected = {("recovery", "qwen3.5-9b", split) for split in tests} | {
        ("successor-index", model, split) for model in MODELS for split in SPLITS
    }
    if any(study == "fresh_page_review" for study, _, _ in live):
        expected.update(("fresh_page_review", "qwen3.5-4b", split) for split in tests)
    require(live.keys() == expected, "Expected complete live comparisons")

    cache = {}
    for case in evidence["fixed_actor_cache"]:
        key = case["model"], case["split"]
        tasks, digest = SPLITS[case["split"]]
        counts = case["counts"]
        require(key not in cache and case["split_sha256"] == digest
                and case["native_grades_audited"] == 2 * tasks
                and all(case[name] == tasks for name in EQUIVALENCE)
                and case["scores"]["tgc"]["count"] == tasks
                and case["scores"]["sgc"]["count"] == tasks // 3,
                "Incomplete fixed actor comparison")
        saved = counts["native_dispatches_before"] - counts["native_dispatches_after"]
        require(saved == counts["avoided_native_dispatches"] == sum(counts.get(key, 0) for key in HITS)
                and counts["native_dispatches_before"] + counts["api_attempts_rejected_by_cell_limit"]
                == counts["logical_api_attempts"], "Cache dispatch ledger does not balance")
        cache[key] = case
    require(cache.keys() == {(model, split) for model in MODELS for split in SPLITS},
            "Expected both models and all three official cache splits")

    held_out = [row for key, row in cache.items() if key[1] != "dev"]
    combined = []
    for case in cases:
        if case["study"] != "recovery" or case["model"] != "qwen3.5-9b":
            continue
        replay = cache[case["model"], case["split"]]
        require(replay["results_sha256"]["control"] == case["results_sha256"]["treatment"]
                and all(replay["scores"][metric] == case["arms"]["treatment"][metric] for metric in METRICS),
                "Cache replay does not match the recovered trajectory")
        combined.append({
            "split": case["split"],
            "native_dispatches_before": case["arms"]["control"]["native_dispatches"],
            "native_dispatches_after": replay["counts"]["native_dispatches_after"],
        })
    before = sum(row["native_dispatches_before"] for row in combined)
    after = sum(row["native_dispatches_after"] for row in combined)
    return {
        "live": list(live.values()),
        "fixed_actor_cache": list(cache.values()),
        "complete_test_cache": cache_totals(held_out),
        "complete_test_cache_by_model": {
            model: cache_totals([row for row in held_out if row["model"] == model]) for model in MODELS
        },
        "recovery_and_cache_qwen3.5-9b": {
            "splits": combined,
            "native_dispatches_before": before,
            "native_dispatches_after": after,
            "relative_reduction_pct": 100 * (before - after) / before,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text())
    for name, digest in evidence["frozen_sha256"].items():
        require(sha256((ROOT / name).read_bytes()).hexdigest() == digest,
                f"Archived code digest differs for {name}")
    result = summarize(evidence)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
