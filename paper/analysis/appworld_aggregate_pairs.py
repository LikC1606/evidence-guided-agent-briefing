#!/usr/bin/env python3
"""Package anonymous scenario counts and recompute exact paired intervals."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path


FORMAT = "appworld-paired-scenarios-v1"
DATA_VERSION = "0.1.0"
VARIANTS = 3
SPLITS = {
    "test_normal": (168, "c3af41497b6f2f0860a2ff8c09b335dca527e2cf48e59b4aabdb301b6b68db8f"),
    "test_challenge": (417, "3c32b481042ac97f7d3477d53f5d196245c885c438d652944edc8a9a28e0f028"),
}
PAGINATION_CONTRASTS = {
    "commit-page-check": "commit-page-check-receipt",
    "commit-page-check-history": "commit-page-check-receipt",
}
CONTRASTS = {
    "qwen3.5-27b": PAGINATION_CONTRASTS,
    "qwen3.5-9b": PAGINATION_CONTRASTS,
    "qwen3.5-4b": PAGINATION_CONTRASTS,
    "qwen3.5-2b": PAGINATION_CONTRASTS,
    "qwen3-8b": PAGINATION_CONTRASTS,
    "qwen2.5-7b-instruct": PAGINATION_CONTRASTS,
    "qwen3-4b-instruct-2507": PAGINATION_CONTRASTS,
    "gemma-4-e4b-it": PAGINATION_CONTRASTS,
    "ministral-3-8b-instruct-2512": PAGINATION_CONTRASTS,
    "gemma-4-31b-it": {
        "selective-status": "selective-pagination",
        "commit-page-check": "commit-page-check-receipt",
    },
}
PATTERN_FIELDS = ("both_pass", "treatment_only", "control_only", "neither")
METRICS = ("tgc", "sgc")


def load_hashed_json(path):
    raw = path.read_bytes()
    return json.loads(raw), sha256(raw).hexdigest()


def load_grades(path, expected_digest, task_ids):
    records, digest = load_hashed_json(path)
    if digest != expected_digest:
        raise ValueError(f"The results at {path} differ from the audited bytes.")
    grades = {}
    for row in records:
        task_id = row["task_id"]
        if task_id in grades or "error" in row or type(row.get("success")) is not bool:
            raise ValueError(f"Duplicate task or missing native grade in {path}.")
        grades[task_id] = row["success"]
    if grades.keys() != set(task_ids):
        raise ValueError(f"The grades at {path} do not cover the official split.")
    return grades


def exact_interval(weights, num_scenarios, pairs):
    """Use inverse CDF percentiles on all ordered scenario resamples."""
    distribution = {0: 1}
    for _ in range(num_scenarios):
        next_distribution = defaultdict(int)
        for subtotal, sequences in distribution.items():
            for delta, count in weights.items():
                next_distribution[subtotal + delta] += sequences * count
        distribution = next_distribution

    target = num_scenarios ** num_scenarios
    bounds = []
    cumulative = 0
    for subtotal, sequences in sorted(distribution.items()):
        cumulative += sequences
        if not bounds and 40 * cumulative >= target:
            bounds.append(100 * subtotal / pairs)
        if 40 * cumulative >= 39 * target:
            bounds.append(100 * subtotal / pairs)
            break
    return bounds


def score_patterns(histogram, metric):
    control_successes = treatment_successes = wins = losses = 0
    weights = Counter()
    num_scenarios = sum(histogram.values())
    pairs = num_scenarios * (VARIANTS if metric == "tgc" else 1)
    for (both, treatment_only, control_only, _), count in histogram.items():
        control = both + control_only
        treatment = both + treatment_only
        if metric == "sgc":
            control = int(control == VARIANTS)
            treatment = int(treatment == VARIANTS)
            treatment_only = int(treatment > control)
            control_only = int(control > treatment)
        control_successes += control * count
        treatment_successes += treatment * count
        wins += treatment_only * count
        losses += control_only * count
        weights[treatment - control] += count
    return {
        "pairs": pairs,
        "scenario_clusters": num_scenarios,
        "control_successes": control_successes,
        "treatment_successes": treatment_successes,
        "wins": wins,
        "losses": losses,
        "ties": pairs - wins - losses,
        "delta_pp": 100 * (wins - losses) / pairs,
        "exact_ci95_pp": exact_interval(weights, num_scenarios, pairs),
    }


def interval_direction(interval):
    lo, hi = interval
    if lo > 0:
        return "positive"
    if hi < 0:
        return "negative"
    return "includes_zero"


def leave_one_scenario_out_tgc(histogram):
    deltas = []
    intervals_include_zero = 0
    for pattern, count in histogram.items():
        remaining = dict(histogram)
        if count > 1:
            remaining[pattern] -= 1
        else:
            del remaining[pattern]
        result = score_patterns(remaining, "tgc")
        deltas.append(result["delta_pp"])
        if interval_direction(result["exact_ci95_pp"]) == "includes_zero":
            intervals_include_zero += count
    return {
        "effect_range_pp": [min(deltas), max(deltas)],
        "intervals_include_zero": intervals_include_zero,
        "scenarios": sum(histogram.values()),
    }


def summarize(artifact):
    split, model = artifact["split"], artifact["model"]
    num_tasks, split_digest = SPLITS[split]
    control, treatment = artifact["control"], artifact["treatment"]
    contrasts = CONTRASTS[model]
    if (artifact["format"] != FORMAT or artifact["data_version"] != DATA_VERSION
            or artifact["split_sha256"] != split_digest
            or control not in contrasts or contrasts[control] != treatment):
        raise ValueError("Artifact settings do not match the supported official contrast.")

    histogram = {}
    for row in artifact["scenario_patterns"]:
        pattern = tuple(row[key] for key in PATTERN_FIELDS)
        frequency = row["scenarios"]
        if (any(type(value) is not int or value < 0 for value in pattern)
                or sum(pattern) != VARIANTS or pattern in histogram
                or type(frequency) is not int or frequency < 1):
            raise ValueError("Expected distinct valid scenario patterns with positive multiplicity.")
        histogram[pattern] = frequency
    if VARIANTS * sum(histogram.values()) != num_tasks:
        raise ValueError("Scenario count does not cover the official split.")

    summary = {"split": split, "model": model, "control": control, "treatment": treatment}
    for metric in METRICS:
        result = score_patterns(histogram, metric)
        frozen = artifact["frozen_ci95_pp"][metric]
        lo, hi = frozen
        if not (-100 <= lo <= hi <= 100):
            raise ValueError("Invalid archived percentile interval.")
        exact = result["exact_ci95_pp"]
        result["frozen_ci95_pp"] = frozen
        result["exact_minus_frozen_pp"] = [x - y for x, y in zip(exact, frozen, strict=True)]
        result["same_interval_direction"] = interval_direction(exact) == interval_direction(frozen)
        summary[metric] = result
    summary["leave_one_scenario_out_tgc"] = leave_one_scenario_out_tgc(histogram)
    return summary


def build(audit_path, split_file, run_dir, control=None):
    from appworld_agent_results import load_split

    audit, audit_digest = load_hashed_json(audit_path)
    split = audit["split"]
    model = audit["settings"]["model"]
    num_tasks, expected_split_digest = SPLITS[split]
    contrasts = CONTRASTS[model]
    control = next(iter(contrasts)) if control is None else control
    if control not in contrasts:
        raise ValueError(f"Unknown control for {model}: {control}")
    treatment = contrasts[control]
    task_ids, scenarios, split_digest = load_split(split_file)
    if (split_file.stem != split or split_digest != expected_split_digest
            or audit["settings"]["split_sha256"] != split_digest
            or audit["settings"]["data_version"] != DATA_VERSION
            or any(len(group) != VARIANTS for group in scenarios.values())
            or audit["native_grades_audited"] != num_tasks * len(audit["arms"])):
        raise ValueError("Expected an audited whole split with three variants per scenario.")

    result_digests = {arm: audit["results_sha256"][arm] for arm in (control, treatment)}
    grades = {arm: load_grades(run_dir / arm / "results.json", digest, task_ids)
              for arm, digest in result_digests.items()}
    histogram = Counter()
    for group in scenarios.values():
        pairs = Counter((grades[control][task], grades[treatment][task]) for task in group)
        histogram[
            pairs[True, True], pairs[False, True], pairs[True, False], pairs[False, False]
        ] += 1
    frozen = audit["comparisons"][f"{treatment}_vs_{control}"]
    artifact = {
        "format": FORMAT,
        "data_version": DATA_VERSION,
        "split": split,
        "split_sha256": split_digest,
        "model": model,
        "control": control,
        "treatment": treatment,
        "audit_sha256": audit_digest,
        "results_sha256": result_digests,
        "frozen_bootstrap_samples": frozen["bootstrap_samples"],
        "frozen_bootstrap_seed": frozen["bootstrap_seed"],
        "frozen_ci95_pp": {metric: frozen[metric]["ci95_pp"] for metric in METRICS},
        "scenario_patterns": [
            {**dict(zip(PATTERN_FIELDS, pattern, strict=True)), "scenarios": count}
            for pattern, count in sorted(histogram.items())
        ],
    }
    summary = summarize(artifact)
    for metric in METRICS:
        actual, expected = summary[metric], frozen[metric]
        counts_match = all(actual[key] == expected[key]
                           for key in ("pairs", "scenario_clusters", "wins", "losses", "ties"))
        arms_match = all(
            (actual[f"{role}_successes"], actual["pairs"]) ==
            (audit["arms"][arm][metric]["successes"], audit["arms"][arm][metric]["count"])
            for role, arm in (("control", control), ("treatment", treatment))
        )
        if (not counts_match or not arms_match
                or not math.isclose(actual["delta_pp"], expected["delta_pp"], abs_tol=1e-10)):
            raise ValueError(f"Recomputed {metric} does not match the archived audit.")
    return artifact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="Package a whole-split audited contrast")
    for arg in ("audit", "split-file", "run-dir", "out"):
        builder.add_argument("--" + arg, required=True, type=Path)
    builder.add_argument("--control", help="Choose the arm compared with receipts")
    reader = commands.add_parser("summarize", help="Recompute both metrics using the packaged data")
    reader.add_argument("artifact", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "build":
            artifact = build(args.audit, args.split_file, args.run_dir, args.control)
            with args.out.open("x", encoding="utf-8") as output:
                json.dump(artifact, output, indent=2)
                output.write("\n")
        else:
            artifact, _ = load_hashed_json(args.artifact)
            print(json.dumps(summarize(artifact), indent=2))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
