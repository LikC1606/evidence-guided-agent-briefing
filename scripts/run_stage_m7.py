#!/usr/bin/env python3
"""Run the M7 calibration matrix: 3 tasks x 2 reps x 4 arms.

Arms (v4 plan Sec 5 M7):
  NATIVE, DIRECT_CONTENT, EGAB_STATIC, EGAB_SELECTIVE_UPDATE
EGAB_SELECTIVE_UPDATE starts from the same frozen agent_brief as EGAB_STATIC and,
through the selective memory gate (scripts/memory_delivery.py), only commits a local
update when new feedback is attributable and budget remains; otherwise the brief is
retained (no_change).

This stage is protocol calibration: use --dry-run and the offline smoke test before
any costly trajectory. It must NOT expand the frozen Stage-B matrix or re-use its
results as confirmation.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DS_PY = Path("/run/determined/workdir/data/EGAB/DeepScientist/runtime/python-env/bin/python")
BM_PY = ROOT / "artifacts" / "pmlbmini-venv" / "bin" / "python"
CODE_DS = ROOT / "artifacts" / "external" / "DeepScientist"
STAGE_B_INPUT = ROOT / "artifacts" / "stage-b" / "input"

TASKS = ("vectorization", "yelp", "whoandwhen")
SEEDS = (230823, 230824)
# M7 protocol arm set (4 arms).
ARM_BRIEF = {
    "DIRECT_CONTENT": "direct_brief.md",
    "EGAB_STATIC": "agent_brief.md",
    "EGAB_SELECTIVE_UPDATE": "agent_brief.md",
}
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_SELECTIVE_UPDATE")
CONTRACT_VERSION = "egab.m7.calibration_matrix.v1"


def task_root(task: str) -> Path:
    return ROOT / "artifacts" / "m0-check" / f"{task}-task-v1" / "agent_workspace"


def brief_source(task: str, arm: str) -> Path:
    if arm == "DIRECT_CONTENT":
        return STAGE_B_INPUT / f"direct_{task}.md"
    return STAGE_B_INPUT / f"agent_brief_{task}.md"


def build_jobs(run_root: Path, prepare: bool) -> list[dict]:
    jobs = []
    for task in TASKS:
        for rep, seed in enumerate(SEEDS):
            for arm in ARMS:
                ws = run_root / task / f"rep{rep}" / f"{arm}_ws"
                if prepare:
                    ws.mkdir(parents=True, exist_ok=True)
                    brief = ARM_BRIEF.get(arm)
                    if brief:
                        shutil.copy2(brief_source(task, arm), ws / brief)
                jobs.append({
                    "task": task, "rep": rep, "arm": arm, "seed": seed,
                    "workspace": str(ws), "content": (arm if arm != "NATIVE" else ""),
                })
    return jobs


def base_cmd(job: dict, args) -> list[str]:
    ws = Path(job["workspace"])
    return [
        str(DS_PY), str(ROOT / "scripts/run_deepscientist_outcome_run.py"),
        "--task-root", str(task_root(job["task"])),
        "--workspace", str(ws),
        "--arm", job["arm"],
        "--seed", str(job["seed"]),
        "--device", "cpu",
        "--budget", "one baseline plus two candidate evaluations",
        "--run-id", f"stage-m7__{job['task']}__{job['arm']}__rep{job['rep']}",
        "--ds-repo", str(CODE_DS),
        "--runner", args.runner,
        "--model", args.model,
        "--benchmark-python", str(BM_PY),
        "--max-evaluations", str(args.max_evaluations),
        "--skill", "optimize",
        "--overwrite",
    ]


def outcome_exists(job: dict) -> bool:
    ws = Path(job["workspace"])
    norm = ws / "normalized" / "outcome_result.json"
    if not norm.is_file():
        return False
    try:
        return bool(json.loads(norm.read_text()).get("valid"))
    except Exception:
        return False


def run_one(job: dict, args) -> dict:
    ws = Path(job["workspace"])
    for stale in ("deepscientist_input", "deepscientist_home"):
        target = ws / stale
        if target.exists():
            for _ in range(5):
                try:
                    shutil.rmtree(target); break
                except Exception:
                    os.system(f"find {target} -delete 2>/dev/null")
    env = dict(os.environ)
    env["HOME"] = "/run/determined/workdir/home"
    env["CODEX_HOME"] = "/run/determined/workdir/home/.codex"
    cmd = base_cmd(job, args)
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(ROOT))
    result = {"job": job, "returncode": proc.returncode}
    try:
        result["json"] = json.loads(proc.stdout)
    except Exception:
        result["stdout"] = proc.stdout[-3000:]
        result["stderr"] = proc.stderr[-2000:]
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", default=str(ROOT / "artifacts/m7"))
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--runner", default="codex")
    ap.add_argument("--max-evaluations", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    run_root = Path(args.run_root)
    jobs = build_jobs(run_root, prepare=not args.dry_run)
    if args.only:
        parts = [p.strip() for p in args.only.split(",") if p.strip()]
        jobs = [j for j in jobs if any(f"{j['task']}.{j['arm']}.{j['rep']}" == p
                                       or f"{j['task']}.{j['arm']}" == p
                                       or j['task'] == p for p in parts)]
    if args.dry_run:
        for j in jobs:
            print("[DRY]", j["task"], j["arm"], "rep", j["rep"], "workspace", j["workspace"])
        print(f"[DRY] total slots: {len(jobs)}")
        return 0
    missing = [str(brief_source(j["task"], j["arm"])) for j in jobs
               if ARM_BRIEF.get(j["arm"]) and not brief_source(j["task"], j["arm"]).is_file()]
    if missing:
        print("[ERROR] missing M7 input brief files:", file=sys.stderr)
        for m in sorted(set(missing)):
            print("  " + m, file=sys.stderr)
        return 1
    outcomes = []
    for j in jobs:
        if outcome_exists(j):
            print(f"[SKIP ] {j['task']}/{j['arm']}/rep{j['rep']} already completed", flush=True)
            outcomes.append({"job": j, "returncode": 0, "json": {"status": "ok", "skipped": True}})
            continue
        print(f"[START] {j['task']}/{j['arm']}/rep{j['rep']} (seed {j['seed']})", flush=True)
        r = run_one(j, args)
        status = (r.get("json") or {}).get("status") if r.get("json") else "no-json"
        print(f"[DONE ] {j['task']}/{j['arm']}/rep{j['rep']} rc={r['returncode']} status={status}", flush=True)
        outcomes.append(r)
    summary = {
        "contract_version": CONTRACT_VERSION,
        "model": args.model,
        "runner": args.runner,
        "max_evaluations": args.max_evaluations,
        "arms": list(ARMS),
        "jobs": [
            {
                "task": o["job"]["task"],
                "arm": o["job"]["arm"],
                "rep": o["job"]["rep"],
                "seed": o["job"]["seed"],
                "returncode": o["returncode"],
                "status": (o.get("json") or {}).get("status"),
                "workspace": o["job"]["workspace"],
            }
            for o in outcomes
        ],
        "count": len(outcomes),
    }
    out_path = run_root / "m7_matrix_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"WROTE {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
