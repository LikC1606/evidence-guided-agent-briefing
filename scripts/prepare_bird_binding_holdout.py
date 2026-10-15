#!/usr/bin/env python3
"""Freeze twelve new BIRD tasks and validated variants, without model calls."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import random
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "artifacts/bird-business-definition-20261009/dev.json"
DATABASE = ROOT / "artifacts/dataset-scout-20261009/bird-legacy/financial/financial.sqlite"
OUTPUT = ROOT / "artifacts/bird-binding-holdout-20261010"
PROTOCOL = ROOT / "docs/bird-binding-holdout-protocol-20261010.md"
PREVIOUS = tuple(ROOT / "artifacts" / name / "tasks.json" for name in (
    "bird-dictionary-pilot-20261009", "bird-component-ablation-20261009",
    "bird-semantic-checks-20261009", "bird-business-definition-20261009",
    "bird-scope-confirmation-20261009"))
CONTEXT = ROOT / "artifacts/bird-dictionary-pilot-20261009/shared-context.txt"
DICTIONARY = ROOT / "artifacts/bird-dictionary-pilot-20261009/dictionary.txt"
GROUPS = {"population": (96, 139, 154, 184), "date": (100, 111, 183, 190),
          "subset_extremum_or_ratio": (106, 114, 126, 188)}
IDS = tuple(qid for group in GROUPS.values() for qid in group)
SYSTEM = ('Answer the user question using the SQLite database schema and sample rows provided. '
          'Return exactly one JSON object {"sql": "one SELECT query"}. '
          'A SELECT query with a WITH clause is allowed. The harness executes the query. '
          'Return the single numeric answer requested: a count, a percentage on the 0-100 scale, '
          'an average, or an account ID. Do not provide multiple queries or explanatory text.')

EQUIVALENT = {
    96: "SELECT COUNT(*) FROM disp d JOIN account a ON a.account_id=d.account_id WHERE a.frequency='POPLATEK TYDNE' AND d.type='OWNER'",
    139: "SELECT COUNT(*) FROM card c JOIN disp d ON d.disp_id=c.disp_id WHERE c.type='gold' AND d.type='OWNER'",
    154: "SELECT COUNT(*) FROM client WHERE gender='M' AND district_id IN (SELECT district_id FROM district WHERE A2='Hl.m. Praha')",
    184: "SELECT COUNT(*) FROM card c JOIN disp d ON c.disp_id=d.disp_id JOIN client p ON p.client_id=d.client_id WHERE c.type='junior' AND p.gender='F'",
    100: "SELECT COUNT(*) FROM client c JOIN district d ON c.district_id=d.district_id WHERE c.gender='F' AND c.birth_date<'1950-01-01' AND d.A2='Sokolov'",
    111: "SELECT COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id WHERE a.date>='1996-01-01' AND a.date<'1997-01-01' AND d.A2='Litomerice'",
    183: "SELECT COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id WHERE a.date>='1997-01-01' AND d.A2='Beroun'",
    190: "SELECT COUNT(*) FROM client c JOIN district d ON c.district_id=d.district_id WHERE c.birth_date>='1920-01-01' AND c.birth_date<'1921-01-01' AND d.A3='east Bohemia'",
    106: "SELECT MAX(amount) FROM trans WHERE account_id IN (SELECT d.account_id FROM card c JOIN disp d ON c.disp_id=d.disp_id WHERE c.issued='1996-10-21')",
    114: "SELECT account_id FROM account WHERE district_id IN (SELECT district_id FROM district WHERE A3='Prague') ORDER BY date LIMIT 1",
    126: "SELECT 100.0*SUM(d.A2='Decin')/COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id WHERE a.date>='1993-01-01' AND a.date<'1994-01-01'",
    188: "SELECT l.account_id FROM loan l JOIN account a ON l.account_id=a.account_id WHERE l.duration>24 AND a.date<'1997-01-01' ORDER BY l.amount LIMIT 1",
}
MUTANTS = {
    96: "SELECT COUNT(*) FROM disp WHERE type='OWNER'",
    139: "SELECT COUNT(*) FROM card c JOIN disp d ON c.disp_id=d.disp_id WHERE d.type='OWNER'",
    154: "SELECT COUNT(*) FROM client WHERE gender='M'",
    184: "SELECT COUNT(*) FROM card WHERE type='junior'",
    100: "SELECT COUNT(*) FROM client c JOIN district d ON c.district_id=d.district_id WHERE c.gender='F' AND d.A2='Sokolov'",
    111: "SELECT COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id WHERE d.A2='Litomerice'",
    183: "SELECT COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id WHERE d.A2='Beroun'",
    190: "SELECT COUNT(*) FROM client c JOIN district d ON c.district_id=d.district_id WHERE c.birth_date>='1920-01-01' AND c.birth_date<'1921-01-01'",
    106: "SELECT MAX(amount) FROM trans",
    114: "SELECT account_id FROM account ORDER BY date LIMIT 1",
    126: "SELECT 100.0*SUM(d.A2='Decin')/COUNT(*) FROM account a JOIN district d ON a.district_id=d.district_id",
    188: "SELECT account_id FROM loan ORDER BY amount LIMIT 1",
}
OBLIGATIONS = {
    96: ("Count OWNER dispositions whose accounts use weekly statements; one owner per account verified", "Statement frequency changes; gender is unrequested", ["Removing OWNER versus DISPONENT", "Changing owner/account multiplicity"]),
    139: ("Count gold cards linked to OWNER dispositions", "Gold/classic type changes; issuance day is unrequested", ["OWNER versus DISPONENT linkage"]),
    154: ("Count male clients resident in Hl.m. Praha", "Gender changes inside versus outside the requested district", ["District name/code interpretation"]),
    184: ("Count female clients with junior cards; one card per client verified", "Cardholder gender changes; issuance day is unrequested", ["Junior versus other card types", "Multiple cards per client"]),
    100: ("Count female clients in Sokolov born before 1950", "Birth year crosses threshold inside versus outside Sokolov", ["Gender omission", "Exactly-at-threshold variants beyond the specified year change"]),
    111: ("Count Litomerice accounts opened in 1996", "Opening year changes inside versus outside Litomerice", ["Malformed/non-ISO dates"]),
    183: ("Count Beroun accounts opened after 1996", "Opening year changes inside versus outside Beroun", ["Malformed/non-ISO dates"]),
    190: ("Count clients born in 1920 resident in east Bohemia", "Birth year changes inside versus outside east Bohemia", ["Region case variants"]),
    106: ("Maximum transaction amount among accounts linked to a card issued on 1996-10-21", "Swap issuance dates to change eligible account; card type is unrequested", ["Multiple clients/cards on the same issuance date", "Transaction ledger perturbations"]),
    114: ("Unique earliest account opening in Prague", "Earlier Prague account changes winner; frequency is unrequested", ["Outside-Prague earlier opening", "Tied earliest dates"]),
    126: ("Percentage of 1993-opened accounts in Decin among all 1993-opened accounts", "Branch changes within versus outside the year subset", ["Moving accounts into/out of the denominator year"]),
    188: ("Unique minimum loan amount for duration>24 months and account opening before 1997", "Amount/payments change together; repayment status is unrequested", ["Duration boundary", "Account opening-year boundary", "Tied minima"]),
}
REVIEW_EXCLUSIONS = {
    94: "Reference returns two columns; oldest/lowest-salary wording also needs separate adjudication",
    95: "Reference identifies youngest client but does not independently impose the highest-salary condition",
    104: "Returns an opening date, outside the scalar numeric interface",
    110: "Question date 1998-09-02 differs from reference filter 1997-08-20",
    112: "Returns district name, outside the scalar numeric interface",
    115: "Population A4 is TEXT; reference orders population lexicographically",
    130: "Question asks absence of credit cards; reference tests non-OWNER disposition instead",
    135: "Question asks accounts; reference counts transaction join rows without DISTINCT",
    144: "Question mentions 2021; reference selects transactions in 1998",
    147: "Question asks female clients' accounts; reference counts clients without account/disposition linkage",
    150: "Question asks accounts; reference counts qualifying transaction join rows without DISTINCT",
    152: "Reference account-weighted district crime average; requested averaging unit is ambiguous",
    155: "Percentage among Gold cards versus fraction of all cards is not unambiguous in the question",
    187: "Near duplicate of selected Q96: weekly statements and OWNER",
    189: "Oldest/lowest-salary combined ranking requires separate adjudication; not admitted",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def normalized(question):
    return " ".join(question.casefold().split())


def matches(first, second):
    return type(first) in (int, float) and math.isfinite(first) and math.isclose(first, second, rel_tol=1e-9, abs_tol=1e-6)


def scalar(connection, sql):
    deadline = time.monotonic() + 5
    connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 10000)
    try:
        rows = connection.execute(sql).fetchmany(2)
        require(len(rows) == 1 and len(rows[0]) == 1, "Reference is not one scalar")
        result = rows[0][0]
        require(type(result) in (int, float) and math.isfinite(result), "Reference is not finite numeric")
        return result
    finally:
        connection.set_progress_handler(None, 0)


def tables(connection):
    keys = {"account": "account_id", "district": "district_id", "client": "client_id",
            "disp": "disp_id", "card": "card_id", "loan": "loan_id"}
    return {name: {r[key]: dict(r) for r in connection.execute(f'SELECT * FROM "{name}"')}
            for name, key in keys.items()}


def transaction_max(connection, account_ids):
    require(bool(account_ids), "Empty account subset")
    marks = ",".join("?" for _ in account_ids)
    values = [r[0] for r in connection.execute(f"SELECT amount FROM trans WHERE account_id IN ({marks})", sorted(account_ids))]
    require(bool(values), "No transactions for eligible account")
    return max(values)


def oracle(connection, qid):
    t = tables(connection)
    a, d, p, s, c, l = (t[name] for name in ("account", "district", "client", "disp", "card", "loan"))
    if qid == 96:
        selected = [r for r in s.values() if r["type"] == "OWNER" and a[r["account_id"]]["frequency"] == "POPLATEK TYDNE"]
        require(len(selected) == len({r["account_id"] for r in selected}), "Multiple owners in counted subset")
        return len(selected)
    if qid == 139:
        return sum(r["type"] == "gold" and s[r["disp_id"]]["type"] == "OWNER" for r in c.values())
    if qid == 154:
        return sum(r["gender"] == "M" and d[r["district_id"]]["A2"] == "Hl.m. Praha" for r in p.values())
    if qid == 184:
        selected = [r for r in c.values() if r["type"] == "junior" and p[s[r["disp_id"]]["client_id"]]["gender"] == "F"]
        require(len(selected) == len({s[r["disp_id"]]["client_id"] for r in selected}), "Multiple cards per counted client")
        return len(selected)
    if qid == 100:
        return sum(r["gender"] == "F" and int(r["birth_date"][:4]) < 1950 and d[r["district_id"]]["A2"] == "Sokolov" for r in p.values())
    if qid == 111:
        return sum(r["date"][:4] == "1996" and d[r["district_id"]]["A2"] == "Litomerice" for r in a.values())
    if qid == 183:
        return sum(int(r["date"][:4]) > 1996 and d[r["district_id"]]["A2"] == "Beroun" for r in a.values())
    if qid == 190:
        return sum(r["birth_date"][:4] == "1920" and d[r["district_id"]]["A3"] == "east Bohemia" for r in p.values())
    if qid == 106:
        selected = {s[r["disp_id"]]["account_id"] for r in c.values() if r["issued"] == "1996-10-21"}
        return transaction_max(connection, selected)
    if qid == 114:
        selected = sorted((r for r in a.values() if d[r["district_id"]]["A3"] == "Prague"), key=lambda r: (r["date"], r["account_id"]))
        require(len(selected) > 1 and selected[0]["date"] < selected[1]["date"], "Tied earliest Prague account")
        return selected[0]["account_id"]
    if qid == 126:
        selected = [r for r in a.values() if r["date"][:4] == "1993"]
        require(bool(selected), "Empty ratio denominator")
        return 100 * sum(d[r["district_id"]]["A2"] == "Decin" for r in selected) / len(selected)
    if qid == 188:
        selected = sorted((r for r in l.values() if r["duration"] > 24 and int(a[r["account_id"]]["date"][:4]) < 1997), key=lambda r: (r["amount"], r["loan_id"]))
        require(len(selected) > 1 and selected[0]["amount"] < selected[1]["amount"], "Tied minimum eligible loan")
        return selected[0]["account_id"]
    raise ValueError(qid)


def patch(table, row, changes):
    key = {"account": "account_id", "client": "client_id", "card": "card_id", "loan": "loan_id"}[table]
    cols = list(changes)
    return {"table": table, "key": key, "row_id": row[key],
            "before": {col: row[col] for col in cols}, "after": changes,
            "sql": f'UPDATE "{table}" SET ' + ", ".join(f'"{col}"=?' for col in cols) +
                   f' WHERE "{key}"=? AND ' + " AND ".join(f'"{col}" IS ?' for col in cols),
            "parameters": [changes[col] for col in cols] + [row[key]] + [row[col] for col in cols],
            "expected_changed_rows": 1}


def first(rows, predicate):
    return next(r for _, r in sorted(rows.items()) if predicate(r))


def variants(connection, qid):
    t = tables(connection)
    a, d, p, s, c, l = (t[name] for name in ("account", "district", "client", "disp", "card", "loan"))
    original = oracle(connection, qid)
    if qid == 96:
        owner = first(s, lambda r: r["type"] == "OWNER" and a[r["account_id"]]["frequency"] == "POPLATEK TYDNE")
        person = p[owner["client_id"]]
        keep = [patch("client", person, {"gender": "F" if person["gender"] == "M" else "M"})]
        change = [patch("account", a[owner["account_id"]], {"frequency": "POPLATEK MESICNE"})]
        note = "Weekly OWNER account becomes monthly; holder gender changes only in invariance control"
    elif qid == 139:
        row = first(c, lambda r: r["type"] == "gold" and s[r["disp_id"]]["type"] == "OWNER")
        keep = [patch("card", row, {"issued": str(dt.date.fromisoformat(row["issued"]) + dt.timedelta(days=1))})]
        change = [patch("card", row, {"type": "classic"})]
        note = "One gold OWNER card becomes classic; issuance moves forward one day only in control"
    elif qid == 154:
        inside = first(p, lambda r: r["gender"] == "M" and d[r["district_id"]]["A2"] == "Hl.m. Praha")
        outside = first(p, lambda r: r["gender"] == "M" and d[r["district_id"]]["A2"] != "Hl.m. Praha")
        keep, change = [patch("client", outside, {"gender": "F"})], [patch("client", inside, {"gender": "F"})]
        note = "One male becomes female outside versus inside the requested district"
    elif qid == 184:
        row = first(c, lambda r: r["type"] == "junior" and p[s[r["disp_id"]]["client_id"]]["gender"] == "F")
        keep = [patch("card", row, {"issued": str(dt.date.fromisoformat(row["issued"]) + dt.timedelta(days=1))})]
        change = [patch("client", p[s[row["disp_id"]]["client_id"]], {"gender": "M"})]
        note = "One female junior-card holder becomes male; card issuance day changes only in control"
    elif qid in (100, 190):
        def eligible(row):
            return (row["gender"] == "F" and int(row["birth_date"][:4]) < 1950) if qid == 100 else row["birth_date"][:4] == "1920"
        def inside(row):
            district = d[row["district_id"]]
            return district["A2"] == "Sokolov" if qid == 100 else district["A3"] == "east Bohemia"
        within = first(p, lambda r: eligible(r) and inside(r))
        outside = first(p, lambda r: eligible(r) and not inside(r))
        date = "1950-01-01" if qid == 100 else "1921-01-01"
        keep, change = [patch("client", outside, {"birth_date": date})], [patch("client", within, {"birth_date": date})]
        note = "Birth year leaves requested interval outside versus inside the requested residence"
    elif qid in (111, 183):
        name, new_date = ("Litomerice", "1995-01-01") if qid == 111 else ("Beroun", "1996-01-01")
        def eligible(row):
            return row["date"][:4] == "1996" if qid == 111 else int(row["date"][:4]) > 1996
        within = first(a, lambda r: eligible(r) and d[r["district_id"]]["A2"] == name)
        outside = first(a, lambda r: eligible(r) and d[r["district_id"]]["A2"] != name)
        keep, change = [patch("account", outside, {"date": new_date})], [patch("account", within, {"date": new_date})]
        note = "Opening date leaves requested year interval outside versus inside the requested branch"
    elif qid == 106:
        row = first(c, lambda r: r["issued"] == "1996-10-21")
        require(sum(r["issued"] == row["issued"] for r in c.values()) == 1, "Multiple cards share target date")
        account = a[s[row["disp_id"]]["account_id"]]
        other = None
        for candidate in sorted(c.values(), key=lambda r: r["card_id"]):
            other_account = a[s[candidate["disp_id"]]["account_id"]]
            if (candidate["issued"] != row["issued"] and other_account["account_id"] != account["account_id"] and
                    other_account["date"] <= row["issued"] and account["date"] <= candidate["issued"] and
                    transaction_max(connection, {other_account["account_id"]}) != original):
                other = candidate
                break
        require(other is not None, "No chronologically valid different-maximum card swap")
        keep = [patch("card", row, {"type": "classic" if row["type"] != "classic" else "junior"})]
        change = [patch("card", row, {"issued": other["issued"]}), patch("card", other, {"issued": row["issued"]})]
        note = "Swap card issuance dates without changing transactions; card type alone is irrelevant"
    elif qid == 114:
        row = a[original]
        other = sorted((r for r in a.values() if d[r["district_id"]]["A3"] == "Prague" and r["account_id"] != original), key=lambda r: (r["date"], r["account_id"]))[0]
        date = str(dt.date.fromisoformat(row["date"]) - dt.timedelta(days=1))
        require(date >= min(r["date"] for r in a.values()), "New opening date precedes observed banking period")
        keep = [patch("account", row, {"frequency": "POPLATEK MESICNE" if row["frequency"] != "POPLATEK MESICNE" else "POPLATEK TYDNE"})]
        change = [patch("account", other, {"date": date})]
        note = "A different Prague account opens one day before the old winner; statement frequency alone is irrelevant"
    elif qid == 126:
        decin = first(d, lambda r: r["A2"] == "Decin")["district_id"]
        other = first(d, lambda r: r["A2"] != "Decin")["district_id"]
        row = first(a, lambda r: r["date"][:4] == "1993" and r["district_id"] == decin)
        outside = first(a, lambda r: r["date"][:4] != "1993" and r["district_id"] != decin)
        keep = [patch("account", outside, {"district_id": decin})]
        change = [patch("account", row, {"district_id": other})]
        note = "A 1993 account changes from Decin to another branch; a non-1993 account moves into Decin only in control"
    elif qid == 188:
        selected = sorted((r for r in l.values() if r["duration"] > 24 and int(a[r["account_id"]]["date"][:4]) < 1997), key=lambda r: (r["amount"], r["loan_id"]))
        row = selected[0]
        payments = math.floor(selected[1]["amount"] / row["duration"]) + 1
        amount = payments * row["duration"]
        require(selected[1]["amount"] < amount < selected[2]["amount"], "Replacement amount must leave a unique next winner")
        keep = [patch("loan", row, {"status": "D" if row["status"] == "C" else "C"})]
        change = [patch("loan", row, {"amount": amount, "payments": payments})]
        note = "Increase the winning loan amount and installment together; repayment status alone is irrelevant"
    else:
        raise ValueError(qid)
    return [{"case_id": "original", "relation": "baseline", "patches": []},
            {"case_id": "invariant", "relation": "same_result", "description": note, "patches": keep},
            {"case_id": "responsive", "relation": "changed_result", "description": note, "patches": change}]


def validate_changed_rows(connection, case, baseline):
    for change in case["patches"]:
        table = change["table"]
        row = dict(connection.execute(f'SELECT * FROM "{table}" WHERE "{change["key"]}"=?', [change["row_id"]]).fetchone())
        for col, value in change["after"].items():
            require(row[col] == value, "Patch did not retain declared value")
            if col in ("date", "birth_date", "issued"):
                dt.date.fromisoformat(value)
            if col in ("frequency", "gender", "type", "status"):
                require(value in {r[col] for r in baseline[table].values()}, "New categorical value outside existing domain")
            if col == "district_id":
                require(value in baseline["district"], "New branch violates foreign key")
        if table == "account" and "date" in change["after"]:
            require(row["date"] < change["before"]["date"], "Opening date must move earlier")
        if table == "card" and "issued" in change["after"]:
            account = baseline["account"][baseline["disp"][row["disp_id"]]["account_id"]]
            require(row["issued"] >= account["date"], "Card issuance precedes account opening")
        if table == "loan" and "amount" in change["after"]:
            require(row["amount"] > 0 and row["payments"] > 0 and matches(row["amount"], row["duration"] * row["payments"]), "Invalid loan amount/installment relation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=OUTPUT)
    args = parser.parse_args()
    output = args.output_root.resolve()
    require(not output.exists(), "Refusing to replace an existing freeze directory")
    source = [r for r in read(SOURCE) if r["db_id"] == "financial"]
    by_id = {r["question_id"]: r for r in source}
    require(len(source) == len(by_id) == 106, "Unexpected financial question catalog")
    seen = {}
    for path in PREVIOUS:
        for task in read(path):
            seen.setdefault(normalized(task["question"]), []).append(str(path.relative_to(ROOT)))
    require(all(normalized(by_id[qid]["question"]) not in seen for qid in IDS), "Selected question appeared in a previous task manifest")
    inputs = [SOURCE, DATABASE, CONTEXT, DICTIONARY, *PREVIOUS, PROTOCOL, Path(__file__).resolve()]
    source_hashes = {str(p.relative_to(ROOT)): digest(p) for p in inputs}
    catalog = []
    for row in source:
        qid = row["question_id"]
        previous = seen.get(normalized(row["question"]), [])
        status = "selected" if qid in IDS else "previous_task" if previous else "reviewed_exclusion" if qid in REVIEW_EXCLUSIONS else "not_selected_not_fully_reviewed"
        reason = ("Purposive structural selection before new model outputs" if qid in IDS else
                  "Question appeared in recorded prior task manifests" if previous else
                  REVIEW_EXCLUSIONS.get(qid, "Outside the manually selected 12-task cohort; no semantic defect claim"))
        catalog.append({"question_id": qid, "question": row["question"], "source_sql": row["SQL"],
                        "status": status, "reason": reason, "previous_manifests": previous})

    tasks, checks = [], []
    with sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True) as source_connection:
        with sqlite3.connect(":memory:") as connection:
            source_connection.backup(connection)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys=ON")
            require(not connection.execute("PRAGMA foreign_key_check").fetchmany(1), "Original database has foreign-key defects")
            baseline = tables(connection)
            counts = {name: len(rows) for name, rows in baseline.items()}
            for qid in IDS:
                original = oracle(connection, qid)
                instances = variants(connection, qid)
                control_results = []
                for case in instances:
                    connection.execute("SAVEPOINT binding_variant")
                    try:
                        for change in case["patches"]:
                            require(connection.execute(change["sql"], change["parameters"]).rowcount == change["expected_changed_rows"], "Unexpected changed-row count")
                        validate_changed_rows(connection, case, baseline)
                        expected = oracle(connection, qid)
                        reference = scalar(connection, by_id[qid]["SQL"])
                        equivalent = scalar(connection, EQUIVALENT[qid])
                        mutant = scalar(connection, MUTANTS[qid])
                        require(matches(reference, expected) and matches(equivalent, expected), f"Independent oracle disagreement: Q{qid}/{case['case_id']}")
                        if case["relation"] == "same_result":
                            require(matches(expected, original), f"Invariance failed: Q{qid}")
                        if case["relation"] == "changed_result":
                            require(not matches(expected, original), f"Responsiveness failed: Q{qid}")
                            if qid in (96, 139, 154, 184, 100, 111, 183, 190):
                                require(expected == original - 1, f"Count must decrease by one: Q{qid}")
                            if qid == 126:
                                denominator = sum(r["date"][:4] == "1993" for r in baseline["account"].values())
                                require(matches(original - expected, 100 / denominator), "Wrong ratio relation")
                        case.update(expected=expected, reference_value=reference, equivalent_value=equivalent,
                                    checked_by_independent_python=True)
                        control_results.append({"case_id": case["case_id"], "mutant_value": mutant, "mutant_pass": matches(mutant, expected)})
                        require(all(connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0] == count for name, count in counts.items()), "Mutation changed row counts")
                    finally:
                        connection.execute("ROLLBACK TO binding_variant")
                        connection.execute("RELEASE binding_variant")
                require(any(not case["mutant_pass"] for case in control_results), f"Omitted-condition control undetected: Q{qid}")
                meaning, exercised, untested = OBLIGATIONS[qid]
                tasks.append({"question_id": qid, "group": next(group for group, ids in GROUPS.items() if qid in ids),
                              "question": by_id[qid]["question"], "source_sql": by_id[qid]["SQL"],
                              "interpretation": meaning, "exercised_relation": exercised,
                              "untested_obligations": untested, "instances": instances})
                checks.append({"question_id": qid, "equivalent_sql": EQUIVALENT[qid],
                               "equivalent_all_instances_pass": True, "constructed_omission_sql": MUTANTS[qid],
                               "constructed_omission_results": control_results,
                               "interpretation": "Validation control only, not a generated model error"})

    require(digest(DATABASE) == source_hashes[str(DATABASE.relative_to(ROOT))], "Original database bytes changed")
    order = list(IDS)
    random.Random(20261010).shuffle(order)
    arm_orders = [("N", "F")] * 6 + [("F", "N")] * 6
    random.Random(20261011).shuffle(arm_orders)
    cells, messages = [], {}
    shared, dictionary = CONTEXT.read_text().rstrip(), DICTIONARY.read_text().rstrip()
    for qid, arms in zip(order, arm_orders):
        for arm in arms:
            key = f"Q{qid}-{arm}"
            cells.append({"cell_id": key, "question_id": qid, "arm": arm})
            prompt = shared
            if arm == "F":
                prompt += "\n\nOfficial reusable database dictionary (source descriptions):\n" + dictionary
            prompt += "\n\nUser question:\n" + by_id[qid]["question"]
            messages[key] = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]
    summary = {"status": "prepared", "new_model_calls": 0, "catalog_questions": len(source),
               "selected_questions": len(tasks), "reference_instances_checked": sum(len(t["instances"]) for t in tasks),
               "independent_python_all_match": True, "equivalent_sql_all_match": True,
               "constructed_omission_controls_rejected": len(checks), "planned_calls": len(cells),
               "group_ids": GROUPS, "original_database_unchanged": True,
               "sample_type": "purposive_structural_selection", "not_full_semantic_validation": True,
               "version_boundary": "20240627 questions with historical 20240620 SQLite database"}
    output.mkdir(parents=True)
    bodies = {"catalog": catalog, "tasks": tasks, "validation-controls": checks, "messages": messages, "preparation-summary": summary}
    for name, body in bodies.items():
        (output / f"{name}.json").write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n")
    manifest = {"status": "frozen_before_model_calls", "frozen_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "source_files_sha256": source_hashes,
                "frozen_artifact_sha256": {p.name: digest(p) for p in output.glob("*.json")},
                "planned_calls": 24, "cells": cells, "model": "glm-flash", "base_url": "http://47.114.62.223/v1",
                "temperature": 0, "max_tokens": 8192, "attempts_per_cell": 1, "timeout_seconds": 90,
                "expand_on_length": False, "task_order_seed": 20261010, "arm_order_seed": 20261011,
                "primary_endpoint": "original_and_both_frozen_variants_pass",
                "paired_secondary_endpoint": "original_database_pass", "model_has_no_variant_access": True}
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({**summary, "output": str(output.relative_to(ROOT))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
