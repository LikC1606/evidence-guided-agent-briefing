#!/usr/bin/env python3
"""Unrun BIRD business-definition tasks: matched and unrelated official cards."""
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

import run_bird_semantic_checks as financial
import run_bird_scope_confirmation as scoring
from run_penguins_prior_pilot import config, write_json

ROOT = financial.ROOT
OUTPUT = ROOT / "artifacts/bird-business-definition-20261009"
SOURCE = OUTPUT / "dev.json"
PROTOCOL = ROOT / "docs/bird-business-definition-protocol-20261009.md"
IDS = (160, 163, 170, 175)
ARMS = ("N", "M", "U")
SYSTEM = scoring.SYSTEM


def dictionary_rows():
    rows = {}
    paths = {}
    for path in sorted((financial.prior.SOURCE / "financial/database_description").glob("*.csv")):
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")
        for row in csv.DictReader(io.StringIO(text)):
            details = [str(v).strip() for k, v in row.items() if k != "original_column_name" and v and str(v).strip()]
            key = f"{path.stem}.{row['original_column_name']}"
            rows[key] = key + ": " + " | ".join(details)
            paths[key] = path
    return rows, paths


def oracle(connection, qid):
    accounts = {r["account_id"]: dict(r) for r in connection.execute("SELECT * FROM account")}
    if qid == 175:
        owners = [dict(r) for r in connection.execute("SELECT * FROM disp WHERE type='OWNER'")]
        assert len({r["account_id"] for r in owners}) == len(owners)
        return sum(accounts[r["account_id"]]["frequency"] == "POPLATEK PO OBRATU" for r in owners)
    if qid == 170:
        return sum(r["date"][:4] > "1995" and r["operation"] == "VYBER KARTOU"
                   for r in connection.execute("SELECT date,operation FROM trans"))
    loans = [dict(r) for r in connection.execute("SELECT * FROM loan")]
    if qid == 160:
        assert len({r["account_id"] for r in loans}) == len(loans)
        return sum(r["amount"] < 200000 and accounts[r["account_id"]]["frequency"] == "POPLATEK TYDNE" for r in loans)
    assert qid == 163
    counts = collections.Counter(accounts[r["account_id"]]["district_id"] for r in loans if r["status"] == "A")
    ranking = counts.most_common()
    assert ranking[0][1] > ranking[1][1]
    districts = {r["district_id"]: r["A2"] for r in connection.execute("SELECT district_id,A2 FROM district")}
    return districts[ranking[0][0]]


def prepare(output, model):
    source = json.loads(SOURCE.read_text())
    legacy = json.loads((financial.prior.SOURCE / "mini_dev_sqlite.json").read_text())
    old_paths = [ROOT / f"artifacts/{directory}/results.json" for directory in
                 ("bird-dictionary-pilot-20261009", "bird-component-ablation-20261009", "bird-semantic-checks-20261009", "bird-scope-confirmation-20261009")]
    seen_ids = {r["question_id"] for path in old_paths for r in json.loads(path.read_text())}
    seen_questions = {r["question"].strip().casefold() for r in legacy if r["question_id"] in seen_ids}
    rows, paths = dictionary_rows()
    matched_keys = ("account.frequency", "loan.status", "trans.operation")
    matched = "\n".join(rows[k] for k in matched_keys)
    # Deterministic, full official rows unrelated to the selected questions, chosen before responses.
    pool = ("card.type", "order.k_symbol", "card.disp_id", "card.card_id", "order.bank_to",
            "district.A4", "district.A5", "district.A6", "district.A7", "district.A8", "district.A9", "district.A10")
    target_words = len(matched.split())
    unrelated_keys = min((pool[:i] for i in range(1, len(pool) + 1)),
                         key=lambda keys: abs(len("\n".join(rows[k] for k in keys).split()) - target_words))
    unrelated = "\n".join(rows[k] for k in unrelated_keys)
    assert abs(len(unrelated.split()) - target_words) <= 10
    cards = {"N": "", "M": matched, "U": unrelated}
    tasks = []
    with financial.database_copy() as connection:
        qualifying = dict(connection.execute(
            "SELECT a.account_id,a.frequency FROM account a JOIN loan l USING(account_id) "
            "WHERE a.frequency='POPLATEK TYDNE' AND l.amount<200000 ORDER BY a.account_id LIMIT 1"
        ).fetchone())
        owner = dict(connection.execute(
            "SELECT a.account_id,a.frequency FROM account a JOIN disp d USING(account_id) "
            "WHERE a.frequency='POPLATEK PO OBRATU' AND d.type='OWNER' ORDER BY a.account_id LIMIT 1"
        ).fetchone())
        transaction = dict(connection.execute(
            "SELECT trans_id,operation FROM trans WHERE date>='1996-01-01' AND operation='VYBER KARTOU' AND type='VYDAJ' ORDER BY trans_id LIMIT 1"
        ).fetchone())
        patches = {
            160: [{"sql": "UPDATE account SET frequency='POPLATEK MESICNE' WHERE account_id=? AND frequency='POPLATEK TYDNE'",
                   "parameters": [qualifying["account_id"]], "expected_changed_rows": 1}],
            163: [{"sql": "UPDATE loan SET status='C' WHERE status='A' AND account_id IN (SELECT account_id FROM account WHERE district_id=1)",
                   "parameters": [], "expected_changed_rows": 34}],
            170: [{"sql": "UPDATE trans SET operation='VYBER' WHERE trans_id=? AND operation='VYBER KARTOU' AND type='VYDAJ'",
                   "parameters": [transaction["trans_id"]], "expected_changed_rows": 1}],
            175: [{"sql": "UPDATE account SET frequency='POPLATEK TYDNE' WHERE account_id=? AND frequency='POPLATEK PO OBRATU'",
                   "parameters": [owner["account_id"]], "expected_changed_rows": 1}],
        }
        descriptions = {
            160: "One qualifying weekly account changes to monthly statement issuance; loan amount unchanged.",
            163: "All 34 previously finished-without-problems loans in district 1 become running-OK (A to C); districts, loan amounts and approval dates unchanged.",
            170: "One after-1995 credit-card withdrawal changes to a cash withdrawal; amount, date and withdrawal transaction type unchanged.",
            175: "One owner account changes from after-transaction to weekly statement issuance; disposition unchanged.",
        }
        for qid in IDS:
            copies = [r for r in source if r["db_id"] == "financial" and r["question_id"] == qid]
            assert len(copies) == 1
            item = copies[0]
            assert item["question"].strip().casefold() not in seen_questions
            instances = [{"case_id": "original", "patches": []},
                         {"case_id": "definition_sensitive_variant", "description": descriptions[qid], "patches": patches[qid]}]
            for case in instances:
                with financial.intervention(connection, case):
                    expected = oracle(connection, qid)
                    reference = scoring.execute(connection, item["SQL"])
                    assert reference["status"] == "executed" and scoring.same_value(reference["value"], expected)
                    case.update(expected=expected, independently_checked=True)
            if qid == 163:
                assert [c["expected"] for c in instances] == ["Hl.m. Praha", "Karvina"]
            else:
                assert instances[1]["expected"] == instances[0]["expected"] - 1
            tasks.append({"question_id": qid, "group": "unrun_full_dev_on_legacy_database", "question": item["question"],
                          "source_sql": item["SQL"], "instances": instances, "difficulty": item["difficulty"]})
    shared_path = ROOT / "artifacts/bird-dictionary-pilot-20261009/shared-context.txt"
    shared = shared_path.read_text().rstrip().replace("identical in both conditions", "identical across conditions")
    cells = [{"cell_id": f"Q{t['question_id']}-N", "question_id": t["question_id"], "arm": "N"} for t in tasks]
    for index, task in enumerate(tasks):
        for arm in (("M", "U") if index % 2 == 0 else ("U", "M")):
            cells.append({"cell_id": f"Q{task['question_id']}-{arm}", "question_id": task["question_id"], "arm": arm})
    messages = {}
    by_id = {t["question_id"]: t for t in tasks}
    for cell in cells:
        prompt = shared
        if cards[cell["arm"]]:
            prompt += "\n\nOfficial reusable database field descriptions:\n" + cards[cell["arm"]]
        prompt += "\n\nUser question:\n" + by_id[cell["question_id"]]["question"]
        messages[cell["cell_id"]] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    configured, _ = config()
    base = os.environ.get("EGAB_LLM_BASE_URL") or configured
    if base != "http://47.114.62.223/v1":
        raise SystemExit("Protocol requires the configured http://47.114.62.223/v1 endpoint")
    files = [Path(__file__), PROTOCOL, SOURCE, financial.prior.DATABASE, shared_path,
             ROOT / "scripts/run_bird_semantic_checks.py", ROOT / "scripts/run_bird_scope_confirmation.py",
             ROOT / "scripts/run_bird_dictionary_pilot.py", ROOT / "scripts/run_penguins_prior_pilot.py",
             ROOT / "scripts/egab_llm_client.py", *old_paths, *{paths[k] for k in (*matched_keys, *unrelated_keys)}]
    manifest = {"cells": cells, "maximum_calls": 12, "minimum_calls": 4, "model": model, "base_url": base,
                "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1, "http_timeout_s": 90,
                "primary_endpoint": "original_and_predefined_variant_pass", "sql_timeout_s": 5,
                "ceiling_gate": "Stop if all four N queries pass both instances; otherwise run both frozen cards on all four tasks.",
                "matched_columns": list(matched_keys), "unrelated_columns": list(unrelated_keys),
                "card_words": {arm: len(card.split()) for arm, card in cards.items()},
                "card_characters": {arm: len(card) for arm, card in cards.items()},
                "files_sha256": {str(p.relative_to(ROOT)): financial.prior.digest(p) for p in files},
                "messages_sha256": financial.text_hash(messages), "tasks_sha256": financial.text_hash(tasks), "cards_sha256": financial.text_hash(cards),
                "task_version": "dev_20240627", "database_version": "2024-06-20 Mini-Dev historical package, independently admitted per task",
                "novelty_check": "casefolded question text excluded against recorded earlier BIRD questions; not only question IDs"}
    output.mkdir(parents=True, exist_ok=True)
    for name, body in (("tasks", tasks), ("cards", cards), ("messages", messages), ("manifest", manifest)):
        write_json(output / f"{name}.json", body)
    return manifest, tasks, messages


def score(task, sql):
    instances = []
    with financial.database_copy() as connection:
        for case in task["instances"]:
            with financial.intervention(connection, case):
                execution = scoring.execute(connection, sql)
            passed = execution["status"] == "executed" and scoring.same_value(execution["value"], case["expected"])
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
            assert financial.prior.digest(ROOT / name) == value, f"Frozen file changed: {name}"
        for name in ("messages", "tasks", "cards"):
            assert financial.text_hash(json.loads((output / f"{name}.json").read_text())) == manifest[f"{name}_sha256"]
    else:
        manifest, tasks, messages = prepare(output, args.model)
    if not args.run:
        print(json.dumps({"status": "prepared", "maximum_calls": 12, "reference_instances_checked": 8,
                          "question_ids": list(IDS), "card_words": manifest["card_words"], "unrelated_columns": manifest["unrelated_columns"]}))
        return 0
    import egab_llm_client as llm
    llm.DEFAULT_BASE_URL = manifest["base_url"].rstrip("/")
    by_id = {t["question_id"]: t for t in tasks}
    results, ceiling = [], False
    for index, cell in enumerate(manifest["cells"]):
        if index == 4 and all(r["robust_correct"] for r in results):
            ceiling = True
            break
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
                sql = financial.prior.parse_reply(reply["text"])
                result.update(sql=sql, transport=reply, **score(by_id[cell["question_id"]], sql))
                result["status"] = "robust_correct" if result["robust_correct"] else "original_only" if result["original_correct"] else "delivery_failure" if sql is None else "wrong_or_failed_result"
            except llm.LLMError as error:
                result.update(status="service_failure", transport={"calls": error.calls})
        write_json(path, result)
        results.append(result)
        write_json(output / "results.json", results)
        print(json.dumps({"cell": cell["cell_id"], "status": result["status"],
                          "values": [v["execution"].get("value") for v in result.get("instances", [])]}), flush=True)
    summary = {"maximum_calls": 12, "recorded_cells": len(results), "baseline_ceiling": ceiling,
               "decision": "stop_after_four_baseline_requests_at_ceiling" if ceiling else "stop_after_frozen_twelve_requests", "arms": {}}
    for arm in ARMS:
        rows = [r for r in results if r["arm"] == arm]
        summary["arms"][arm] = {"original_correct": sum(r["original_correct"] for r in rows),
                                "all_instances_correct": sum(r["robust_correct"] for r in rows), "total": len(rows),
                                "statuses": dict(collections.Counter(r["status"] for r in rows)),
                                "usage": {field: sum(r.get("transport", {}).get(field, 0) for r in rows) for field in ("prompt_tokens", "completion_tokens")}}
    write_json(output / "results.json", results)
    write_json(output / "summary.json", summary)
    print(json.dumps({"status": "complete", **summary}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
