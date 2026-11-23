#!/usr/bin/env python3
"""Audit independently generated AppWorld history and receipt rollouts."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_aggregate_pairs import SPLITS
from appworld_commit_results import audit_feedback


HISTORY = "commit-page-check-history"
RECEIPT = "commit-page-check-receipt"
ARMS = (HISTORY, RECEIPT)
FRESH_SETTINGS = {
    "guided": True,
    "review_on_page_gap": True,
    "repair_empty_action": True,
    "thinking": False,
    "reference": [],
    "model_replay": None,
    "replay_only": False,
    "smoke": 0,
    "steps": 30,
    "output_tokens": 1536,
    "apis": 800,
    "step_apis": 200,
}
CACHE_FLAGS = ("reuse_observed_pages", "reuse_observed_details", "reuse_api_docs",
               "reuse_supervisor_reads", "reuse_rejected_writes", "reuse_page_review")


def audit(run_dir, driver):
    runs = {arm: read_json(run_dir / arm / "run.json") for arm in ARMS}
    history, receipt = (runs[arm] for arm in ARMS)
    if any(history.get(k) != receipt.get(k) for k in (history.keys() | receipt.keys()) - {"out", "mode"}):
        raise ValueError("Both policies must share the runner, model, service and budgets")
    data = Path(receipt["root"]) / "data"
    split = receipt["split"]
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    if SPLITS[split] != (len(ids), digest) or any(len(group) != 3 for group in scenarios.values()):
        raise ValueError("Expected a complete official split with three variants per scenario")
    prompt_digest = sha256(Path(receipt["prompt"]).read_bytes()).hexdigest()
    driver_digest = sha256(driver.read_bytes()).hexdigest()
    expected_settings = FRESH_SETTINGS | {
        "data_version": "0.1.0", "split_sha256": digest, "task_ids": ids,
        "prompt_sha256": prompt_digest, "driver_sha256": driver_digest,
    }
    rows, traces, metrics = {}, {}, {}
    for arm, run in runs.items():
        path = run_dir / arm
        if (run["mode"] != arm or any(run.get(k) != v for k, v in expected_settings.items())
                or any(run.get(flag) for flag in CACHE_FLAGS)):
            raise ValueError(f"{arm} did not use the expected fresh review settings")
        results = path / "results.json"
        rows[arm] = load_arm(results, arm, ids, split, digest)
        if rows[arm].keys() != set(ids) or any("error" in row for row in rows[arm].values()):
            raise ValueError(f"{arm} does not have a native grade for every task")
        traces[arm] = {}
        checks = Counter()
        for task_id in ids:
            row = rows[arm][task_id]
            trace = audit_case(path / task_id, row)
            traces[arm][task_id] = trace
            checkpoints = [step["checkpoint"] for step in trace if step.get("pending")]
            if (len(trace) != row["new_model_calls"] or len(trace) > run["steps"]
                    or row["api_calls"] > run["apis"] or row["reused_api_calls"] or row["probe_api_calls"]
                    or bool(checkpoints) != row["reviewed"]
                    or bool(checkpoints) != bool(row["fork_sha256"])
                    or sorted(checkpoints) != row["checkpoints"]
                    or len(set(checkpoints)) != len(checkpoints)
                    or any(step["from_reference"] or step.get("from_model_replay")
                           or step["usage"]["completion_tokens"] > run["output_tokens"]
                           or sum(call.get("exception") != "NumRequestsLimitError"
                                  for call in step["api_calls"]) > run["step_apis"]
                           for step in trace)):
                raise ValueError(f"{arm} {task_id}: generation, checkpoint or budget mismatch")
            checks.update(checkpoints)
        metrics[arm] = summarize(rows[arm], ids, scenarios)[0] | {
            "checkpoints": dict(checks),
            "results_sha256": sha256(results.read_bytes()).hexdigest(),
        }
    audit_feedback(run_dir, ARMS, traces, runs, data, driver)
    proposals = {}
    for task_id in ids:
        control, treatment = (rows[arm][task_id] for arm in ARMS)
        left, right = control["fork_sha256"], treatment["fork_sha256"]
        if not left and not right:
            group = "neither_reviewed"
        elif not left or not right:
            group = "only_one_reviewed"
        elif left == right:
            group = "same_first_proposal"
        else:
            group = "different_first_proposals"
        proposals.setdefault(group, Counter()).update(
            tasks=1, control_passed=int(control["success"]), receipt_passed=int(treatment["success"])
        )
    return {
        "study": "fresh_page_review",
        "model": receipt["model"],
        "split": split,
        "split_sha256": digest,
        "driver_sha256": driver_digest,
        "prompt_sha256": prompt_digest,
        "data_version": receipt["data_version"],
        "seed": receipt["seed"],
        "native_grades_audited": 2 * len(ids),
        "first_review_agreement": proposals,
        "arms": metrics,
        "paired_receipt_over_history": compare(rows[RECEIPT], rows[HISTORY], scenarios, 10_000, 20261119),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="Directory for one official split")
    parser.add_argument("--driver", type=Path, required=True, help="Frozen rollout driver")
    parser.add_argument("--out", type=Path, required=True, help="Aggregate JSON output")
    args = parser.parse_args()
    result = audit(args.run, args.driver)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
