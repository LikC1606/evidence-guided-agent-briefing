#!/usr/bin/env python3
"""Score the frozen matched-stage trajectories and recompute their summary."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import ecc_matched_stage as run
from epistemic_coverage_contract import quantile


BOOTSTRAP_DRAWS = 20_000
BOOTSTRAP_SEED = 20261118
STATS = (
    "environment_queries", "actor_calls", "verifier_calls", "cache_hits",
    "forward_interventions", "answer_rejections", "prompt_tokens", "completion_tokens", "total_tokens",
)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def compact_episode(episode: dict, target, prompt_hash: str) -> dict:
    events = episode["trace"]
    decisions = Counter(e["decision"] for e in events)
    answer = episode["submitted"]
    require(episode["initial_prompt_sha256"] == prompt_hash, "Episode prompt differs from freeze")
    require(0 < len(events) == episode["actor_calls"] <= run.CALL_CAP, "Invalid actor call count")
    for field, decision, cap in (
        ("environment_queries", "environment_sql", run.SQL_CAP),
        ("answer_rejections", "answer_rejected", run.REJECT_CAP),
        ("forward_interventions", "query_intercepted", 6),
        ("cache_hits", "cache_hit", run.CALL_CAP),
    ):
        require(episode[field] == decisions[decision] <= cap, f"Invalid {field}")
    require(episode["verifier_calls"] == 0, "Unexpected verifier call")
    if episode["arm"] == run.ARMS[0]:
        require(episode["forward_interventions"] == 0, "Guard arm got an ECC intervention")
    if answer is None:
        require(
            episode["termination"] == "actor_call_limit" and len(events) == run.CALL_CAP and not decisions["submitted"],
            "Unexpected episode without a submitted answer",
        )
    else:
        require(
            episode["termination"] == "submitted" and decisions["submitted"] == 1
            and events[-1]["decision"] == "submitted" and events[-1]["content"] == answer,
            "Graded answer does not match the submission",
        )
    for key, count in episode["tokens"].items():
        require(count == sum(e["usage"][key] for e in events), f"Invalid {key} accounting")
    flat = {**episode, **episode["tokens"]}
    return {
        "correct": run.terminal_match(answer, target),
        **{key: flat[key] for key in STATS},
        "unsubmitted": answer is None,
        "format_retries": decisions["format_retry"],
    }


def collect(root: Path) -> dict:
    f, frozen_hash = run.load_frozen(root)
    gold = run.read_json(root / "gold-local.json")
    require(set(gold) == {t["id"] for t in f["tasks"]}, "Task labels differ from freeze")
    pairs = []
    expected = set()
    for model in f["models"]:
        for task in f["tasks"]:
            prompt = run.actor_prompt(task, f["databases"][task["db"]])
            prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
            arms = {}
            for arm in f["arms"]:
                path = root / "episodes" / model / f"{task['id']}--{arm}.json"
                expected.add(path)
                ep = run.read_json(path)
                require(
                    (ep["freeze_sha256"], ep["model"], ep["arm"], ep["id"], ep["database"])
                    == (frozen_hash, model, arm, task["id"], task["db"]),
                    f"Unexpected episode identity: {path}",
                )
                arms[arm] = {"receipt_sha256": run.digest(path), **compact_episode(ep, gold[task["id"]], prompt_hash)}
            pairs.append({"id": task["id"], "database": task["db"], "model": model, "arms": arms})
    actual = set((root / "episodes").glob("*/*--*.json"))
    require(actual == expected, "Unexpected rollout inventory")
    metadata_receipts = sum(len(db["metadata_cache"]) for db in f["databases"].values())
    return {
        "freeze_sha256": frozen_hash,
        "unique_tasks": len(f["tasks"]),
        "database_count": len(f["databases"]),
        "shared_stage_metadata_receipts": metadata_receipts,
        # The frozen builder reads the catalog and column info for both the schema and the cache.
        "shared_stage_metadata_queries": 2 * metadata_receipts,
        "paired_model_tasks": len(pairs),
        "episodes": len(actual),
        "pairs": pairs,
    }


def sign_flip(deltas: list[int]) -> float:
    # Dynamic convolution is equivalent to enumerating all database-level sign flips.
    counts = Counter({0: 1})
    for delta in deltas:
        next_counts = Counter()
        for partial, n in counts.items():
            next_counts[partial + delta] += n
            next_counts[partial - delta] += n
        counts = next_counts
    observed = abs(sum(deltas))
    return sum(n for value, n in counts.items() if abs(value) >= observed) / 2 ** len(deltas)


def summarize(pairs: list[dict]) -> dict:
    control, treatment = run.ARMS
    totals = {arm: Counter() for arm in run.ARMS}
    clusters = {}
    wins = losses = 0
    for pair in pairs:
        a, b = (pair["arms"][arm] for arm in run.ARMS)
        for arm in run.ARMS:
            totals[arm].update({k: pair["arms"][arm][k] for k in (*STATS, "correct", "unsubmitted", "format_retries")})
        delta = int(b["correct"]) - int(a["correct"])
        wins += delta > 0
        losses += delta < 0
        c = clusters.setdefault(pair["database"], [0, 0, 0, 0])
        c[0] += 1
        c[1] += delta
        c[2] += a["environment_queries"]
        c[3] += b["environment_queries"]

    population = [clusters[name] for name in sorted(clusters)]
    rng = random.Random(BOOTSTRAP_SEED)
    accuracy_draws, savings_draws = [], []
    for _ in range(BOOTSTRAP_DRAWS):
        draw = rng.choices(population, k=len(population))
        count, delta, control_sql, treatment_sql = map(sum, zip(*draw))
        accuracy_draws.append(100 * delta / count)
        require(control_sql > 0, "Cannot estimate relative savings against zero control SQL")
        savings_draws.append(100 * (1 - treatment_sql / control_sql))
    accuracy_draws.sort()
    savings_draws.sort()
    accuracy_ci = [quantile(accuracy_draws, q) for q in (.025, .975)]
    sql_ci = [quantile(savings_draws, q) for q in (.025, .975)]
    sql_savings = 100 * (1 - totals[treatment]["environment_queries"] / totals[control]["environment_queries"])
    p = sign_flip([c[1] for c in population])
    return {
        "pairs": len(pairs),
        "accuracy_delta_pp": 100 * (wins - losses) / len(pairs),
        "accuracy_ci95_pp": accuracy_ci,
        "database_sign_flip_p": p,
        "sql_savings_percent": sql_savings,
        "sql_savings_ci95_percent": sql_ci,
        "token_savings_percent": 100 * (1 - totals[treatment]["total_tokens"] / totals[control]["total_tokens"]),
        "ecc_wins": wins,
        "ecc_losses": losses,
        "accuracy_superiority_met": accuracy_ci[0] > 0 and p <= .05,
        "efficiency_met": accuracy_ci[0] > -3 and sql_savings >= 10 and sql_ci[0] > 0,
        "arms": {arm: dict(totals[arm]) for arm in run.ARMS},
    }


def full_summary(data: dict) -> dict:
    pairs = data["pairs"]
    by_model = {model: summarize([p for p in pairs if p["model"] == model]) for model in run.MODELS}
    return {
        **{key: value for key, value in data.items() if key != "pairs"},
        "overall": summarize(pairs),
        "by_model": by_model,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run-dir", type=Path)
    group.add_argument("--inputs", type=Path)
    parser.add_argument("--write-inputs", type=Path)
    report = parser.add_mutually_exclusive_group()
    report.add_argument("--output", type=Path)
    report.add_argument("--check", type=Path)
    args = parser.parse_args()
    data = collect(args.run_dir) if args.run_dir else run.read_json(args.inputs)
    if args.write_inputs:
        run.write_json(args.write_inputs, data)
    result = full_summary(data)
    if args.output:
        run.write_json(args.output, result)
    if args.check:
        require(result == run.read_json(args.check), "Tracked summary differs from recomputation")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
