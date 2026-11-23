#!/usr/bin/env python3
"""Audit three matched arms for one complete official AppWorld split and model.

Use the frozen runner to verify the held proposals and review messages. The
report includes native grades, scenario-paired intervals, and API and model
costs. Run once per model and split.
"""

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path

from appworld_agent_results import SPLIT_SIZES, load_split, read_json, summarize
from appworld_commit_results import (
    MATCHED_SETTINGS,
    PAGINATION_INSTRUCTION_ARMS,
    PAGE_HISTORY_ARM,
    TEST_SELECTIVE_ARMS,
    audit_feedback,
    audit_forks,
    audit_run,
    comparisons,
)


def read_before_action(trace, targets, runner, docs, *, allow_other_page_sizes=False):
    """Return hits, the following action, and the GET attempt rank of the first hit."""
    matched = {}
    read_attempts = 0
    first_match_rank = None
    for step in trace:
        for call in step["api_calls"]:
            endpoint = call.get("app"), call.get("api")
            if endpoint == ("supervisor", "complete_task"):
                return matched, "submit", first_match_rank
            app, api = endpoint
            if (app not in (None, "supervisor", "api_docs") and api not in ("login", "logout")
                    and call["method"].upper() in runner.APP_WRITES):
                return matched, "write", first_match_rank
            if call["method"] != "get":
                continue
            read_attempts += 1
            if call.get("status") != 200 or "list_length" not in call:
                continue
            position = runner.page_position(call, docs)
            if position is None:
                continue
            index, limit = position
            page = (*endpoint, call["path"], call.get("scope"), index, limit)
            if page in targets:
                matched.setdefault(page, call["list_length"])
            size = call["list_length"]
            if allow_other_page_sizes and index >= 0 and 0 <= size <= limit:
                start = index * limit
                end = start + size
                for target in targets:
                    if target[:4] != page[:4] or target[-1] == limit:
                        continue
                    target_index, width = target[-2:]
                    next_start = target_index * width
                    if start <= next_start <= end and (end >= next_start + width or size < limit):
                        matched.setdefault(target, size)
            if matched and first_match_rank is None:
                first_match_rank = read_attempts
    return matched, None, first_match_rank


def audit_dev_followup(selective_arms, traces, rows, task_ids, runner, docs, *, read_ranks=False):
    """Measure the exact feedback targets under both matched first checkpoints."""
    control, treatment = selective_arms[:2]
    metrics = {arm: Counter(episodes_without_action=0, episodes_read_then_acted=0,
                            pages_read_then_acted=0, nonempty_pages_read_then_acted=0)
               for arm in selective_arms}
    eligible = Counter()
    paired = Counter(both=0, neither=0, receipt_only=0, control_only=0)
    history_comparison = PAGE_HISTORY_ARM in selective_arms
    position_metrics = {arm: Counter(episodes_read_then_acted=0, pages_read_then_acted=0)
                        for arm in selective_arms}
    wins_by_followup = Counter(receipt_only=0, both=0, history_only=0, neither=0)
    first_hits = {arm: {"exact": Counter(), "position": Counter()} for arm in selective_arms}
    listed_pages = 0
    for task_id in task_ids:
        prefix_receipts = []
        for first, step in enumerate(traces[control][task_id]):
            if step.get("pending"):
                break
            prefix_receipts.extend(step["api_calls"])
        else:
            continue
        eligible[step["checkpoint"]] += 1
        visible = runner.commit_evidence(prefix_receipts, docs)[runner.PAGE_GAPS]
        visible_indices = {
            (page["endpoint"], page["scope"], page["limit"]): set(page["unobserved_next_pages"])
            for page in visible
        }
        targets = {
            (scope["app"], scope["api"], scope["path"], scope["scope_digest"],
             index, scope["limit"])
            for scope in runner.pagination_evidence(prefix_receipts, docs)
            for index in visible_indices.get(
                (f"{scope['app']}.{scope['api']}", scope["scope"], scope["limit"]), set()
            ).intersection(scope["unread_after_full_page"])
        }
        if not targets or len(targets) != sum(len(page["unobserved_next_pages"]) for page in visible):
            raise ValueError(f"Dev {task_id}: could not match visible targets to exact query scopes")
        listed_pages += len(targets)
        read_then_acted = {}
        covered_then_acted = {}
        for arm in selective_arms:
            aftermath = traces[arm][task_id][first + 1:]
            reads, action, rank = read_before_action(aftermath, targets, runner, docs)
            first_hits[arm]["exact"][rank or 0] += 1
            read_then_acted[arm] = bool(reads) and action is not None
            metrics[arm].update(
                episodes_without_action=action is None,
                episodes_read_then_acted=read_then_acted[arm],
                pages_read_then_acted=len(reads) if action else 0,
                nonempty_pages_read_then_acted=sum(size > 0 for size in reads.values()) if action else 0,
            )
            if history_comparison or read_ranks:
                covered, action, rank = read_before_action(
                    aftermath, targets, runner, docs, allow_other_page_sizes=True,
                )
                first_hits[arm]["position"][rank or 0] += 1
                covered_then_acted[arm] = bool(covered) and action is not None
                position_metrics[arm].update(episodes_read_then_acted=covered_then_acted[arm],
                                             pages_read_then_acted=len(covered) if action else 0)
        if (history_comparison and rows[treatment][task_id]["success"]
                and not rows[PAGE_HISTORY_ARM][task_id]["success"]):
            receipt_covered, history_covered = covered_then_acted[treatment], covered_then_acted[PAGE_HISTORY_ARM]
            wins_by_followup.update(both=receipt_covered and history_covered,
                                    neither=not (receipt_covered or history_covered),
                                    receipt_only=receipt_covered and not history_covered,
                                    history_only=history_covered and not receipt_covered)
        control_read, receipt_read = read_then_acted[control], read_then_acted[treatment]
        paired.update(both=control_read and receipt_read, neither=not (control_read or receipt_read),
                      receipt_only=receipt_read and not control_read,
                      control_only=control_read and not receipt_read)
    report = {
        "first_checkpoints": dict(eligible),
        "listed_successor_pages": listed_pages,
        "arms": {arm: dict(metric) for arm, metric in metrics.items()},
        "episodes_with_a_read_before_action": dict(paired),
    }
    if history_comparison:
        report["positional_coverage"] = {
            "arms": {arm: dict(metric) for arm, metric in position_metrics.items()},
            "receipt_wins_over_history": dict(wins_by_followup),
        }
    if read_ranks:
        report["first_match_get_attempt_rank"] = {
            arm: {kind: dict(sorted(counts.items())) for kind, counts in hits.items()}
            for arm, hits in first_hits.items()
        }
    return report


def attempt_kind(call, runner, docs):
    if call.get("exception") == "NumRequestsLimitError":
        return "cell_limit_rejections"
    app, api = endpoint = call.get("app"), call.get("api")
    if app in ("api_docs", "supervisor", "admin") or api in ("login", "logout"):
        return "other_attempts"
    method = call["method"].upper()
    if docs.get(endpoint, {}).get("method") != method:
        return "other_attempts"
    success = 200 <= call.get("status", 0) < 300
    if method in runner.APP_WRITES:
        return "successful_writes" if success else "unconfirmed_writes"
    if not runner.changes_page_state(call["method"], endpoint, docs):
        return "successful_reads" if success else "unconfirmed_reads"
    return "other_attempts"


def audit_dev_costs(run_dir, traces, rows, task_ids, runner, docs):
    """Partition logical API attempts around the matched first checkpoint."""
    from appworld_batch_write_feedback_results import audit_like_repeats

    arms = PAGINATION_INSTRUCTION_ARMS
    kinds = ("successful_reads", "successful_writes", "unconfirmed_reads",
             "unconfirmed_writes", "repeated_confirmed_like_rejections",
             "cell_limit_rejections", "other_attempts")
    totals = {arm: {phase: Counter(dict.fromkeys(kinds, 0))
                    for phase in ("shared_prefix", "after_checkpoint")} for arm in arms}
    episode_deltas = []
    read_deltas = Counter()
    for task_id in task_ids:
        control = traces[arms[0]][task_id]
        # The held proposal makes no calls. With no hold, the whole episode is shared.
        fork = next((turn for turn, step in enumerate(control, 1) if step.get("pending")), len(control))
        for arm in arms:
            trace = traces[arm][task_id]
            if trace[fork - 1].get("pending") and trace[fork - 1]["api_calls"]:
                raise ValueError(f"{arm} {task_id}: first checkpoint dispatched a request")
            repeats = audit_like_repeats(run_dir / arm / task_id, trace, fork, runner, docs)
            if not repeats["native_logs_aligned"]:
                raise ValueError(f"{arm} {task_id}: API ledger does not match native request log")
            repeated_total = repeats["repeated_confirmed_like_rejections"]
            repeated_after = repeats["repeated_confirmed_like_rejections_after_first_feedback"]
            after_reads = Counter()
            for phase, steps, repeated in (
                ("shared_prefix", trace[:fork], repeated_total - repeated_after),
                ("after_checkpoint", trace[fork:], repeated_after),
            ):
                counts = Counter(attempt_kind(call, runner, docs)
                                 for step in steps for call in step["api_calls"])
                if repeated > counts["unconfirmed_writes"]:
                    raise ValueError(f"{arm} {task_id}: too many confirmed repeat rejections")
                counts["unconfirmed_writes"] -= repeated
                counts["repeated_confirmed_like_rejections"] = repeated
                totals[arm][phase].update(counts)
                if phase == "after_checkpoint":
                    after_reads.update(f"{call['app']}.{call['api']}" for step in steps
                                       for call in step["api_calls"]
                                       if attempt_kind(call, runner, docs) == "successful_reads")
            read_deltas.update({key: count if arm == arms[1] else -count
                                for key, count in after_reads.items()})
        episode_deltas.append(rows[arms[1]][task_id]["api_calls"] - rows[arms[0]][task_id]["api_calls"])

    if totals[arms[0]]["shared_prefix"] != totals[arms[1]]["shared_prefix"]:
        raise ValueError("The two arms do not share the same prefix costs")
    for arm, phases in totals.items():
        for counts in phases.values():
            counts["attempts"] = sum(counts.values())
        if sum(counts["attempts"] for counts in phases.values()) != sum(row["api_calls"] for row in rows[arm].values()):
            raise ValueError(f"{arm}: cost breakdown does not match the audited attempt ledger")
    control, receipt = (totals[arm]["after_checkpoint"] for arm in arms)
    return {
        "native_logs_aligned": len(arms) * len(task_ids),
        "arms": totals,
        "after_checkpoint_receipt_minus_instruction": {key: receipt[key] - control[key] for key in receipt},
        "after_checkpoint_successful_read_deltas_by_endpoint": dict(sorted(read_deltas.items())),
        "largest_episode_increase": max(episode_deltas),
        "largest_episode_decrease": min(episode_deltas),
    }


def audit(data, run_dir, driver, *, pagination_instruction=False, page_history_driver=None,
          dev_api_costs=False, dev_read_ranks=False):
    selective_arms = PAGINATION_INSTRUCTION_ARMS if pagination_instruction else TEST_SELECTIVE_ARMS
    baseline = read_json(run_dir / "guided" / "run.json")
    split = baseline["split"]
    if split not in SPLIT_SIZES:
        raise ValueError(f"Expected an official split, got {split!r}")
    if dev_api_costs and (split != "dev" or not pagination_instruction):
        raise ValueError("API cost decomposition requires the Dev pagination instruction comparison")
    all_selective_arms = selective_arms
    if page_history_driver is not None:
        if not pagination_instruction:
            raise ValueError("The page history ablation requires the explicit pagination instruction")
        all_selective_arms += (PAGE_HISTORY_ARM,)
    arms = ("guided", *all_selective_arms)
    task_ids, scenarios, split_digest = load_split(data / "datasets" / f"{split}.txt")
    if baseline["data_version"] != (data / "version.txt").read_text().strip():
        raise ValueError("Installed data version differs from the run manifests")
    if baseline["reference"]:
        raise ValueError("Guided ReAct must generate its own trajectories")

    driver_digest = sha256(driver.read_bytes()).hexdigest()
    history_digest = sha256(page_history_driver.read_bytes()).hexdigest() if page_history_driver else None
    rows, traces, runs, metrics = {}, {}, {}, {}
    for arm in arms:
        rows[arm], traces[arm], budgets, runs[arm] = audit_run(
            run_dir, arm, task_ids, split, split_digest, baseline,
        )
        run = runs[arm]
        archived_guided = pagination_instruction and arm == "guided"
        expected_digest = history_digest if arm == PAGE_HISTORY_ARM else driver_digest
        if not archived_guided and run["driver_sha256"] != expected_digest:
            raise ValueError(f"{arm} does not match the frozen runner")
        if pagination_instruction and any(run.get(key) for key in (
            "model_replay", "repair_empty_action", "policy", "task_id",
        )):
            raise ValueError(f"{arm} enables an additional runtime option")
        report, _ = summarize(rows[arm], task_ids, scenarios)
        budgets["ended_incomplete_at_turn_cap"] = sum(
            not row["complete"] and row["model_calls"] == runs[arm]["steps"]
            for row in rows[arm].values()
        )
        report["budgets"] = dict(budgets)
        report["review_checkpoints"] = dict(Counter(
            stage for row in rows[arm].values() for stage in row.get("checkpoints", [])
        ))
        metrics[arm] = report

    if any(row["reviewed"] or row["new_model_calls"] != row["model_calls"]
           for row in rows["guided"].values()):
        raise ValueError("Guided ReAct contains held or replayed proposals")
    for task_id in task_ids:
        task = read_json(run_dir / "guided" / task_id / "task.json")
        for arm in all_selective_arms:
            if read_json(run_dir / arm / task_id / "task.json") != task:
                raise ValueError(f"{arm} {task_id}: different task observation at initialization")

    matched = audit_forks(rows, traces, task_ids, all_selective_arms)
    audit_feedback(run_dir, selective_arms, traces, runs, data, driver)
    if page_history_driver is not None:
        audit_feedback(run_dir, (PAGE_HISTORY_ARM,), traces, runs, data, page_history_driver)

    multi = {task_id for task_id in task_ids if read_json(
        data / "tasks" / task_id / "ground_truth" / "metadata.json"
    )["num_apps"] >= 2}
    cross_app_groups = {key: group for key, group in scenarios.items() if multi.issuperset(group)}
    if {task_id for group in cross_app_groups.values() for task_id in group} != multi:
        raise ValueError(f"{split} cross-app labels do not preserve complete scenarios")
    cross_app_scores = {}
    for arm, scores in rows.items():
        subset = {task_id: row for task_id, row in scores.items() if task_id in multi}
        report, _ = summarize(subset, sorted(multi), cross_app_groups)
        cross_app_scores[arm] = {metric: report[metric] for metric in ("tgc", "sgc")}

    report = {
        "split": split,
        "native_grades_audited": len(arms) * len(task_ids),
        "settings": {key: baseline[key] for key in MATCHED_SETTINGS if key != "api_base"},
        "driver_sha256": {arm: runs[arm]["driver_sha256"] for arm in arms},
        "results_sha256": {
            arm: sha256((run_dir / arm / "results.json").read_bytes()).hexdigest() for arm in arms
        },
        "matched_selective_first_checkpoints": matched,
        "arms": metrics,
        "comparisons": comparisons(rows, scenarios, include_task_ids=False),
        "cross_app": {
            "tasks": len(multi),
            "scenarios": len(cross_app_groups),
            "arms": cross_app_scores,
            "comparisons": comparisons(rows, cross_app_groups, include_task_ids=False),
        },
    }
    if split == "dev":
        spec = spec_from_file_location("appworld_followup_driver", driver)
        runner = module_from_spec(spec)
        spec.loader.exec_module(runner)
        docs = runner.public_api_docs(data)
        report["dev_first_checkpoint_followup"] = audit_dev_followup(
            all_selective_arms, traces, rows, task_ids, runner, docs, read_ranks=dev_read_ranks,
        )
        if dev_api_costs:
            report["dev_api_costs"] = audit_dev_costs(run_dir, traces, rows, task_ids, runner, docs)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Installed official AppWorld data directory")
    parser.add_argument("--run", type=Path, required=True,
                        help="Split directory containing guided and both selective arms")
    parser.add_argument("--driver", type=Path, required=True,
                        help="Frozen Python runner used for the two selective arms")
    parser.add_argument("--pagination-instruction", action="store_true",
                        help="Audit commit-page-check and commit-page-check-receipt against archived guided "
                        "from an earlier runner; default arms are selective-status and selective-pagination")
    parser.add_argument("--page-history-driver", type=Path,
                        help="Also audit the scope-history control using its frozen runner")
    parser.add_argument("--dev-api-costs", action="store_true",
                        help="Decompose Dev API costs before and after the matched checkpoint")
    parser.add_argument("--dev-read-ranks", action="store_true",
                        help="Report first hits by GET attempt rank on Dev (zero means no hit)")
    parser.add_argument("--out", type=Path, required=True, help="Write the aggregate JSON report here")
    args = parser.parse_args()
    report = audit(args.data, args.run.resolve(), args.driver,
                   pagination_instruction=args.pagination_instruction,
                   page_history_driver=args.page_history_driver, dev_api_costs=args.dev_api_costs,
                   dev_read_ranks=args.dev_read_ranks)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
