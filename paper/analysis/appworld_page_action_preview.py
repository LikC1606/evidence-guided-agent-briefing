#!/usr/bin/env python3
"""Audit adoption and matched native continuations for page action previews."""

import argparse
import ast
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_audit import audit_case
from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_verifier_results import PREFIX_SETTINGS, audit_verifier_case


RECEIPT_MODE = "commit-page-check-receipt"
TOOL = "egab_preview_page_action"


def arm_data(directory, split, ids, digest, scenarios):
    run = read_json(directory / "run.json")
    rows = load_arm(directory, RECEIPT_MODE, ids, split, digest)
    metrics, scored = summarize(rows, ids, scenarios)
    if not metrics["coverage"]["full_split"] or run["task_ids"] != ids:
        raise ValueError(f"Missing native scores for {directory}")
    traces = {task: audit_case(directory / task, rows[task]) for task in ids}
    return run, scored, traces, metrics


def is_preview_cell(step):
    try:
        tree = ast.parse(step["code"])
    except SyntaxError:
        return False
    return any(isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
               and node.func.id == TOOL for node in ast.walk(tree))


def preview_counts(traces):
    counts = Counter()
    for trace in traces.values():
        calls = [step for step in trace if is_preview_cell(step)]
        completed = [event for step in trace for event in step.get("page_action_previews", ())]
        counts.update({
            "holds_with_cursor": sum(bool(step.get("page_cursors")) for step in trace),
            "planning_turns": sum(bool(step.get("action_projection_turn")) for step in trace),
            "planning_skips": sum(step["code"] == "pass" or step["code"].startswith('print("Skip:')
                                  for step in trace if step.get("action_projection_turn")),
            "preview_cells_with_error": sum(step["observation"].startswith("Execution failed") for step in calls),
            "episodes_attempting_projection": int(bool(calls)),
            "projection_cells": len(calls),
            "episodes_with_native_successor": int(bool(completed)),
            "native_successors": len(completed),
            "episodes_with_change": int(any(event["status"] == "changed" for event in completed)),
        })
        counts.update(event["status"] for event in completed)
    return dict(counts)


def fork_proposal(step):
    return {key: step[key] for key in ("response", "code", "usage", "checkpoint", "api_calls")}


def plain_step(step):
    return {key: value for key, value in step.items()
            if key not in ("from_model_replay", "show_page_action_effect")}


def audit(run_dir, paired, verifier_dir=None):
    control_dir = run_dir / "evidence"
    manifest = read_json(control_dir / "run.json")
    root = Path(manifest["root"])
    split = manifest["split"]
    ids, scenarios, digest = load_split(root / "data" / "datasets" / f"{split}.txt")
    baseline_dir = Path(manifest["model_replay"])
    control, control_rows, ctrl_trace, control_metrics = arm_data(control_dir, split, ids, digest, scenarios)
    _, base_rows, base_trace, base_metrics = arm_data(baseline_dir, split, ids, digest, scenarios)
    if (control["page_action_preview"] != "evidence"
            or control["driver_sha256"] != sha256((run_dir / "frozen/benchmark_appworld_agent.py").read_bytes()).hexdigest()):
        raise ValueError("Evidence arm does not match the frozen implementation")
    common_holds = 0
    for task in ids:
        baseline, current = base_trace[task], ctrl_trace[task]
        boundary = next((i for i, row in enumerate(baseline) if row.get("pending")), None)
        if base_rows[task]["fork_sha256"] != control_rows[task]["fork_sha256"]:
            raise ValueError(f"First receipt checkpoint differs for {task}")
        if [plain_step(step) for step in baseline[:boundary]] != [plain_step(step) for step in current[:boundary]]:
            raise ValueError(f"Execution differs before the receipt checkpoint for {task}")
        if boundary is None:
            if control_rows[task]["success"] != base_rows[task]["success"]:
                raise ValueError(f"Native pass flag differs without a checkpoint for {task}")
        else:
            common_holds += 1
            if not current[boundary].get("pending") or fork_proposal(current[boundary]) != fork_proposal(baseline[boundary]):
                raise ValueError(f"Pending proposal differs for {task}")

    report = {
        "checkpoint": control["model"],
        "split": split,
        "split_sha256": digest,
        "shared_first_holds_with_receipt_baseline": common_holds,
        "native_grades_audited": 2 * len(ids),
        "receipt_baseline": base_metrics,
        "evidence": control_metrics,
        "evidence_usage": preview_counts(ctrl_trace),
        "evidence_vs_archived_receipts": compare(control_rows, base_rows, scenarios, 10_000, 20261122),
    }
    if not paired:
        return report

    diff, diff_rows, diff_trace, diff_metrics = arm_data(run_dir / "diff", split, ids, digest, scenarios)
    different_settings = {"out", "resume_at_page_review", "model_replay", "page_action_preview"}
    if (diff["page_action_preview"] != "diff" or Path(diff["model_replay"]) != control_dir
            or any(diff.get(key) != control.get(key) for key in diff.keys() | control.keys()
                   if key not in different_settings)):
        raise ValueError("The effect arm must replay exactly the same evidence arm configuration")
    diverged = 0
    for task in ids:
        baseline, current = ctrl_trace[task], diff_trace[task]
        effect = next((i for i, step in enumerate(baseline)
                       if any(event["status"] == "changed" for event in step.get("page_action_previews", ()))),
                      None)
        through = len(baseline) if effect is None else effect + 1
        if [plain_step(step) for step in baseline[:through]] != [plain_step(step) for step in current[:through]]:
            raise ValueError(f"Native inputs, observations, or projected outputs differ before the effect for {task}")
        if any(not step["from_reference"] and not step.get("from_model_replay") for step in current[:through]):
            raise ValueError(f"A matching actor reply was not replayed for {task}")
        if effect is not None:
            if not current[effect].get("show_page_action_effect"):
                raise ValueError(f"The effect was not exposed for {task}")
            if current[through:]:
                diverged += 1
                if any(step["from_reference"] or step.get("from_model_replay") for step in current[through:]):
                    raise ValueError(f"An actor reply was replayed after exposure for {task}")
        if not current[through:] and diff_rows[task]["success"] != control_rows[task]["success"]:
            raise ValueError(f"Native pass flag differs without a changed continuation for {task}")
        if effect is None and len(current) != through:
            raise ValueError(f"An unchanged observation forked the actor for {task}")
    report.update(
        native_grades_audited=3 * len(ids),
        diff=diff_metrics,
        diff_usage=preview_counts(diff_trace),
        regenerated_after_changed_preview=diverged,
        diff_vs_evidence=compare(diff_rows, control_rows, scenarios, 10_000, 20261122),
        diff_vs_archived_receipts=compare(diff_rows, base_rows, scenarios, 10_000, 20261122),
    )
    if verifier_dir:
        manifest = read_json(verifier_dir / "verify-pages/run.json")
        driver = verifier_dir / "frozen/benchmark_appworld_agent.py"
        if (manifest["mode"] != "verify-pages" or Path(manifest["model_replay"]) != baseline_dir
                or manifest["driver_sha256"] != sha256(driver.read_bytes()).hexdigest()
                or any(manifest[key] != control[key] for key in (*PREFIX_SETTINGS, "image", "api_base", "task_ids",
                                                                "reference", "review_on_page_gap"))):
            raise ValueError("Independent verification must share the archived proposals and episode budgets")
        spec = spec_from_file_location("appworld_matched_verifier_driver", driver)
        runner = module_from_spec(spec)
        spec.loader.exec_module(runner)
        docs = runner.public_api_docs(root / "data")
        template = Path(manifest["prompt"]).read_text()
        verify_rows = load_arm(verifier_dir / "verify-pages", "verify-pages", ids, split, digest)
        verify_metrics, verify_rows = summarize(verify_rows, ids, scenarios)
        if not verify_metrics["coverage"]["full_split"]:
            raise ValueError("Independent verification lacks a native grade for every task")
        checks = Counter()
        reviewer_bill = Counter()
        verified = 0
        for task_id in ids:
            episode = verifier_dir / "verify-pages" / task_id
            task = read_json(episode / "task.json")
            if task != read_json(baseline_dir / task_id / "task.json"):
                raise ValueError(f"Independent verification changed the initial task {task_id}")
            initial = runner.prompt_messages(template, task, docs)
            first, _, reviewer, stats = audit_verifier_case(
                episode, verify_rows[task_id], manifest, base_trace[task_id], base_rows[task_id],
                initial, runner, docs, matched_receipt=True,
            )
            verified += first is not None
            checks.update(stats)
            reviewer_bill.update(reviewer)
        if verified != common_holds:
            raise ValueError("Independent verification did not check every shared first hold")
        report.update(
            native_grades_audited=4 * len(ids),
            independent_verification=verify_metrics | {"reviewer": dict(reviewer_bill), "checks": dict(checks)},
            independent_vs_archived_receipts=compare(verify_rows, base_rows, scenarios, 10_000, 20261122),
            diff_vs_independent=compare(diff_rows, verify_rows, scenarios, 10_000, 20261122),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--paired", action="store_true")
    parser.add_argument("--verifier", type=Path)
    args = parser.parse_args()
    report = audit(args.run.resolve(), args.paired, args.verifier.resolve() if args.verifier else None)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
