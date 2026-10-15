#!/usr/bin/env python3
"""Freeze and execute an interleaved Stage-4 schedule; never retry recorded cells."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run_ds1000_egab as runner

ARMS = ("base", "prior", "mismatched_prior", "feedback", "egab", "mismatched_feedback")
MODELS = ("deepseek", "glm-flash")
SOURCE_FILES = (
    "scripts/run_ds1000_egab.py", "scripts/egab_llm_client.py", "scripts/ds1000_eval.py",
    "paper/analysis/run_stage4.py", "paper/analysis/build_ds1000_cpu_cohort.py",
    "docs/stage4-preregistered-expansion.md",
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(args) -> dict:
    cohort = json.loads(args.cohort.read_text())
    rng = random.Random(20261004)
    pools = [list(cohort["selected"][library]) for library in cohort["libraries"]]
    for pool in pools:
        rng.shuffle(pool)
    tasks = [task for block in zip(*pools) for task in block]
    arm_order = list(ARMS)
    rng.shuffle(arm_order)
    cells = []
    for task_index, task in enumerate(tasks):
        offset = task_index % len(ARMS)
        rotated = arm_order[offset:] + arm_order[:offset]
        for arm_index, arm in enumerate(rotated):
            models = MODELS if (task_index + arm_index) % 2 == 0 else MODELS[::-1]
            for model in models:
                cells.append({"problem_id": task, "arm": arm, "model": model})
    return {
        "schema": "egab.stage4.v1", "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "protocol": "stage4", "max_rounds": 3, "max_tokens": 4096, "temperature": 0.6,
        "request_retries": 2, "request_timeout_s": 90, "shared_slots": 1,
        "schedule_seed": 20261004, "api_model_seed": None,
        "eval_python": args.eval_python, "cohort": str(args.cohort),
        "dataset": str(args.dataset), "outdir": str(args.outdir),
        "sha256": {str(args.dataset): digest(args.dataset), str(args.cohort): digest(args.cohort),
                   **{name: digest(ROOT / name) for name in SOURCE_FILES}},
        "cells": cells,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", type=Path, default=Path("/tmp/ds1000.jsonl"))
    ap.add_argument("--cohort", type=Path, default=Path("paper/analysis/STAGE4_COHORT.json"))
    ap.add_argument("--outdir", type=Path, default=Path("paper/analysis/results/stage4_raw"))
    ap.add_argument("--eval-python", required=True)
    ap.add_argument("--freeze-only", action="store_true")
    args = ap.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)
    manifest_path = args.outdir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        for name, expected in manifest["sha256"].items():
            path = Path(name) if Path(name).is_absolute() else ROOT / name
            if digest(path) != expected:
                raise ValueError(f"frozen input changed: {name}")
        if args.eval_python != manifest["eval_python"]:
            raise ValueError("frozen evaluator Python changed")
        if str(args.outdir) != manifest["outdir"] or str(args.cohort) != manifest["cohort"]:
            raise ValueError("frozen output/cohort changed")
        if str(args.dataset) != manifest["dataset"]:
            raise ValueError("frozen dataset changed")
    else:
        manifest = freeze(args)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    manifest_hash = digest(manifest_path)
    if args.freeze_only:
        print(f"frozen {len(manifest['cells'])} cells; manifest sha256={manifest_hash}")
        return
    for name, expected in (("EGAB_LLM_RETRIES", "2"), ("EGAB_LLM_TIMEOUT", "90"),
                           ("EGAB_LLM_SLOTS", "1")):
        if os.environ.get(name) != expected:
            raise ValueError(f"{name} must equal frozen setting {expected}")
    runner.VENV_PY = args.eval_python
    problems = {int(p["metadata"]["problem_id"]): p
                for p in map(json.loads, args.dataset.read_text().splitlines())}
    done = set()
    for model in MODELS:
        for arm in ARMS:
            path = args.outdir / model / f"runs_{arm}.jsonl"
            if not path.exists():
                continue
            for line in path.read_text().splitlines():
                row = json.loads(line)
                key = (row["model"], row["arm"], row["problem_id"])
                if row["manifest_sha256"] != manifest_hash or key in done:
                    raise ValueError(f"inconsistent/duplicate recorded cell: {key}")
                done.add(key)
    for index, cell in enumerate(manifest["cells"]):
        key = (cell["model"], cell["arm"], cell["problem_id"])
        if key in done:
            continue
        started = datetime.now(timezone.utc).isoformat()
        record = runner.run_problem(
            problems[cell["problem_id"]], cell["arm"], manifest["max_rounds"], cell["model"],
            manifest["max_tokens"], manifest["temperature"], protocol="stage4",
        )
        record.update(manifest_sha256=manifest_hash, schedule_index=index, started_at_utc=started,
                      finished_at_utc=datetime.now(timezone.utc).isoformat())
        path = args.outdir / cell["model"] / f"runs_{cell['arm']}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as handle:
            handle.write(json.dumps(record) + "\n")
            handle.flush()
        done.add(key)
        error = any("error" in a for a in record["attempts"])
        ceilings = sum(a.get("finish_reason") == "length" for a in record["attempts"])
        print(f"[{index + 1}/{len(manifest['cells'])}] {cell['model']} {cell['arm']} "
              f"p{cell['problem_id']} first={int(record['pass_at_1'])} "
              f"budget={int(record['pass_at_budget'])} rounds={record['rounds_used']} "
              f"transport_error={int(error)} length={ceilings}", flush=True)
    print(f"complete: {len(done)} recorded cells", flush=True)


if __name__ == "__main__":
    main()
