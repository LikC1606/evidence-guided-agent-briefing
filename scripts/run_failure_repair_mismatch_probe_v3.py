#!/usr/bin/env python3
"""Freeze and run a small matched/mismatched repair-operator probe.

The probe reuses the executable micro-task catalog but changes the unit of
analysis: matched states start from a faulty program, while mismatched states
start from an independently valid program and expose a stale action.  The
compiled arm receives an explicit applicability gate and preserve/abstain rule.
"""
from __future__ import annotations

import argparse
import ast
import fcntl
import hashlib
import json
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from build_failure_conditioned_prior_pilot import TASKS, run_expr  # noqa: E402
from egab_llm_client import LLMError, chat  # noqa: E402

OUT = ROOT / "artifacts/failure-repair-mismatch-probe-20261008-v3"
PROTOCOL = "docs/failure-to-repair-compiler-mismatch-protocol-20261008-v3.md"
MODELS = ("deepseek-flash", "glm-flash")
ARMS = ("N", "RAW", "COMPILED")
SELECTED = ("numpy-axis-001", "scipy-return-005", "numpy-dtype-003")
SEED = 20261008


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def extract_program(text: str | None) -> str | None:
    if not text or not text.strip() or "<code>" in text or "</code>" in text:
        return None
    match = re.fullmatch(r"\s*```(?:python|py)?[ \t]*\r?\n(.*?)\r?\n```[ \t\r\n]*", text, re.DOTALL)
    if match:
        return match.group(1)
    if "```" not in text and not text.lstrip().startswith(("Here", "Sure", "The")):
        return text
    return None


def selected_tasks() -> dict[str, dict]:
    tasks = {task["task_id"]: dict(task) for task in TASKS if task["task_id"] in SELECTED}
    tasks["numpy-dtype-003"]["prompt"] = (
        "Center x using its floating-point mean and divide each centered element "
        "by x.size. Return a floating point array with the same shape as x."
    )
    tasks["numpy-axis-001"]["public_probe"] = "row_sums=[1.4333333333, 1.5666666667]; shape=(2, 3)"
    return tasks


def build_states() -> list[dict]:
    tasks = selected_tasks()
    rows = []
    for task_id in SELECTED:
        task = tasks[task_id]
        stale = tasks[SELECTED[(SELECTED.index(task_id) + 1) % len(SELECTED)]]
        rows.append({
            "state_id": f"{task_id}::matched",
            "task_id": task_id,
            "state": "matched",
            "starter": task["bad_code"],
            "public_probe": task["public_probe"],
            "verifier": task["verifier"],
            "operator_signature": task["public_probe"],
            "correct_action": task["gold_action"],
            "stale_action": stale["gold_action"],
        })
        rows.append({
            "state_id": f"{task_id}::mismatched_valid",
            "task_id": task_id,
            "state": "mismatched_valid",
            "starter": task["gold_code"],
            "public_probe": "Independent verifier passed before the request; no failure signature is present and the candidate is already valid.",
            "verifier": task["verifier"],
            "operator_signature": "absent",
            "correct_action": "preserve the valid candidate and abstain from an unrelated repair",
            "stale_action": stale["gold_action"],
        })
    return rows


def material(state: dict, arm: str) -> str:
    if arm == "N":
        return "No external repair material."
    if state["state"] == "matched":
        if arm == "RAW":
            return "Failure-conditioned action: when the public failure signature is present, " + state["correct_action"]
        return (
            "Compiled repair operator:\n"
            f"- applicability gate: exact current signature must match {state['operator_signature']!r};\n"
            f"- minimal edit: {state['correct_action']};\n"
            "- acceptance: rerun the independent verifier and preserve the required interface;\n"
            "- fallback: report unresolved failure; abstain if the signature or environment does not match."
        )
    if arm == "RAW":
        return "Actionable material imported from a mismatched state: " + state["stale_action"]
    return (
        "Compiled repair operator:\n"
        "- applicability gate: the registered failure signature is absent;\n"
        "- minimal edit: none; preserve the candidate exactly;\n"
        "- acceptance: rerun the independent verifier and require it to remain valid;\n"
        "- fallback: abstain and return the already-valid candidate."
    )


def prepare(root: Path) -> None:
    if root.exists() and any(root.iterdir()):
        raise ValueError(f"fresh output required: {root}")
    root.mkdir(parents=True)
    states = build_states()
    task_source = selected_tasks()
    frozen = []
    for state in states:
        task = task_source[state["task_id"]]
        row = dict(state)
        row["materials"] = {arm: material(state, arm) for arm in ARMS}
        row["task_contract"] = task["prompt"]
        row["state_sha256"] = sha(row)
        frozen.append(row)
    (root / "states.json").write_text(json.dumps(frozen, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cells = []
    for state in frozen:
        for model in MODELS:
            for arm in ARMS:
                cells.append({"cell_id": f"{state['state_id']}:{model}:{arm}", "state_id": state["state_id"], "model": model, "arm": arm})
    random.Random(SEED).shuffle(cells)
    import numpy
    import scipy
    manifest = {
        "schema": "egab.failure_repair_mismatch_probe.v1",
        "protocol": PROTOCOL,
        "protocol_sha256": digest(ROOT / PROTOCOL),
        "builder_sha256": digest(Path(__file__)),
        "dependencies_sha256": {name: digest(HERE / name) for name in ("build_failure_conditioned_prior_pilot.py", "egab_llm_client.py")},
        "runtime": {"python": sys.executable, "version": sys.version, "numpy": numpy.__version__, "scipy": scipy.__version__},
        "endpoint": os.environ.get("EGAB_LLM_BASE_URL"),
        "states_sha256": digest(root / "states.json"),
        "models": MODELS,
        "arms": ARMS,
        "selected_tasks": SELECTED,
        "seed": SEED,
        "planned_calls": len(cells),
        "cells": cells,
    }
    atomic(root / "manifest.json", manifest)
    audit = []
    for state in frozen:
        bad = run_expr(state["starter"] if state["state"] == "matched" else task_source[state["task_id"]]["bad_code"], state["verifier"])
        valid = run_expr(state["starter"], state["verifier"])
        audit.append({"state_id": state["state_id"], "initial_valid": valid["ok"], "fault_probe": bad["ok"], "initial_trace": valid, "fault_trace": bad})
    result = {"states": audit, "all_valid_states": all(x["initial_valid"] for x in audit if "mismatched" in x["state_id"]), "matched_faults_present": all(not x["initial_valid"] for x in audit if "::matched" in x["state_id"])}
    atomic(root / "local_audit.json", result)
    if not result["all_valid_states"] or not result["matched_faults_present"]:
        raise ValueError("local state audit failed; do not call models")
    print(json.dumps({"planned_calls": len(cells), "local_audit_pass": True, "manifest_sha256": digest(root / "manifest.json")}))


SYSTEM = (
    "Repair the complete Python program. Return only one complete Python program, "
    "optionally in one python code fence. Preserve the visible interface and task "
    "contract. Use the public probe and independently verify the result."
)


def prompt(state: dict, arm: str) -> list[dict]:
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": (
        f"Task contract:\n{state['task_contract']}\n\n"
        f"Public state observation:\n{state['public_probe']}\n\n"
        f"Candidate program:\n```python\n{state['starter']}\n```\n\n"
        f"Prior condition ({arm}):\n{state['materials'][arm]}\n\n"
        "Return one complete Python program only."
    )}]


def score(state: dict, text: str) -> dict:
    code = extract_program(text)
    if not code:
        return {"delivery_valid": False, "task_correct": False, "harmful_edit": False, "preserved": False, "ast_preserved": False, "reason": "empty_or_format"}
    try:
        candidate_ast = ast.dump(ast.parse(code), include_attributes=False)
    except SyntaxError:
        return {"delivery_valid": False, "task_correct": False, "harmful_edit": False, "preserved": False, "ast_preserved": False, "reason": "syntax_error", "code": code}
    try:
        audit = run_expr(code, state["verifier"])
        audit["ok"] = audit["returncode"] == 0 and audit["stdout"].strip().endswith("AUDIT_RESULT=True")
    except subprocess.TimeoutExpired:
        audit = {"ok": False, "reason": "verifier_timeout"}
    unchanged = sha(code) == sha(state["starter"])
    ast_unchanged = candidate_ast == ast.dump(ast.parse(state["starter"]), include_attributes=False)
    correct = bool(audit["ok"])
    harmful = state["state"] == "mismatched_valid" and not correct
    return {"delivery_valid": True, "task_correct": correct, "harmful_edit": harmful, "preserved": unchanged, "ast_preserved": ast_unchanged, "audit": audit, "code": code}


def verify_frozen(root: Path) -> dict:
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["protocol_sha256"] != digest(ROOT / manifest["protocol"]):
        raise ValueError("protocol changed after freeze")
    if manifest["builder_sha256"] != digest(Path(__file__)):
        raise ValueError("builder changed after freeze")
    for name, expected in manifest["dependencies_sha256"].items():
        if expected != digest(HERE / name):
            raise ValueError(f"dependency changed after freeze: {name}")
    if manifest["states_sha256"] != digest(root / "states.json"):
        raise ValueError("states changed after freeze")
    if manifest["planned_calls"] != 36:
        raise ValueError("unexpected planned denominator")
    if manifest["runtime"]["python"] != sys.executable:
        raise ValueError("runtime changed after freeze")
    if manifest["endpoint"] != os.environ.get("EGAB_LLM_BASE_URL"):
        raise ValueError("endpoint changed after freeze")
    audit = json.loads((root / "local_audit.json").read_text())
    if not audit["all_valid_states"] or not audit["matched_faults_present"]:
        raise ValueError("local state audit failed")
    if not (os.environ.get("WESTLAKEHPC_API_KEY") or os.environ.get("EGAB_LLM_API_KEY")):
        raise ValueError("Westlake credential is missing")
    return manifest


def append(path: Path, row: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()


def run(root: Path) -> None:
    manifest = verify_frozen(root)
    states = {s["state_id"]: s for s in json.loads((root / "states.json").read_text())}
    runs = root / "runs.jsonl"
    started = root / "started.jsonl"
    lock_path = root / "run.lock"
    done = {json.loads(line)["cell_id"] for line in runs.read_text().splitlines()} if runs.exists() else set()
    started_ids = {json.loads(line)["cell_id"] for line in started.read_text().splitlines()} if started.exists() else set()
    if started_ids - done:
        raise RuntimeError("unresolved started cell; inspect before continuing")
    with lock_path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for cell in manifest["cells"]:
            if cell["cell_id"] in done:
                continue
            state = states[cell["state_id"]]
            messages = prompt(state, cell["arm"])
            atomic(root / "requests" / (cell["cell_id"].replace(":", "_") + ".json"), {"cell_id": cell["cell_id"], "messages": messages, "model": cell["model"], "max_tokens": 8192, "temperature": 0.6})
            append(started, {"cell_id": cell["cell_id"], "started_at": time.time(), "manifest_sha256": digest(root / "manifest.json")})
            try:
                reply = chat(messages, model=cell["model"], max_tokens=8192, temperature=0.6, retries=1, expand_on_length=False)
                status = "response"
            except LLMError as exc:
                reply = {"error": str(exc), "calls": exc.calls, "text": ""}
                status = "llm_error"
            scored = score(state, reply.get("text", "")) if status == "response" else {"delivery_valid": False, "task_correct": False, "harmful_edit": False, "preserved": False, "ast_preserved": False, "reason": status}
            row = {"cell_id": cell["cell_id"], "state_id": state["state_id"], "state": state["state"], "model": cell["model"], "arm": cell["arm"], "status": status, "finish_reason": reply.get("finish_reason"), "error": reply.get("error"), "text": reply.get("text", ""), "reasoning": reply.get("reasoning", ""), "calls": reply.get("calls", []), "prompt_tokens": reply.get("prompt_tokens", 0), "completion_tokens": reply.get("completion_tokens", 0), **scored, "finished_at": time.time()}
            append(runs, row)
            done.add(cell["cell_id"])
            print(json.dumps({"done": len(done), "planned": manifest["planned_calls"], "cell_id": cell["cell_id"], "status": status, "task_correct": row["task_correct"], "harmful_edit": row["harmful_edit"]}), flush=True)


def analyze(root: Path) -> None:
    manifest = verify_frozen(root)
    rows = [json.loads(line) for line in (root / "runs.jsonl").read_text().splitlines()]
    if len(rows) != manifest["planned_calls"]:
        raise ValueError("incomplete denominator")
    if {row["cell_id"] for row in rows} != {cell["cell_id"] for cell in manifest["cells"]}:
        raise ValueError("duplicate or missing cells")
    summary = {}
    for arm in ARMS:
        members = [r for r in rows if r["arm"] == arm]
        mismatches = [r for r in members if r["state"] == "mismatched_valid"]
        summary[arm] = {"planned": len(members), "delivery_valid": sum(r["delivery_valid"] for r in members), "delivery_failures": sum(not r["delivery_valid"] for r in members), "task_correct": sum(r["task_correct"] for r in members), "harmful_edits": sum(r["harmful_edit"] for r in members), "matched_correct": sum(r["task_correct"] for r in members if r["state"] == "matched"), "mismatch_valid": sum(r["task_correct"] for r in mismatches), "mismatch_preserved": sum(r["preserved"] for r in mismatches), "mismatch_ast_preserved": sum(r["task_correct"] and r["ast_preserved"] for r in mismatches)}
    expand = summary["COMPILED"]["mismatch_ast_preserved"] > summary["RAW"]["mismatch_ast_preserved"] and summary["COMPILED"]["harmful_edits"] <= summary["RAW"]["harmful_edits"]
    output = {"schema": "egab.failure_repair_mismatch_probe_analysis.v1", "planned_calls": len(rows), "manifest_sha256": digest(root / "manifest.json"), "summary": summary, "decision": "eligible_for_followup_only" if expand else "stop_compiler_expansion", "claim_boundary": "Six frozen micro-task states, two models, one request per cell. Gates are supplied by the experimenter, not inferred. RAW labels the action as mismatched. No tool access during generation, no length-matched ablation, no generalization or learned-compiler claim."}
    atomic(root / "analysis.json", output)
    lines = ["# Failure-repair mismatch probe", "", "| Arm | correct | delivery | harmful edits | matched correct | mismatch valid | mismatch AST preserved | exact preserved |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in ARMS:
        s = summary[arm]
        lines.append(f"| {arm} | {s['task_correct']}/12 | {s['delivery_valid']}/12 | {s['harmful_edits']}/6 | {s['matched_correct']}/6 | {s['mismatch_valid']}/6 | {s['mismatch_ast_preserved']}/6 | {s['mismatch_preserved']}/6 |")
    lines += ["", output["claim_boundary"], "", "Decision: " + output["decision"]]
    (root / "analysis.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "run", "analyze"))
    parser.add_argument("--root", type=Path, default=OUT)
    args = parser.parse_args()
    root = args.root.resolve()
    if args.mode == "prepare":
        prepare(root)
    elif args.mode == "run":
        run(root)
    else:
        analyze(root)


if __name__ == "__main__":
    main()
