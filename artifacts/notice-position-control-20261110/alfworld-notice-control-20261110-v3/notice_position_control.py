"""Verify and summarize one complete frozen notice-position confirmation run."""

from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import sys


ARMS = ("notice_absent", "notice_front", "notice_tail")
BOOTSTRAP_SEED = 20261110
BOOTSTRAP_SAMPLES = 20000


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def paired(rows, treatment, control):
    by_task = defaultdict(dict)
    for row in rows:
        by_task[row["task"]][row["arm"]] = row["success"]
    differences = [int(item[treatment]) - int(item[control]) for item in by_task.values()]
    wins, losses = differences.count(1), differences.count(-1)
    n = wins + losses
    p = min(1., 2 * sum(math.comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n)
    return {"treatment": treatment, "control": control, "tasks": len(differences),
            "wins": wins, "losses": losses, "ties": differences.count(0),
            "success_difference": statistics.mean(differences), "exact_mcnemar_p": p}


def quantile(values, q):
    position = (len(values) - 1) * q
    lower = math.floor(position)
    upper = math.ceil(position)
    return values[lower] + (position - lower) * (values[upper] - values[lower])


def stratified_interval(rows, samples=BOOTSTRAP_SAMPLES):
    tasks = defaultdict(dict)
    families = {}
    for row in rows:
        tasks[row["task"]][row["arm"]] = row["success"]
        families[row["task"]] = row["family"]
    groups = defaultdict(list)
    for task in sorted(tasks):
        groups[families[task]].append(int(tasks[task]["notice_front"])
                                      - int(tasks[task]["notice_tail"]))
    rng = random.Random(BOOTSTRAP_SEED)
    values = []
    for _ in range(samples):
        values.append(sum(rng.choice(group) for family, group in sorted(groups.items())
                          for _ in group) / len(tasks))
    values.sort()
    return [quantile(values, .025), quantile(values, .975)]


def action_timing(receipt):
    records = receipt["actor_prompt_records"]
    before = [record["public_steps_before"] for record in records]
    assert before and before[0] == 0
    assert before == sorted(before)
    final = len(receipt["trace"])
    assert before[-1] <= final
    after = before[1:] + [final]
    first, streak, longest = None, 0, 0
    for index, (start, end) in enumerate(zip(before, after), 1):
        if end > start:
            if first is None:
                first = index
            streak = 0
        else:
            streak += 1
            longest = max(longest, streak)
    return {"first_environment_step_actor_call": first,
            "longest_actor_streak_without_environment_step": longest}


def summarize(campaign):
    campaign = Path(campaign)
    plan_path, run = campaign / "plan.json", campaign / "run"
    plan = json.loads(plan_path.read_text())
    lock = json.loads((campaign / "protocol-lock.json").read_text())
    assert lock["stage"] == "confirmation"
    assert digest(plan_path) == lock["plan_sha256"]
    assert digest(campaign / "notice-position-control-protocol.md") == lock["protocol_sha256"]
    pool = json.loads((campaign / "notice-position-control-pool.json").read_text())
    assert {t["id"] for t in plan["tasks"]} == set(pool["confirmation_task_ids"])
    assert len(plan["tasks"]) == lock["confirmation_target_count"]
    assert json.loads((run / "plan.json").read_text()) == plan
    for name, sha in plan["source_hashes"].items():
        assert digest(campaign / "source" / name) == sha
    subprocess.run([sys.executable, "-B", str(campaign / "source/scripts/benchmark_alfworld.py"),
                    "--analyze", "--out", str(run)], check=True, capture_output=True, text=True)
    checked = json.loads((run / "analysis.json").read_text())
    rows = json.loads((run / "rows.json").read_text())
    primary = paired(rows, "notice_front", "notice_tail")
    assert primary["wins"] == checked["primary"]["front_wins"]
    assert primary["losses"] == checked["primary"]["front_losses"]
    assert primary["exact_mcnemar_p"] == checked["primary"]["exact_mcnemar_p"]
    primary["stratified_bootstrap_95_percentile_interval"] = stratified_interval(rows)
    primary["bootstrap_samples"] = BOOTSTRAP_SAMPLES
    primary["bootstrap_seed"] = BOOTSTRAP_SEED
    families = {}
    for family in sorted({row["family"] for row in rows}):
        families[family] = {arm: sum(row["success"] for row in rows
                                   if row["family"] == family and row["arm"] == arm) for arm in ARMS}
    timing, receipt_hashes, costs = {}, {}, {}
    for arm in ARMS:
        subset = [r for r in rows if r["arm"] == arm]
        events = []
        for row in subset:
            name = f"{row['task']}--{arm}.json"
            receipt = json.loads((run / name).read_text())
            events.append({"task": row["task"], **action_timing(receipt)})
            receipt_hashes[name] = digest(run / name)
        timing[arm] = events
        costs[arm] = {key: sum(row[key] for row in subset) for key in
                      ("model_calls", "actor_calls", "egab_calls", "prompt_tokens", "generated_tokens", "seconds")}
    return {"campaign": campaign.name, "protocol_sha256": lock["protocol_sha256"],
            "plan_sha256": lock["plan_sha256"], "analysis_script_sha256": digest(__file__),
            "scope": pool["scope"], "episodes": len(rows), "primary": primary,
            "secondary_descriptive": [paired(rows, arm, "notice_absent") for arm in ARMS[1:]],
            "arms": checked["arms"], "families": families, "cost_totals": costs,
            "action_timing": timing, "receipt_sha256": receipt_hashes}


def render(result):
    primary = result["primary"]
    ci = primary["stratified_bootstrap_95_percentile_interval"]
    lines = ["# Controlled notice placement: confirmation result", "",
             f"Campaign: `{result['campaign']}`. Complete episodes: {result['episodes']}.", "",
             result["scope"] + ".", "",
             f"Primary front − tail: **{primary['success_difference'] * 100:+.2f} percentage points**, "
             f"{primary['wins']} wins / {primary['losses']} losses / {primary['ties']} ties; "
             f"two-sided exact McNemar **p={primary['exact_mcnemar_p']:.8g}**.",
             f"Prespecified 95% task bootstrap interval: [{100 * ci[0]:.2f}, {100 * ci[1]:.2f}] points "
             "(20,000 resamples, seed 20261110, stratified by family).", "",
             "| Arm | Success | Zero-step episodes | Think / ask / other outputs | Mean calls | Mean prompt / generated tokens |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for arm in ARMS:
        data = result["arms"][arm]; b = data["behaviour"]
        lines.append(f"| {arm} | {data['successes']}/{data['episodes']} | "
                     f"{b['zero_environment_step_episodes']} | {b['think']} / {b['ask']} / {b['other']} | "
                     f"{data['mean_model_calls']:.2f} | {data['mean_prompt_tokens']:.2f} / {data['mean_generated_tokens']:.2f} |")
    lines += ["", "Other outputs are not automatically executed actions. All three arms share the controller/helper; "
              "absent is a no-notice control, not the native baseline.", "",
              "| Task family | Absent | Front | Tail |", "| --- | ---: | ---: | ---: |"]
    for family, values in result["families"].items():
        lines.append(f"| {family} | " + " | ".join(str(values[a]) for a in ARMS) + " |")
    lines += ["", "Comparisons with absent are secondary and descriptive; no multiplicity-adjusted claims."]
    for item in result["secondary_descriptive"]:
        lines.append(f"- {item['treatment']} − absent: {100 * item['success_difference']:+.2f} points, "
                     f"W/L/T {item['wins']}/{item['losses']}/{item['ties']}, p={item['exact_mcnemar_p']:.8g}.")
    lines += ["", "This experiment tests placement under one fixed model and existing task families. "
              "It does not establish a repaired interface, collaboration benefit, or cross-model generalization.", "",
              f"Protocol SHA256: `{result['protocol_sha256']}`.",
              f"Plan SHA256: `{result['plan_sha256']}`.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = summarize(args.campaign)
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    (args.out / "result.md").write_text(render(result))
    print(json.dumps({"status": "verified", "episodes": result["episodes"], "primary": result["primary"]}))


if __name__ == "__main__":
    main()
