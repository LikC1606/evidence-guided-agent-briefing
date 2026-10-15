#!/usr/bin/env python3
"""Twelve requests on four unseen student-club scope tasks, with a format control."""
from __future__ import annotations

import argparse
import collections
import contextlib
import csv
import io
import json
import math
import os
import sqlite3
import time
from pathlib import Path

import run_bird_semantic_checks as previous
from run_penguins_prior_pilot import config, write_json

ROOT = previous.ROOT
SOURCE = previous.prior.SOURCE
DATABASE = SOURCE / "student_club.sqlite"
PROTOCOL = ROOT / "docs/bird-scope-confirmation-protocol-20261009.md"
OUTPUT = ROOT / "artifacts/bird-scope-confirmation-20261009"
IDS = (1359, 1380, 1390, 1398)
ARMS = ("D", "S", "P")
ORDERS = (("D", "S", "P"), ("S", "P", "D"), ("P", "D", "S"), ("D", "P", "S"))
SYSTEM = (
    'Answer the user question using the SQLite database schema and sample rows provided. '
    'Return exactly one JSON object {"sql": "one SELECT query"}. '
    'A SELECT query with a WITH clause is allowed. The harness executes the query. '
    'Return the single scalar answer requested, including a numeric value or an event name. '
    'Percentages use the 0-100 scale. Do not provide multiple queries or explanatory text.'
)
SCOPE = """Reusable SQL scope checks (researcher-written procedure):
Before returning SQL, silently check these points.
1. Identify the population named by the question and preserve all of its restrictions in the query.
2. Compute an aggregate or extremum over that population, rather than a broader or narrower population.
3. For a ratio or percentage, identify the requested numerator and denominator separately. Keep each aggregation inside its own specified population.
4. Check the requested unit and join cardinality so that the same record is not counted repeatedly through a join.
Return the single JSON object required by the system instruction after completing these checks."""
FORMAT = """Reusable SQL format checks (researcher-written procedure):
Before returning SQL, silently check these points.
1. Produce one JSON object with a single sql property and a string value containing the query.
2. Ensure that quotation marks, backslashes, and any newlines inside the value are escaped correctly.
3. Do not include Markdown code fences, commentary, headings, alternative queries, or any extra explanatory text around the JSON object.
4. Use consistent whitespace and indentation within the SQL string. Make sure the object has balanced braces and contains no trailing comma.
Return the single JSON object required by the system instruction after completing these checks."""


@contextlib.contextmanager
def database_copy():
    source = sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)
    target = sqlite3.connect(":memory:")
    try:
        source.backup(target)
        target.row_factory = sqlite3.Row
        yield target
    finally:
        target.close()
        source.close()


def execute(connection, sql):
    if not isinstance(sql, str) or not sql.strip() or len(sql) > 16000:
        return {"status": "delivery_failure"}
    deadline = time.monotonic() + 5
    allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}

    def authorize(action, first, second, database, trigger):
        if action not in allowed or (action == sqlite3.SQLITE_FUNCTION and str(second).lower() in {"load_extension", "readfile", "writefile"}):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    connection.set_authorizer(authorize)
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
    try:
        rows = [tuple(r) for r in connection.execute(sql).fetchmany(3)]
        if len(rows) != 1 or len(rows[0]) != 1:
            return {"status": "wrong_result", "reason": "expected_one_scalar", "rows": rows}
        value = rows[0][0]
        if type(value) not in (int, float, str) or (type(value) in (int, float) and not math.isfinite(value)):
            return {"status": "wrong_result", "reason": "invalid_scalar", "rows": rows}
        return {"status": "executed", "value": value}
    except sqlite3.Error as error:
        return {"status": "execution_failure", "error": str(error)[:300]}
    finally:
        connection.set_authorizer(None)
        connection.set_progress_handler(None, 0)


def same_value(value, expected):
    if type(expected) is str:
        return type(value) is str and value == expected
    return type(value) in (int, float) and previous.prior.same_value(value, expected)


def oracle(connection, qid):
    events = {r["event_id"]: dict(r) for r in connection.execute("SELECT * FROM event")}
    budgets = {r["budget_id"]: dict(r) for r in connection.execute("SELECT * FROM budget")}
    if qid == 1359:
        totals = {name: sum(r["amount"] for r in budgets.values() if r["category"] == "Advertisement"
                           and events[r["link_to_event"]]["type"] == "Meeting"
                           and events[r["link_to_event"]]["event_name"] == name)
                  for name in ("Yearly Kickoff", "October Meeting")}
        assert totals["October Meeting"] > 0
        return totals["Yearly Kickoff"] / totals["October Meeting"]
    if qid == 1380:
        return sum(r["spent"] for r in budgets.values() if r["category"] == "Food")
    if qid == 1390:
        expenses = [dict(r) for r in connection.execute("SELECT * FROM expense")]
        target = sum(r["cost"] for r in expenses if events[budgets[r["link_to_budget"]]["link_to_event"]]["event_name"] == "Yearly Kickoff")
        return 100 * target / sum(r["cost"] for r in expenses)
    assert qid == 1398
    # Current data and every planned variant have one Advertisement line per event.
    candidates = sorted((r for r in budgets.values() if r["category"] == "Advertisement"), key=lambda r: r["spent"], reverse=True)
    assert len({r["link_to_event"] for r in candidates}) == len(candidates)
    assert candidates[0]["spent"] > candidates[1]["spent"]
    return events[candidates[0]["link_to_event"]]["event_name"]


def consistency(connection):
    assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    assert not connection.execute(
        "SELECT b.budget_id FROM budget b LEFT JOIN expense x ON x.link_to_budget=b.budget_id "
        "GROUP BY b.budget_id HAVING ABS(b.spent-COALESCE(SUM(x.cost),0))>0.000001"
    ).fetchall()
    assert not connection.execute("SELECT 1 FROM budget WHERE ABS(remaining-(amount-spent))>0.000001").fetchone()


def update(sql, parameters):
    return {"sql": sql, "parameters": parameters, "expected_changed_rows": 1}


def expense_variant(connection, case_id, description, expense_id, increment):
    budget_id = connection.execute("SELECT link_to_budget FROM expense WHERE expense_id=?", (expense_id,)).fetchone()[0]
    return {"case_id": case_id, "description": description, "patches": [
        update("UPDATE expense SET cost=cost+? WHERE expense_id=?", [increment, expense_id]),
        update("UPDATE budget SET spent=(SELECT SUM(cost) FROM expense WHERE link_to_budget=?) WHERE budget_id=?", [budget_id, budget_id]),
        update("UPDATE budget SET remaining=amount-spent WHERE budget_id=?", [budget_id])]}


def prepare(output, model):
    source = json.loads((SOURCE / "mini_dev_sqlite.json").read_text())
    seen = set()
    earlier_results = [ROOT / f"artifacts/{directory}/results.json" for directory in
                       ("bird-dictionary-pilot-20261009", "bird-component-ablation-20261009", "bird-semantic-checks-20261009")]
    for path in earlier_results:
        seen.update(r["question_id"] for r in json.loads(path.read_text()))
    assert not (set(IDS) & seen)
    tasks = []
    with database_copy() as connection:
        consistency(connection)
        schemas = [dict(r) for r in connection.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        samples = {r["name"]: [dict(s) for s in connection.execute(f'SELECT * FROM "{r["name"]}" ORDER BY 1 LIMIT 3')] for r in schemas}
        shared = "SQLite DDL:\n" + "\n".join(r["sql"] + ";" for r in schemas)
        shared += "\n\nFirst three rows per table (identical across conditions):\n" + json.dumps(samples, ensure_ascii=False)
        cases = {
            1359: [
                {"case_id": "outside_category_budget", "description": "Increase October Meeting Food budget amount and remaining by 1000; advertising budget unchanged.",
                 "patches": [update("UPDATE budget SET amount=amount+1000,remaining=remaining+1000 WHERE budget_id=? AND category='Food'", ["rec1bG6HSft7XIvTP"])]},
                {"case_id": "inside_denominator_budget", "description": "Double October Meeting Advertisement budget amount, retaining remaining=amount-spent.",
                 "patches": [update("UPDATE budget SET amount=amount*2,remaining=amount*2-spent WHERE budget_id=? AND category='Advertisement'", ["recTxecmwIhCdIKvl"])]}],
            1380: [expense_variant(connection, "outside_category_cost", "Increase a November Speaker Advertisement expense by 1000; food spending unchanged.", "recS4pFu5y7MIT4ar", 1000),
                   expense_variant(connection, "inside_category_cost", "Increase a November Meeting Food expense by 50, synchronizing budget totals.", "recPjEDS0hBq1saTk", 50)],
            1390: [expense_variant(connection, "outside_target_cost", "Increase a November Meeting expense by 500; Yearly Kickoff numerator unchanged, total denominator increases.", "recPjEDS0hBq1saTk", 500),
                   expense_variant(connection, "inside_target_cost", "Increase a Yearly Kickoff expense by 50; both numerator and denominator increase.", "recNQk5EsFhOWLl4R", 50)],
            1398: [expense_variant(connection, "outside_category_distractor", "Increase a November Meeting Food expense by 1000; advertising winner unchanged.", "recPjEDS0hBq1saTk", 1000),
                   expense_variant(connection, "inside_category_new_winner", "Increase a November Speaker Advertisement expense by 100, making it the unique advertising winner.", "recS4pFu5y7MIT4ar", 100)],
        }
        for qid in IDS:
            copies = [r for r in source if r["db_id"] == "student_club" and r["question_id"] == qid]
            assert len(copies) == 1
            item = copies[0]
            instances = [{"case_id": "original", "patches": []}, *cases[qid]]
            for case in instances:
                with previous.intervention(connection, case):
                    consistency(connection)
                    expected = oracle(connection, qid)
                    actual = execute(connection, item["SQL"])
                    assert actual["status"] == "executed" and same_value(actual["value"], expected)
                    case.update(expected=expected, reference_checked_with_python=True, database_consistency_checked=True)
            tasks.append({"question_id": qid, "group": "unseen_cross_database_scope", "question": item["question"],
                          "source_sql": item["SQL"], "instances": instances})
    dictionary_lines, dictionary_hashes = [], {}
    for path in sorted((SOURCE / "database_description").glob("*.csv")):
        raw = path.read_bytes()
        try:
            content = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            content = raw.decode("cp1252")
        dictionary_hashes[path.name] = previous.prior.digest(path)
        for row in csv.DictReader(io.StringIO(content)):
            details = [str(v).strip() for k, v in row.items() if k != "original_column_name" and v and str(v).strip()]
            dictionary_lines.append(f"{path.stem.lower()}.{row['original_column_name']}: " + " | ".join(details))
    dictionary = "\n".join(dictionary_lines)
    assert len(SCOPE.split()) == len(FORMAT.split()) == 101
    cards = {"D": "", "S": SCOPE, "P": FORMAT}
    cells, messages = [], {}
    for index, task in enumerate(tasks):
        for arm in ORDERS[index]:
            cell_id = f"Q{task['question_id']}-{arm}"
            cells.append({"cell_id": cell_id, "question_id": task["question_id"], "arm": arm})
            prompt = shared + "\n\nOfficial reusable database dictionary (source descriptions):\n" + dictionary
            if cards[arm]:
                prompt += "\n\n" + cards[arm]
            prompt += "\n\nUser question:\n" + task["question"]
            messages[cell_id] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    configured, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or configured
    if base != "http://47.114.62.223/v1":
        raise SystemExit("Protocol requires the configured http://47.114.62.223/v1 endpoint")
    paths = [Path(__file__), PROTOCOL, DATABASE, SOURCE / "mini_dev_sqlite.json", *earlier_results,
             ROOT / "scripts/run_bird_semantic_checks.py", ROOT / "scripts/run_bird_dictionary_pilot.py",
             ROOT / "scripts/run_penguins_prior_pilot.py", ROOT / "scripts/egab_llm_client.py"]
    manifest = {"cells": cells, "planned_calls": 12, "model": model, "base_url": base, "temperature": 0,
                "max_tokens": 8192, "attempts_per_cell": 1, "http_timeout_s": 90, "sql_timeout_s": 5,
                "primary_endpoint": "all_three_instances_pass", "study_type": "unseen_cross_database_one_shot_SQL",
                "files_sha256": {str(p.relative_to(ROOT)): previous.prior.digest(p) for p in paths},
                "dictionary_sha256": dictionary_hashes, "messages_sha256": previous.text_hash(messages),
                "tasks_sha256": previous.text_hash(tasks), "cards_sha256": previous.text_hash(cards),
                "additional_card_words": {arm: len(cards[arm].split()) for arm in ARMS},
                "additional_card_characters": {arm: len(cards[arm]) for arm in ARMS},
                "control_limit": "Equal whitespace-delimited word count; tokenizer lengths and generated reasoning are not controlled."}
    output.mkdir(parents=True, exist_ok=True)
    for name, body in (("tasks", tasks), ("cards", cards), ("messages", messages), ("manifest", manifest)):
        write_json(output / f"{name}.json", body)
    return manifest, tasks, messages


def score(task, sql):
    instances = []
    with database_copy() as connection:
        for case in task["instances"]:
            with previous.intervention(connection, case):
                execution = execute(connection, sql)
            passed = execution["status"] == "executed" and same_value(execution["value"], case["expected"])
            instances.append({"case_id": case["case_id"], "expected": case["expected"], "passed": passed, "execution": execution})
    return {"original_correct": instances[0]["passed"], "robust_correct": all(r["passed"] for r in instances), "instances": instances}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-root", type=Path, default=OUTPUT)
    parser.add_argument("--model", default="glm-flash")
    args = parser.parse_args()
    output = args.output_root.resolve()
    if (output / "manifest.json").exists():
        manifest, tasks, messages = [json.loads((output / f"{name}.json").read_text()) for name in ("manifest", "tasks", "messages")]
        assert manifest["model"] == args.model
        for name, value in manifest["files_sha256"].items():
            assert previous.prior.digest(ROOT / name) == value, f"Frozen file changed: {name}"
        for name in ("messages", "tasks", "cards"):
            assert previous.text_hash(json.loads((output / f"{name}.json").read_text())) == manifest[f"{name}_sha256"]
        for name, value in manifest["dictionary_sha256"].items():
            assert previous.prior.digest(SOURCE / "database_description" / name) == value
    else:
        manifest, tasks, messages = prepare(output, args.model)
    if not args.run:
        print(json.dumps({"status": "prepared", "planned_calls": 12, "reference_instances_checked": 12,
                          "question_ids": list(IDS), "card_words": manifest["additional_card_words"], "output": str(output)}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = manifest["base_url"].rstrip("/")
    by_id = {t["question_id"]: t for t in tasks}
    results = []
    for cell in manifest["cells"]:
        path = output / f"{cell['cell_id']}.json"
        if path.exists():
            results.append(json.loads(path.read_text()))
            continue
        result = {**cell, "original_correct": False, "robust_correct": False}
        started = output / f"{cell['cell_id']}.started.json"
        if started.exists():
            result.update(status="service_failure", reason="interrupted_started_cell_no_retry")
        else:
            write_json(started, {"started_at": time.time(), "cell_id": cell["cell_id"]})
            try:
                reply = llm.chat(messages[cell["cell_id"]], model=args.model, temperature=0, max_tokens=8192,
                                 timeout=90, retries=1, expand_on_length=False)
                sql = previous.prior.parse_reply(reply["text"])
                result.update(sql=sql, transport=reply, **score(by_id[cell["question_id"]], sql))
                result["status"] = "robust_correct" if result["robust_correct"] else "original_only" if result["original_correct"] else "delivery_failure" if sql is None else "wrong_or_failed_result"
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "status": result["status"],
                          "values": [r["execution"].get("value") for r in result.get("instances", [])]}), flush=True)
    summary = {"planned_calls": 12, "recorded_cells": len(results), "arms": {}, "decision": "stop_at_12_calls_review_signal"}
    for arm in ARMS:
        rows = [r for r in results if r["arm"] == arm]
        summary["arms"][arm] = {"original_correct": sum(r["original_correct"] for r in rows),
                                "all_instances_correct": sum(r["robust_correct"] for r in rows), "total": len(rows),
                                "statuses": dict(collections.Counter(r["status"] for r in rows)),
                                "usage": {field: sum(r.get("transport", {}).get(field, 0) for r in rows)
                                          for field in ("prompt_tokens", "completion_tokens")}}
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
