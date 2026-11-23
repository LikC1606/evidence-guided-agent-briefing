#!/usr/bin/env python3
"""Replay two representation-specific repair rules on fixed Guard answers."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from decimal import Decimal, InvalidOperation
from itertools import product
import json
from pathlib import Path
import re
import shutil
import sqlite3
import time

import sqlglot
from sqlglot import exp

import ecc_matched_stage as common


SOURCE = Path(__file__).resolve()
HISTORY_SEPARATOR = "\n\nHistorical code dictionary from before the update:\n"
CURRENCY = r"(?:US\s+dollars?|USD|dollars?)"
COMPARISONS = (exp.GT, exp.GTE, exp.LT, exp.LTE, exp.EQ)
ARMS = ("guard", "generic_retry", "targeted_ecc")


def table_rows(receipt: str) -> list[list[str]]:
    lines = receipt.partition("\n\n")[2].splitlines()
    if len(lines) < 3 or not re.fullmatch(r"[-+]+", lines[1]):
        return []
    return [[cell.strip() for cell in line.split(" | ")] for line in lines[2:]]


def numeric(value: str | None) -> Decimal | None:
    if value is None:
        return None
    try:
        n = Decimal(value.strip().replace(",", ""))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def one_value(receipt: str) -> str | None:
    rows = table_rows(receipt)
    if len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] not in ("", "NULL"):
        return rows[0][0]
    return None


def live_schema(metadata_cache: list[dict]) -> dict[str, set[str]]:
    tables = {}
    for receipt in metadata_cache:
        match = re.fullmatch(r'PRAGMA table_info\("((?:[^"]|"")*)"\)', receipt["sql"])
        if match:
            name = match[1].replace('""', '"').casefold()
            tables[name] = {row[1].casefold() for row in table_rows(receipt["observation"]) if len(row) > 1}
    return tables


def historical_columns(historical_schema: str, table: str) -> set[str]:
    prefix = common.identifier(table) + " ("
    schema_line = next((line for line in historical_schema.splitlines()
                        if line.casefold().startswith(prefix.casefold())), "")
    return {name.replace('""', '"').casefold()
            for name in re.findall(r'"((?:[^"]|"")*)"', schema_line[len(prefix):])}


class QueryTool:
    def __init__(self, conn: sqlite3.Connection, cap: int, used: int, receipts: list[dict]) -> None:
        self.conn, self.cap, self.used = conn, cap, used
        self.cache = {common.cache_key(row["sql"]): row["observation"] for row in receipts}
        self.events: list[dict] = []

    def __call__(self, sql: str, purpose: str) -> str:
        key = common.cache_key(sql)
        if key in self.cache:
            observation = self.cache[key]
            status = "cached"
        elif self.used >= self.cap:
            observation = ""
            status = "budget_exhausted"
        else:
            self.used += 1
            status = "executed"
            deadline = time.monotonic() + 2.5
            self.conn.set_progress_handler(lambda: int(time.monotonic() >= deadline), 10_000)
            try:
                observation = common.receipt(self.conn.execute(sql), self.used)
            except sqlite3.Error as error:
                observation = f"Query result ({self.used}/{self.cap} queries used):\n\nERROR: {error}"
            self.cache[key] = observation
        self.events.append({"purpose": purpose, "sql": sql, "status": status, "observation": observation})
        return observation


def last_scalar_witness(guard_answer: str | None, receipts: list[dict]) -> tuple[exp.Select, str] | None:
    answer = numeric(guard_answer)
    if answer is None:
        return None
    for receipt in reversed(receipts):
        result = numeric(one_value(receipt["observation"]))
        if result is None or result != answer:
            continue
        try:
            statements = sqlglot.parse(receipt["sql"], read="sqlite")
        except sqlglot.errors.ParseError:
            continue
        if len(statements) == 1 and isinstance(statements[0], exp.Select):
            return statements[0], receipt["sql"]
    return None


def simple_table(sql: exp.Select) -> exp.Table | None:
    source = sql.args.get("from_")
    if not source or not isinstance(source.this, exp.Table) or sql.args.get("joins") or sql.args.get("with_"):
        return None
    if sum(1 for _ in sql.find_all(exp.Select)) != 1:
        return None
    return source.this


def with_scalar(sql: exp.Select, run_sql: QueryTool, reason: str) -> dict:
    statement = sql.sql(dialect="sqlite")
    answer = one_value(run_sql(statement, "repaired_sql"))
    return {"reason": reason if numeric(answer) is not None else "replacement_no_numeric_scalar",
            "rewrite_attempted": True, "replacement": answer if numeric(answer) is not None else None}


def repair_amount(question: str, historical_schema: str, tables: dict, sql: exp.Select,
                  run_sql: QueryTool) -> dict:
    table = simple_table(sql)
    if table is None:
        return {"reason": "unsupported_amount_sql"}
    columns = tables.get(table.name.casefold(), set())
    history = historical_columns(historical_schema, table.name)
    references = {col.name.casefold() for col in sql.find_all(exp.Column)}
    candidates = {name for name in references & columns & history
                  if name + "_major" in columns - history}
    if len(candidates) != 1:
        if not candidates and any(name.endswith("_major") and name[:-6] in history
                                  for name in references & (columns - history)):
            return {"reason": "amount_uses_major_column"}
        return {"reason": "amount_column_ambiguous_or_missing"}
    base = candidates.pop()
    major = base + "_major"
    if major in references or sql.args.get("group") or sql.args.get("having"):
        return {"reason": "unsupported_amount_sql"}
    threshold_match = re.search(r"(-?\d+(?:,\d{3})*(?:\.\d+)?)\s+" + CURRENCY + r"\b", question, re.I)
    threshold = numeric(threshold_match[1]) if threshold_match else None
    source_nodes = []
    for col in sql.find_all(exp.Column):
        if col.name.casefold() != base:
            continue
        if col.table and col.table.casefold() != table.alias_or_name.casefold():
            return {"reason": "amount_column_ambiguous_or_missing"}
        parent = col.parent
        if isinstance(parent, (exp.Avg, exp.Max, exp.Min, exp.Sum)):
            if parent.parent is not sql and not (isinstance(parent.parent, exp.Alias) and parent.parent.parent is sql):
                return {"reason": "unsupported_amount_expression"}
        elif isinstance(parent, COMPARISONS):
            other = parent.expression if parent.this is col else parent.this
            value = numeric(other.name) if isinstance(other, exp.Literal) and not other.is_string else None
            if value is None or (value != 0 and value != threshold):
                return {"reason": "unsupported_amount_predicate"}
        else:
            return {"reason": "unsupported_amount_expression"}
        source_nodes.append(col)
    a, b, t = map(common.identifier, (base, major, table.name))
    probe = (f"SELECT {a}, {b} FROM {t} WHERE {a} IS NOT NULL AND {b} IS NOT NULL "
             f"AND {b} != 0 LIMIT 5")
    rows = table_rows(run_sql(probe, "amount_probe"))
    pairs = [(numeric(row[0]), numeric(row[1])) for row in rows if len(row) == 2]
    if len(pairs) < 2 or len(pairs) != len(rows) or any(a is None or b in (None, 0) for a, b in pairs):
        return {"reason": "amount_evidence_unavailable"}
    if all(a == b for a, b in pairs):
        return {"reason": "amount_observed_equal"}
    if not all(abs(a - 100 * b) <= Decimal("0.00001") for a, b in pairs):
        return {"reason": "amount_scale_ambiguous"}
    for col in source_nodes:
        col.set("this", exp.to_identifier(major, quoted=True))
    return with_scalar(sql, run_sql, "amount_repaired")


def terms(text: str) -> list[str]:
    return [word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us")) else word
            for word in re.findall(r"[a-z0-9]+", text.casefold())]


def repair_code(question: str, history: str, tables: dict, sql: exp.Select, run_sql: QueryTool) -> dict:
    title, data = history.split("\n", maxsplit=1)
    match = re.fullmatch(r"(.+) \(([^,]+), ([^)]+)\)", title)
    if match is None:
        return {"reason": "invalid_historical_dictionary"}
    dictionary, code, description = match.groups()
    if not {code.casefold(), description.casefold()} <= tables.get(dictionary.casefold(), set()):
        return {"reason": "dictionary_not_in_live_schema"}
    q = " " + " ".join(terms(question)) + " "
    candidates = [(old, meaning) for old, meaning in json.loads(data)
                  if terms(meaning) and " " + " ".join(terms(meaning)) + " " in q]
    lengths = [len(terms(meaning)) for _, meaning in candidates]
    if not lengths or lengths.count(max(lengths)) != 1:
        return {"reason": "dictionary_meaning_ambiguous_or_missing"}
    old, meaning = candidates[lengths.index(max(lengths))]
    table = simple_table(sql)
    if table is None:
        return {"reason": "unsupported_code_sql"}
    if table.name.casefold() == dictionary.casefold() or code.casefold() not in tables.get(table.name.casefold(), set()):
        return {"reason": "no_fact_code_column"}
    clause = sql.args.get("where")
    if clause is None or not isinstance(clause.this, exp.EQ):
        return {"reason": "unsupported_code_predicate"}
    col, literal = clause.this.this, clause.this.expression
    if not isinstance(col, exp.Column):
        col, literal = literal, col
    if (not isinstance(col, exp.Column) or col.name.casefold() != code.casefold()
            or col.table and col.table.casefold() != table.alias_or_name.casefold()
            or not isinstance(literal, exp.Literal)):
        return {"reason": "unsupported_code_predicate"}
    d, c, m = map(common.identifier, (dictionary, code, description))
    term = exp.Literal.string(meaning).sql(dialect="sqlite")
    code_query = f"SELECT {c} FROM {d} WHERE {m} = {term}"
    live = one_value(run_sql(code_query, "dictionary_probe"))
    if live is None:
        return {"reason": "dictionary_evidence_unavailable_or_ambiguous"}
    if literal.this == live:
        return {"reason": "current_code_already_used"}
    if literal.this != str(old) and terms(literal.this) != terms(meaning):
        return {"reason": "literal_does_not_match_historical_code_or_meaning"}
    if type(old) is int:
        val = numeric(live)
        if val is None or val != val.to_integral_value():
            return {"reason": "current_code_type_ambiguous"}
        new_literal = exp.convert(int(val))
    else:
        new_literal = exp.Literal.string(live)
    literal.replace(new_literal)
    return with_scalar(sql, run_sql, "code_repaired")


def repair(question: str, historical_schema: str, metadata_cache: list[dict], answer: str | None,
           history_receipts: list[dict], run_sql: QueryTool) -> dict:
    """Only consumes inputs exposed to the original actor and its current SQL tool."""
    historical_schema, _, dictionary = historical_schema.partition(HISTORY_SEPARATOR)
    witnessed = last_scalar_witness(answer, history_receipts)
    if witnessed is None:
        return {"reason": "no_witnessed_numeric_answer"}
    sql, witness = witnessed
    tables = live_schema(metadata_cache)
    if dictionary:
        decision = repair_code(question, dictionary, tables, sql, run_sql)
    elif re.search(r"\b" + CURRENCY + r"\b", question, re.I):
        decision = repair_amount(question, historical_schema, tables, sql, run_sql)
    else:
        decision = {"reason": "no_supported_evidence_type"}
    return {"witness": witness, **decision}


def archive_identity(root: Path) -> tuple[dict, str, dict[str, str]]:
    freeze_path = root / "freeze.json"
    freeze = common.read_json(freeze_path)
    if freeze["settings"]["sqlite"] != sqlite3.sqlite_version:
        raise ValueError(f"SQLite does not match the freeze for {root}")
    inputs = {f"triplets/{model}/{task['id']}--{task['condition']}.json"
              for model in freeze["models"] for task in freeze["tasks"]}
    if inputs != {str(path.relative_to(root)) for path in (root / "triplets").rglob("*.json")}:
        raise ValueError(f"Triplets differ from the frozen cohort for {root}")
    for key in {task["db_key"] for task in freeze["tasks"]}:
        if common.digest(root / "db" / f"{key}.sqlite") != freeze["databases"][key]["live_sha256"]:
            raise ValueError(f"Current database changed for {root / 'db' / key}")
    return freeze, common.digest(freeze_path), {filename: common.digest(root / filename) for filename in sorted(inputs)}


def run(args) -> None:
    roots = {"amount": args.amount, "code": args.code}
    archives = {name: archive_identity(root) for name, root in roots.items()}
    args.out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(SOURCE, args.out / SOURCE.name)
    shutil.copyfile(common.SOURCE, args.out / common.SOURCE.name)
    manifest = {
        "source_sha256": {path.name: common.digest(path) for path in (SOURCE, common.SOURCE)},
        "sqlite": sqlite3.sqlite_version, "sqlglot": sqlglot.__version__,
        "inputs": {name: {"root": str(roots[name].resolve()), "freeze_sha256": identity,
                          "triplets": digests}
                   for name, (_, identity, digests) in archives.items()},
    }
    common.write_json(args.out / "freeze.json", manifest)
    predictions = []
    for study, (freeze, identity, hashes) in archives.items():
        root = roots[study]
        tasks = {(task["id"], task["condition"]): task for task in freeze["tasks"]}
        for filename in hashes:
            previous = common.read_json(root / filename)
            if previous["freeze_sha256"] != identity:
                raise ValueError(f"Triplet freeze mismatch in {filename}")
            task = tasks[previous["id"], previous["condition"]]
            guard = previous["arms"]["guard"]
            database = freeze["databases"][task["db_key"]]
            receipts = [{"sql": event["content"], "observation": event["observation"]}
                        for event in guard["trace"] if "observation" in event and event.get("action") == "QUERY"]
            with closing(common.open_readonly(root / "db" / f"{task['db_key']}.sqlite")) as conn:
                conn.execute("PRAGMA query_only=ON")
                conn.set_authorizer(common.read_only_action)
                tool = QueryTool(conn, freeze["settings"]["sql_cap"], guard["environment_queries"],
                                 database["metadata_cache"] + receipts)
                decision = repair(task["question"], database["historical_schema"], database["metadata_cache"],
                                  guard["submitted"], receipts, tool)
            predictions.append({
                "study": study, "id": task["id"], "model": previous["model"], "condition": task["condition"],
                "database": task["database"], "source_triplet": filename, "source_triplet_sha256": hashes[filename],
                "guard_answer": guard["submitted"], "answer": decision.get("replacement") or guard["submitted"],
                "actor_calls": guard["actor_calls"], "actor_tokens": guard["tokens"],
                "extra_sql": tool.used - guard["environment_queries"], "total_sql": tool.used,
                "events": tool.events, **decision,
            })
    common.write_json(args.out / "predictions.json", predictions)
    print(f"Saved {len(predictions)} unscored predictions to {args.out}")


def summarize(rows: list[dict], cluster_test: bool = False) -> dict:
    trials = len(rows)
    report = {"n": trials, "reasons": dict(Counter(row["reason"] for row in rows)),
              "probed": sum(any(event["purpose"] != "repaired_sql" for event in row["events"]) for row in rows),
              "rewrite_attempts": sum(row.get("rewrite_attempted", False) for row in rows),
              "detected_wrong": sum(row.get("rewrite_attempted", False) and not row["correct"]["guard"] for row in rows),
              "detected_correct": sum(row.get("rewrite_attempted", False) and row["correct"]["guard"] for row in rows),
              "changed_scalar": sum(numeric(row["answer"]) != numeric(row["guard_answer"]) for row in rows),
              "extra_sql": sum(row["extra_sql"] for row in rows), "total_sql": sum(row["total_sql"] for row in rows),
              "actor_calls": sum(row["actor_calls"] for row in rows),
              "actor_tokens": sum(row["actor_tokens"]["total_tokens"] for row in rows),
              "query_requests": dict(Counter(f"{e['purpose']}:{e['status']}" for row in rows for e in row["events"])),
              "accuracy_count": {arm: sum(row["correct"][arm] for row in rows) for arm in (*ARMS, "metadata")},
              "vs": {}}
    for arm in ARMS:
        wins = sum(row["correct"]["metadata"] and not row["correct"][arm] for row in rows)
        losses = sum(row["correct"][arm] and not row["correct"]["metadata"] for row in rows)
        comparison = {"wins": wins, "losses": losses, "ties": trials - wins - losses,
                      "accuracy_delta_pp": 100 * (wins - losses) / trials}
        if cluster_test:
            by_database = defaultdict(int)
            for row in rows:
                by_database[row["database"]] += int(row["correct"]["metadata"]) - int(row["correct"][arm])
            deltas = list(by_database.values())
            magnitude = abs(sum(deltas))
            comparison["database_signflip_p"] = sum(
                abs(sum(a * b for a, b in zip(deltas, signs))) >= magnitude
                for signs in product((-1, 1), repeat=len(deltas))
            ) / (2 ** len(deltas))
        report["vs"][arm] = comparison
    return report


def score(args) -> None:
    manifest = common.read_json(args.out / "freeze.json")
    predictions_path = args.out / "predictions.json"
    predictions = common.read_json(predictions_path)
    targets = {}
    for study, info in manifest["inputs"].items():
        root = Path(info["root"])
        freeze = common.read_json(root / "freeze.json")
        labels = root / "gold-local.json"
        if (common.digest(root / "freeze.json") != info["freeze_sha256"]
                or common.digest(labels) != freeze["artifacts"][labels.name]):
            raise ValueError(f"Frozen labels changed for {root}")
        targets[study] = common.read_json(labels)
    seen = set()
    for row in predictions:
        study, filename = row["study"], row["source_triplet"]
        key = study, filename
        if key in seen:
            raise ValueError(f"Duplicate scored row {key}")
        seen.add(key)
        info = manifest["inputs"][study]
        path = Path(info["root"]) / filename
        if row["source_triplet_sha256"] != info["triplets"][filename] or common.digest(path) != info["triplets"][filename]:
            raise ValueError(f"Scored triplet changed for {filename}")
        previous = common.read_json(path)
        if (row["id"], row["condition"], row["model"], row["database"], row["guard_answer"]) != (
            previous["id"], previous["condition"], previous["model"], previous["database"], previous["arms"]["guard"]["submitted"]
        ):
            raise ValueError(f"Prediction does not match triplet {filename}")
        gold = targets[study][row["id"]]
        row["correct"] = {arm: common.terminal_match(previous["arms"][arm]["submitted"], gold) for arm in ARMS}
        row["correct"]["metadata"] = common.terminal_match(row["answer"], gold)
    if seen != {(study, filename) for study, info in manifest["inputs"].items() for filename in info["triplets"]}:
        raise ValueError("Predictions do not cover the frozen cohort")
    groups = defaultdict(list)
    for row in predictions:
        groups[row["study"], row["condition"]].append(row)
    report = {"predictions_sha256": common.digest(predictions_path), "n": len(predictions), "groups": {}}
    for (study, condition), rows in groups.items():
        results = summarize(rows, cluster_test=True)
        for dimension in ("model", "database"):
            results[f"by_{dimension}"] = {key: summarize([row for row in rows if row[dimension] == key])
                                         for key in sorted({row[dimension] for row in rows})}
        report["groups"][f"{study}/{condition}"] = results
        print(study, condition, results["n"], results["accuracy_count"],
              "extra SQL", results["extra_sql"], "attempts", results["rewrite_attempts"])
    common.write_json(args.out / "scored.json", predictions)
    common.write_json(args.out / "summary.json", report)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    online = commands.add_parser("run", help="Freeze and run the metadata rules without reading labels")
    online.add_argument("--amount", required=True, type=Path)
    online.add_argument("--code", required=True, type=Path)
    online.add_argument("--out", required=True, type=Path)
    online.set_defaults(command=run)
    grade = commands.add_parser("score", help="Score frozen predictions against the original labels")
    grade.add_argument("--out", required=True, type=Path)
    grade.set_defaults(command=score)
    args = parser.parse_args()
    args.command(args)


if __name__ == "__main__":
    main()
