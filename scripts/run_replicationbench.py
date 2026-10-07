#!/usr/bin/env python3
"""ReplicationBench (astrophysics paper replication) x EGAB - minimal sealed driver.

Unlike the official Inspect/Docker harness this is a no-tool setting: the model is
given the (masked) manuscript, the task and the data-file inventory, and must write
ONE self-contained Python script that computes the answer and prints it as JSON.
The script is executed in a subprocess inside the paper's data workspace and the
JSON is graded with the benchmark's own `compare_values` tolerance logic.

Objective endpoint: per-task answer correct within the dataset's tolerance; a
paper's score is the fraction of its tasks solved. No judge, no self-reporting.

Arms:
  base       - manuscript + task
  egab_paper - same, plus an EGAB structured brief (contract, constants table,
               data files, equation checklist, parents' computed answers)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from egab_llm_client import chat  # noqa: E402

RB_REPO = Path("/tmp/rb")
RB_ASSETS = Path("/run/determined/workdir/data/egabnn/rb_assets")
PMLB_PY = "/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python"
OUTDIR = ROOT / "plan/egab-stronger-20261006/replicationbench"
ARMS = ("base", "egab_paper")

SYSTEM = (
    "You are an expert astrophysicist reproducing a specific numerical result from a "
    "research paper. Write ONE self-contained Python script that performs the full "
    "computation from scratch using the data files in the current working directory. "
    "Never hardcode a value quoted in the paper; all numbers must be computed by code. "
    "Print the final answer as a single JSON object on the last line of stdout, with "
    "exactly the keys and value shapes the task specifies. "
    "Reply with ONLY one ```python code block - no reasoning, no explanation, no text "
    "before or after it - and keep the script under 250 lines."
)


def _load(paper_id: str) -> dict:
    papers = {p["paper_id"]: p for p in json.loads((RB_REPO / "src/dataset/papers").glob("*.json").__iter__().__next__().read_text())} if False else None
    # robust load
    import glob
    papers = {}
    for f in glob.glob(str(RB_REPO / "src/dataset/papers/*.json")):
        d = json.load(open(f))
        papers[d["paper_id"]] = d
    tasks = {}
    for f in glob.glob(str(RB_REPO / f"src/dataset/tasks/{paper_id}/*.json")):
        d = json.load(open(f))
        tasks[d["task_id"]] = d
    text_path = RB_REPO / f"src/dataset/manuscripts/masked/{paper_id}.txt"
    text = text_path.read_text() if text_path.exists() else ""
    return {"paper": papers.get(paper_id, {}), "tasks": tasks, "text": text}


def output_schema(expected) -> str:
    if isinstance(expected, dict):
        return "JSON object with keys: " + ", ".join(f'"{k}"' for k in expected)
    if isinstance(expected, list):
        return f"JSON list of {len(expected)} numbers"
    return "a single JSON number"


def build_prompt(spec: dict, task: dict, arm: str, parent_answers: dict) -> str:
    parts = [
        "MANUSCRIPT:\n" + spec["text"][:120000],
        "\n\nTASK: " + task["description"],
        "\nINSTRUCTIONS: " + (task["instructions"] if isinstance(task["instructions"], str)
                              else " ".join(task["instructions"])),
        f"\n\nDATA FILES in the working directory: "
        + ", ".join(sorted(p.name for p in (RB_ASSETS / task['paper_id']).glob("*") if p.is_file())),
        f"\n\nOUTPUT: {output_schema(task['expected_output'])}",
        "\nThe data files are in the CURRENT WORKING DIRECTORY; open them by relative name.",
    ]
    if parent_answers:
        parts.append("\n\nANSWERS ALREADY COMPUTED FOR THIS PAPER (reuse as inputs where the "
                     "instructions say to):\n" + json.dumps(parent_answers, indent=1)[:2000])
    if arm == "egab_paper":
        parts.append(
            "\n\nEGAB BRIEF - reproduce like a verifier would:\n"
            "1. CONTRACT: restate the quantity, its units, the exact keys and the value shape "
            "the task requires, and what each parent task supplies.\n"
            "2. CONSTANTS: list every constant the instructions fix (names and values) in a "
            "table before using them.\n"
            "3. EQUATIONS: list the equation numbers you will implement, in order, and what "
            "each produces.\n"
            "4. DATA: name the file each input comes from (e.g. cold.s1p) and the column/units.\n"
            "5. CHECK: after computing, assert the result is in a physically sensible range and "
            "that every required key is present; print the JSON only at the end."
        )
    return "\n".join(parts)


def extract_code(text: str) -> str:
    blocks = re.findall(r"```(?:python)?\s*\n(.*?)```", text, re.DOTALL)
    if blocks:
        return max(blocks, key=len).strip()
    # no fenced block: drop leading prose down to the first plausible code line
    lines = text.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s*(import |from |def |class |#!|# )", line):
            return "\n".join(lines[i:]).strip()
    return text.strip()


def _last_json(stdout: str):
    for line in reversed(stdout.strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except Exception:
                continue
    m = re.findall(r"\{.*\}", stdout, re.DOTALL)
    for c in reversed(m):
        try:
            return json.loads(c)
        except Exception:
            continue
    return None


def compare_values(actual, expected, tolerance) -> bool:
    """Faithful copy of the release harness' tolerance comparison."""
    if expected is None:
        return actual is None
    if type(actual) != type(expected):
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            actual, expected = float(actual), float(expected)
        else:
            return False
    if isinstance(expected, dict):
        if set(expected) - set(actual or {}):
            return False
        return all(compare_values(actual[k], expected[k], tolerance.get(k, 0)
                                  if isinstance(tolerance, dict) else tolerance) for k in expected)
    if isinstance(expected, (list, tuple)):
        if not isinstance(actual, (list, tuple)) or len(actual) != len(expected):
            return False
        return all(compare_values(a, e, tolerance[i] if isinstance(tolerance, (list, tuple)) else tolerance)
                   for i, (a, e) in enumerate(zip(actual, expected)))
    if isinstance(expected, (int, float)):
        tol = tolerance if isinstance(tolerance, (int, float)) else 0
        return abs(actual - expected) <= tol
    return actual == expected


WORKER = r'''
import json, sys, traceback
payload = json.load(open(sys.argv[1]))
out = {"stdout": "", "stderr": "", "error": "", "answer": None}
try:
    ns = {"__name__": "__main__"}
    exec(compile(payload["code"], "<solution>", "exec"), ns)
    out["stdout"] = str(ns.get("_stdout", ""))
except SystemExit:
    pass
except Exception as exc:
    out["error"] = "%s: %s" % (type(exc).__name__, exc)
    out["stderr"] = traceback.format_exc()[-1500:]
json.dump(out, open(sys.argv[2], "w"))
'''

WORKER = r'''
import json, sys, traceback, io, contextlib
payload = json.load(open(sys.argv[1]))
out = {"stdout": "", "stderr": "", "error": ""}
buf = io.StringIO()
try:
    ns = {"__name__": "__main__"}
    with contextlib.redirect_stdout(buf):
        exec(compile(payload["code"], "<solution>", "exec"), ns)
except BaseException as exc:
    out["error"] = "%s: %s" % (type(exc).__name__, exc)
    out["stderr"] = traceback.format_exc()[-1500:]
out["stdout"] = buf.getvalue()
json.dump(out, open(sys.argv[2], "w"))
'''


def run_task(spec: dict, task: dict, arm: str, parent_answers: dict, model: str,
             max_tokens: int, temperature: float, timeout: int) -> dict:
    workspace = RB_ASSETS / task["paper_id"]
    prompt = build_prompt(spec, task, arm, parent_answers)
    try:
        reply = chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
                     model=model, max_tokens=max_tokens, temperature=temperature,
                     allow_expand=True, max_tokens_cap=24576, timeout=600,
                     extra_body={"chat_template_kwargs": {"enable_thinking": False}})
    except Exception as exc:
        return {"task_id": task["task_id"], "arm": arm, "error": f"llm: {exc}"}
    code = extract_code(reply["text"])
    with tempfile.TemporaryDirectory(prefix="rb-") as tmp:
        (Path(tmp) / "worker.py").write_text(WORKER)
        payload = Path(tmp) / "payload.json"
        payload.write_text(json.dumps({"code": code}))
        result = Path(tmp) / "result.json"
        env = dict(os.environ)
        env["PYTHONPATH"] = str(workspace)
        try:
            subprocess.run([PMLB_PY, str(Path(tmp) / "worker.py"), str(payload), str(result)],
                           capture_output=True, text=True, timeout=timeout, env=env, cwd=str(workspace))
        except subprocess.TimeoutExpired:
            return {"task_id": task["task_id"], "arm": arm, "error": f"timeout after {timeout}s",
                    "code": code}
        if not result.exists():
            return {"task_id": task["task_id"], "arm": arm, "error": "worker crashed", "code": code}
        out = json.loads(result.read_text())
    answer = _last_json(out.get("stdout", ""))
    correct = bool(answer is not None and compare_values(answer, task["expected_output"], task["tolerance"]))
    return {
        "task_id": task["task_id"], "paper_id": task["paper_id"], "arm": arm,
        "difficulty": task["difficulty"], "correct": correct,
        "answer": answer, "error": out.get("error", ""),
        "stdout_tail": out.get("stdout", "")[-400:], "stderr_tail": out.get("stderr", "")[-400:],
        "code": code,
        "prompt_tokens": reply["prompt_tokens"], "completion_tokens": reply["completion_tokens"],
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--arm", default="base", choices=list(ARMS))
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--max-tokens", type=int, default=16384)
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--outdir", default=str(OUTDIR))
    args = ap.parse_args()

    spec = _load(args.paper)
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out_file = outdir / f"runs_{args.paper}_{args.arm}.jsonl"
    done = set()
    if out_file.exists():
        for line in out_file.open():
            done.add(json.loads(line)["task_id"])
    tasks = [t for tid, t in sorted(spec["tasks"].items()) if tid not in done]
    print(f"[{args.paper}/{args.arm}] {len(tasks)} tasks", flush=True)

    handle = out_file.open("a")
    lock = threading.Lock()

    def work(task):
        rec = run_task(spec, task, args.arm, {}, args.model, args.max_tokens, args.temperature, args.timeout)
        with lock:
            handle.write(json.dumps(rec) + "\n")
            handle.flush()
        print(f"[{args.paper}/{args.arm}] {rec['task_id']:<22s} correct={int(bool(rec.get('correct')))} "
              f"err={rec.get('error','')[:60]}", flush=True)
        return rec

    try:
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(work, tasks))
    finally:
        handle.close()


if __name__ == "__main__":
    main()
