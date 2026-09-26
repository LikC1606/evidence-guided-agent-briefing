#!/usr/bin/env python3
"""Run the M8 independent-confirmation matrix (v4 plan Sec 5 M8).

Independent tasks (PMLBmini/TabMini binary-classification), distinct from the
three Stage-A/B development tasks, are materialized and run through the frozen
M7 four-arm protocol (NATIVE / DIRECT_CONTENT / EGAB_STATIC /
EGAB_SELECTIVE_UPDATE) with a paired task/seed design (task = generalization
unit; fixed rep seeds). Endpoint is the sealed outer-test ROC-AUC.

This stage is pre-registered in plan/m8-20260925/m8_protocol_20260925.md and
must be gated by a single-slot smoke before any full confirmation run.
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
ADAPTER = ROOT / "scripts" / "pmlbmini_deepscientist_adapter.py"
CODE_DS = ROOT / "artifacts" / "external" / "DeepScientist"
TABMINI = ROOT / "artifacts" / "external" / "TabMini"
PAPER_COMMIT = "7350c02b7cddc5fdba1e211d3b3aa2804916d4e0"

# Independent confirmation tasks (pre-registered pool; k chosen after smoke).
DEFAULT_TASKS = ("sonar", "saheart")
SEEDS = (230823, 230824)
ARMS = ("NATIVE", "DIRECT_CONTENT", "EGAB_STATIC", "EGAB_SELECTIVE_UPDATE")
ARM_BRIEF = {"DIRECT_CONTENT": "direct_brief.md",
             "EGAB_STATIC": "agent_brief.md",
             "EGAB_SELECTIVE_UPDATE": "agent_brief.md"}
CONTRACT_VERSION = "egab.m8.independent_confirmation.v1"
INPUT_DIR = ROOT / "artifacts" / "m8-confirm" / "input"


def materialize(task: str, build_root: Path, outer_fold: int = 0, agent_seed: int = 230823) -> Path:
    # Each rep is a distinct seed (paired task/seed design): the task must be
    # materialized with the SAME agent_seed so task_context/split/baseline and
    # the evaluation rows carry a seed consistent with the run seed.
    # Block is keyed by (task, seed): never reuse a block materialized for a
    # different dataset, otherwise the slot silently runs the wrong task.
    block = build_root / f"block-{task}-seed{agent_seed}"
    result = block / "materialization_result.json"
    if result.is_file():
        try:
            meta = json.loads(result.read_text())
            if meta.get("dataset_id") == task:
                return block
        except Exception as e:
            print(f"[WARN] invalid cached block {block}: {e}; re-materializing", flush=True)
        shutil.rmtree(block, ignore_errors=True)
    cmd = [
        str(BM_PY), str(ADAPTER), "materialize",
        "--source-repo", str(TABMINI),
        "--source-commit", PAPER_COMMIT,
        "--dataset-id", task,
        "--output-dir", str(block),
        "--outer-fold", str(outer_fold),
        "--agent-seed", str(agent_seed),
    ]
    subprocess.run(cmd, cwd=str(ROOT), check=True)
    return block


def task_root_from_block(block: Path, seed: int) -> Path:
    # Task-root for a given rep; clone the frozen seed-specific search_task so
    # per-rep edits stay isolated and the brief copy is deterministic.
    tr = block / f"task-root-seed{seed}"
    if not tr.is_dir():
        shutil.copytree(block / "search_task", tr)
    return tr


def gen_briefs(task: str, block: Path) -> dict[str, Path]:
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    tc = json.loads((block / "search_task" / "task_context.json").read_text())
    action = json.loads((block / "search_task" / "action_schema.json").read_text())
    bs = json.loads((block / "search_task" / "baseline_selection.json").read_text())
    contract = json.loads((block / "search_task" / "evaluation_contract.json").read_text())

    egab_path = INPUT_DIR / f"agent_brief_{task}.md"
    direct_path = INPUT_DIR / f"direct_{task}.md"

    egab = f"""# EGAB 结构化研究简报 — {task}（独立确认任务）

- 任务：{tc.get('task_objective')}
- 主指标：{tc.get('metric')}（方向：{tc.get('metric_direction')}），以公共内折评估为迭代反馈，最终以外折密封 ROC-AUC 为准。
- 允许修改：{', '.join(tc.get('allowed_edits') or [])}。禁止修改 evaluate.py / 数据 / manifest / 预算。
- 动作空间字段：{', '.join(action.get('fields') or [])}。
- 基线选择（冻结，已由宿主密封）：模型族 {bs.get('model_family')}、缩放器 {bs.get('scaler')}、C={bs.get('C')}。
- 评估契约：{json.dumps(contract, ensure_ascii=False)}。

方法学约束（M6 契约）：
- 候选每次只改动作空间中的一个字段；逐条用 evaluate.py 测量并提交记录。
- 只有归因到单一机制的测量证据才可更新方法条件；混杂/未知一律保守保留。
"""
    direct = f"""# DIRECT_CONTENT 简报 — {task}（独立确认任务）

直接给出当前可操作内容，不含结构化方法学元数据：
- 任务：{tc.get('task_objective')}
- 指标：{tc.get('metric')}（{tc.get('metric_direction')}）
- 允许修改：{', '.join(tc.get('allowed_edits') or [])}
- 备选动作空间：{', '.join(action.get('fields') or [])}（含各字段取值，见 action_schema.json）
- 基线：模型族 {bs.get('model_family')}、缩放器 {bs.get('scaler')}、C={bs.get('C')}。
请在你的能力范围内开展候选尝试并提交记录。
"""
    egab_path.write_text(egab)
    direct_path.write_text(direct)
    return {"agent_brief.md": egab_path, "direct_brief.md": direct_path}


def build_jobs(tasks, run_root: Path, prepare: bool) -> list[dict]:
    jobs = []
    build_root = run_root / "build"
    build_root.mkdir(parents=True, exist_ok=True)
    for task in tasks:
        for rep, seed in enumerate(SEEDS):
            # Materialize per seed so task_context/split/baseline/evaluation rows
            # are seed-consistent with the run seed (paired task/seed design).
            block = materialize(task, build_root, agent_seed=seed)
            briefs = gen_briefs(task, block)
            tr = task_root_from_block(block, seed)
            for arm in ARMS:
                ws = run_root / task / f"rep{rep}" / f"{arm}_ws"
                if prepare:
                    ws.mkdir(parents=True, exist_ok=True)
                    bf = ARM_BRIEF.get(arm)
                    if bf:
                        shutil.copy2(briefs[bf], ws / bf)
                jobs.append({
                    "task": task, "rep": rep, "arm": arm, "seed": seed,
                    "workspace": str(ws), "task_root": str(tr),
                    "content": (arm if arm != "NATIVE" else ""),
                    "outer_fold": 0,
                    "block": str(block),
                })
    return jobs


def base_cmd(job: dict, args) -> list[str]:
    return [
        str(DS_PY), str(ROOT / "scripts/run_deepscientist_outcome_run.py"),
        "--task-root", job["task_root"],
        "--workspace", job["workspace"],
        "--arm", job["arm"],
        "--seed", str(job["seed"]),
        "--device", "cpu",
        "--budget", "one baseline plus two candidate evaluations",
        "--run-id", f"stage-m8__{job['task']}__{job['arm']}__rep{job['rep']}",
        "--ds-repo", str(CODE_DS),
        "--runner", args.runner,
        "--model", args.model,
        "--benchmark-python", str(BM_PY),
        "--max-evaluations", str(args.max_evaluations),
        "--skill", "optimize",
        "--overwrite",
    ]


def outcome_ok(job: dict) -> bool:
    ws = Path(job["workspace"])
    norm = ws / "normalized" / "outcome_result.json"
    if not norm.is_file():
        return False
    try:
        a = json.loads((ws / "normalized" / "post_run_audit.json").read_text())
        o = json.loads(norm.read_text())
        ok = bool(o.get("valid")) and a.get("status") == "ok"
        if not ok:
            return False
        # Cross-check the sealed outcome actually ran on this slot's dataset.
        # Guards against the materialization-cache bug where a slot's task_root
        # was reused from another task (e.g. saheart running on sonar rows).
        expected = f"pmlbmini/{job['task']}/outer_fold_{job.get('outer_fold', 0)}"
        actual = o.get("task")
        if actual != expected:
            print(f"[TASK-CHECK] {job['task']}/{job['arm']}/rep{job['rep']} "
                  f"task mismatch: outcome.task={actual} expected={expected}; "
                  f"forcing rerun on correct dataset", flush=True)
            return False
        return True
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
    proc = subprocess.run(base_cmd(job, args), capture_output=True, text=True, env=env, cwd=str(ROOT))
    result = {"job": job, "returncode": proc.returncode}
    try:
        result["json"] = json.loads(proc.stdout)
    except Exception:
        result["stdout"] = proc.stdout[-3000:]
        result["stderr"] = proc.stderr[-2000:]
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-root", default=str(ROOT / "artifacts/m8-confirm/matrix"))
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--runner", default="codex")
    ap.add_argument("--max-evaluations", type=int, default=3)
    ap.add_argument("--tasks", default=",".join(DEFAULT_TASKS))
    ap.add_argument("--only", default="")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    run_root = Path(args.run_root)
    tasks = tuple(t.strip() for t in args.tasks.split(",") if t.strip())
    jobs = build_jobs(tasks, run_root, prepare=not args.dry_run)
    if args.only:
        parts = [p.strip() for p in args.only.split(",") if p.strip()]
        jobs = [j for j in jobs if any(f"{j['task']}.{j['arm']}.{j['rep']}" == p
                                       or f"{j['task']}.{j['arm']}" == p
                                       or j['task'] == p for p in parts)]
    if args.dry_run:
        for j in jobs:
            print("[DRY]", j["task"], j["arm"], "rep", j["rep"], "->", j["workspace"])
        print(f"[DRY] total slots: {len(jobs)}")
        return 0
    missing = [j for j in jobs if ARM_BRIEF.get(j["arm"]) and not Path(j["workspace"], ARM_BRIEF[j["arm"]]).is_file()]
    if missing:
        print("[ERROR] missing M8 brief files in workspaces")
        for j in missing:
            print("  ", j["task"], j["arm"], "rep", j["rep"])
        return 1
    outcomes = []
    for j in jobs:
        if outcome_ok(j):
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
        "tasks": list(tasks),
        "arms": list(ARMS),
        "jobs": [
            {"task": o["job"]["task"], "arm": o["job"]["arm"], "rep": o["job"]["rep"],
             "seed": o["job"]["seed"], "returncode": o["returncode"],
             "status": (o.get("json") or {}).get("status"), "workspace": o["job"]["workspace"],
             "task_root": o["job"]["task_root"], "block": o["job"]["block"]}
            for o in outcomes
        ],
        "count": len(outcomes),
    }
    out_path = run_root / "m8_matrix_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"WROTE {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
