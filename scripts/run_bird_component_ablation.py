#!/usr/bin/env python3
"""Four prior components on four unrun BIRD questions and two selected diagnostics."""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import os
import sqlite3
import time
from pathlib import Path

import run_bird_dictionary_pilot as previous
from run_penguins_prior_pilot import config, write_json

ROOT = previous.ROOT
SOURCE = previous.SOURCE
DATABASE = previous.DATABASE
PROTOCOL = ROOT / "docs/bird-component-ablation-protocol-20261009.md"
OUTPUT = ROOT / "artifacts/bird-component-ablation-20261009"
GROUPS = {92: "unrun", 98: "unrun", 99: "unrun", 116: "unrun", 89: "selected_diagnostic", 136: "selected_diagnostic"}
ARMS = ("N", "C", "S", "F")
ORDERS = (("N", "C", "F", "S"), ("C", "S", "N", "F"), ("S", "F", "C", "N"), ("F", "N", "S", "C"))
SYSTEM = previous.SYSTEM.replace(
    'Return one scalar number: a count, a percentage on the 0-100 scale, or an average as requested.',
    'Return the single numeric answer requested: a count, a percentage on the 0-100 scale, an average, or an account ID.',
)


def prepare():
    original, shared, full, audit = previous.prepare_inputs()
    cards = {"N": "", "F": full}
    provenance = {}
    for arm, filename, columns in (("C", "account.csv", ("frequency",)), ("S", "loan.csv", ("date", "status"))):
        path = SOURCE / "financial/database_description" / filename
        text = path.read_bytes().decode("utf-8-sig")
        rows = [row for row in csv.DictReader(io.StringIO(text)) if row["original_column_name"] in columns]
        assert len(rows) == len(columns)
        lines = []
        for row in rows:
            details = [str(value).strip() for key, value in row.items() if key != "original_column_name" and value and str(value).strip()]
            line = f"{path.stem}.{row['original_column_name']}: " + " | ".join(details)
            assert line in full
            lines.append(line)
        cards[arm] = "\n".join(lines)
        provenance[arm] = {"file": str(path.relative_to(ROOT)), "columns": list(columns), "sha256": previous.digest(path)}
    with sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        districts = {r["district_id"]: dict(r) for r in connection.execute("SELECT * FROM district")}
        accounts = {r["account_id"]: dict(r) for r in connection.execute("SELECT * FROM account")}
        clients = [dict(r) for r in connection.execute("SELECT * FROM client")]
        loans = [dict(r) for r in connection.execute("SELECT * FROM loan")]
        balances = [dict(r) for r in connection.execute("SELECT account_id,date,balance FROM trans WHERE date IN ('1993-03-22','1998-12-27')")]
    assert not any(r["A11"] in (6000, 10000) for r in districts.values())
    weekly = sorted([r for r in loans if r["date"].startswith("1997-") and accounts[r["account_id"]]["frequency"] == "POPLATEK TYDNE"], key=lambda r: r["amount"])
    highest = sorted([r for r in loans if r["duration"] > 12 and accounts[r["account_id"]]["date"].startswith("1993-")], key=lambda r: r["amount"], reverse=True)
    assert weekly[0]["amount"] < weekly[1]["amount"] and highest[0]["amount"] > highest[1]["amount"]
    dated = [r for r in loans if r["date"] == "1993-07-05"]
    assert len(dated) == 1
    account_id = dated[0]["account_id"]
    early = [r["balance"] for r in balances if r["account_id"] == account_id and r["date"] == "1993-03-22"]
    late = [r["balance"] for r in balances if r["account_id"] == account_id and r["date"] == "1998-12-27"]
    assert len(early) == len(late) == 1 and early[0] != 0
    expected = {
        92: len({r["district_id"] for r in clients if r["gender"] == "F" and 6000 < districts[r["district_id"]]["A11"] < 10000}),
        98: weekly[0]["account_id"], 99: highest[0]["account_id"],
        116: 100 * (late[0] - early[0]) / early[0],
        **{t["question_id"]: t["expected"] for t in original if t["question_id"] in (89, 136)},
    }
    source = json.loads((SOURCE / "mini_dev_sqlite.json").read_text())
    previous_results = json.loads((ROOT / "artifacts/bird-dictionary-pilot-20261009/results.json").read_text())
    seen = {r["question_id"] for r in previous_results}
    assert not any(qid in seen for qid, group in GROUPS.items() if group == "unrun")
    tasks = []
    for qid, group in GROUPS.items():
        copies = [t for t in source if t["db_id"] == "financial" and t["question_id"] == qid]
        assert len(copies) == 1
        item = copies[0]
        execution = previous.query(item["SQL"])
        assert execution["status"] == "executed" and previous.same_value(execution["value"], expected[qid])
        tasks.append({"question_id": qid, "group": group, "question": item["question"], "source_sql": item["SQL"], "expected": expected[qid], "independently_checked": True})
    return tasks, shared, cards, {"card_provenance": provenance, "dictionary_sha256": audit["dictionary_sha256"], "independent_reference_checks": 6}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-root", type=Path, default=OUTPUT)
    parser.add_argument("--model", default="glm-flash")
    args = parser.parse_args()
    output = args.output_root.resolve()
    tasks, shared, cards, audit = prepare()
    base, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or base
    if not base:
        raise SystemExit("No explicitly configured provider base URL")
    cells, messages = [], {}
    for index, task in enumerate(tasks):
        for arm in ORDERS[index % 4]:
            cell_id = f"Q{task['question_id']}-{arm}"
            cells.append({"cell_id": cell_id, "question_id": task["question_id"], "group": task["group"], "arm": arm})
            prompt = shared
            if cards[arm]:
                prompt += "\n\nOfficial reusable database dictionary (source descriptions):\n" + cards[arm]
            prompt += "\n\nUser question:\n" + task["question"]
            messages[cell_id] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    manifest = {
        "cells": cells, "planned_calls": 24, "model": args.model, "base_url": base,
        "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1,
        "http_timeout_s": 90, "sql_timeout_s": 5, "study_type": "one_shot_SQL_generation_and_execution",
        "database_sha256": previous.digest(DATABASE), "source_tasks_sha256": previous.digest(SOURCE / "mini_dev_sqlite.json"),
        "dictionary_sha256": audit["dictionary_sha256"], "runner_sha256": previous.digest(Path(__file__)),
        "protocol_sha256": previous.digest(PROTOCOL),
        "supporting_scripts_sha256": {name: previous.digest(ROOT / "scripts" / name) for name in ("run_bird_dictionary_pilot.py", "run_penguins_prior_pilot.py", "egab_llm_client.py")},
        "messages_sha256": hashlib_text(json.dumps(messages, sort_keys=True)),
        "previous_results_sha256": previous.digest(ROOT / "artifacts/bird-dictionary-pilot-20261009/results.json"),
    }
    output.mkdir(parents=True, exist_ok=True)
    if (output / "manifest.json").exists():
        if json.loads((output / "manifest.json").read_text()) != manifest:
            raise SystemExit("Frozen manifest differs; use a new output root")
    else:
        for name, body in (("tasks", tasks), ("cards", cards), ("admission", audit), ("messages", messages), ("manifest", manifest)):
            write_json(output / f"{name}.json", body)
    if not args.run:
        print(json.dumps({"status": "prepared", "planned_calls": len(cells), "unrun_questions": 4, "selected_diagnostics": 2, "output": str(output)}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = base.rstrip("/")
    expected = {t["question_id"]: t["expected"] for t in tasks}
    results = []
    for cell in cells:
        path = output / f"{cell['cell_id']}.json"
        if path.exists():
            results.append(json.loads(path.read_text()))
            continue
        result = {**cell, "model": args.model, "correct": False}
        started = output / f"{cell['cell_id']}.started.json"
        if started.exists():
            result.update(status="service_failure", reason="interrupted_started_cell_no_retry")
        else:
            write_json(started, {"started_at": time.time(), "cell_id": cell["cell_id"]})
            try:
                reply = llm.chat(messages[cell["cell_id"]], model=args.model, temperature=0, max_tokens=8192, timeout=90, retries=1, expand_on_length=False)
                sql = previous.parse_reply(reply["text"])
                execution = previous.query(sql) if sql is not None else {"status": "delivery_failure"}
                correct = execution["status"] == "executed" and previous.same_value(execution["value"], expected[cell["question_id"]])
                status = "correct" if correct else "wrong_result" if execution["status"] == "executed" else execution["status"]
                result.update(status=status, correct=correct, sql=sql, execution=execution, transport=reply)
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "group": cell["group"], "status": result["status"], "value": result.get("execution", {}).get("value")}), flush=True)
    summary = {"planned_calls": 24, "recorded_cells": len(results)}
    summary["groups"] = {
        group: {arm: {"correct": sum(r["correct"] for r in results if r["group"] == group and r["arm"] == arm),
                      "total": sum(r["group"] == group and r["arm"] == arm for r in results),
                      "statuses": dict(collections.Counter(r["status"] for r in results if r["group"] == group and r["arm"] == arm))}
                for arm in ARMS}
        for group in ("unrun", "selected_diagnostic")
    }
    summary["pairs"] = [{"question_id": t["question_id"], "group": t["group"], **{r["arm"]: r["correct"] for r in results if r["question_id"] == t["question_id"]}} for t in tasks]
    summary["usage"] = {arm: {field: sum(r.get("transport", {}).get(field, 0) for r in results if r["arm"] == arm) for field in ("prompt_tokens", "completion_tokens")} for arm in ARMS}
    summary["unrun_ceiling"] = summary["groups"]["unrun"]["N"]["correct"] == 4
    summary["decision"] = "stop_at_registered_24_calls_and_review_signal"
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}, indent=2))
    return 0


def hashlib_text(text):
    import hashlib
    return hashlib.sha256(text.encode()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
