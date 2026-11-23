#!/usr/bin/env python3
"""Audit the paired AppWorld independent verifier runs on one official split."""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import re

from appworld_agent_audit import audit_case, read_trace
from appworld_agent_results import compare, load_split, matches_reference, read_json, summarize


ARMS = ("verify-counts", "verify-pages")
PREFIX_SETTINGS = (
    "split", "data_version", "split_sha256", "prompt_sha256", "model",
    "thinking", "seed", "steps", "apis", "step_apis", "output_tokens",
)
PAIR_SETTINGS = (*PREFIX_SETTINGS, "root", "image", "api_base", "review_on_page_gap", "driver_sha256")
EXTRA_POLICIES = (
    "model_replay", "repair_empty_action", "policy", "task_id", "write_recovery",
    "page_cursors", "merge_page_sizes", "reuse_observed_pages",
)
SCORE_FIELDS = ("task_id", "success", "tests_passed", "tests")
PROPOSAL_FIELDS = ("step", "response", "code", "usage", "finish_reason")
BILL_FIELDS = (
    "model_calls", "prompt_tokens", "completion_tokens",
    "api_attempts", "api_attempts_rejected_by_cell_cap",
)


def require(condition, where, message):
    if not condition:
        raise ValueError(f"{where}: {message}")


def load_full_run(path, mode, task_ids, split, split_digest, version):
    run = read_json(path / "run.json")
    require(
        run["mode"] == mode and run["guided"] is True and run["split"] == split
        and run["split_sha256"] == split_digest and run["data_version"] == version
        and run["task_ids"] == task_ids and run["smoke"] == 0
        and not any(run.get(flag) for flag in EXTRA_POLICIES),
        path, "manifest differs from the complete official split or enables an extra policy",
    )
    raw_rows = read_json(path / "results.json")
    rows = {row["task_id"]: row for row in raw_rows}
    require(len(raw_rows) == len(task_ids) and rows.keys() == set(task_ids)
            and all("error" not in row for row in rows.values()),
            path, "expected exactly one native grade for every official task")
    return run, rows


def charge(record, bill, remaining, run, where):
    usage = record["usage"]
    calls = record["api_calls"]
    rejected = sum(call.get("exception") == "NumRequestsLimitError" for call in calls)
    remaining -= len(calls)
    require(
        type(usage["prompt_tokens"]) is int and usage["prompt_tokens"] >= 0
        and type(usage["completion_tokens"]) is int
        and 0 <= usage["completion_tokens"] <= run["output_tokens"]
        and 0 <= remaining == record["remaining_apis"]
        and len(calls) - rejected <= run["step_apis"],
        where, "token budget, per-cell cap, or episode API ledger differs",
    )
    bill.update(model_calls=1, prompt_tokens=usage["prompt_tokens"],
                completion_tokens=usage["completion_tokens"], api_attempts=len(calls),
                api_attempts_rejected_by_cell_cap=rejected)
    return remaining


def audit_verification(verification, limit, remaining, run, runner, docs, bill, where):
    rounds = verification["rounds"]
    require(0 < len(rounds) <= limit, where, "incorrect number of verifier calls")
    receipts = []
    verdict = None
    note = ""
    for index, record in enumerate(rounds, 1):
        round_label = f"{where}, verifier call {index}"
        require(remaining > 0 and verdict is None, round_label, "verifier continued after stopping")
        code, _ = runner.extract_code(record["response"])
        decision = re.search(r"(?mi)^DECISION:\s*(APPROVE|REJECT)[ \t]*$", record["response"])
        observed_note = re.search(r"(?mis)^OBSERVE:[ \t]*(\S.*)", record["response"])
        require(code == record["code"], round_label, "logged probe differs from the model response")
        if decision and not code and observed_note:
            verdict = decision[1].lower()
            note = runner.clip(observed_note[1], 2400)
        should_probe = bool(code and not decision)
        require(
            should_probe == ("observation" in record)
            and (should_probe or not record["api_calls"])
            and all(not runner.changes_page_state(call["method"], (call.get("app"), call.get("api")), docs)
                    for call in record["api_calls"]),
            round_label, "verifier observation or read-only receipts differ",
        )
        remaining = charge(record, bill, remaining, run, round_label)
        receipts.extend(record["api_calls"])
    if verdict is None:
        require(len(rounds) == limit or remaining == 0, where, "verifier stopped before a decision or cap")
    require(
        verification["decision"] == (verdict or "approve") and verification["note"] == note
        and verification.get("budget_default", False) == (verdict is None),
        where, "recorded verifier decision differs from its response or budget",
    )
    return remaining, receipts


def audit_verifier_case(case, row, run, base, base_row, initial, runner, docs, *, matched_receipt=False):
    score = read_json(case / "score.json")
    require(
        row == read_json(case / "summary.json")
        and all(row[key] == score[key] for key in SCORE_FIELDS)
        and type(score["success"]) is bool
        and 0 <= score["tests_passed"] <= score["tests"]
        and score["success"] == (score["tests_passed"] == score["tests"] > 0),
        case, "summary and native grade differ",
    )
    trace = read_trace(case / "trajectory.jsonl")
    require(trace, case, "missing actor trajectory")
    actor, reviewer, checks = Counter(), Counter(), Counter()
    remaining = run["apis"]
    receipts = []
    first = None
    archived_calls = executed_cells = 0
    for turn, (step, messages) in enumerate(zip(trace, runner.model_replay_inputs(initial, trace)), 1):
        where = f"{case}, actor turn {turn}"
        available = run["steps"] - actor["model_calls"] - reviewer["model_calls"]
        verification = step.get("verification")
        code, _ = runner.extract_code(step["response"])
        require(code == step["code"], where, "logged proposal differs from the actor response")
        stage = runner.commit_stage(code, docs)
        eligible = (
            stage is not None and available > 2 and checks["rejected"] < runner.VERIFIER_REJECTIONS
            and (not run["review_on_page_gap"] or bool(runner.commit_page_gaps(receipts, docs)))
        )
        require(
            step["step"] == turn and available > 0 and remaining > 0
            and eligible == (verification is not None)
            and not step.get("write_recovery")
            and (matched_receipt or not (step.get("from_model_replay") or step.get("empty_action"))),
            where, "turn budget or verifier eligibility differs",
        )
        prefix = first is None
        archived = step["from_reference"] or bool(step.get("from_model_replay"))
        require(archived is prefix, where, "archived calls differ at the first review boundary")
        if prefix:
            require(
                turn <= len(base) and all(step[key] == base[turn - 1][key] for key in PROPOSAL_FIELDS),
                where, "proposal differs from archived Guided ReAct",
            )
            archived_calls += 1
            if not eligible:
                if matched_receipt:
                    original, candidate = (dict(record) for record in (base[turn - 1], step))
                    for record in (original, candidate):
                        record.pop("from_model_replay", None)
                    require(candidate == original, where, "execution differs before the shared receipt review")
                else:
                    require(step == (base[turn - 1] | {"from_reference": True}), where,
                            "executed prefix differs from archived Guided ReAct")
            else:
                payload = {"messages": messages, "code": step["code"], "receipts": receipts}
                digest = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                first = (turn, stage, digest)
                if matched_receipt:
                    require(
                        base[turn - 1].get("pending") and base[turn - 1]["checkpoint"] == stage
                        and digest == base_row["fork_sha256"],
                        where, "first verification does not match the held receipt proposal",
                    )

        pending = False
        if verification is not None:
            require(verification["stage"] == stage, where, "incorrect verifier stage")
            remaining, probed = audit_verification(
                verification, min(runner.VERIFIER_ROUNDS, available - 2),
                remaining, run, runner, docs, reviewer, where,
            )
            receipts.extend(probed)
            rejected = verification["decision"] == "reject"
            pending = rejected or remaining == 0
            checks.update(
                reviews=1, rejected=rejected, approved=not rejected,
                approvals_by_default=bool(verification.get("budget_default")),
                observation_cells=sum("observation" in record for record in verification["rounds"]),
            )
            checks[stage] += 1
        require(
            pending == bool(step.get("pending")) and step.get("checkpoint") == (stage if pending else None)
            and (not pending or (not step["api_calls"] and step["complete"] is False))
            and (not step["complete"] or turn == len(trace)),
            where, "proposal execution or episode termination differs",
        )
        remaining = charge(step, actor, remaining, run, where)
        receipts.extend(step["api_calls"])
        executed_cells += bool(step["code"]) and not pending

    total = actor + reviewer
    expected = {
        "complete": trace[-1]["complete"], "reviewed": first is not None,
        "fork_sha256": first[2] if first else None, "code_cells": executed_cells,
        "actor_calls": actor["model_calls"], "reviewer_calls": reviewer["model_calls"],
        "reviewer_rejections": checks["rejected"], "model_calls": total["model_calls"],
        "new_model_calls": total["model_calls"] - archived_calls,
        "api_calls": total["api_attempts"], "probe_api_calls": reviewer["api_attempts"],
        "reused_api_calls": 0, "prompt_tokens": total["prompt_tokens"],
        "completion_tokens": total["completion_tokens"],
    }
    require(all(row[key] == val for key, val in expected.items()), case, "summary differs from the actor and verifier bills")
    require(row["complete"] or remaining == 0 or row["model_calls"] == run["steps"],
            case, "episode stopped before completion or a limit")
    if first is None:
        require(len(trace) == len(base) and row["success"] == base_row["success"], case,
                "episode without review differs from the archived Guided ReAct outcome")
    checks.update(
        episodes_reviewed=first is not None, archived_actor_calls=archived_calls,
        episodes_at_model_cap=row["model_calls"] == run["steps"],
        episodes_at_api_cap=remaining == 0,
        episodes_at_rejection_cap=checks["rejected"] == runner.VERIFIER_REJECTIONS,
    )
    return first, actor, reviewer, checks


def audit(data, run_dir, driver, *, guided=None, prompt=None):
    guided = (guided or run_dir / "guided").resolve()
    baseline = read_json(guided / "run.json")
    split = baseline["split"]
    task_ids, scenarios, split_digest = load_split(data / "datasets" / f"{split}.txt")
    version = (data / "version.txt").read_text().strip()
    paths = {"guided": guided, **{arm: run_dir / arm for arm in ARMS}}
    runs, grades = {}, {}
    for arm, path in paths.items():
        runs[arm], grades[arm] = load_full_run(
            path, "react" if arm == "guided" else arm, task_ids, split, split_digest, version,
        )
    require(not baseline["reference"] and not baseline.get("review_on_page_gap"), guided,
            "Guided ReAct must supply original proposals")

    driver_digest = sha256(driver.read_bytes()).hexdigest()
    control = runs["verify-counts"]
    for arm in ARMS:
        run = runs[arm]
        require(
            run["driver_sha256"] == driver_digest
            and all(run[key] == control[key] for key in PAIR_SETTINGS)
            and all(run[key] == baseline[key] for key in PREFIX_SETTINGS)
            and matches_reference(run, baseline, guided),
            paths[arm], "verifier arms or archived Guided ReAct settings differ",
        )
    template = (prompt or Path(control["prompt"])).read_text(encoding="utf-8")
    require(sha256(template.encode()).hexdigest() == control["prompt_sha256"], run_dir,
            "archived actor prompt differs from manifest")
    spec = spec_from_file_location("appworld_verifier_driver", driver)
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    docs = runner.public_api_docs(data)

    first_checkpoints = Counter()
    actor_bills = {arm: Counter() for arm in ARMS}
    reviewer_bills = {arm: Counter() for arm in ARMS}
    checks = {arm: Counter() for arm in ARMS}
    for task_id in task_ids:
        base_case = guided / task_id
        base_row = grades["guided"][task_id]
        base = audit_case(base_case, base_row)
        require(not base_row["reviewed"] and base_row["new_model_calls"] == len(base)
                and all(not step["from_reference"] and not step.get("pending") for step in base),
                base_case, "archived Guided ReAct contains held or replayed proposals")
        task = read_json(base_case / "task.json")
        initial = runner.prompt_messages(template, task, docs)
        forks = set()
        for arm in ARMS:
            case = paths[arm] / task_id
            require(read_json(case / "task.json") == task, case, "different initial task observation")
            first, actor, reviewer, stats = audit_verifier_case(
                case, grades[arm][task_id], runs[arm], base, base_row, initial, runner, docs,
            )
            forks.add(first)
            actor_bills[arm].update(actor)
            reviewer_bills[arm].update(reviewer)
            checks[arm].update(stats)
        require(len(forks) == 1, task_id, "verifier arms diverged before the first shared proposal")
        first = forks.pop()
        first_checkpoints[first[1] if first else "no_review"] += 1

    metrics = {arm: summarize(rows, task_ids, scenarios)[0] for arm, rows in grades.items()}
    for arm in ARMS:
        metrics[arm].update(
            actor_bill={key: actor_bills[arm][key] for key in BILL_FIELDS},
            reviewer_bill={key: reviewer_bills[arm][key] for key in BILL_FIELDS},
            verification=dict(checks[arm]),
        )
    return {
        "split": split,
        "method": "Same-harness ACCORD-style adaptation with a common pagination-aware reviewer prompt",
        "scenarios": len(scenarios),
        "native_grades_audited": len(task_ids) * len(ARMS),
        "archived_guided_grades_audited": len(task_ids),
        "settings": {key: control[key] for key in (*PREFIX_SETTINGS, "review_on_page_gap", "driver_sha256", "image")},
        "verifier_round_limit": runner.VERIFIER_ROUNDS,
        "verifier_rejection_limit": runner.VERIFIER_REJECTIONS,
        "first_checkpoints": dict(first_checkpoints),
        "arms": metrics,
        "verify-pages_vs_verify-counts": compare(
            grades["verify-pages"], grades["verify-counts"], scenarios, samples=10_000, seed=20261120,
        ),
        "results_sha256": {arm: sha256((path / "results.json").read_bytes()).hexdigest()
                           for arm, path in paths.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Installed official data directory")
    parser.add_argument("--run", type=Path, required=True, help="Directory with verify-counts and verify-pages")
    parser.add_argument("--guided", type=Path, help="Archived Guided ReAct arm (defaults to RUN/guided)")
    parser.add_argument("--prompt", type=Path, help="Copy of the manifest prompt for an archive at a new path")
    parser.add_argument("--driver", type=Path, required=True, help="Frozen benchmark runner used by both arms")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = audit(args.data, args.run, args.driver, guided=args.guided, prompt=args.prompt)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
