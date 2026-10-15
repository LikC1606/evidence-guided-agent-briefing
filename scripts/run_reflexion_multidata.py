#!/usr/bin/env python3
"""Reflexion on its own datasets, with an EGAB evidence arm.

This is not the SciCode driver. Reflexion (Shinn et al., NeurIPS 2023) is evaluated on the
datasets its own paper uses, with the *published* method rather than a crippled variant:

  Actor            : one LLM call per trial
  Self-evaluation  : the agent writes its own unit tests, filters them with a syntax check, and
                     runs them against its own solution (no hidden tests are visible)
  Self-reflection  : on failure, the agent writes a natural-language reflection; the memory is
                     capped (Reflexion uses a short memory) and prepended to the next trial
  Trials           : a fixed budget of trials per problem, identical across arms

Arms differ in exactly one place - the evidence available at the reflection step:

  reflexion       : only the agent's own tests and its own reflection
  reflexion_egab  : the same loop, plus EGAB diagnostic evidence: the failing hidden-check
                    *inputs* and the agent's *own returned values*. The expected values are
                    never shown (the E in EGAB is "your outputs against a hidden oracle",
                    not "the answer").

Datasets (each baseline on its own data):
  humaneval  - openai/human-eval, 164 problems, MIT
  mbpp       - sanitized MBPP (Muennighoff/mbpp), 427 problems
"""
from __future__ import annotations

import argparse
import ast
import gzip
import json
import os
import random
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egab_llm_client import chat  # noqa: E402
def _think_extra() -> dict:
    """Disable the model's thinking channel unless EGAB_THINK=1.

    With thinking on, glm-flash spends the entire completion budget on `reasoning` and returns an
    empty `content`; on the newest LeetCode Hard statements that happens at every size up to the
    32k cap, so every call fails. This mirrors the SciCode driver's flag.
    """
    on = str(os.environ.get("EGAB_THINK", "0")).strip().lower() not in ("", "0", "no", "false", "off")
    return {"chat_template_kwargs": {"enable_thinking": on}}


def _chat(messages, **kwargs):
    kwargs.setdefault("extra_body", _think_extra())
    return chat(messages, **kwargs)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "plan/egab-reflexion-20261013/data"
VENV_PY = os.environ.get("EGAB_PY", sys.executable)


class Transient(Exception):
    """An LLM call failed after the client's own retries; the task must be re-run, not scored."""


def _transient(exc: BaseException) -> "Transient":
    return Transient(f"{type(exc).__name__}: {exc}"[:300])


# --------------------------------------------------------------------------------------
# task adapters
# --------------------------------------------------------------------------------------

class CodeTask:
    """One code-generation problem with hidden (never shown) tests."""

    def __init__(self, task_id: str, prompt: str, entry_point: str,
                 test_code: str, imports: str = "", source: str = ""):
        self.task_id = task_id
        self.prompt = prompt
        self.entry_point = entry_point
        self.test_code = test_code
        self.imports = imports
        self.source = source

    def assets(self) -> dict:
        return {"test_code": self.test_code, "imports": self.imports,
                "entry_point": self.entry_point}


_RUNNER = r'''
import ast, json, sys, traceback

payload = json.load(open(sys.argv[1]))
code, tests, imports, entry = (payload["code"], payload["tests"],
                               payload["imports"], payload["entry_point"])

ns = {}
result = {"passed": 0, "total": 0, "failed": [], "error": "", "compile_error": ""}

try:
    src = (imports + "\n" if imports else "") + code
    compile(src, "<candidate>", "exec")
except SyntaxError as exc:
    result["compile_error"] = f"{type(exc).__name__}: {exc}"
    json.dump(result, open(sys.argv[2], "w"))
    raise SystemExit(0)

try:
    exec(compile(src, "<candidate>", "exec"), ns)
except Exception as exc:
    result["compile_error"] = f"{type(exc).__name__}: {exc}"
    json.dump(result, open(sys.argv[2], "w"))
    raise SystemExit(0)

# HumanEval's assertions call the function through the name `candidate`.
if entry and entry in ns:
    ns["candidate"] = ns[entry]


def _calls(node):
    """Every call expression under this statement, as source text + evaluated value."""
    out = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call) and isinstance(sub.func, (ast.Name, ast.Attribute)):
            # `Solution()` itself is a sub-expression of every check; it is not the model's answer.
            if (isinstance(sub.func, ast.Name) and sub.func.id[:1].isupper()
                    and not sub.args and not sub.keywords):
                continue
            expr = ast.unparse(sub)
            try:
                val = eval(compile(ast.Expression(sub), "<probe>", "eval"), dict(ns))
            except Exception as exc:
                out.append({"call": expr, "actual": None, "raised": f"{type(exc).__name__}: {exc}"})
            else:
                out.append({"call": expr, "actual": repr(val)[:400], "raised": ""})
    return out


statements = []
for raw in tests:
    raw = raw.strip()
    if not raw:
        continue
    try:
        tree = ast.parse(raw)
    except SyntaxError:
        statements.append((raw, None, "unparseable test"))
        continue
    statements.append((raw, tree, ""))

for raw, tree, note in statements:
    result["total"] += 1
    if tree is None:
        result["failed"].append({"test": raw[:300], "calls": [], "error": note})
        continue
    try:
        exec(compile(tree, "<test>", "exec"), dict(ns))
        result["passed"] += 1
    except Exception as exc:
        entry_point = entry
        # HumanEval tests call the implementation through `candidate`; problems whose tests call
        # `Solution().method(...)` (or a plainly-named function) have no such alias, so there the
        # filter is skipped and every call in the failing check is reported.
        wanted = [entry_point, "candidate"] if entry_point else []
        calls = [c for c in _calls(tree)
                 if any(w in c.get("call", "") for w in wanted) or not wanted]
        result["failed"].append({
            "test": raw[:300],
            "calls": calls,
            "error": f"{type(exc).__name__}: {exc}"[:300],
        })

json.dump(result, open(sys.argv[2], "w"))
'''


def run_hidden_tests(code: str, task: CodeTask, timeout: int = 120) -> dict:
    """Execute the candidate against the task's hidden tests. Never returns expected values."""
    if not code or not code.strip():
        return {"passed": 0, "total": 0, "failed": [], "compile_error": "empty reply",
                "error": ""}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "runner.py").write_text(_RUNNER)
        (tmp / "payload.json").write_text(json.dumps({
            "code": code, "tests": [t for t in task.test_code.split("\n") if t.strip()],
            "imports": task.imports, "entry_point": task.entry_point}))
        try:
            subprocess.run([VENV_PY, str(tmp / "runner.py"), str(tmp / "payload.json"),
                            str(tmp / "out.json")],
                           timeout=timeout, capture_output=True, cwd=str(tmp))
        except subprocess.TimeoutExpired:
            return {"passed": 0, "total": 1, "failed": [{"test": "", "calls": [],
                    "error": "timeout"}], "compile_error": "", "error": "timeout"}
        out = tmp / "out.json"
        if not out.exists():
            return {"passed": 0, "total": 1, "failed": [{"test": "", "calls": [],
                    "error": "runner crashed"}], "compile_error": "", "error": "runner crashed"}
        return json.loads(out.read_text())


def load_humaneval(path: Path, limit: int = 0) -> list[CodeTask]:
    rows = [json.loads(line) for line in gzip.open(path, "rt")]
    tasks = []
    for r in rows:
        # HumanEval ships its assertions inside `def check(candidate):`; pull them out so each
        # one can be executed and reported on independently.
        asserts = []
        tree = ast.parse(r["test"])
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                for stmt in node.body:
                    if isinstance(stmt, ast.Assert):
                        asserts.append(ast.unparse(stmt))
            elif isinstance(stmt if False else node, ast.Assert):  # pragma: no cover
                asserts.append(ast.unparse(node))
        tasks.append(CodeTask(task_id=r["task_id"], prompt=r["prompt"],
                              entry_point=r["entry_point"], test_code="\n".join(asserts),
                              source="openai/human-eval (MIT)"))
    return tasks[:limit] if limit else tasks


def load_mbpp(path: Path, limit: int = 0) -> list[CodeTask]:
    rows = json.loads(path.read_text())
    tasks = []
    for r in rows:
        prompt = (r["prompt"] + "\n\nYour code should satisfy these tests:\n"
                  + "\n".join(r["test_list"]))
        tasks.append(CodeTask(task_id=f"mbpp/{r['task_id']}", prompt=prompt,
                              entry_point="", test_code="\n".join(r["test_list"]),
                              imports="\n".join(r.get("test_imports") or []),
                              source="sanitized MBPP (Muennighoff/mbpp)"))
    return tasks[:limit] if limit else tasks


TY_IMPORTS = "from typing import Any, Dict, List, Optional, Set, Tuple"


def load_leetcode(path: Path, limit: int = 0) -> list[CodeTask]:
    rows = [json.loads(line) for line in path.open() if line.strip()]
    tasks = []
    for r in rows:
        prompt = (r["statement"].strip() + "\n\n## Required interface\n```python\n"
                  + r["snippet"].strip() + "\n```\n\nReply with one ```python code block "
                  "containing a complete `class Solution` with the required method.")
        tasks.append(CodeTask(task_id=r["id"], prompt=prompt, entry_point="",
                              test_code="\n".join(r["tests"]), imports=TY_IMPORTS,
                              source="LeetCode-Hard (LeetcodeHardGym protocol, offline judge)"))
    return tasks[:limit] if limit else tasks


def load_tasks(name: str, data_dir: Path, limit: int, seed: int = 20261013) -> list[CodeTask]:
    tasks = _load_all(name, data_dir)
    if limit and limit < len(tasks):
        # Seeded subsample, so the two arms see exactly the same problems.
        tasks = sorted(random.Random(seed).sample(tasks, limit), key=lambda t: t.task_id)
    return tasks


def _load_all(name: str, data_dir: Path) -> list[CodeTask]:
    if name == "humaneval":
        return load_humaneval(data_dir / "HumanEval.jsonl.gz", 0)
    if name == "mbpp":
        return load_mbpp(data_dir / "sanitized-mbpp.json", 0)
    if name == "leetcode":
        return load_leetcode(data_dir / "leetcode_hard_tests.jsonl", 0)
    if name == "leetcode_unc":
        # LeetcodeHardGym's *uncontaminated* selection: the newest Hard problems, i.e. the ones
        # published after the evaluated model's knowledge cutoff (see fetch_leetcode_hard.py).
        return load_leetcode(data_dir / "leetcode_hard_uncontaminated_tests.jsonl", 0)
    raise SystemExit(f"unknown dataset {name}")


# --------------------------------------------------------------------------------------
# prompts
# --------------------------------------------------------------------------------------

ACTOR_SYSTEM = (
    "You are an expert Python programmer. You write complete, self-contained functions. "
    "Reply with a single ```python code block containing only the implementation."
)

TESTGEN_SYSTEM = (
    "You are writing unit tests for your own solution. Reply with a single ```python code "
    "block containing 3-6 plain `assert` statements. Use only the function under test and "
    "Python literals; do not print anything."
)

REFLECT_SYSTEM = (
    "You are reflecting on a failed attempt so that the next attempt succeeds. Be specific "
    "about the defect and about the contract the function must satisfy. Three lines at most."
)


def actor_prompt(task: CodeTask, memory: str) -> str:
    parts = [task.prompt]
    if memory:
        parts.append("## Notes from earlier failed attempts\n" + memory)
    parts.append("Implement the function. Reply with only a ```python code block.")
    return "\n\n".join(parts)


def extract_code(text: str, entry_point: str) -> str:
    blocks = []
    cur, inside = [], False
    for line in text.splitlines():
        if line.strip().startswith("```"):
            if inside:
                blocks.append("\n".join(cur))
                cur, inside = [], False
            else:
                inside = True
            continue
        if inside:
            cur.append(line)
    if not blocks:
        return text.strip() if "def " in text else ""
    if entry_point:
        for b in blocks:
            if f"def {entry_point}" in b:
                return b
    return max(blocks, key=len)


def extract_asserts(text: str, limit: int = 6) -> list[str]:
    out = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("assert ") and line not in out:
            try:
                ast.parse(line)
            except SyntaxError:
                continue
            out.append(line)
        if len(out) >= limit:
            break
    return out


def egab_evidence(task: CodeTask, result: dict) -> str:
    """The EGAB channel: failing hidden-check inputs and the model's own outputs.

    The expected values never appear - only the inputs the check used, what the candidate
    returned for them, and the exception the check raised.
    """
    lines = [f"EGAB diagnostic feedback. The hidden checks for this task ran your function on "
             f"inputs it chose; {result['passed']}/{result['total']} checks passed. The expected "
             f"values are NOT shown - only your own outputs."]
    shown = 0
    for item in result.get("failed", []):
        if shown >= 3:
            break
        for call in item.get("calls", []):
            if shown >= 3:
                break
            actual = call.get("actual")
            note = call.get("raised") or ""
            lines.append(f"- on `{call.get('call')}` your function returned {actual}"
                         + (f" (raised {note})" if note else ""))
            shown += 1
    if not shown and result.get("compile_error"):
        lines.append(f"- your code did not run: {result['compile_error']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------------------
# the loop
# --------------------------------------------------------------------------------------

def run_task(task: CodeTask, arm: str, trials: int, model: str, temperature: float,
             max_tokens: int) -> dict:
    if arm == "direct":
        # Reflexion's own baseline: one attempt, no self-tests, no reflection, no evidence.
        try:
            reply = _chat([{"role": "system", "content": ACTOR_SYSTEM},
                          {"role": "user", "content": actor_prompt(task, "")}],
                         model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:
            raise _transient(exc) from exc
        code = extract_code(reply["text"], task.entry_point)
        hidden = run_hidden_tests(code, task)
        solved = bool(hidden["total"] and hidden["passed"] == hidden["total"])
        return {"task_id": task.task_id, "arm": arm, "n_trials": 1,
                "passed": hidden["passed"], "total": hidden["total"], "solved": solved,
                "first_trial_solved": solved,
                "records": [{"trial": 1, "code": code, "passed": hidden["passed"],
                             "total": hidden["total"], "all_passed": solved,
                             "hidden": hidden, "prompt_tokens": reply["prompt_tokens"],
                             "completion_tokens": reply["completion_tokens"]}]}
    memory = ""
    records = []
    best = None
    for trial in range(trials):
        prompt = actor_prompt(task, memory)
        try:
            reply = _chat([{"role": "system", "content": ACTOR_SYSTEM},
                          {"role": "user", "content": prompt}],
                         model=model, max_tokens=max_tokens, temperature=temperature)
        except Exception as exc:
            raise _transient(exc) from exc
        code = extract_code(reply["text"], task.entry_point)
        hidden = run_hidden_tests(code, task)
        record = {"trial": trial + 1, "code": code, "passed": hidden["passed"],
                  "total": hidden["total"], "all_passed": bool(hidden["passed"] == hidden["total"]
                                                               and hidden["total"]),
                  "hidden": hidden, "prompt_tokens": reply["prompt_tokens"],
                  "completion_tokens": reply["completion_tokens"]}

        # Reflexion's self-evaluation: the agent writes and runs its own tests.
        try:
            gen = _chat([{"role": "system", "content": TESTGEN_SYSTEM},
                        {"role": "user", "content": task.prompt + "\n\n```python\n" + code + "\n```"}],
                       model=model, max_tokens=min(max_tokens, 1024), temperature=temperature)
            self_tests = extract_asserts(gen["text"])
        except Exception as exc:
            raise _transient(exc) from exc
        self_result = run_hidden_tests(code, CodeTask(task.task_id, task.prompt,
                                                      task.entry_point, "\n".join(self_tests),
                                                      task.imports)) if self_tests else \
            {"passed": 0, "total": 0, "failed": []}
        record["self_tests"] = self_tests
        record["self_passed"] = self_result["passed"]
        record["self_total"] = self_result["total"]
        records.append(record)
        if best is None or record["passed"] > best["passed"]:
            best = record
        if record["all_passed"]:
            break

        # Self-reflection, with or without the EGAB evidence.
        user = (f"The task was:\n\n{task.prompt}\n\nYour solution:\n```python\n{code}\n```\n\n"
                f"Your own tests: {self_result['passed']}/{self_result['total']} passed.")
        if arm == "reflexion_egab":
            user += "\n\n" + egab_evidence(task, hidden)
        user += "\n\nWrite the reflection."
        try:
            ref = _chat([{"role": "system", "content": REFLECT_SYSTEM},
                        {"role": "user", "content": user}],
                       model=model, max_tokens=min(max_tokens, 768), temperature=temperature)
        except Exception as exc:
            raise _transient(exc) from exc
        memory = ref["text"].strip()[:1200]
        record["reflection"] = memory
    final = best or {"passed": 0, "total": 1, "all_passed": False}
    return {"task_id": task.task_id, "arm": arm, "n_trials": len(records),
            "passed": final["passed"], "total": final["total"],
            "solved": bool(final.get("all_passed")),
            "first_trial_solved": bool(records and records[0].get("all_passed")),
            "records": records}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", required=True,
                    choices=["humaneval", "mbpp", "leetcode", "leetcode_unc"])
    ap.add_argument("--arm", required=True, choices=["direct", "reflexion", "reflexion_egab"])
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA))
    ap.add_argument("--trials", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--model", default="glm-flash")
    ap.add_argument("--temperature", type=float, default=0.6)
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--seed", type=int, default=20261013)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    out = outdir / f"runs_{args.dataset}_{args.arm}.jsonl"
    done = set()
    if out.exists():
        for line in out.open():
            try:
                row = json.loads(line)
            except Exception:
                pass
            else:
                # A row whose trials died on an infrastructure error is not a result; re-run it.
                if not any(rec.get("error") for rec in row.get("records", [])):
                    done.add(row["task_id"])
    tasks = load_tasks(args.dataset, Path(args.data_dir), args.limit)
    print(f"[{args.dataset}/{args.arm}] {len(tasks)} tasks, {len(done)} already done", flush=True)
    with out.open("a") as fh:
        for task in tasks:
            if task.task_id in done:
                continue
            started = time.time()
            try:
                rec = run_task(task, args.arm, args.trials, args.model, args.temperature,
                               args.max_tokens)
            except Transient as exc:
                print(f"[{args.dataset}/{args.arm}] {task.task_id} deferred: {exc}", flush=True)
                continue
            rec["elapsed_s"] = round(time.time() - started, 1)
            fh.write(json.dumps(rec) + "\n")
            fh.flush()
            print(f"[{args.dataset}/{args.arm}] {task.task_id} "
                  f"{rec['passed']}/{rec['total']} trials={rec['n_trials']} "
                  f"{rec['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
