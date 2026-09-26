#!/usr/bin/env python3
"""M8b budget-scan: test whether the EGAB content increment (STATIC vs NATIVE/DC)
becomes visible when the evaluation budget is raised from 3 to 6
(1 baseline + up to 5 candidates). This is an exploratory follow-up to the
pre-registered M8 (which froze max_evaluations=3 and concluded no-go), used to
test the hypothesis that the no-go result was partly an artifact of the tiny budget.
Results are written to artifacts/m8-budget/ and are NOT part of the frozen M8 run.
"""
from __future__ import annotations
import argparse, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DS_PY = Path("/run/determined/workdir/data/EGAB/DeepScientist/runtime/python-env/bin/python")
BM_PY = ROOT / "artifacts" / "pmlbmini-venv" / "bin" / "python"
CODE_DS = ROOT / "artifacts" / "external" / "DeepScientist"
M8_MATRIX = ROOT / "artifacts" / "m8-confirm" / "matrix"
INPUT_DIR = ROOT / "artifacts" / "m8-confirm" / "input"
OUT_ROOT = ROOT / "artifacts" / "m8-budget"
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC")
ARM_BRIEF = {"NATIVE": None, "DIRECT_CONTENT": "direct_brief.md", "EGAB_STATIC": "agent_brief.md"}

def seed_for_rep(rep): return (230823, 230824)[rep]

def build_jobs(tasks, budget):
    jobs = []
    for task in tasks:
        for rep in (0, 1):
            seed = seed_for_rep(rep)
            tr = M8_MATRIX / f"build/block-{task}-seed{seed}/task-root-seed{seed}"
            if not tr.is_dir():
                print(f"[WARN] task-root missing for {task} rep{rep}; skipping", flush=True)
                continue
            for arm in ARMS:
                ws = OUT_ROOT / task / f"rep{rep}" / f"{arm}_ws"
                jobs.append({"task": task, "rep": rep, "arm": arm, "seed": seed,
                             "content": ("" if arm == "NATIVE" else (INPUT_DIR / f"agent_brief_{task}.md"
                                        if arm == "EGAB_STATIC" else INPUT_DIR / f"direct_{task}.md")),
                             "workspace": str(ws), "task_root": str(tr)})
    return jobs

def outcome_ok(job):
    ws = Path(job["workspace"])
    nf = ws / "normalized" / "outcome_result.json"
    if not nf.is_file():
        return False
    try:
        o = json.loads(nf.read_text())
        a = json.loads((ws / "normalized" / "post_run_audit.json").read_text())
        return bool(o.get("valid")) and a.get("status") == "ok" and \
            o.get("task") == f"pmlbmini/{job['task']}/outer_fold_0"
    except Exception:
        return False

def run_one(job, args):
    ws = Path(job["workspace"])
    for stale in ("deepscientist_input", "deepscientist_home"):
        t = ws / stale
        if t.exists():
            subprocess.run(["find", str(t), "-name", ".nfs*", "-delete"], capture_output=True)
            subprocess.run(["find", str(t), "-delete"], capture_output=True)
    ws.mkdir(parents=True, exist_ok=True)
    # copy brief (re-mount deterministically)
    for fn in ("agent_brief.md", "direct_brief.md"):
        f = ws / fn
        f.unlink(missing_ok=True)
    if job["content"]:
        shutil.copy2(job["content"], ws / job["content"].name)
    cmd = [str(DS_PY), str(ROOT / "scripts/run_deepscientist_outcome_run.py"),
           "--task-root", job["task_root"], "--workspace", str(ws),
           "--arm", job["arm"], "--seed", str(job["seed"]), "--device", "cpu",
           "--budget", f"one baseline plus {args.max_evaluations-1} candidate evaluations",
           "--run-id", f"m8b__{job['task']}__{job['arm']}__rep{job['rep']}__m{args.max_evaluations}",
           "--ds-repo", str(CODE_DS), "--runner", args.runner, "--model", args.model,
           "--benchmark-python", str(BM_PY), "--max-evaluations", str(args.max_evaluations),
           "--skill", "optimize", "--overwrite"]
    env = dict(os.environ)
    env["HOME"] = "/run/determined/workdir/home"
    env["CODEX_HOME"] = "/run/determined/workdir/home/.codex"
    r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(ROOT))
    result = {"job": job, "returncode": r.returncode}
    try:
        result["json"] = json.loads(r.stdout)
    except Exception:
        result["stdout"] = r.stdout[-2000:]
    return result

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default="sonar")
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--runner", default="codex")
    ap.add_argument("--max-evaluations", type=int, default=6)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--reps", default="0,1")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    tasks = tuple(t.strip() for t in args.tasks.split(",") if t.strip())
    arms = tuple(a.strip() for a in args.arms.split(",") if a.strip())
    reps = tuple(int(r) for r in args.reps.split(",") if r.strip())
    jobs = [j for j in build_jobs(tasks, args.max_evaluations) if j["arm"] in arms and j["rep"] in reps]
    if args.only:
        parts = [p.strip() for p in args.only.split(",") if p.strip()]
        jobs = [j for j in jobs if any(f"{j['task']}.{j['arm']}.{j['rep']}" == p
                                       or f"{j['task']}.{j['arm']}" == p or j["task"] == p for p in parts)]
    summary = {"experiment": "M8b budget-scan", "model": args.model,
               "max_evaluations": args.max_evaluations, "tasks": list(tasks),
               "arms": list(arms), "slots": []}
    for j in jobs:
        if outcome_ok(j):
            print(f"[SKIP ] {j['task']}/{j['arm']}/rep{j['rep']} already done", flush=True)
            summary["slots"].append({"task": j["task"], "arm": j["arm"], "rep": j["rep"],
                                     "status": "ok", "skipped": True})
            continue
        print(f"[START] {j['task']}/{j['arm']}/rep{j['rep']} (m{args.max_evaluations})", flush=True)
        r = run_one(j, args)
        st = ((r.get("json") or {}).get("status")) if r.get("json") else "no-json"
        print(f"[DONE ] {j['task']}/{j['arm']}/rep{j['rep']} rc={r['returncode']} status={st}", flush=True)
        summary["slots"].append({"task": j["task"], "arm": j["arm"], "rep": j["rep"],
                                 "returncode": r["returncode"], "status": st,
                                 "workspace": j["workspace"]})
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / f"m8b_summary_m{args.max_evaluations}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"WROTE {OUT_ROOT / ('m8b_summary_m%d.json' % args.max_evaluations)}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
