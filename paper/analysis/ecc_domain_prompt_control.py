#!/usr/bin/env python3
"""Repeat Qwen's LOCuST pilot without inviting early abstention."""

import argparse
from pathlib import Path
from types import SimpleNamespace

import ecc_domain_followup as trial
import ecc_domain_followup_results as results
from ecc_retry_control import common, require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--endpoint", default="http://127.0.0.1:18773")
    args = parser.parse_args()
    root = args.run_dir.resolve()
    prior, identity = trial.load(root)
    initial = prior["settings"]["system_prompt"]
    sentence = "Use the value ABSTAIN if the\navailable evidence cannot settle the answer. "
    require(initial.count(sentence) == 1 and initial == trial.PROMPT, "Unexpected initial system prompt")
    system = initial.replace(sentence, "")
    child = root / "prompt-control"
    child.mkdir(exist_ok=True)
    for name in ("db", "frozen-engine", "locust-gold.json", "locust-reference.json"):
        if not (child / name).exists():
            (child / name).symlink_to(Path("..") / name)
    gold = common.read_json(root / "locust-gold.json")
    common.write_json(child / "gold-local.json", gold)
    tasks = [t for t in prior["tasks"] if t["condition"] == "locust_new"]
    freeze = {
        **prior, "parent_freeze_sha256": identity, "settings": {**prior["settings"], "system_prompt": system},
        "control_script_sha256": common.digest(Path(__file__)),
        "tasks": tasks, "models": ["qwen3-8b"],
        "databases": {key: prior["databases"][key] for key in sorted({t["db_key"] for t in tasks})},
        "scoring_artifacts": {name: common.digest(child / name) for name in prior["scoring_artifacts"]},
    }
    if (child / "freeze.json").exists():
        require(freeze == common.read_json(child / "freeze.json"), "Prompt control differs from existing freeze")
    else:
        common.write_json(child / "freeze.json", freeze)
    trial.PROMPT = system
    trial.run(SimpleNamespace(run_dir=child, endpoint=args.endpoint, model="qwen3-8b", smoke=False, workers=8))
    common.write_json(child / "results.json", results.grade(child))


if __name__ == "__main__":
    main()
