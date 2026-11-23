#!/usr/bin/env python3
"""Audit AppWorld history and receipt policies forked at the first page review."""

import argparse
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_commit_results import audit_feedback, audit_run
from appworld_cross_model_results import audit_dev_followup


HISTORY = "commit-page-check-history"
RECEIPT = "commit-page-check-receipt"
ARMS = (HISTORY, RECEIPT)
SOURCE_RUN_DIFFERENCES = {"driver_sha256", "jobs", "model_replay", "out", "resume_at_page_review"}
REPORT_METRICS = ("tgc", "sgc", "model_calls", "new_model_calls", "api_attempts",
                  "prompt_tokens", "completion_tokens")


def without_replay(step):
    return {key: value for key, value in step.items() if key != "from_model_replay"}


def first_review(trace):
    return next((index for index, step in enumerate(trace) if step.get("pending")), None)


def audit_prefix(task_id, arm, original, candidate, original_score, score, source_row, row):
    boundary = first_review(original)
    if first_review(candidate) != boundary:
        raise ValueError(f"{arm} {task_id}: first review occurs at a different turn")
    if [without_replay(step) for step in original[:boundary]] != [
        without_replay(step) for step in candidate[:boundary]
    ]:
        raise ValueError(f"{arm} {task_id}: trace differs before the first review")

    through_review = len(original) if boundary is None else boundary + 1
    if any(bool(step.get("from_model_replay")) != (not step["from_reference"])
           for step in candidate[:through_review]):
        raise ValueError(f"{arm} {task_id}: an archived response was not replayed")
    if boundary is None:
        if original_score != score:
            raise ValueError(f"{arm} {task_id}: native score changed without review")
        return

    proposal = without_replay(candidate[boundary])
    expected = without_replay(original[boundary])
    # audit_feedback verifies the policy's new observation separately.
    if arm == HISTORY:
        proposal["observation"] = expected["observation"]
    if proposal != expected or row["fork_sha256"] != source_row["fork_sha256"]:
        raise ValueError(f"{arm} {task_id}: different proposal at the first review")
    continuation = candidate[through_review:]
    if not continuation or any(step["from_reference"] or step.get("from_model_replay")
                               for step in continuation):
        raise ValueError(f"{arm} {task_id}: the continuation was not generated live")


def audit(run_dir, driver, source_driver, *, dev_read_ranks=False):
    runs = {arm: read_json(run_dir / arm / "run.json") for arm in ARMS}
    history, receipt = (runs[arm] for arm in ARMS)
    paired_settings = (history.keys() | receipt.keys()) - {"mode", "out"}
    if any(history.get(key) != receipt.get(key) for key in paired_settings):
        raise ValueError("History and receipt must share the same run settings and model service")
    if not receipt.get("model_replay"):
        raise ValueError("The paired runs must replay a frozen recovery run")
    source = Path(receipt["model_replay"])
    source_run = read_json(source / "run.json")
    if (any(source_run.get(key, False) != receipt.get(key, False)
            for key in (source_run.keys() | receipt.keys()) - SOURCE_RUN_DIFFERENCES)
            or source_run.get("resume_at_page_review") or not source_run.get("model_replay")
            or receipt.get("repair_empty_action") is not True
            or receipt.get("resume_at_page_review") is not True
            or receipt.get("resume_at_empty_action") or receipt.get("replay_only") or receipt.get("task_id")
            or receipt["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()
            or source_run["driver_sha256"] != sha256(source_driver.read_bytes()).hexdigest()):
        raise ValueError("Expected matching recovery settings and the two frozen drivers")

    data = Path(receipt["root"]) / "data"
    split = receipt["split"]
    ids, scenarios, digest = load_split(data / "datasets" / f"{split}.txt")
    if (source_run["task_ids"] != ids or source_run["split_sha256"] != digest
            or receipt["data_version"] != (data / "version.txt").read_text().strip()
            or receipt["prompt_sha256"] != sha256(Path(receipt["prompt"]).read_bytes()).hexdigest()):
        raise ValueError("Expected the original prompt and full official split")
    (reference,) = map(Path, receipt["reference"])
    guided = read_json(reference / "run.json")
    # The Guided ReAct replies can come from an older service for the same checkpoint.
    guided["api_base"] = receipt["api_base"]
    rows, traces = {}, {}
    for arm in ARMS:
        rows[arm], traces[arm], _, _ = audit_run(run_dir, arm, ids, split, digest, guided)
    audit_feedback(run_dir, ARMS, traces, runs, data, driver)

    source_rows = load_arm(source / "results.json", RECEIPT, ids, split, digest)
    if set(source_rows) != set(ids) or any("error" in row for row in source_rows.values()):
        raise ValueError("The recovery archive must contain a native grade for each official task")

    first_reviews = 0
    for task_id in ids:
        source_case = source / task_id
        source_row = source_rows[task_id]
        original = audit_case(source_case, source_row)
        task = read_json(source_case / "task.json")
        original_score = read_json(source_case / "score.json")
        first_reviews += first_review(original) is not None
        for arm in ARMS:
            case = run_dir / arm / task_id
            if task != read_json(case / "task.json"):
                raise ValueError(f"{arm} {task_id}: public task differs from the recovery archive")
            audit_prefix(task_id, arm, original, traces[arm][task_id], original_score,
                         read_json(case / "score.json"), source_row, rows[arm][task_id])

    metrics = {arm: summarize(rows[arm], ids, scenarios)[0] for arm in ARMS}
    report = {
        "model": receipt["model"],
        "split": split,
        "native_grades_audited": len(ids) * len(ARMS),
        "results_sha256": {arm: sha256((run_dir / arm / "results.json").read_bytes()).hexdigest()
                           for arm in ARMS},
        "first_reviews": first_reviews,
        "arms": {arm: {key: metrics[arm][key] for key in REPORT_METRICS} for arm in ARMS},
        "paired_receipt_over_history": compare(rows[RECEIPT], rows[HISTORY], scenarios, 10_000, 20261119),
    }
    if split == "dev":
        spec = spec_from_file_location("appworld_matched_driver", driver)
        runner = module_from_spec(spec)
        spec.loader.exec_module(runner)
        report["dev_first_checkpoint_followup"] = audit_dev_followup(
            ARMS, traces, rows, ids, runner, runner.public_api_docs(data), read_ranks=dev_read_ranks,
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="Directory holding both policy arms")
    parser.add_argument("--driver", type=Path, required=True, help="Frozen matched review driver")
    parser.add_argument("--source-driver", type=Path, required=True, help="Frozen recovery driver")
    parser.add_argument("--dev-read-ranks", action="store_true",
                        help="Report first hits by GET attempt rank on Dev (zero means no hit)")
    parser.add_argument("--out", type=Path, required=True, help="Aggregate JSON output path")
    args = parser.parse_args()
    report = audit(args.run, args.driver, args.source_driver, dev_read_ranks=args.dev_read_ranks)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
