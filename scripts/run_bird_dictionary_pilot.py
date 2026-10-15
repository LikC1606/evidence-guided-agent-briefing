#!/usr/bin/env python3
"""Eight audited BIRD financial questions, two dictionary conditions, 16 calls."""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import math
import os
import re
import sqlite3
import time
from pathlib import Path

from run_penguins_prior_pilot import config, write_json

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/dataset-scout-20261009/bird-legacy"
DATABASE = SOURCE / "financial/financial.sqlite"
OUTPUT = ROOT / "artifacts/bird-dictionary-pilot-20261009"
PROTOCOL = ROOT / "docs/bird-dictionary-pilot-protocol-20261009.md"
IDS = (89, 93, 117, 118, 136, 137, 138, 192)
ROLES = {
    89: "statement_code", 93: "column_meaning", 117: "loan_status",
    118: "loan_status", 136: "statement_code", 137: "loan_status",
    138: "column_meaning", 192: "status_and_statement_code",
}
SYSTEM = (
    'Answer the user question using the SQLite database schema and sample rows provided. '
    'Return exactly one JSON object {"sql": "one SELECT query"}. '
    'A SELECT query with a WITH clause is allowed. The harness executes the query. '
    'Return one scalar number: a count, a percentage on the 0-100 scale, or an average '
    'as requested. Do not provide multiple queries or explanatory text.'
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def query(sql: str) -> dict:
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 16000:
        return {"status": "delivery_failure"}
    deadline = time.monotonic() + 5
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

    def authorize(action, first, second, database, trigger):
        if action not in allowed:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION and str(second).lower() in {"load_extension", "readfile", "writefile"}:
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    try:
        with sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as connection:
            connection.set_authorizer(authorize)
            connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
            rows = connection.execute(sql).fetchmany(3)
        if len(rows) != 1 or len(rows[0]) != 1:
            return {"status": "wrong_result", "reason": "expected_one_scalar", "rows": rows}
        value = rows[0][0]
        if type(value) not in (int, float) or not math.isfinite(value):
            return {"status": "wrong_result", "reason": "nonfinite_or_nonnumeric", "rows": rows}
        return {"status": "executed", "value": value}
    except sqlite3.Error as error:
        return {"status": "execution_failure", "error_type": type(error).__name__, "error": str(error)[:300]}


def same_value(value, expected) -> bool:
    if type(expected) is int:
        return value == expected
    return math.isclose(value, expected, rel_tol=1e-9, abs_tol=1e-6)


def prepare_inputs() -> tuple[list[dict], str, str, dict]:
    source_rows = json.loads((SOURCE / "mini_dev_sqlite.json").read_text())
    tasks = []
    for qid in IDS:
        copies = [t for t in source_rows if t["db_id"] == "financial" and t["question_id"] == qid]
        if not copies or len({json.dumps(t, sort_keys=True) for t in copies}) != 1:
            raise ValueError(f"Missing or inconsistent source copies: {qid}")
        source = copies[0]
        tasks.append({
            "question_id": qid, "question": source["question"], "source_sql": source["SQL"],
            "source_occurrences": len(copies), "role": ROLES[qid], "difficulty": source["difficulty"],
        })
    with sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as con:
        con.row_factory = sqlite3.Row
        districts = {r["district_id"]: dict(r) for r in con.execute("SELECT * FROM district")}
        accounts = {r["account_id"]: dict(r) for r in con.execute("SELECT * FROM account")}
        clients = [dict(r) for r in con.execute("SELECT client_id,gender,district_id FROM client")]
        loans = [dict(r) for r in con.execute("SELECT account_id,amount,status,date FROM loan")]
        schemas = [dict(r) for r in con.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        samples = {}
        for table in schemas:
            name = table["name"].replace('"', '""')
            samples[table["name"]] = [dict(r) for r in con.execute(f'SELECT * FROM "{name}" ORDER BY 1 LIMIT 3')]
    if len({r["account_id"] for r in loans}) != len(loans):
        raise ValueError("Account/loan count interpretation requires one loan per account")
    crime_values = sorted([r["A15"] for r in districts.values() if r["A15"] is not None], reverse=True)
    if crime_values[0] == crime_values[1] or crime_values[1] == crime_values[2]:
        raise ValueError("Second-highest-crime task has a tie")
    small = [r for r in loans if r["amount"] < 100000]
    running_after = [r["amount"] for r in loans if r["status"] in ("C", "D") and accounts[r["account_id"]]["frequency"] == "POPLATEK PO OBRATU"]
    independent = {
        89: sum(r["frequency"] == "POPLATEK PO OBRATU" and districts[r["district_id"]]["A3"] == "east Bohemia" for r in accounts.values()),
        93: sum(r["gender"] == "M" and districts[r["district_id"]]["A3"] == "north Bohemia" and districts[r["district_id"]]["A11"] > 8000 for r in clients),
        117: 100 * sum(r["amount"] for r in loans if r["status"] == "A") / sum(r["amount"] for r in loans),
        118: 100 * sum(r["status"] == "C" for r in small) / len(small),
        136: sum("1995-01-01" <= r["date"] <= "1997-12-31" and r["amount"] >= 250000 and accounts[r["account_id"]]["frequency"] == "POPLATEK MESICNE" for r in loans),
        137: sum(r["status"] in ("C", "D") and accounts[r["account_id"]]["district_id"] == 1 for r in loans),
        138: sum(r["gender"] == "M" and districts[r["district_id"]]["A15"] == crime_values[1] for r in clients),
        192: sum(running_after) / len(running_after),
    }
    for task in tasks:
        execution = query(task["source_sql"])
        expected = independent[task["question_id"]]
        if execution["status"] != "executed" or not same_value(execution["value"], expected) or expected == 0:
            raise ValueError(f"Reference admission failed: {task['question_id']}")
        task.update(expected=expected, reference_verified_with_python=True)
    dictionary_lines = []
    dictionary_hashes = {}
    for path in sorted((SOURCE / "financial/database_description").glob("*.csv")):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
        dictionary_hashes[path.name] = digest(path)
        for row in csv.DictReader(io.StringIO(text)):
            column = row.get("original_column_name", "")
            details = [str(value).strip() for key, value in row.items() if key != "original_column_name" and value and str(value).strip()]
            dictionary_lines.append(f"{path.stem}.{column}: " + " | ".join(details))
    shared = "SQLite DDL:\n" + "\n".join(t["sql"] + ";" for t in schemas)
    shared += "\n\nFirst three rows per table (identical in both conditions):\n" + json.dumps(samples, ensure_ascii=False)
    audit = {
        "selected_ids": list(IDS), "independent_reference_checks": 8,
        "dictionary_sha256": dictionary_hashes,
        "duplicate_ids_deduplicated_after_exact_record_comparison": [137, 138],
        "excluded_example": {
            "question_id": 115,
            "reason": "A4 stored as TEXT; source ORDER BY A4 picks lexicographic rather than numeric largest population",
            "source_selected_district": max([r for r in districts.values() if r["A3"] == "south Bohemia"], key=lambda r: r["A4"])["district_id"],
            "numeric_largest_district": max([r for r in districts.values() if r["A3"] == "south Bohemia"], key=lambda r: int(r["A4"]))["district_id"],
        },
        "dictionary_defects_known_before_calls": [
            "account.date and card.issued descriptions say YYMMDD but stored sample dates are ISO YYYY-MM-DD",
            "account.frequency mappings occur under a blank CSV header; renderer preserves that source note",
        ],
    }
    return tasks, shared, "\n".join(dictionary_lines), audit


def parse_reply(text: str) -> str | None:
    match = re.fullmatch(r"\s*```(?:json)?\s*\n(.*?)\n```\s*", text or "", re.DOTALL)
    try:
        body = json.loads(match.group(1) if match else text)
    except (json.JSONDecodeError, TypeError):
        return None
    return body.get("sql") if isinstance(body, dict) and isinstance(body.get("sql"), str) else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--model", default="glm-flash")
    parser.add_argument("--output-root", type=Path, default=OUTPUT)
    args = parser.parse_args()
    output = args.output_root.resolve()
    tasks, shared, dictionary, audit = prepare_inputs()
    base, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or base
    if not base:
        raise SystemExit("No explicitly configured provider base URL")
    messages = {}
    cells = []
    for index, task in enumerate(tasks):
        arms = ("N", "D") if index % 2 == 0 else ("D", "N")
        for arm in arms:
            cell_id = f"Q{task['question_id']}-{arm}"
            cells.append({"cell_id": cell_id, "question_id": task["question_id"], "arm": arm})
            prompt = shared
            if arm == "D":
                prompt += "\n\nOfficial reusable database dictionary (source descriptions):\n" + dictionary
            prompt += "\n\nUser question:\n" + task["question"]
            messages[cell_id] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    manifest = {
        "cells": cells, "planned_calls": 16, "model": args.model, "base_url": base,
        "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1,
        "http_timeout_s": 90, "sql_timeout_s": 5,
        "study_type": "one_shot_SQL_generation_and_execution",
        "database_sha256": digest(DATABASE), "source_tasks_sha256": digest(SOURCE / "mini_dev_sqlite.json"),
        "dictionary_sha256": audit["dictionary_sha256"], "runner_sha256": digest(Path(__file__)),
        "config_resolver_sha256": digest(ROOT / "scripts/run_penguins_prior_pilot.py"),
        "protocol_sha256": digest(PROTOCOL),
        "messages_sha256": hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest(),
    }
    output.mkdir(parents=True, exist_ok=True)
    if (output / "manifest.json").exists():
        if json.loads((output / "manifest.json").read_text()) != manifest:
            raise SystemExit("Frozen manifest differs; use a new output root")
    else:
        write_json(output / "tasks.json", tasks)
        write_json(output / "admission.json", audit)
        write_json(output / "messages.json", messages)
        (output / "shared-context.txt").write_text(shared + "\n")
        (output / "dictionary.txt").write_text(dictionary + "\n")
        write_json(output / "manifest.json", manifest)
    if not args.run:
        print(json.dumps({"status": "prepared", "questions": len(tasks), "planned_calls": len(cells), "reference_checks": 8, "output": str(output)}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = base.rstrip("/")
    lookup = {t["question_id"]: t for t in tasks}
    results = []
    for cell in cells:
        result_path = output / f"{cell['cell_id']}.json"
        if result_path.exists():
            results.append(json.loads(result_path.read_text()))
            continue
        result = {**cell, "model": args.model, "correct": False}
        started = output / f"{cell['cell_id']}.started.json"
        if started.exists():
            result.update(status="service_failure", reason="interrupted_started_cell_no_retry")
        else:
            write_json(started, {"started_at": time.time(), "cell_id": cell["cell_id"]})
            try:
                reply = llm.chat(messages[cell["cell_id"]], model=args.model, temperature=0, max_tokens=8192,
                                 timeout=90, retries=1, expand_on_length=False)
                sql = parse_reply(reply["text"])
                execution = query(sql) if sql is not None else {"status": "delivery_failure"}
                correct = execution["status"] == "executed" and same_value(execution["value"], lookup[cell["question_id"]]["expected"])
                status = "correct" if correct else "wrong_result" if execution["status"] == "executed" else execution["status"]
                result.update(status=status, correct=correct, sql=sql, execution=execution, transport=reply)
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(result_path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "status": result["status"], "value": result.get("execution", {}).get("value")}), flush=True)
    by_arm = {arm: {"correct": sum(r["correct"] for r in results if r["arm"] == arm),
                    "total": sum(r["arm"] == arm for r in results),
                    "statuses": dict(collections.Counter(r["status"] for r in results if r["arm"] == arm))}
              for arm in ("N", "D")}
    pairs = []
    for qid in IDS:
        arms = {r["arm"]: r for r in results if r["question_id"] == qid}
        pairs.append({"question_id": qid, "N": arms["N"]["correct"], "D": arms["D"]["correct"], "role": ROLES[qid]})
    summary = {
        "planned_calls": 16, "recorded_cells": len(results), "by_arm": by_arm, "pairs": pairs,
        "D_only_correct": sum(p["D"] and not p["N"] for p in pairs),
        "N_only_correct": sum(p["N"] and not p["D"] for p in pairs),
        "prompt_tokens": sum(r.get("transport", {}).get("prompt_tokens", 0) for r in results),
        "completion_tokens": sum(r.get("transport", {}).get("completion_tokens", 0) for r in results),
    }
    summary["decision"] = "stop_ceiling" if by_arm["N"]["correct"] == 8 else "retain_signal_for_independent_replication" if summary["D_only_correct"] > summary["N_only_correct"] else "no_positive_signal_stop_expansion"
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
