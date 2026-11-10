"""Draft offline analyzer for a same-task Qwen2.5-14B notice-position replication."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import random
import statistics

_spec = importlib.util.spec_from_file_location(
    "notice_position_control", Path(__file__).with_name("notice_position_control.py"))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)


REFERENCE_MODEL = "Qwen/Qwen2.5-7B-Instruct"
REPLICATION_MODEL = "Qwen/Qwen2.5-14B-Instruct"
REFERENCE_REVISION = "a09a35458c702b33eeacc393d103063234e8bc28"
REPLICATION_REVISION = "cf98f3b3bbb457ad9e2bb7baf9a0125b6b88caa8"
SCOPE = (
    "Second-model replication on the same 36 tasks already used in the archived "
    "Qwen2.5-7B-Instruct experiment, within the same six valid_seen families; "
    "not new unexposed tasks, not 72 independent targets, and not cross-family transfer"
)


def task_manifest(plan):
    tasks = {task["id"]: (task["sha256"], task["family"]) for task in plan["tasks"]}
    assert len(tasks) == len(plan["tasks"]) == 36, "Expected 36 unique task IDs"
    counts = Counter(family for _, family in tasks.values())
    assert len(counts) == 6 and set(counts.values()) == {6}, "Expected six tasks per family"
    return tasks


def verify_replication_settings(plan, reference_plan):
    # Only model identity/assets and administrative descriptions may differ.
    # Compare all remaining fields so a new setting cannot silently add a
    # controller, schedule, demonstration or episode-budget confound.
    allowed = {"campaign", "model", "model_revision", "pilot_root", "input_hashes",
               "scope", "task_selection"}
    assert {k: v for k, v in plan.items() if k not in allowed} == {
        k: v for k, v in reference_plan.items() if k not in allowed
    }, "Reference and replication settings differ beyond model identity"
    model_inputs = {"pilot-plan.json", "hf-pinned-tree.json", "model-path.txt"}
    assert model_inputs <= plan["input_hashes"].keys(), "Replication model input hashes missing"
    assert plan["input_hashes"].keys() == reference_plan["input_hashes"].keys(), "Input hash inventories differ"
    assert {k: v for k, v in plan["input_hashes"].items() if k not in model_inputs} == {
        k: v for k, v in reference_plan["input_hashes"].items() if k not in model_inputs
    }, "Reference and replication non-model input hashes differ"


def task_outcomes(rows):
    tasks = {}
    for row in rows:
        task = tasks.setdefault(row["task"], {"family": row["family"], "success": {}})
        assert task["family"] == row["family"], "Inconsistent task family"
        assert row["arm"] in base.ARMS and row["arm"] not in task["success"], "Duplicate or unknown arm"
        assert type(row["success"]) is bool, "Success must be Boolean"
        task["success"][row["arm"]] = row["success"]
    assert len(tasks) == 36 and len(rows) == 108, "Expected all 36 three-arm task blocks"
    assert all(set(task["success"]) == set(base.ARMS) for task in tasks.values()), "Missing arm"
    counts = Counter(task["family"] for task in tasks.values())
    assert len(counts) == 6 and set(counts.values()) == {6}, "Expected six tasks per family"
    return tasks


def cross_model_difference(rows, reference_rows, samples=base.BOOTSTRAP_SAMPLES):
    """Resample whole tasks, retaining both models and all three arms together."""
    current, reference = task_outcomes(rows), task_outcomes(reference_rows)
    assert current.keys() == reference.keys(), "Reference and replication task IDs differ"
    paired_tasks, groups = [], defaultdict(list)
    for task_id in sorted(current):
        new, old = current[task_id], reference[task_id]
        assert new["family"] == old["family"], "Reference and replication task families differ"
        old_delta = int(old["success"]["notice_front"]) - int(old["success"]["notice_tail"])
        new_delta = int(new["success"]["notice_front"]) - int(new["success"]["notice_tail"])
        block = {"task": task_id, "family": new["family"],
                 "reference_success": old["success"], "replication_success": new["success"],
                 "reference_front_minus_tail": old_delta,
                 "replication_front_minus_tail": new_delta,
                 "difference": new_delta - old_delta}
        paired_tasks.append(block)
        groups[new["family"]].append(block)
    rng = random.Random(base.BOOTSTRAP_SEED)
    values = []
    for _ in range(samples):
        values.append(sum(rng.choice(group)["difference"]
                          for _, group in sorted(groups.items()) for _ in group) / 36)
    values.sort()
    return {
        "definition": "D = (front - tail)14B - (front - tail)7B",
        "tasks": 36,
        "reference_front_minus_tail": statistics.mean(t["reference_front_minus_tail"] for t in paired_tasks),
        "replication_front_minus_tail": statistics.mean(t["replication_front_minus_tail"] for t in paired_tasks),
        "difference": statistics.mean(t["difference"] for t in paired_tasks),
        "stratified_bootstrap_95_percentile_interval": [base.quantile(values, .025), base.quantile(values, .975)],
        "bootstrap_samples": samples, "bootstrap_seed": base.BOOTSTRAP_SEED,
        "resampling_unit": "One task with both models and all three arms; six draws per family",
        "interpretation": "Prespecified secondary description; no cross-model significance claim or pooling as 72 tasks",
        "paired_tasks": paired_tasks,
    }


def summarize(campaign, reference_campaign):
    campaign, reference_campaign = Path(campaign), Path(reference_campaign)
    lock_path = campaign / "replication-lock.json"
    lock = json.loads(lock_path.read_text())
    reference_plan_path = reference_campaign / "plan.json"
    reference_result_path = reference_campaign / "derived/result.json"
    assert base.digest(reference_plan_path) == lock["reference_plan_sha256"], "Reference plan hash mismatch"
    assert base.digest(reference_result_path) == lock["reference_result_sha256"], "Reference result hash mismatch"
    assert base.digest(base.__file__) == lock["base_analyzer_sha256"], "Base analyzer hash mismatch"
    assert base.digest(__file__) == lock["replication_analyzer_sha256"], "Replication analyzer hash mismatch"
    reference_result = json.loads(reference_result_path.read_text())
    assert reference_campaign.name == reference_result["campaign"] == lock["reference_campaign"], "Reference campaign mismatch"
    assert reference_result["plan_sha256"] == lock["reference_plan_sha256"]
    assert reference_result["analysis_script_sha256"] == lock["base_analyzer_sha256"]
    assert reference_result["episodes"] == 108 and reference_result["primary"]["tasks"] == 36
    reference_plan = json.loads(reference_plan_path.read_text())
    plan = json.loads((campaign / "plan.json").read_text())
    assert reference_plan["model"] == REFERENCE_MODEL and plan["model"] == REPLICATION_MODEL
    assert reference_plan["model_revision"] == REFERENCE_REVISION, "Reference model revision mismatch"
    assert plan["model_revision"] == REPLICATION_REVISION, "Replication model revision mismatch"
    tasks = task_manifest(plan)
    assert tasks == task_manifest(reference_plan), "Reference and replication task ID/hash/family mismatch"
    verify_replication_settings(plan, reference_plan)
    protocol_lock = json.loads((campaign / "protocol-lock.json").read_text())
    assert protocol_lock["analysis_script_sha256"] == lock["base_analyzer_sha256"]

    # This invokes the unchanged frozen analyzer, including the complete runner
    # receipt/prompt/budget checks, before any new-model result is reported.
    result = base.summarize(campaign)
    assert result["analysis_script_sha256"] == lock["base_analyzer_sha256"]
    rows = json.loads((campaign / "run/rows.json").read_text())
    reference_rows = json.loads((reference_campaign / "run/rows.json").read_text())
    for block_rows in (rows, reference_rows):
        outcomes = task_outcomes(block_rows)
        assert set(outcomes) == set(tasks), "Rows differ from the frozen task manifest"
        assert all(outcomes[task]["family"] == tasks[task][1] for task in tasks), "Row family differs from plan"

    # Pin the read-only reference rows to the receipts named by the locked result.
    expected = {f"{task}--{arm}.json" for task in tasks for arm in base.ARMS}
    assert set(reference_result["receipt_sha256"]) == expected, "Incomplete reference receipts"
    for row in reference_rows:
        name = f"{row['task']}--{row['arm']}.json"
        receipt_path = reference_campaign / "run" / name
        assert base.digest(receipt_path) == reference_result["receipt_sha256"][name], "Reference receipt hash mismatch"
        assert json.loads(receipt_path.read_text())["row"] == row, "Reference row differs from pinned receipt"
    for key, value in base.paired(reference_rows, "notice_front", "notice_tail").items():
        assert reference_result["primary"][key] == value, "Reference primary result differs from rows"

    result.update(
        scope=SCOPE, model=plan["model"], reference_model=reference_plan["model"],
        replication_analysis_script_sha256=lock["replication_analyzer_sha256"],
        replication_lock_sha256=base.digest(lock_path),
        reference_campaign=lock["reference_campaign"],
        reference_plan_sha256=lock["reference_plan_sha256"],
        reference_result_sha256=lock["reference_result_sha256"],
        secondary_cross_model_descriptive=cross_model_difference(rows, reference_rows),
    )
    return result


def render(result):
    text = base.render(result).replace(
        "# Controlled notice placement: confirmation result",
        "# Controlled notice placement: same-task 14B replication", 1)
    comparison = result["secondary_cross_model_descriptive"]
    ci = comparison["stratified_bootstrap_95_percentile_interval"]
    lines = [text.rstrip(), "", "## Prespecified secondary cross-model description", "",
             f"Reference: `{result['reference_campaign']}` ({result['reference_model']}). "
             f"Replication model: {result['model']}.", "",
             f"Front − tail: 7B {100 * comparison['reference_front_minus_tail']:+.2f} points; "
             f"14B {100 * comparison['replication_front_minus_tail']:+.2f} points.", "",
             f"D = (front − tail)14B − (front − tail)7B: "
             f"**{100 * comparison['difference']:+.2f} percentage points**; "
             f"95% stratified percentile interval [{100 * ci[0]:.2f}, {100 * ci[1]:.2f}] points.", "",
             "20,000 resamples, seed 20261110; each draw retains one task's two models and "
             "three arms, with six draws in each of six families. The 36 tasks were already "
             "used by the reference experiment. This is a secondary description, without a "
             "cross-model significance claim or pooling the evaluations as 72 independent tasks. "
             "It does not isolate parameter count from other differences between the two models.", "",
             f"Reference plan SHA256: `{result['reference_plan_sha256']}`.",
             f"Reference result SHA256: `{result['reference_result_sha256']}`.",
             f"Base analyzer SHA256: `{result['analysis_script_sha256']}`.",
             f"Replication analyzer SHA256: `{result['replication_analysis_script_sha256']}`.",
             f"Replication lock SHA256: `{result['replication_lock_sha256']}`.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--reference-campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must be a new directory; refusing to overwrite existing output")
    result = summarize(args.campaign, args.reference_campaign)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    (args.out / "result.md").write_text(render(result))
    print(json.dumps({"status": "verified", "episodes": result["episodes"], "primary": result["primary"],
                      "secondary_difference": result["secondary_cross_model_descriptive"]["difference"]}))


if __name__ == "__main__":
    main()
