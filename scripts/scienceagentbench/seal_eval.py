"""Score ScienceAgentBench submissions from an EGAB experiment with the official harness.

The search never sees evaluation scripts, gold programs, or rubrics; this is
the only step that does. Each (arm, seed) is scored in its own harness run.

Submission choice per arm (``--submission auto``): Base and Direct-Knowledge
submit their last program, as official self-debug does; EGAB arms submit the
incumbent (the program that got furthest). ``last``/``best`` force one rule.

Usage:
  EGAB_SAB_ROOT=<checkout> python scripts/scienceagentbench/seal_eval.py artifacts/<exp>/out --workers 4
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAB_ROOT = Path(os.environ.get("EGAB_SAB_ROOT", "/workspace/external/ScienceAgentBench"))
HARNESS_PYTHON = os.environ.get("EGAB_SAB_HARNESS_PYTHON", str(Path.home() / ".venvs/sab-harness/bin/python"))


def choose(arm: str, rule: str) -> str:
    if rule != "auto":
        return rule
    return "best" if arm.startswith("EGAB") else "last"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiment", type=Path, help="runner --output directory")
    parser.add_argument("--submission", choices=["auto", "last", "best"], default="auto")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--judge-key", default="unused-non-figure-tasks", help="GPT-4o judge key; figure tasks only")
    args = parser.parse_args(argv)
    exp = args.experiment.resolve()
    sealed = exp / f"sealed-{args.submission}"
    if sealed.exists():
        raise SystemExit(f"refusing to overwrite {sealed}")
    order = [json.loads(line)["instance_id"] for line in (SAB_ROOT / "_download/verified.jsonl").read_text().splitlines() if line.strip()]

    groups: dict[tuple[str, int], list[dict]] = defaultdict(list)
    for run_json in sorted(exp.glob("*/seed-*/*/run.json")):
        state = json.loads(run_json.read_text())
        meta = state.get("sab") or {}
        rule = choose(state["arm"], args.submission)
        source = run_json.parent / f"submission_{rule}.py"
        groups[(state["arm"], int(state["seed"]))].append({
            "task": int(meta["instance_id"]), "gold": meta["gold_program_name"], "source": source, "rule": rule,
            "search_stage": meta.get(f"final_stage_{rule}"),
        })

    rows = []
    for (arm, seed), items in sorted(groups.items()):
        work = sealed / f"{arm}__seed{seed}"
        preds = work / "pred_programs"
        preds.mkdir(parents=True)
        for item in items:
            target = preds / f"pred_{item['gold']}"
            if item["source"].is_file():
                shutil.copy(item["source"], target)
            else:
                target.write_text("ERROR\n", encoding="utf-8")  # no program was ever executed
        log = work / "eval.jsonl"
        env = {**os.environ, "HF_ENDPOINT": os.environ.get("HF_ENDPOINT", "https://hf-mirror.com")}
        command = [
            HARNESS_PYTHON, str(HERE / "run_harness.py"), "--benchmark_path", "benchmark",
            "--pred_program_path", str(preds), "--log_fname", str(log), "--run_id", f"egab_{exp.parent.name}_{arm}_{seed}",
            "--split", "verified", "--cache_level", "base", "--max_workers", str(args.workers),
            "--timeout", str(args.timeout), "--instance_ids", *[str(i["task"]) for i in items],
            # The harness requires a judge key at startup; only figure tasks use it.
            "--openai_api_key", args.judge_key,
        ]
        with (work / "harness.log").open("w") as handle:
            subprocess.run(command, cwd=SAB_ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, check=False)
        results = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        for item in items:
            index = order.index(item["task"])
            result = results[index] if index < len(results) else {}
            rows.append({
                "arm": arm, "seed": seed, "task": item["task"], "submission": item["rule"],
                "search_stage": item["search_stage"], "valid_program": result.get("valid_program"),
                "success_rate": result.get("success_rate"), "codebert_score": result.get("codebert_score"),
                "log_info": str(result.get("log_info", ""))[:300],
            })

    (sealed / "sealed.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
    with (sealed / "sealed.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["arm"])
        writer.writeheader()
        writer.writerows(rows)
    for arm in sorted({r["arm"] for r in rows}):
        mine = [r for r in rows if r["arm"] == arm]
        sr = sum(bool(r["success_rate"]) for r in mine)
        ver = sum(bool(r["valid_program"]) for r in mine)
        print(f"{arm:18} SR {sr}/{len(mine)}  VER {ver}/{len(mine)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
