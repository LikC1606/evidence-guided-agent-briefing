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
import re
import os
import shutil
import subprocess
import sys
import time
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
    parser.add_argument("experiments", type=Path, nargs="+", help="runner --output directories")
    parser.add_argument("--output", type=Path, help="sealed dir (default: <first experiment>/sealed-<rule>)")
    parser.add_argument("--submission", choices=["auto", "last", "best"], default="auto")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--judge-key", default="unused-non-figure-tasks", help="GPT-4o judge key; figure tasks only")
    parser.add_argument("--parallel-groups", type=int, default=1,
                        help="score this many (arm, seed) groups at once, each with its own image names")
    args = parser.parse_args(argv)
    experiments = [e.resolve() for e in args.experiments]
    sealed = (args.output or experiments[0] / f"sealed-{args.submission}").resolve()
    # Unique per sealing: the harness reuses any report.json under a run id.
    stamp = time.strftime("%m%d%H%M%S")
    if sealed.exists():
        raise SystemExit(f"refusing to overwrite {sealed}")
    order = [json.loads(line)["instance_id"] for line in (SAB_ROOT / "_download/verified.jsonl").read_text().splitlines() if line.strip()]

    groups: dict[tuple[str, int], list[dict]] = defaultdict(list)
    seen: set[tuple[str, int, int]] = set()
    for run_json in sorted(p for exp in experiments for p in exp.glob("*/seed-*/*/run.json")):
        state = json.loads(run_json.read_text())
        meta = state.get("sab") or {}
        key = (state["arm"], int(state["seed"]), int(meta["instance_id"]))
        if key in seen:
            raise SystemExit(f"duplicate arm/seed/task across experiments: {key}")
        seen.add(key)
        rule = choose(state["arm"], args.submission)
        source = run_json.parent / f"submission_{rule}.py"
        groups[(state["arm"], int(state["seed"]))].append({
            "task": int(meta["instance_id"]), "gold": meta["gold_program_name"], "source": source, "rule": rule,
            "search_stage": meta.get(f"final_stage_{rule}"),
        })

    def score_group(arm: str, seed: int, items: list[dict]) -> list[dict]:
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
        cache_level = "base"
        suffix = ""
        if args.parallel_groups > 1:
            # Own image names per group, so groups can overlap; "instance" keeps
            # the harness cleanup from force-removing other groups' images.
            suffix = re.sub(r"[^a-z0-9]+", "-", f"{stamp}-{arm}-{seed}".lower()).strip("-")
            env["EGAB_SAB_IMAGE_SUFFIX"] = suffix
            cache_level = "instance"
        command = [
            HARNESS_PYTHON, str(HERE / "run_harness.py"), "--benchmark_path", "benchmark",
            "--pred_program_path", str(preds), "--log_fname", str(log), "--run_id", f"egab_{sealed.name}_{stamp}_{arm}_{seed}",
            "--split", "verified", "--cache_level", cache_level, "--max_workers", str(args.workers),
            "--timeout", str(args.timeout), "--instance_ids", *[str(i["task"]) for i in items],
            # The harness requires a judge key at startup; only figure tasks use it.
            "--openai_api_key", args.judge_key,
        ]
        with (work / "harness.log").open("w") as handle:
            subprocess.run(command, cwd=SAB_ROOT, env=env, stdout=handle, stderr=subprocess.STDOUT, check=False)
        if suffix:
            images = subprocess.run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}}"], capture_output=True, text=True).stdout.split()
            mine = [image for image in images if image.startswith("sab.eval.") and f".{suffix}:" in image]
            if mine:
                subprocess.run(["docker", "rmi", "-f", *mine], capture_output=True)
        results = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
        out = []
        for item in items:
            index = order.index(item["task"])
            result = results[index] if index < len(results) else {}
            out.append({
                "arm": arm, "seed": seed, "task": item["task"], "submission": item["rule"],
                "search_stage": item["search_stage"], "valid_program": result.get("valid_program"),
                "success_rate": result.get("success_rate"), "codebert_score": result.get("codebert_score"),
                "log_info": str(result.get("log_info", ""))[:300],
            })
        return out

    from concurrent.futures import ThreadPoolExecutor

    ordered = sorted(groups.items())
    with ThreadPoolExecutor(max_workers=max(1, args.parallel_groups)) as pool:
        futures = [pool.submit(score_group, arm, seed, items) for (arm, seed), items in ordered]
        rows = [row for future in futures for row in future.result()]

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
