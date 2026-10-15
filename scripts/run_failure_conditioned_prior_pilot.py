#!/usr/bin/env python3
"""Execute the frozen failure-conditioned prior pilot.

The task catalog and schedule are read-only inputs.  One started cell is
consumed even when transport fails; no completed request is regenerated.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from build_failure_conditioned_prior_pilot import ARMS, OUT as DEFAULT_OUT, run_expr  # noqa: E402
from egab_llm_client import LLMError, chat  # noqa: E402

OUT = Path(os.environ.get("EGAB_FAILURE_PRIOR_OUT", str(DEFAULT_OUT)))
TASKS_PATH = OUT / "tasks.json"
MANIFEST_PATH = OUT / "manifest.json"
STARTED = OUT / "started.jsonl"
RUNS = OUT / "runs.jsonl"
LOCK = OUT / "run.lock"
SYSTEM = (
    "You are repairing a complete Python program. Return only one complete Python "
    "program, optionally inside one python code fence. Do not return XML or prose. "
    "Preserve the visible interface and task contract. Use the public failure "
    "signature to make a concrete repair, but independently check the result."
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_program(text: str | None) -> str | None:
    if not text or not text.strip() or "<code>" in text or "</code>" in text:
        return None
    match = re.fullmatch(r"\s*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```[ \t\r\n]*", text, re.DOTALL)
    if match:
        return match.group(1)
    if "```" not in text and not text.lstrip().startswith(("Here", "Sure", "The")):
        return text
    return None


def first_messages(task: dict, arm: str) -> list[dict]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": (
            f"Task contract:\n{task['prompt']}\n\n"
            f"Public failure signature from the supplied starter:\n{task['public_probe']}\n\n"
            f"Starter program to repair:\n```python\n{task['bad_code']}\n```\n\n"
            f"Prior condition ({arm}):\n{task['priors'][arm]}\n\n"
            "Return the complete repaired program now."
        )},
    ]


def second_messages(task: dict, arm: str, first_text: str) -> list[dict]:
    return first_messages(task, arm) + [
        {"role": "assistant", "content": first_text or "[empty or unavailable previous candidate]"},
        {"role": "user", "content": (
            f"Public verification of the previous candidate:\n{task['public_probe']}\n\n"
            "The candidate must satisfy the original contract, not merely compile. "
            "Revise it if needed and return one complete Python program only."
        )},
    ]


def score(task: dict, text: str | None) -> dict:
    code = extract_program(text)
    if not code:
        return {"code": None, "delivery_valid": False, "task_correct": False, "audit": {"reason": "empty_or_format"}}
    audit = run_expr(code, task["verifier"])
    return {"code": code, "delivery_valid": True, "task_correct": bool(audit["ok"]), "audit": audit}


def verify_frozen(manifest: dict) -> None:
    assert manifest["tasks_sha256"] == digest(TASKS_PATH), "task catalog changed after freeze"
    assert manifest["protocol_sha256"] == digest(ROOT / manifest["protocol"]), "protocol changed after freeze"
    assert manifest["builder_sha256"] == digest(HERE / "build_failure_conditioned_prior_pilot.py"), "builder changed after freeze"
    assert manifest["planned_calls"] == 96
    assert os.environ.get("WESTLAKEHPC_API_KEY") or os.environ.get("EGAB_LLM_API_KEY"), "Westlake credential is missing"


def append_jsonl(path: Path, row: dict) -> None:
    with path.open("a") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()


def run() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text())
    verify_frozen(manifest)
    tasks = {t["task_id"]: t for t in json.loads(TASKS_PATH.read_text())["tasks"]}
    cells = manifest["cells"]
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        prior_rows = [json.loads(line) for line in RUNS.read_text().splitlines()] if RUNS.exists() else []
        prior_started = [json.loads(line) for line in STARTED.read_text().splitlines()] if STARTED.exists() else []
        done = {r["cell_id"] for r in prior_rows}
        started = {r["cell_id"] for r in prior_started}
        assert len(done) == len(prior_rows) and not (started - done), "unresolved started cell; inspect before continuing"
        queue = [c for c in cells if c["cell_id"] not in done]
        for cell in queue:
            task = tasks[cell["task_id"]]
            started_at = time.time()
            append_jsonl(STARTED, {"cell_id": cell["cell_id"], "started_at": started_at,
                                   "manifest_sha256": digest(MANIFEST_PATH)})
            round_id = cell["round"]
            messages = first_messages(task, cell["arm"])
            if round_id == 1:
                prior = next((r for r in prior_rows if r["task_id"] == cell["task_id"] and r["model"] == cell["model"]
                              and r["arm"] == cell["arm"] and r["round"] == 0), None)
                if prior is None:
                    raise RuntimeError(f"round-01 candidate missing for {cell['cell_id']}")
                messages = second_messages(task, cell["arm"], prior.get("text", ""))
            payload = {"model": cell["model"], "messages": messages, "max_tokens": 8192, "temperature": 0.6}
            payload_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
            reply = {}
            try:
                reply = chat(messages, model=cell["model"], max_tokens=8192, temperature=0.6,
                             retries=1, expand_on_length=False)
                status = "response"
            except LLMError as exc:
                reply = {"status": "llm_error", "error": str(exc), "calls": exc.calls}
                status = "llm_error"
            scored = score(task, reply.get("text", "")) if status == "response" else {
                "code": None, "delivery_valid": False, "task_correct": False, "audit": {"reason": status}}
            row = {"cell_id": cell["cell_id"], "task_id": cell["task_id"], "model": cell["model"],
                   "arm": cell["arm"], "round": round_id, "prior": cell["prior"], "status": status,
                   "error": reply.get("error"),
                   "text": reply.get("text", ""), "reasoning": reply.get("reasoning", ""),
                   "finish_reason": reply.get("finish_reason"), "calls": reply.get("calls", []),
                   "prompt_tokens": reply.get("prompt_tokens", 0), "completion_tokens": reply.get("completion_tokens", 0),
                   "elapsed_s": reply.get("elapsed_s", 0), "payload_sha256": payload_hash,
                   **scored, "finished_at": time.time()}
            append_jsonl(RUNS, row)
            prior_rows.append(row)
            print(json.dumps({"done": len(done) + 1, "planned": len(cells), "cell_id": cell["cell_id"],
                              "status": status, "finish": row.get("finish_reason"), "task_correct": row["task_correct"]}), flush=True)
            done.add(cell["cell_id"])


def analyze() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text())
    verify_frozen(manifest)
    rows = [json.loads(line) for line in RUNS.read_text().splitlines()]
    assert len(rows) == manifest["planned_calls"]
    expected = {c["cell_id"] for c in manifest["cells"]}
    assert {r["cell_id"] for r in rows} == expected
    lookup = {(r["task_id"], r["model"], r["arm"], r["round"]): r for r in rows}
    models = manifest["models"]
    tasks = sorted({r["task_id"] for r in rows})

    def ok(r):
        return bool(r.get("status") == "response" and r.get("task_correct"))

    def delivered(r):
        return bool(r.get("status") == "response" and r.get("delivery_valid"))

    def summary(subset):
        return {
            "n": len(subset),
            "correct": sum(ok(r) for r in subset),
            "delivered": sum(delivered(r) for r in subset),
            "responses": sum(r.get("status") == "response" for r in subset),
            "length": sum(r.get("finish_reason") == "length" for r in subset),
            "transport_or_llm_error": sum(r.get("status") != "response" for r in subset),
            "empty_or_format": sum(r.get("status") == "response" and not r.get("delivery_valid") for r in subset),
        }

    arms = {}
    for model in models:
        arms[model] = {}
        for arm in ARMS:
            arms[model][arm] = {
                "round0": summary([lookup[t, model, arm, 0] for t in tasks]),
                "round1": summary([lookup[t, model, arm, 1] for t in tasks]),
                "final": summary([lookup[t, model, arm, 1] for t in tasks]),
            }

    contrasts = []
    for model in models:
        for left, right in (("matched_actionable", "no_prior"), ("descriptive", "no_prior"), ("stale_actionable", "no_prior")):
            for round_id in (0, 1):
                pairs = []
                for task_id in tasks:
                    a, b = lookup[task_id, model, left, round_id], lookup[task_id, model, right, round_id]
                    pairs.append({"task_id": task_id, "left": int(ok(a)), "right": int(ok(b)),
                                  "delta": int(ok(a)) - int(ok(b)),
                                  "left_status": a.get("status"), "right_status": b.get("status")})
                contrasts.append({"model": model, "contrast": left + "-" + right, "round": round_id,
                                  "wins": sum(p["delta"] == 1 for p in pairs),
                                  "losses": sum(p["delta"] == -1 for p in pairs),
                                  "ties": sum(p["delta"] == 0 for p in pairs), "net": sum(p["delta"] for p in pairs),
                                  "pairs": pairs})

    transitions = []
    for model in models:
        for arm in ARMS:
            cells = []
            for task_id in tasks:
                r0, r1 = lookup[task_id, model, arm, 0], lookup[task_id, model, arm, 1]
                cells.append({"task_id": task_id, "round0_correct": int(ok(r0)), "round1_correct": int(ok(r1)),
                              "recovery": int(not ok(r0) and ok(r1)), "regression": int(ok(r0) and not ok(r1)),
                              "both_correct": int(ok(r0) and ok(r1))})
            transitions.append({"model": model, "arm": arm, "n": len(cells),
                                "recovery": sum(c["recovery"] for c in cells),
                                "regression": sum(c["regression"] for c in cells),
                                "both_correct": sum(c["both_correct"] for c in cells), "cells": cells})

    result = {"artifact": str(OUT), "manifest_sha256": digest(MANIFEST_PATH), "run_sha256": digest(RUNS),
              "planned_calls": len(rows), "models": models, "tasks": tasks, "arms": arms,
              "contrasts": contrasts, "transitions": transitions,
              "interpretation": "Finite six-task pilot; paired descriptive summaries only. Primary endpoint is round-1 task_correct under the planned denominator."
              }
    (OUT / "analysis.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    lines = ["# Failure-conditioned prior pilot: transport-amended analysis", "",
             "This report uses the 96 planned cells in the 47-address transport amendment. It makes no new model calls.", "",
             "| Model | Arm | Round 0 correct | Round 1 correct | Round 1 delivered | Length | Transport/error |", "|---|---|---:|---:|---:|---:|---:|"]
    for model in models:
        for arm in ARMS:
            a = arms[model][arm]
            lines.append(f"| {model} | {arm} | {a['round0']['correct']}/{a['round0']['n']} | {a['round1']['correct']}/{a['round1']['n']} | {a['round1']['delivered']}/{a['round1']['n']} | {a['round1']['length']} | {a['round1']['transport_or_llm_error']} |")
    lines += ["", "| Model | Contrast | Round | Wins/losses/ties | Net |", "|---|---|---:|---|---:|"]
    for c in contrasts:
        lines.append(f"| {c['model']} | {c['contrast']} | {c['round']} | {c['wins']}/{c['losses']}/{c['ties']} | {c['net']} |")
    lines += ["", "Transition counts are reported in analysis.json; regression is a final-round failure after a first-round success.", ""]
    (OUT / "analysis.md").write_text("\n".join(lines))
    print(json.dumps({"planned": len(rows), "analysis": str(OUT / "analysis.json"),
                      "run_sha256": digest(RUNS)}))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("run", "audit", "analyze"))
    args = parser.parse_args()
    if args.action == "run":
        run()
    elif args.action == "analyze":
        analyze()
    else:
        manifest = json.loads(MANIFEST_PATH.read_text())
        verify_frozen(manifest)
        print(json.dumps({"frozen_calls": manifest["planned_calls"], "manifest_sha256": digest(MANIFEST_PATH)}))


if __name__ == "__main__":
    main()
