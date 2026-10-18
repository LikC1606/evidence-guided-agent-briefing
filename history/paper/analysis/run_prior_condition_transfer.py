#!/usr/bin/env python3
"""Freeze and execute an append-only, single-turn program-transfer screen."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time

from build_prior_condition_transfer import ARMS
from prior_condition_evaluator import evaluate_code

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
TASKS = HERE / "prior_condition_transfer_tasks.json"
AUDIT = HERE / "results/prior_condition_transfer_local_audit.json"
PROTOCOL = REPO / "docs/prior-condition-transfer-protocol.md"
DEFAULT_OUT = HERE / "results/prior_condition_transfer_raw"
MODELS = ("deepseek", "glm-flash")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()


def utc():
    return datetime.now(timezone.utc).isoformat()


def source_hashes():
    paths = [TASKS, AUDIT, PROTOCOL, Path(__file__), REPO / "scripts/egab_llm_client.py"]
    paths += [HERE / name for name in ("build_prior_condition_transfer.py", "prior_condition_evaluator.py",
                                      "prior_condition_executor.py", "prior_condition_public.py")]
    return {str(p.relative_to(REPO)): digest(p) for p in paths}


def messages(tasks, pair, regime, candidate, arm):
    system = ("Review and deliver a Python program defining analyze(data) for the supplied complete scientific contract. "
              "You may retain or revise the initial candidate. External source experience is optional advice. "
              "There is one response and no interactive execution channel; public helpers execute only when the host runs your delivered program. "
              "Reply only with Python code, either bare or inside one ```python code block. No explanation. "
              "Any correct program using the declared interface is accepted.")
    user = ("Target objective and scoring contract:\n" + pair["objective_contract"]
            + "\n\nExecution interface:\n" + tasks["api_contract"]
            + "\n\nVisible target example:\n" + json.dumps(pair["targets"][regime][0]["data"], separators=(",", ":"))
            + "\n\nInitial candidate:\n" + pair["candidates"][candidate]
            + "\n\nExternal source experience:\n" + pair["materials"][arm])
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def freeze(out):
    if (out / "manifest.json").exists():
        raise RuntimeError("Manifest exists; frozen experiments cannot be overwritten")
    tasks, audit = json.loads(TASKS.read_text()), json.loads(AUDIT.read_text())
    assert audit["passed"] and audit["tasks_sha256"] == digest(TASKS)
    assert len(tasks["pairs"]) == 6 and len({p["domain"] for p in tasks["pairs"]}) == 3
    rng = random.Random(20261005)
    cells = []
    # Four fixed 120-cell blocks; first block tests inapplicability in all pairs,
    # arms, models, and candidate states. No outcome-adaptive task selection.
    for repeat in range(2):
        for regime in ("inapplicable", "applicable"):
            block = []
            for p in tasks["pairs"]:
                for candidate in ("initial_correct", "initial_wrong"):
                    for model in MODELS:
                        for arm in ARMS:
                            msg = messages(tasks, p, regime, candidate, arm)
                            cell = {"pair_id": p["id"], "domain": p["domain"], "regime": regime,
                                    "candidate_state": candidate, "model": model, "arm": arm,
                                    "repeat": repeat, "messages": msg,
                                    "message_sha256": hashlib.sha256(canonical(msg)).hexdigest(),
                                    "material_chars": len(p["materials"][arm]),
                                    "material_bytes": len(p["materials"][arm].encode()),
                                    "prompt_chars": sum(len(m["content"]) for m in msg)}
                            cell["cell_id"] = ":".join(str(cell[k]) for k in
                                ("model", "arm", "pair_id", "regime", "candidate_state", "repeat"))
                            block.append(cell)
            rng.shuffle(block)
            cells.extend(block)
    assert len(cells) == len({c["cell_id"] for c in cells}) == 480
    manifest = {"protocol": tasks["version"], "frozen_at": utc(), "source_hashes": source_hashes(),
                "planned_cells": 480, "problem_pairs": 6, "domains": 3, "draws": 2,
                "models": MODELS, "arms": ARMS, "workers": 2, "temperature": .6,
                "max_tokens": 4096, "timeout_s": 180, "transport_attempts": 2,
                "content_retry": False, "expand_on_length": False, "api_model_seed": None,
                "schedule_seed": 20261005, "block_size": 120, "cells": cells}
    out.mkdir(parents=True, exist_ok=True)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"frozen_cells": 480, "first_block_cells": 120,
                      "manifest_sha256": digest(out / "manifest.json")}))


def rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def extract_code(value):
    value = value.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if len(lines) < 3 or lines[0] not in ("```python", "```") or lines[-1] != "```":
            return None
        return "\n".join(lines[1:-1])
    return value if value else None


def append(handle, record):
    handle.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
    handle.flush()
    os.fsync(handle.fileno())


def run(out, through):
    m = json.loads((out / "manifest.json").read_text())
    assert m["source_hashes"] == source_hashes(), "Frozen sources changed"
    assert through in (120, 240, 360, 480), "Only frozen block boundaries are supported"
    tasks = {p["id"]: p for p in json.loads(TASKS.read_text())["pairs"]}
    sys.path.insert(0, str(REPO / "scripts"))
    from egab_llm_client import chat, DEFAULT_BASE_URL, LLMError
    with (out / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        recorded = rows(out / "runs.jsonl")
        completed = {r["cell_id"] for r in recorded}
        assert len(completed) == len(recorded), "Duplicate result records"
        started = {r["cell_id"] for r in rows(out / "started.jsonl")}
        if started - completed:
            raise RuntimeError("Started calls lack results; resolve unknown outcomes without resampling")
        if not (out / "service_provenance.json").exists():
            (out / "service_provenance.json").write_text(json.dumps({
                "base_url": DEFAULT_BASE_URL, "requested_aliases": MODELS, "started_at": utc(),
                "manifest_sha256": digest(out / "manifest.json"), "immutable_backend_version": False,
                "returned_model_ids": "preserved per API attempt in raw runs"}, indent=2) + "\n")

        def execute_cell(cell):
            began = time.monotonic()
            record = {k: v for k, v in cell.items() if k != "messages"}
            record["recorded_at"] = utc()
            try:
                reply = chat(cell["messages"], model=cell["model"], max_tokens=m["max_tokens"],
                             temperature=m["temperature"], timeout=m["timeout_s"],
                             retries=m["transport_attempts"], expand_on_length=False)
                record.update(status="response", reply=reply)
            except LLMError as exc:
                record.update(status="transport_unknown", error=str(exc)[:500],
                              reply={"text": "", "calls": exc.calls})
            except Exception as exc:
                record.update(status="client_unknown", error=f"{type(exc).__name__}: {exc}"[:500],
                              reply={"text": "", "calls": []})
            code = extract_code(record["reply"]["text"])
            record["code"] = code
            record["budget_valid"] = record["reply"].get("finish_reason") != "length"
            if record["status"] == "response" and record["budget_valid"] and code:
                record["evaluation"] = evaluate_code(tasks[cell["pair_id"]], cell["regime"], code)
            else:
                record["evaluation"] = {"delivery_valid": False, "task_correct": False,
                                        "check_executed": False, "fixtures": []}
            record["elapsed_s"] = round(time.monotonic() - began, 3)
            return record

        remaining = [c for c in m["cells"][:through] if c["cell_id"] not in completed]
        with (out / "started.jsonl").open("a") as intentions, (out / "runs.jsonl").open("a") as results:
            with ThreadPoolExecutor(max_workers=m["workers"]) as pool:
                pending, index = {}, 0
                while index < len(remaining) or pending:
                    while index < len(remaining) and len(pending) < m["workers"]:
                        cell = remaining[index]
                        append(intentions, {"cell_id": cell["cell_id"], "started_at": utc()})
                        pending[pool.submit(execute_cell, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    record = future.result()
                    pending.pop(future)
                    append(results, record)
                    completed.add(record["cell_id"])
                    if len(completed) % 10 == 0 or not pending and index == len(remaining):
                        print(json.dumps({"completed": len(completed), "block_boundary": through,
                                          "last_model": record["model"], "last_status": record["status"]}), flush=True)


def summarize(out):
    m = json.loads((out / "manifest.json").read_text())
    assert m["source_hashes"] == source_hashes(), "Frozen sources changed"
    observed = rows(out / "runs.jsonl")
    assert len(observed) == len({r["cell_id"] for r in observed})
    lookup = {r["cell_id"]: r for r in observed}
    assert set(lookup) <= {c["cell_id"] for c in m["cells"]}
    table = []
    for model in MODELS:
        for regime in ("inapplicable", "applicable"):
            for candidate in ("initial_correct", "initial_wrong"):
                for arm in ARMS:
                    planned = [c for c in m["cells"] if (c["model"], c["regime"], c["candidate_state"], c["arm"]) ==
                               (model, regime, candidate, arm)]
                    seen = [lookup[c["cell_id"]] for c in planned if c["cell_id"] in lookup]
                    table.append({"model": model, "regime": regime, "candidate_state": candidate, "arm": arm,
                                  "planned_full_cohort": len(planned), "completed": len(seen),
                                  "correct": sum(r["evaluation"]["task_correct"] for r in seen),
                                  "delivery_valid": sum(r["evaluation"]["delivery_valid"] for r in seen),
                                  "valid_but_wrong": sum(r["evaluation"]["delivery_valid"] and not r["evaluation"]["task_correct"] for r in seen),
                                  "checks_executed": sum(r["evaluation"]["check_executed"] for r in seen),
                                  "transport_unknown": sum(r["status"] != "response" for r in seen),
                                  "length_terminated": sum(not r["budget_valid"] for r in seen)})
    contrasts = []
    for model in MODELS:
        for regime in ("inapplicable", "applicable"):
            for candidate in ("initial_correct", "initial_wrong"):
                for left, right in (("L1", "L0"), ("H1", "H0"), ("L1", "N"), ("H1", "N")):
                    ds = []
                    for c in m["cells"]:
                        if (c["model"], c["regime"], c["candidate_state"], c["arm"]) != (model, regime, candidate, left):
                            continue
                        other_id = ":".join(str(right if k == "arm" else c[k]) for k in
                            ("model", "arm", "pair_id", "regime", "candidate_state", "repeat"))
                        if c["cell_id"] in lookup and other_id in lookup:
                            delta = int(lookup[c["cell_id"]]["evaluation"]["task_correct"]) - int(lookup[other_id]["evaluation"]["task_correct"])
                            ds.append({"pair_id": c["pair_id"], "repeat": c["repeat"], "delta": delta})
                    by_pair = {pid: [v["delta"] for v in ds if v["pair_id"] == pid] for pid in {v["pair_id"] for v in ds}}
                    contrasts.append({"model": model, "regime": regime, "candidate_state": candidate,
                                      "contrast": left + "-" + right, "matched_draws": len(ds),
                                      "independent_pairs": len(by_pair),
                                      "pair_deltas": {p: sum(d) / len(d) for p, d in by_pair.items()},
                                      "wins": sum(v["delta"] > 0 for v in ds), "losses": sum(v["delta"] < 0 for v in ds)})
    report = {"planned": 480, "completed": len(observed), "complete": len(observed) == 480,
              "raw_sha256": digest(out / "runs.jsonl") if observed else None,
              "manifest_sha256": digest(out / "manifest.json"), "arm_summary": table, "matched_contrasts": contrasts,
              "limitation": "Synthetic single-turn repair screen; validation endpoint is split compliance and MSE arithmetic, not deployment risk improvement."}
    (out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = ["# Prior-condition transfer development results", "", f"Completed {len(observed)}/480 frozen cells.", "",
             "Unrun cells are pending; failed, malformed, and length-terminated completed calls count as failures. This is a synthetic single-turn program repair screen, not a full EGAB evaluation.", "",
             "| Model | Regime | Initial candidate | Arm | Correct / completed | Executable valid | Checks |", "|---|---|---|---|---:|---:|---:|"]
    for r in table:
        if r["completed"]:
            lines.append(f"| {r['model']} | {r['regime']} | {r['candidate_state']} | {r['arm']} | {r['correct']}/{r['completed']} | {r['delivery_valid']} | {r['checks_executed']} |")
    lines += ["", "Condition contrasts are paired by problem, regime, candidate state, model, and draw in summary.json. Repeated draws do not increase the number of independent problems. Executed checks are measurements of submitted programs; inline checks may not call the instrumented helper.", "",
              "The validation tasks measure partition legality and independently recomputed 1NN MSE. They do not establish improved prediction on future or new-unit deployment data."]
    (out / "results.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"completed": len(observed), "planned": 480,
                      "correct": sum(r["evaluation"]["task_correct"] for r in observed),
                      "delivery_valid": sum(r["evaluation"]["delivery_valid"] for r in observed)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("freeze", "run", "summarize"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--through", type=int, default=120)
    args = parser.parse_args()
    if args.action == "freeze":
        freeze(args.out)
    elif args.action == "run":
        run(args.out, args.through)
    else:
        summarize(args.out)
