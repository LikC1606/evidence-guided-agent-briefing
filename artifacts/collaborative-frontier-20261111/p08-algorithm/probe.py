"""Finite evidence-strength compiler and probe repair, not a general SQL verifier."""

import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import sqlite3

IDENT = r"[A-Za-z_][A-Za-z_0-9]*"


def projection(sql):
    """Recognize a deliberately small SELECT subset; unknown syntax is unsupported."""
    sql = sql.strip().rstrip(";")
    if ";" in sql:
        return None
    match = re.fullmatch(
        rf"SELECT\s+(.+?)\s+FROM\s+({IDENT})(?:\s+WHERE\s+(.+?))?(?:\s+LIMIT\s+(\d+))?",
        sql, re.I | re.S,
    )
    if not match or re.search(r"\b(JOIN|GROUP|UNION|HAVING|SELECT|WITH)\b", match[1] + (match[3] or ""), re.I):
        return None
    columns = []
    for field in match[1].split(","):
        part = re.fullmatch(rf"\s*({IDENT})(?:\s+AS\s+({IDENT}))?\s*", field, re.I)
        if not part:
            return None
        columns.append({"column": part[1], "output": part[2] or part[1]})
    return {"table": match[2], "columns": columns, "where": match[3], "limit": match[4]}


def simple_conjuncts(where):
    if not where:
        return set()
    # Exact shared atoms are a sufficient subset certificate, not full implication.
    # Split only outside SQL string literals so a literal containing AND is stable.
    parts = re.split(r"\s+AND\s+(?=(?:[^']*'[^']*')*[^']*$)", where, flags=re.I)
    atoms = set()
    for part in parts:
        match = re.fullmatch(rf"\s*({IDENT})\s*(=|<>|>=|<=|>|<)\s*('(?:[^']|'')*'|-?\d+(?:\.\d+)?)\s*", part)
        if not match:
            return None
        atoms.add((match[1].lower(), match[2], match[3]))
    return atoms


def scope_certificate(actual_where, requested_where):
    if not requested_where:
        return True
    actual, requested = simple_conjuncts(actual_where), simple_conjuncts(requested_where)
    return actual is not None and requested is not None and requested <= actual


def compile_questions(advice, sql):
    p = projection(sql)
    if p is None:
        return {"status": "unsupported", "reason": "not a supported single-table projection", "questions": []}
    names = {x["column"].lower(): x["column"] for x in p["columns"]}
    text = advice.lower()
    questions = []
    if {"prc", "prc_usd"} <= names.keys() and re.search(r"price|scale|null|version differences", text):
        columns = [names["prc"], names["prc_usd"]]
        for kind in ("exists_joint_nonnull", "exists_unequal_pair"):
            questions.append({"kind": kind, "quantifier": "exists", "columns": columns,
                              "origin": "generated diagnostic subquestion, not an asserted meaning of the task"})
        if "scale" in text:
            questions.append({"kind": "scale_summary", "quantifier": "table_summary", "columns": columns,
                              "text_basis": "scale", "intended_semantic_scope": "ambiguous",
                              "note": "Measure full declared SQL domain; do not assert a currency or ratio invariant."})
        if re.search(r"null\s+coverage", text):
            questions.append({"kind": "null_summary", "quantifier": "table_summary", "columns": columns,
                              "text_basis": "NULL coverage", "intended_semantic_scope": "ambiguous"})
    if "category distribution" in text and "main_cat" in names:
        questions.append({"kind": "category_summary", "quantifier": "table_summary", "columns": [names["main_cat"]],
                          "text_basis": "category distribution", "intended_semantic_scope": "ambiguous",
                          "note": "Counts only; no inferred dataset identity or representative-sampling guarantee."})
    return {"status": "compiled" if questions else "unsupported", "table": p["table"],
            "domain": p["where"], "questions": questions,
            "unsupported_promotions": (["representative sample not established by LIMIT"] if "representative" in text else [])}


def table_rows(observation):
    lines = observation.splitlines()
    if "(no results)" in observation:
        return [], []
    for i, line in enumerate(lines[:-1]):
        if "|" in line and re.fullmatch(r"[-+\s]+", lines[i + 1]) and "-" in lines[i + 1]:
            columns = [x.strip() for x in line.split("|")]
            rows = []
            for row in lines[i + 2:]:
                if not row.strip():
                    continue
                values = [x.strip() for x in row.split("|")]
                if len(values) != len(columns):
                    return [], []
                rows.append(dict(zip(columns, values)))
            return columns, rows
    return [], []


def numeric(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (InvalidOperation, TypeError):
        return None


def update(compiled, actual_sql, observation, evidence_id):
    actual = projection(actual_sql)
    _, rows = table_rows(observation)
    output = []
    for q in compiled["questions"]:
        record = {**q, "status": "open", "evidence_id": evidence_id, "witness": None}
        if not actual or actual["table"].lower() != compiled["table"].lower():
            record["reason"] = "unsupported query or different relation origin"
            output.append(record)
            continue
        if not scope_certificate(actual["where"], compiled.get("domain")):
            record["reason"] = "actual domain not proved a subset of requested domain"
            output.append(record)
            continue
        outputs = {c["column"].lower(): c["output"] for c in actual["columns"]}
        if q["kind"] in {"exists_joint_nonnull", "exists_unequal_pair"}:
            c1, c2 = [outputs.get(c.lower()) for c in q["columns"]]
            for row in rows:
                v1, v2 = numeric(row.get(c1)), numeric(row.get(c2))
                if v1 is not None and v2 is not None and (q["kind"] == "exists_joint_nonnull" or v1 != v2):
                    record.update(status="witnessed_true", witness={c1: row[c1], c2: row[c2]})
                    break
            record["reason"] = "positive numeric witness survives filtering" if record["witness"] else "no witness; bounded/filtered absence does not close existence"
        else:
            record["reason"] = "projection rows do not certify full-domain summary"
        output.append(record)
    return output


def residual(compiled, states):
    open_kinds = {s["kind"] for s in states if s["status"] == "open"}
    table = compiled.get("table")
    if not table:
        return None
    domain = compiled.get("domain")
    where = " WHERE " + domain if domain else ""
    if open_kinds & {"scale_summary", "null_summary"}:
        c1, c2 = next(q["columns"] for q in compiled["questions"] if len(q["columns"]) == 2)
        return (f"SELECT COUNT(*) AS n_rows, "
                f"SUM({c1} IS NOT NULL AND {c2} IS NOT NULL) AS n_pairs, "
                f"SUM({c1} IS NULL) AS n_null_left, SUM({c2} IS NULL) AS n_null_right, "
                f"SUM({c1} IS NOT NULL AND {c2} = 0) AS n_zero_denominator, "
                f"MIN(CAST({c1} AS REAL) / NULLIF({c2}, 0)) AS min_ratio, "
                f"MAX(CAST({c1} AS REAL) / NULLIF({c2}, 0)) AS max_ratio FROM {table}{where};")
    if "category_summary" in open_kinds:
        c = next(q["columns"][0] for q in compiled["questions"] if q["kind"] == "category_summary")
        return f"SELECT {c}, COUNT(*) AS n FROM {table}{where} GROUP BY {c};"
    if open_kinds & {"exists_joint_nonnull", "exists_unequal_pair"}:
        c1, c2 = next(q["columns"] for q in compiled["questions"] if len(q["columns"]) == 2)
        predicate = f"{c1} IS NOT NULL AND {c2} IS NOT NULL"
        if "exists_unequal_pair" in open_kinds:
            predicate += f" AND {c1} <> {c2}"
        if domain:
            predicate = f"({domain}) AND ({predicate})"
        return f"SELECT {c1}, {c2} FROM {table} WHERE {predicate} LIMIT 1;"
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    advice = data["messages"][0]
    proposed = re.search(r"Suggested query:\s*(SELECT.+?;)", advice).group(1)
    compiled = compile_questions(advice, proposed)
    natural = []
    for receipt in data["receipts"]:
        states = update(compiled, receipt["action"]["content"], receipt["observation"], receipt["evidence_id"])
        natural.append({"evidence_id": receipt["evidence_id"], "states": states,
                        "optional_diagnostic_probe": residual(compiled, states),
                        "selection_status": "not selected without a consumer requiring this strength",
                        "probe_executed": False})
    # Authored execution fixture checks that the compiled aggregate, unlike a sample,
    # reveals a held-out nonconstant ratio. This is not the original database.
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE items_g2 (ttl TEXT, main_cat TEXT, prc REAL, prc_usd REAL)")
    connection.executemany("INSERT INTO items_g2 VALUES (?, ?, ?, ?)",
                           [("a", "cat", 100, 1), ("b", "cat", 200, 2), ("c", "cat", 300, 1), ("d", "cat", None, None)])
    sql = residual(compiled, natural[-1]["states"])
    cursor = connection.execute(sql)
    values = dict(zip([c[0] for c in cursor.description], cursor.fetchone()))
    assert values["n_rows"] == 4 and values["n_pairs"] == 3
    assert values["min_ratio"] == 100 and values["max_ratio"] == 300
    connection.close()
    # Controls share the same extracted questions. A conventional witness/cache
    # backend makes precisely the same decisions for the supported fragment.
    controls = {"same_compiler_semantic_cache": "identical states and residual by the same logical rules; no backend novelty",
                "plan_level_all_or_none": "no whole plan complete; does not reuse the two witnessed subquestions",
                "original_sql_replay": "remains a bounded sample; cannot certify full-domain summary",
                "fixed_quantifier_scope_rules": "matches this finite compiler; no measured advantage"}
    assert projection("SELECT p.prc FROM products p JOIN reviews r ON p.id=r.id") is None
    assert projection("SELECT AVG(prc) FROM items_g2 LIMIT 10") is None
    # Domain mismatch is an in-scope counterexample, not an extra application layer.
    scoped = compile_questions("Check price differences", "SELECT prc, prc_usd FROM items_g2 WHERE main_cat = 'Office Products' LIMIT 10")
    observed = "prc | prc_usd\n----+--------\n100 | 1"
    wrong_domain = update(scoped, "SELECT prc, prc_usd FROM items_g2 WHERE main_cat = 'All Electronics' LIMIT 10", observed, "authored:wrong-domain")
    narrower_domain = update(scoped, "SELECT prc, prc_usd FROM items_g2 WHERE main_cat = 'Office Products' AND prc > 50 LIMIT 10", observed, "authored:narrower-domain")
    assert all(s["status"] == "open" for s in wrong_domain)
    assert all(s["status"] == "witnessed_true" for s in narrower_domain)
    case_mismatch = update(scoped, "SELECT prc, prc_usd FROM items_g2 WHERE main_cat = 'office products' LIMIT 10", observed, "authored:case-mismatch")
    assert all(s["status"] == "open" for s in case_mismatch)
    result = {"scope": "Natural q18 receipts + one authored SQLite execution fixture; no actor continuation or task gain.",
              "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
              "compiler_scope": "finite keywords and single-table identifier projections; generated diagnostics, not general NL understanding",
              "compiled": compiled, "natural_receipt_replay": natural,
              "authored_execution_fixture": {"sql": sql, "values": values, "not_original_database": True},
              "authored_scope_checks": {"cross_category_same_table": wrong_domain, "healthy_narrower_domain": narrower_domain,
                                        "case_sensitive_literal_mismatch": case_mismatch},
              "controls": controls, "new_model_calls": 0, "production_sql_calls": 0,
              "authored_sqlite_selects": 1, "unsupported_queries_return_unknown": True}
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"natural_receipts": len(natural), "compiled_questions": len(compiled["questions"]),
                      "positive_witness_counts": [sum(s["status"] == "witnessed_true" for s in x["states"]) for x in natural],
                      "authored_aggregate_executed": True}))


if __name__ == "__main__":
    main()
