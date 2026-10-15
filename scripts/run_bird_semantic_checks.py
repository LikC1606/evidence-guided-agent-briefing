#!/usr/bin/env python3
"""Twelve frozen SQL requests, evaluated on original and hidden data variants."""
from __future__ import annotations

import argparse
import collections
import contextlib
import hashlib
import json
import math
import os
import sqlite3
import time
from pathlib import Path

import run_bird_dictionary_pilot as prior
from run_penguins_prior_pilot import config, write_json

ROOT = prior.ROOT
OUTPUT = ROOT / "artifacts/bird-semantic-checks-20261009"
PROTOCOL = ROOT / "docs/bird-semantic-checks-protocol-20261009.md"
IDS = (89, 92, 98, 136)
ARMS = ("N", "D", "DS")
ORDERS = (("N", "D", "DS"), ("D", "DS", "N"), ("DS", "N", "D"), ("N", "DS", "D"))
SYSTEM = prior.SYSTEM.replace(
    "Return one scalar number: a count, a percentage on the 0-100 scale, or an average as requested.",
    "Return the single numeric answer requested: a count, a percentage on the 0-100 scale, an average, or an account ID.",
)
CHECKS = """Reusable query scope checks (researcher-written procedure):
Before returning SQL, silently check the following:
1. Map every explicit restriction in the question to the query: population, time, value range, and requested output unit.
2. Keep every requested restriction. Do not add filters based on unstated assumptions about what records should qualify.
3. For an extremum or aggregate within a subset, apply the same subset restrictions before computing it and when retrieving its result.
4. Check join cardinality and count or aggregate the requested unit; avoid duplicating records through joins.
5. Resolve encoded values using the supplied definitions and sample rows. Check that each selected value represents the requested concept.
Return only the JSON object required by the system instruction."""


def text_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


@contextlib.contextmanager
def database_copy():
    source = sqlite3.connect(prior.DATABASE.resolve().as_uri() + "?mode=ro", uri=True)
    target = sqlite3.connect(":memory:")
    try:
        source.backup(target)
        target.row_factory = sqlite3.Row
        yield target
    finally:
        target.close()
        source.close()


def oracle(connection, qid):
    districts = {r["district_id"]: dict(r) for r in connection.execute("SELECT * FROM district")}
    if qid == 92:
        return len({r["district_id"] for r in connection.execute("SELECT * FROM client")
                    if r["gender"] == "F" and 6000 < districts[r["district_id"]]["A11"] < 10000})
    accounts = {r["account_id"]: dict(r) for r in connection.execute("SELECT * FROM account")}
    if qid == 89:
        return sum(r["frequency"] == "POPLATEK PO OBRATU" and districts[r["district_id"]]["A3"] == "east Bohemia"
                   for r in accounts.values())
    loans = [dict(r) for r in connection.execute("SELECT * FROM loan")]
    if qid == 98:
        candidates = sorted((r for r in loans if r["date"].startswith("1997-")
                             and accounts[r["account_id"]]["frequency"] == "POPLATEK TYDNE"), key=lambda r: r["amount"])
        assert len(candidates) > 1 and candidates[0]["amount"] < candidates[1]["amount"]
        return candidates[0]["account_id"]
    assert qid == 136
    return sum("1995-01-01" <= r["date"] <= "1997-12-31" and r["amount"] >= 250000
               and accounts[r["account_id"]]["frequency"] == "POPLATEK MESICNE" for r in loans)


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
        if type(value) not in (int, float) or not math.isfinite(value):
            return {"status": "wrong_result", "reason": "nonfinite_or_nonnumeric", "rows": rows}
        return {"status": "executed", "value": value}
    except sqlite3.Error as error:
        return {"status": "execution_failure", "error": str(error)[:300]}
    finally:
        connection.set_authorizer(None)
        connection.set_progress_handler(None, 0)


@contextlib.contextmanager
def intervention(connection, case):
    connection.execute("SAVEPOINT diagnostic_variant")
    try:
        for patch in case["patches"]:
            changed = connection.execute(patch["sql"], patch["parameters"]).rowcount
            assert changed == patch["expected_changed_rows"]
        yield
    finally:
        connection.execute("ROLLBACK TO diagnostic_variant")
        connection.execute("RELEASE diagnostic_variant")


def variant(case_id, description, sql, parameters, changed=1):
    return {"case_id": case_id, "description": description,
            "patches": [{"sql": sql, "parameters": parameters, "expected_changed_rows": changed}]}


def prepare(output, model):
    _, shared, dictionary, audit = prior.prepare_inputs()
    source = json.loads((prior.SOURCE / "mini_dev_sqlite.json").read_text())
    cases = {
        89: [variant("frequency_change", "Eligible account 66 changes from after-transaction to weekly issuance.",
                     "UPDATE account SET frequency=? WHERE account_id=? AND frequency=?", ["POPLATEK TYDNE", 66, "POPLATEK PO OBRATU"]),
             variant("outside_region_change", "Account 1 outside East Bohemia changes from monthly to after-transaction issuance.",
                     "UPDATE account SET frequency=? WHERE account_id=? AND frequency=?", ["POPLATEK PO OBRATU", 1, "POPLATEK MESICNE"])],
        92: [variant("female_presence_change", "All 26 female clients in qualifying district 2 change to male; salary stays unchanged.",
                     "UPDATE client SET gender='M' WHERE district_id=? AND gender='F'", [2], 26),
             variant("salary_range_change", "District 2 average salary changes from 8507 to 11000; genders stay unchanged.",
                     "UPDATE district SET A11=? WHERE district_id=? AND A11=?", [11000, 2, 8507])],
        98: [variant("repayment_status_change", "Winning account 176 loan changes repayment status A to C, preserving selection attributes.",
                     "UPDATE loan SET status='C' WHERE account_id=? AND status='A'", [176])],
        136: [variant("repayment_status_change", "Qualifying loan 4988 changes repayment status D to B, preserving selection attributes.",
                      "UPDATE loan SET status='B' WHERE loan_id=? AND status='D'", [4988]),
              variant("approval_date_change", "Qualifying loan 4988 moves from 1997-12-06 to 1998-01-01, outside the requested interval.",
                      "UPDATE loan SET date=? WHERE loan_id=? AND date=?", ["1998-01-01", 4988, "1997-12-06"])],
    }
    tasks = []
    with database_copy() as connection:
        loan = dict(connection.execute("SELECT * FROM loan WHERE account_id=176").fetchone())
        payment = math.floor(44940 / loan["duration"]) + 1
        amount = payment * loan["duration"]
        assert loan["amount"] == 27456 and 44940 < amount < 48096
        cases[98].append(variant("minimum_amount_change", "Increase account 176 loan amount above the next weekly candidate, retaining amount = duration * payments.",
                                 "UPDATE loan SET amount=?,payments=? WHERE account_id=? AND amount=?",
                                 [amount, payment, 176, 27456]))
        assert not connection.execute("SELECT 1 FROM district WHERE A11 IN (6000,10000)").fetchone()
        for qid in IDS:
            item = next(t for t in source if t["db_id"] == "financial" and t["question_id"] == qid)
            instances = [{"case_id": "original", "patches": []}, *cases[qid]]
            for case in instances:
                with intervention(connection, case):
                    expected = oracle(connection, qid)
                    check = execute(connection, item["SQL"])
                    assert check["status"] == "executed" and prior.same_value(check["value"], expected)
                    case.update(expected=expected, reference_checked_with_python=True)
            assert [c["expected"] for c in instances] == {89: [13, 12, 13], 92: [69, 68, 68], 98: [176, 176, 11141], 136: [65, 65, 64]}[qid]
            tasks.append({"question_id": qid, "group": "selected_seen_diagnostic", "question": item["question"],
                          "source_sql": item["SQL"], "instances": instances})
    cards = {"N": "", "D": dictionary, "DS": dictionary + "\n\n" + CHECKS}
    messages, cells = {}, []
    for index, task in enumerate(tasks):
        for arm in ORDERS[index]:
            cell_id = f"Q{task['question_id']}-{arm}"
            cells.append({"cell_id": cell_id, "question_id": task["question_id"], "arm": arm})
            prompt = shared
            if cards[arm]:
                prompt += "\n\nOfficial reusable database dictionary (source descriptions):\n" + cards[arm]
            prompt += "\n\nUser question:\n" + task["question"]
            messages[cell_id] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    configured_base, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or configured_base
    if base != "http://47.114.62.223/v1":
        raise SystemExit("This protocol requires the configured http://47.114.62.223/v1 endpoint")
    frozen_paths = [Path(__file__), PROTOCOL, prior.DATABASE, prior.SOURCE / "mini_dev_sqlite.json",
                    ROOT / "scripts/run_bird_dictionary_pilot.py", ROOT / "scripts/run_penguins_prior_pilot.py",
                    ROOT / "scripts/egab_llm_client.py"]
    manifest = {"cells": cells, "planned_calls": 12, "model": model, "base_url": base,
                "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1, "http_timeout_s": 90,
                "sql_timeout_s": 5, "study_type": "selected_seen_one_shot_SQL_diagnostics",
                "primary_endpoint": "all_three_instances_pass", "dictionary_sha256": audit["dictionary_sha256"],
                "files_sha256": {str(p.relative_to(ROOT)): prior.digest(p) for p in frozen_paths},
                "messages_sha256": text_hash(messages), "tasks_sha256": text_hash(tasks), "cards_sha256": text_hash(cards)}
    output.mkdir(parents=True, exist_ok=True)
    for name, body in (("tasks", tasks), ("cards", cards), ("messages", messages), ("manifest", manifest)):
        write_json(output / f"{name}.json", body)
    return manifest, tasks, messages


def score(task, sql):
    instances = []
    with database_copy() as connection:
        for case in task["instances"]:
            with intervention(connection, case):
                execution = execute(connection, sql)
            passed = execution["status"] == "executed" and prior.same_value(execution["value"], case["expected"])
            instances.append({"case_id": case["case_id"], "expected": case["expected"], "passed": passed, "execution": execution})
    return {"original_correct": instances[0]["passed"], "robust_correct": all(c["passed"] for c in instances), "instances": instances}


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
            assert prior.digest(ROOT / name) == value, f"Frozen file changed: {name}"
        assert text_hash(messages) == manifest["messages_sha256"] and text_hash(tasks) == manifest["tasks_sha256"]
        assert text_hash(json.loads((output / "cards.json").read_text())) == manifest["cards_sha256"]
    else:
        manifest, tasks, messages = prepare(output, args.model)
    if not args.run:
        print(json.dumps({"status": "prepared", "planned_calls": 12, "reference_instances_checked": 12,
                          "endpoint": manifest["base_url"], "output": str(output)}))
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
                sql = prior.parse_reply(reply["text"])
                result.update(sql=sql, transport=reply, **score(by_id[cell["question_id"]], sql))
                result["status"] = "robust_correct" if result["robust_correct"] else "original_only" if result["original_correct"] else "delivery_failure" if sql is None else "wrong_or_failed_result"
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "status": result["status"],
                          "values": [v["execution"].get("value") for v in result.get("instances", [])]}), flush=True)
    summary = {"recorded_cells": len(results), "planned_calls": 12, "arms": {},
               "decision": "stop_at_12_calls_review_selected_diagnostic_signal"}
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
