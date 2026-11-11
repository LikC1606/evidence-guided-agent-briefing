"""Compile four exposed SQL statements against their public schema in memory.

No database data, evaluator, model, or natural query execution is used.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3


def quote_identifier(name):
    return '"' + name.replace('"', '""') + '"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    evidence = json.loads(args.inputs.read_text())["q36"]
    schemas = evidence["retained_public_schemas"]
    statements = {item["receipt_index_0based"]: item["action"]["content"]
                  for item in evidence["query_receipts"]}
    connection = sqlite3.connect(":memory:")
    try:
        for table, schema in schemas.items():
            columns = ", ".join(quote_identifier(column["name"]) + " " + column["type"]
                                for column in schema["columns"])
            connection.execute("CREATE TABLE " + quote_identifier(table) + " (" + columns + ")")
        cases = []
        for index in (3, 4, 10, 11):
            sql = statements[index]
            assert sql.lstrip().upper().startswith("SELECT ")
            plan = connection.execute("EXPLAIN QUERY PLAN " + sql).fetchall()
            qualified = re.sub(r"SELECT item_id FROM items_g1", "SELECT items_g1.item_id FROM items_g1", sql)
            assert qualified != sql
            try:
                connection.execute("EXPLAIN QUERY PLAN " + qualified).fetchall()
                error = None
            except sqlite3.OperationalError as exc:
                error = str(exc)
            cases.append({"receipt_index_0based": index, "original_sql": sql,
                          "correlated_subquery": any("CORRELATED" in row[3] for row in plan),
                          "qualified_inner_error": error})
    finally:
        connection.close()
    result = {"scope": "Source-derived schema, zero rows, compilation only; no task performance.",
              "input_sha256": hashlib.sha256(args.inputs.read_bytes()).hexdigest(),
              "sqlite_version": sqlite3.sqlite_version, "cases": cases,
              "correlated_cases": sum(case["correlated_subquery"] for case in cases),
              "qualified_missing_column_cases": sum(case["qualified_inner_error"] ==
                  "no such column: items_g1.item_id" for case in cases),
              "new_model_calls": 0, "production_database_calls": 0,
              "limits": ["Implicit correlation already exists before the first timeout.",
                         "The original statement is not a correct-query reference.",
                         "Adding positive LIMIT inside this correlated constant projection is not shown to change its meaning."]}
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
