#!/usr/bin/env python3
"""Run upstream SAB self-debug control flow with an isolated CPU runtime.

The frozen runtime replaces upstream's mutable conda/pip-tools installation.
Official task evaluators remain unchanged and are visible only after inference.
This is a paired feasibility pilot, not an exact paper-number reproduction.
"""
import argparse
import ast
from collections import Counter
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time

import requests

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / "artifacts/egab-future-work-refresh-20261012"
UPSTREAM = ROOT / "upstream/ScienceAgentBench-main"
BENCHMARK = ROOT / "verified-subset/benchmark"
OUT = ROOT / "execution/native-pilot"
DOCKER = PROJECT.parent / ".local/bin/docker"
IMAGE = "localhost/egab-sab-pilot:20261012"
BASE = "http://47.114.62.223/v1"


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def folder(row):
    return row["dataset_folder_tree"].split("\n")[0][4:].strip('/')


def execute(row, job, command, evaluation=False):
    args = [str(DOCKER), "run", "--rm", "--pull", "never", "--cgroups", "disabled", "--network", "none", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges",
            "-v", str(job) + ":/work:rw", "-v", str(BENCHMARK / "datasets" / folder(row)) +
            ":/work/benchmark/datasets/" + folder(row) + ":ro", "-w", "/work"]
    if evaluation:
        args += ["-v", str(BENCHMARK / "eval_programs") + ":/work/benchmark/eval_programs:ro"]
    limit = ("import os,resource,sys; "
             "os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:2]); "
             "resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3)); "
             "os.execvp(sys.argv[1],sys.argv[1:])")
    args += [IMAGE, "python", "-c", limit] + command
    return subprocess.run(args, capture_output=True, timeout=900)


def setup(job):
    for name in ["pred_results", "pred_programs", "benchmark/datasets"]:
        (job / name).mkdir(parents=True, exist_ok=True)


def grade(row, job):
    code = ("import importlib.util,json; "
            "s=importlib.util.spec_from_file_location('official_eval','benchmark/eval_programs/" +
            row["eval_script_name"] + "'); m=importlib.util.module_from_spec(s); s.loader.exec_module(m); "
            "r=m.eval(); print('SAB_RESULT='+json.dumps([int(r[0]),str(r[1])]))")
    try:
        result = execute(row, job, ["python", "-c", code], evaluation=True)
        (job / "eval.stdout.txt").write_bytes(result.stdout)
        (job / "eval.stderr.txt").write_bytes(result.stderr)
        lines = [line.removeprefix('SAB_RESULT=') for line in result.stdout.decode(errors='replace').splitlines()
                 if line.startswith('SAB_RESULT=')]
        if result.returncode == 0 and lines:
            passed, info = json.loads(lines[-1])
            return {"official_success": bool(passed), "official_info": info, "evaluator_exit": 0}
        return {"official_success": False, "evaluator_exit": result.returncode,
                "evaluator_error": result.stderr.decode(errors='replace')[-1200:]}
    except subprocess.TimeoutExpired:
        return {"official_success": False, "evaluator_error": "900s timeout"}


def qualify(rows, retry_ids=()):
    protocol = read(ROOT / "execution/future-work-protocol.json")
    ids = protocol["pilot_ids"] + [92]
    records = []
    for iid in ids:
        row = next(r for r in rows if r["instance_id"] == iid)
        job = OUT / "reference" / str(iid)
        setup(job)
        saved = job / "result.json"
        if saved.exists():
            previous = read(saved)
            if iid in retry_ids:
                archive = job / "before-runtime-repair.json"
                if archive.exists():
                    archive = job / f"before-runtime-repair-{time.time_ns()}.json"
                saved.rename(archive)
            elif previous.get('reference_exit') in (125, 126):
                saved.rename(job / "initial-infrastructure-failure.json")
            else:
                records.append(previous)
                continue
        source = BENCHMARK / "gold_programs" / row["gold_program_name"]
        shutil.copyfile(source, job / "reference.py")
        started = time.monotonic()
        try:
            process = execute(row, job, ["python", "reference.py"])
            (job / "stdout.txt").write_bytes(process.stdout)
            (job / "stderr.txt").write_bytes(process.stderr)
            result = {"instance_id": iid, "reference_exit": process.returncode,
                      "reference_sha256": checksum(source)}
            if process.returncode == 0:
                result.update(grade(row, job))
            else:
                result.update({"official_success": False, "reference_error": process.stderr.decode(errors='replace')[-1200:]})
        except subprocess.TimeoutExpired:
            result = {"instance_id": iid, "official_success": False, "reference_error": "900s timeout"}
        result["elapsed_seconds"] = time.monotonic() - started
        result["evaluator_sha256"] = checksum(BENCHMARK / "eval_programs" / row["eval_script_name"])
        write(saved, result)
        records.append(result)
        print(json.dumps({"reference_id": iid, "qualified": result["official_success"]}), flush=True)
    write(OUT / "qualification.json", {"runtime": IMAGE, "all_requested_ids": ids, "results": records})


class ServiceEngine:
    # Used only for upstream tokenizer/trimming; the actual service model is deepseek.
    llm_engine_name = "deepseek/deepseek-chat"

    def __init__(self, job):
        self.job = job
        self.index = 0
        self.session = requests.Session()
        self.session.trust_env = False

    def respond(self, messages, temperature, top_p):
        self.index += 1
        call = self.job / "calls" / f"{self.index:02d}"
        call.mkdir(parents=True, exist_ok=True)
        payload = {"model": "deepseek", "messages": messages, "temperature": temperature,
                   "top_p": top_p, "max_tokens": 2000}
        write(call / "request.json", payload)
        path = call / "response.json"
        if not path.exists():
            started = time.monotonic()
            response = self.session.post(BASE + "/chat/completions", json=payload,
                        headers={"Authorization": "Bearer " + os.environ["WESTLAKEHPC_API_KEY"]}, timeout=180)
            if response.status_code != 200:
                write(call / "api_error.json", {"http_status": response.status_code})
                raise RuntimeError("service HTTP " + str(response.status_code))
            write(path, response.json())
            write(call / "timing.json", {"seconds": time.monotonic() - started})
        raw = read(path)
        return raw["choices"][0]["message"]["content"], raw["usage"]["prompt_tokens"], raw["usage"]["completion_tokens"]


def upstream_module(row, job):
    sys.path.insert(0, str(UPSTREAM))
    spec = importlib.util.spec_from_file_location("sab_native_agent", UPSTREAM / "agent.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    class ContainerProcess:
        TimeoutExpired = subprocess.TimeoutExpired

        @staticmethod
        def run(args, **kwargs):
            assert args[:5] == ["conda", "run", "-n", "sci-agent-eval", "python"], args
            result = execute(row, job, args[4:])
            calls = list((job / "calls").glob('*'))
            step = job / "execution" / f"{len(calls):02d}"
            step.mkdir(parents=True, exist_ok=True)
            (step / "stdout.txt").write_bytes(result.stdout)
            (step / "stderr.txt").write_bytes(result.stderr)
            write(step / "result.json", {"exit_code": result.returncode})
            return result
    module.subprocess = ContainerProcess
    return module


def infer(rows):
    qualified = read(OUT / "qualification.json")
    initial = set(read(ROOT / "execution/future-work-protocol.json")["pilot_ids"])
    ids = sorted(r["instance_id"] for r in qualified["results"] if r["official_success"] and r["instance_id"] in initial)
    jobs = [(iid, arm) for iid in ids for arm in ["none", "expert_original"]]
    random.Random(20261012).shuffle(jobs)
    protocol = {"split": "verified", "qualified_ids": ids, "job_order": jobs,
                "model": "deepseek", "base_url": BASE, "runtime": IMAGE,
                "agent_sha256": checksum(UPSTREAM / "agent.py"),
                "controller": "Unmodified upstream get_sys_msg, write_program, step and solve_task; initial generation plus up to 10 repairs, unchanged-code early stop, latest assistant/error feedback, native execution/output stopping.",
                "environment_adaptation": "Frozen Python 3.10 CPU container replaces native conda/pip-tools installation; packages shared across arms. New missing modules produce native error feedback. This feasibility pilot does not isolate environment adaptation or reproduce paper numbers.",
                "evaluation": "Unchanged verified evaluator, mounted only after inference. Excluded IDs failed reference qualification before target model generations; all exclusions reported.",
                "budget": "One trajectory per task/arm, max 11 model calls each, 2000 completion tokens per call, temperature .2/top_p .95, no HTTP retries or model judge.",
                "pricing": "Actual tokens recorded. No inferred dollar prices or upstream GPT price substitution."}
    write(OUT / "protocol.json", protocol)
    for iid, arm in jobs:
        row = next(r for r in rows if r["instance_id"] == iid)
        job = OUT / "jobs" / str(iid) / arm
        setup(job)
        if (job / "result.json").exists():
            continue
        module = upstream_module(row, job)
        agent = module.ScienceAgent.__new__(module.ScienceAgent)
        agent.llm_engine = ServiceEngine(job)
        agent.llm_cost = {"input_cost_per_token": 0, "output_cost_per_token": 0}
        agent.context_cutoff, agent.use_self_debug, agent.use_knowledge = 28000, True, arm == "expert_original"
        agent.sys_msg, agent.history = "", []
        agent.install = lambda out_fname: (False, "")
        task = {k: row[k] for k in ["task_inst", "domain_knowledge", "dataset_folder_tree", "dataset_preview", "output_fname"]}
        task["dataset_path"] = "benchmark/datasets/" + folder(row)
        before = Path.cwd()
        started = time.monotonic()
        result = {"instance_id": iid, "arm": arm}
        try:
            os.chdir(job)
            trajectory = agent.solve_task(task, "pred_programs/pred_" + row["gold_program_name"])
            trajectory.pop('cost', None)
            write(job / "trajectory.json", trajectory)
            steps = [read(p) for p in sorted((job / "execution").glob('*/result.json'))]
            result["execution_success"] = bool(steps and steps[-1]['exit_code'] == 0 and (job / row['output_fname']).exists())
        except Exception as exc:
            result.update({"execution_success": False, "agent_error": str(exc)[:1200]})
        finally:
            os.chdir(before)
        result.update(grade(row, job) if result["execution_success"] else {"official_success": False})
        raw_calls = [read(p) for p in sorted((job / "calls").glob('*/response.json'))]
        result.update({"calls": len(raw_calls), "prompt_tokens": sum(c["usage"]["prompt_tokens"] for c in raw_calls),
                       "completion_tokens": sum(c["usage"]["completion_tokens"] for c in raw_calls),
                       "returned_models": dict(Counter(c.get("model") for c in raw_calls)),
                       "elapsed_seconds": time.monotonic() - started,
                       "false_completion": bool(result["execution_success"] and not result["official_success"])})
        write(job / "result.json", result)
        print(json.dumps({k: result[k] for k in ["instance_id", "arm", "calls", "execution_success", "official_success"]}), flush=True)
    summarize()


def summarize():
    rows = [read(p) for p in OUT.glob('jobs/*/*/result.json')]
    arms = {}
    for arm in ["none", "expert_original"]:
        selected = [r for r in rows if r['arm'] == arm]
        arms[arm] = {"tasks": len(selected), "execution_success": sum(r['execution_success'] for r in selected),
                     "official_success": sum(r['official_success'] for r in selected),
                     "false_completion": sum(r['false_completion'] for r in selected),
                     "calls": sum(r['calls'] for r in selected),
                     "tokens": sum(r['prompt_tokens'] + r['completion_tokens'] for r in selected)}
    write(OUT / "summary.json", {"arms": arms, "rows": rows,
           "scope": "One paired feasibility run on reference-qualified subset; frozen runtime adaptation, no repeated-trial efficacy or all-benchmark success claim."})
    print(json.dumps(arms), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['qualify', 'infer', 'summarize'])
    parser.add_argument('--retry-reference-ids', type=int, nargs='*', default=[])
    args = parser.parse_args()
    rows = read(ROOT / 'primary/sab-verified-all.json')
    if args.mode in ['qualify', 'infer']:
        ready = subprocess.run([str(DOCKER), 'image', 'inspect', IMAGE, '--format', '{{.Id}}'],
                               capture_output=True, check=True)
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / 'runtime-image-id.txt').write_bytes(ready.stdout)
    if args.mode == 'qualify':
        qualify(rows, args.retry_reference_ids)
    elif args.mode == 'infer':
        infer(rows)
    else:
        summarize()
