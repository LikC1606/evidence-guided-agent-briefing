#!/usr/bin/env python3
"""ReplicationBench x EGAB: local agentic harness (see scripts/rb_harness.py).

One agent session per paper (the official unit of evaluation). The agent explores the
pre-downloaded data, writes code, and submits a JSON answer; tasks are graded with the
benchmark's own per-task tolerance.

Arms (compute-matched: same turn budget, same number of allowed submissions):

  rb_base  - incorrect submissions are acknowledged but no per-task detail is given
  rb_egab  - incorrect submissions return the EGAB evidence channel: per-task
             structure (missing keys / wrong type / wrong length) and, for numeric
             leaves outside tolerance, a binned relative error and the error
             direction. The expected value is never emitted.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from egab_llm_client import chat  # noqa: E402
import rb_harness as H  # noqa: E402

OUTDIR = ROOT / "plan/egab-rb-agent-20261007"
ARMS = ("rb_base", "rb_egab")

TOOL_PROTOCOL = """

TOOL PROTOCOL:
This environment has no native tool calling. To act, reply with EXACTLY ONE JSON object
and nothing else (you may wrap it in a ```json fence):

  {"tool": "execute_python", "code": "<python source>"}
      Run python source in your working directory. The interpreter is EPHEMERAL: nothing
      is preserved between calls, so write scripts to files with the create tool first.

  {"tool": "execute_bash", "command": "<shell command>"}
      Run a bash command in your working directory (also ephemeral). Prefix long commands
      with `timeout <seconds>`.

  {"tool": "create", "path": "<absolute path>", "file_text": "<file contents>"}
      Write a file. Use absolute paths inside your working directory.

  {"tool": "submit", "message": "<short note>"}
      Grade the `submission.json` currently in your working directory and end the run.

Your working directory is given above; the pre-downloaded paper data is in ./data/.
"""


def parse_action(text: str) -> dict | None:
    import re
    candidates: list[str] = []
    for block in re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL):
        candidates.append(block.strip())
    candidates.append(text.strip())
    for cand in reversed(candidates):
        obj = _first_json(cand)
        if isinstance(obj, dict) and ("tool" in obj or "command" in obj):
            return obj
    # fallback: the model wrote a bare ```python block - treat it as a python tool call
    for block in re.findall(r"```(?:python)\s*(.*?)```", text, re.DOTALL):
        if block.strip():
            return {"tool": "execute_python", "code": block}
    return None


def _first_json(text: str):
    dec = json.JSONDecoder()
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = dec.raw_decode(text[i:])
            return obj
        except Exception:
            continue
    return None


def run_paper(paper_id: str, arm: str, max_turns: int, max_submits: int) -> dict:
    paper = H.load_paper(paper_id)
    compare_values = H.load_scorer()
    prompts = H.load_prompts()

    run_dir = Path(OUTDIR) / paper_id / arm
    if run_dir.exists():
        import shutil
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    ws = make_ws(paper_id, run_dir)

    user = prompts.get_paper_prompt(paper, workspace=str(ws), include_workspace=True)
    user += "\n\n" + prompts.get_submission_instructions(submit_file=True)
    user += TOOL_PROTOCOL
    # guarantee a gradable artefact and a submit inside the action budget
    blank = {tid: None for tid in paper.tasks}
    (ws / "submission.json").write_text(json.dumps(blank))
    user += (
        f"\n\nACTION BUDGET: you have at most {max_turns} tool actions. A template "
        "`submission.json` with every task key set to None is already in your working "
        "directory: overwrite it in place as soon as you compute anything (partial answers "
        "count), and call submit() when you have your best values - you MUST call submit() "
        "before the budget runs out."
    )
    messages = [{"role": "system", "content": prompts.get_system_prompt()},
                {"role": "user", "content": user}]

    transcript: list[dict] = []
    turns = submits = 0
    first_submit: dict[str, bool] | None = None
    final: dict[str, bool] | None = None
    issues: dict[str, list[str]] = {}
    t0 = time.time()
    n_llm_errors = 0

    while turns < max_turns and submits < max_submits:
        try:
            reply = chat(messages, model="glm-flash", max_tokens=6000, temperature=0.3,
                         allow_expand=True, max_tokens_cap=16384, timeout=900,
                         extra_body={"chat_template_kwargs": {"enable_thinking": False}})
            content = reply["text"]
        except Exception as exc:
            n_llm_errors += 1
            transcript.append({"turn": turns, "error": f"{type(exc).__name__}: {exc}"})
            if n_llm_errors > 5:
                break
            messages.append({"role": "user", "content": "Transport error; repeat your last "
                                                        "action as one JSON object."})
            continue
        action = parse_action(content)
        if action is None:
            transcript.append({"turn": turns, "raw_head": content[:400], "parsed": None})
            messages.append({"role": "assistant", "content": content[:2000]})
            messages.append({"role": "user", "content":
                             "Could not parse your reply. Reply with EXACTLY ONE JSON object "
                             "using the tool protocol, e.g. {\"tool\": \"execute_python\", "
                             "\"code\": \"print(1)\"}."})
            turns += 1
            continue

        tool = action.get("tool") or action.get("command")
        turns += 1
        if tool == "execute_python":
            out = H.run_python(action.get("code", ""), ws)
        elif tool in ("execute_bash", "bash"):
            out = H.run_bash(action.get("command", action.get("cmd", "")), ws)
        elif tool == "create":
            path = Path(action.get("path", ""))
            if not path.is_absolute():
                path = ws / path
            if ws not in path.parents and path != ws:
                out = "[create refused: path is outside your working directory]"
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(action.get("file_text", ""))
                out = f"[wrote {path}]"
        elif tool == "submit":
            submits += 1
            sub_path = ws / "submission.json"
            if sub_path.exists():
                try:
                    submission = json.loads(sub_path.read_text())
                except Exception as exc:
                    submission = {}
                    gradable = False
                else:
                    gradable = True
            else:
                submission, gradable = {}, False
            if not gradable:
                out = ("[no valid submission.json found in your working directory - write it "
                       "first]")
                transcript.append({"turn": turns, "tool": "submit", "gradable": False})
                messages.append({"role": "assistant", "content": content[:2000]})
                messages.append({"role": "user", "content": out})
                continue
            res, iss = H.grade(compare_values, submission, paper.tasks)
            if first_submit is None:
                first_submit = dict(res)
            final = dict(res)
            issues = iss
            transcript.append({"turn": turns, "tool": "submit", "submits": submits,
                               "results": res})
            solved = sum(res.values())
            messages.append({"role": "assistant", "content": content[:2000]})
            if all(res.values()) or submits >= max_submits:
                break
            if arm == "rb_egab":
                lines = [f"SUBMISSION GRADED: {solved}/{len(res)} tasks are correct within "
                         "the paper's tolerance. Per-task evidence (expected values are "
                         "never shown):"]
                for tid in paper.tasks:
                    if res[tid]:
                        lines.append(f"- {tid}: CORRECT")
                        continue
                    detail = H.diagnostics(submission.get(tid), paper.tasks[tid].expected_output,
                                           paper.tasks[tid].tolerance, tid)
                    lines.append(f"- {tid}: INCORRECT")
                    lines.extend(f"    {d}" for d in detail[:6])
                lines.append("Repair only the failing quantities, keep the correct ones, "
                             "rewrite submission.json and submit again.")
                feedback = "\n".join(lines)
            else:
                feedback = (f"SUBMISSION GRADED: {solved}/{len(res)} tasks are correct within "
                            "the paper's tolerance. You may revise submission.json and submit "
                            "again.")
            messages.append({"role": "user", "content": feedback})
            continue
        else:
            out = f"[unknown tool {tool!r}]"

        out = out if len(out) <= 6000 else out[:3000] + "\n...[truncated]...\n" + out[-3000:]
        remaining = max_turns - turns
        if remaining <= 3:
            out += (f"\n[ACTION BUDGET: {remaining} actions left. Update submission.json with "
                    "your best computed values now, then call submit().]")
        transcript.append({"turn": turns, "tool": tool, "out_head": out[:300]})
        messages.append({"role": "assistant", "content": content[:4000]})
        messages.append({"role": "user", "content": f"TOOL RESULT:\n{out}"})

    if final is None:  # never submitted: grade whatever submission.json exists
        sub_path = ws / "submission.json"
        submission = json.loads(sub_path.read_text()) if sub_path.exists() else {}
        try:
            final, issues = H.grade(compare_values, submission, paper.tasks)
        except Exception:
            final, issues = {t: False for t in paper.tasks}, {}
    return {
        "paper_id": paper_id, "arm": arm, "turns": turns, "submits": submits,
        "n_tasks": len(paper.tasks),
        "first_submit_correct": first_submit,
        "final_correct": final,
        "final_issues": issues,
        "solved_first": sum((first_submit or {}).values()),
        "solved_final": sum((final or {}).values()),
        "n_llm_errors": n_llm_errors,
        "elapsed_s": round(time.time() - t0, 1),
        "transcript": transcript,
    }


def make_ws(paper_id: str, run_dir: Path) -> Path:
    ws = run_dir / "workspace"
    H.make_workspace(paper_id, ws)
    return ws


def main() -> None:
    global OUTDIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--paper", required=True)
    ap.add_argument("--arm", required=True, choices=list(ARMS))
    ap.add_argument("--outdir", default=str(OUTDIR))
    ap.add_argument("--max-turns", type=int, default=30)
    ap.add_argument("--max-submits", type=int, default=3)
    args = ap.parse_args()

    OUTDIR = Path(args.outdir)
    out_file = OUTDIR / f"runs_{args.arm}.jsonl"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    record = run_paper(args.paper, args.arm, args.max_turns, args.max_submits)
    with out_file.open("a") as fh:
        fh.write(json.dumps(record) + "\n")
    print(f"[{args.arm}] {args.paper}: first={record['solved_first']}/{record['n_tasks']} "
          f"final={record['solved_final']}/{record['n_tasks']} turns={record['turns']} "
          f"submits={record['submits']} errs={record['n_llm_errors']} "
          f"{record['elapsed_s']}s", flush=True)


if __name__ == "__main__":
    main()
