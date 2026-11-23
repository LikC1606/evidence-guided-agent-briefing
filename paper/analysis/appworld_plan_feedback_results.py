#!/usr/bin/env python3
"""Check that a receipt restoration run changes only the post-plan continuation."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from appworld_agent_results import compare, load_arm, load_split, read_json, summarize
from appworld_executable_plan_results import (
    SETTINGS, audit_episode, compare_evidence, plan_steps, require, without_replay,
)


def without_restoration(step):
    step = without_replay(step)
    if plan := step.get("action_plan"):
        step["action_plan"] = {key: value for key, value in plan.items() if key != "restored_receipt_context"}
    return step


def audit(run, split, *, retained=False):
    arm = "retained" if retained else "restored"
    resumed = run / split
    config = read_json(resumed / "run.json")
    execute = Path(config["model_replay"])
    archived = read_json(execute / "run.json")
    receipt = Path(archived["model_replay"])
    require(bool(config.get("restore_receipt_on_plan_failure")) == (not retained)
            and bool(config.get("resume_after_plan_failure")) == retained
            and not archived.get("restore_receipt_on_plan_failure")
            and not archived.get("resume_after_plan_failure")
            and not config["resume_at_page_review"] and archived["resume_at_page_review"]
            and config["action_plan"] == archived["action_plan"] == "execute"
            and config["repair_action_plan"] and archived["repair_action_plan"]
            and config["action_plan_sha256"] == archived["action_plan_sha256"]
            and all(config[key] == archived[key] for key in SETTINGS), "Execution settings changed")
    driver = run / "frozen" / "benchmark_appworld_agent.py"
    require(config["driver_sha256"] == sha256(driver.read_bytes()).hexdigest()
            and resumed.with_suffix(".exit").read_text().strip() == "0", "Run did not finish with its frozen driver")
    data = Path(config["root"]) / "data"
    ids, scenarios, split_hash = load_split(data / "datasets" / f"{split}.txt")
    paths = {"receipt": receipt, "execute": execute, arm: resumed}
    results = {name: load_arm(path, config["mode"], ids, split, split_hash) for name, path in paths.items()}
    require(all(set(rows) == set(ids) and all("error" not in row for row in rows.values())
                for rows in results.values()), "Expected all native scores in the original split")
    rows = []
    for task in ids:
        e_row, r_row = (results[name][task] for name in ("execute", arm))
        original, _ = audit_episode(execute / task, e_row, archived, "execute")
        candidate, _ = audit_episode(resumed / task, r_row, config, "execute")
        compare_evidence(original, candidate, arm, task)
        plan = plan_steps(original)
        restored_steps = [s["step"] for s in plan_steps(candidate) if s["action_plan"].get("restored_receipt_context")]
        expected = (plan[-1]["step"] if plan and
                    plan[-1]["action_plan"]["status"] in ("failed_to_prepare", "skipped") else None)
        require(restored_steps == ([expected] if expected is not None and not retained else []),
                f"Wrong restoration boundary in {task}")
        prefix = expected if expected is not None else len(original)
        require(len(candidate) >= prefix and all(
            without_restoration(a) == without_restoration(b) and (b["from_reference"] or b.get("from_model_replay"))
            for a, b in zip(original[:prefix], candidate[:prefix])
        ) and e_row["fork_sha256"] == r_row["fork_sha256"], f"Unmatched preparation or earlier action in {task}")
        if expected is None:
            require(len(candidate) == len(original) and r_row["new_model_calls"] == 0
                    and all(r_row[key] == e_row[key] for key in ("success", "tests_passed", "tests")),
                    f"Score or trace changed without restoration in {task}")
        else:
            require(not any(s.get("from_model_replay") or s["from_reference"] for s in candidate[prefix:]),
                    f"Replayed the archived actor after the intervention in {task}")
        rows.append({
            "task_id": task, "resumed_at_turn": expected, "matched_prefix_turns": prefix,
            "regenerated_actor_turns": r_row["new_model_calls"],
            "scores": {name: grades[task]["success"] for name, grades in results.items()},
        })
    return {
        "split": split, "model": config["model"], "generation_seed": config["seed"],
        "episode_count": len(rows), "episodes_resumed": sum(row["resumed_at_turn"] is not None for row in rows),
        "episodes_with_new_actor_turns": sum(bool(row["regenerated_actor_turns"]) for row in rows),
        "model_turns_verified": sum(row["matched_prefix_turns"] for row in rows),
        "metrics": {name: summarize(grades, ids, scenarios)[0] for name, grades in results.items()},
        f"{arm}_comparisons": {
            name: compare(results[arm], results[name], scenarios, 10_000, 20261119)
            for name in ("execute", "receipt")
        },
        "result_hashes": {name: sha256((path / "results.json").read_bytes()).hexdigest()
                          for name, path in paths.items()},
        "tasks": rows,
    }


def compare_live(restored, retained, split):
    result = audit(restored, split)
    control = audit(retained, split, retained=True)
    require(all(result["result_hashes"][arm] == control["result_hashes"][arm]
                for arm in ("receipt", "execute")), "The two continuations use different archives")
    cfg = read_json(restored / split / "run.json")
    ctl = read_json(retained / split / "run.json")
    require(all(cfg[key] == ctl[key] for key in SETTINGS)
            and (split == "dev" or cfg["jobs"] == ctl["jobs"]),
            "The two live continuations use different settings")
    ids, scenarios, split_hash = load_split(Path(cfg["root"]) / "data/datasets" / f"{split}.txt")
    both = ("restored", "retained")
    paths = dict(zip(both, (restored / split, retained / split)))
    results = {arm: load_arm(path, cfg["mode"], ids, split, split_hash) for arm, path in paths.items()}
    for a, b in zip(result["tasks"], control["tasks"], strict=True):
        require(all(a[key] == b[key] for key in ("task_id", "resumed_at_turn", "matched_prefix_turns")),
                "The two continuing actors started at different turns")
        a["scores"]["retained"] = b["scores"]["retained"]
        a["retained_actor_turns"] = b["regenerated_actor_turns"]
    result["metrics"]["retained"] = control["metrics"]["retained"]
    result["result_hashes"]["retained"] = control["result_hashes"]["retained"]
    result["parallel_episodes"] = {"restored": cfg["jobs"], "retained": ctl["jobs"]}
    result["restored_comparisons"]["retained"] = compare(
        results["restored"], results["retained"], scenarios, 10_000, 20261119,
    )
    result["retained_comparisons"] = control["retained_comparisons"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--split", required=True, choices=("dev", "test_normal", "test_challenge"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--retained", type=Path, help="Also audit a fresh control that keeps the failure conversation")
    args = parser.parse_args()
    report = (compare_live(args.run.resolve(), args.retained.resolve(), args.split) if args.retained
              else audit(args.run.resolve(), args.split))
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
