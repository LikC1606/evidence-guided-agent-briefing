"""Finite, authored SQLite interface probe; no task efficacy or novelty estimate."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path


def make_db(reference: str | None, same_decision: bool) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("CREATE TABLE products(id TEXT PRIMARY KEY, sku TEXT UNIQUE, eligible INTEGER)")
    db.executemany(
        "INSERT INTO products VALUES(?,?,?)",
        [("A", "B", 1), ("B", "A", 1 if same_decision else 0)],
    )
    relation = f", FOREIGN KEY(item_ref) REFERENCES products({reference})" if reference else ""
    db.execute("CREATE TABLE events(item_ref TEXT" + relation + ")")
    db.execute("INSERT INTO events VALUES('A')")
    db.execute("CREATE TABLE unrelated_audit(actor_ref TEXT)")
    return db


def candidates_from_public_schema(db: sqlite3.Connection) -> list[str]:
    """Candidates are possibilities, never asserted bindings. No gold mapping."""
    columns = {r[1]: r[2] for r in db.execute("PRAGMA table_info(products)")}
    unique = set()
    for row in db.execute("PRAGMA index_list(products)"):
        if row[2]:
            fields = list(db.execute(f'PRAGMA index_info("{row[1]}")'))
            if len(fields) == 1:
                unique.add(fields[0][2])
    return sorted(k for k in unique if columns[k] == "TEXT")


def decision_under(db: sqlite3.Connection, key: str) -> list[int]:
    # key comes only from SQLite's unique index metadata above.
    return [r[0] for r in db.execute(
        f'SELECT p.eligible FROM events AS e JOIN products AS p ON e.item_ref=p."{key}"'
    )]


def run_case(name: str, reference: str | None, same: bool, closed_contract: bool) -> dict:
    db = make_db(reference, same)
    keys = candidates_from_public_schema(db)
    decisions = {k: decision_under(db, k) for k in keys}
    # Without a public exhaustive candidate contract, an unlinked/unknown world
    # remains possible even when all coincidental equality joins match.
    signatures = {json.dumps(v) for v in decisions.values()}
    if not closed_contract:
        signatures.add("unknown_relation")
    issued = []
    binding = None
    if len(signatures) > 1:
        sql = "PRAGMA foreign_key_list(events)"
        issued.append(sql)
        rows = [list(r) for r in db.execute(sql)]
        matches = [r for r in rows if r[2] == "products" and r[3] == "item_ref" and r[4] in keys]
        if len(matches) == 1:
            binding = matches[0][4]
        status = "verified_relation" if binding else "unknown_relation"
        decision = decisions[binding] if binding else None
    else:
        rows = []
        status = "decision_invariant_under_public_closed_candidates"
        decision = next(iter(decisions.values()))
    # Execute the strongest simple control on the same authored database. It
    # uses the same public decision-invariance rule; this is intentionally an
    # ordinary lazy key checker, not an independently novel selector.
    lazy_queries = []
    if closed_contract and len({json.dumps(v) for v in decisions.values()}) == 1:
        lazy_decision = next(iter(decisions.values()))
    else:
        lazy_queries.append("PRAGMA foreign_key_list(events)")
        lazy_rows = list(db.execute(lazy_queries[-1]))
        lazy_keys = [r[4] for r in lazy_rows if r[2] == "products" and r[3] == "item_ref" and r[4] in keys]
        lazy_decision = decisions[lazy_keys[0]] if len(lazy_keys) == 1 else None
    all_queries = ["PRAGMA foreign_key_list(events)", "PRAGMA foreign_key_list(unrelated_audit)"]
    all_receipts = [list(db.execute(sql)) for sql in all_queries]
    result = {
        "name": name,
        "authored_fixture": True,
        "public_closed_candidate_contract": closed_contract,
        "public_schema_candidates": keys,
        "candidate_decisions": decisions,
        "all_local_leaf_rows_true": True,
        "all_candidate_equality_joins_compile_and_match": all(len(v) == 1 for v in decisions.values()),
        "coincidental_value_overlap_is_not_relation_proof": True,
        "issued_verification_queries": issued,
        "verification_receipt": rows,
        "status": status,
        "decision": decision,
        "verification_query_cost": len(issued),
        "simple_lazy_explicit_key_baseline_queries": lazy_queries,
        "simple_lazy_explicit_key_baseline_decision": lazy_decision,
        "simple_lazy_baseline_same_result": lazy_decision == decision,
        "check_every_relation_queries": all_queries,
        "check_every_relation_receipts": all_receipts,
        "verification_queries_avoided_against_check_all": len(all_queries) - len(issued),
        "shared_candidate_evaluation_selects": len(keys),
        "cost_scope": "verification PRAGMAs only; public schema reads and two candidate SELECTs are shared setup, not free deployment work",
    }
    db.close()
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = [
        run_case("declared_id_relation", "id", False, False),
        run_case("declared_sku_relation", "sku", False, False),
        run_case("coincidental_values_without_relation", None, False, False),
        run_case("same_decision_but_open_relation_space", None, True, False),
        run_case("same_decision_with_authored_closed_contract", None, True, True),
    ]
    assert cases[0]["decision"] == [1]
    assert cases[1]["decision"] == [0]
    assert cases[2]["decision"] is None and cases[3]["decision"] is None
    assert cases[4]["decision"] == [1] and cases[4]["verification_query_cost"] == 0
    result = {
        "scope": "five authored in-memory SQLite interface cases; no natural task continuation",
        "candidate_generation": "single-column unique TEXT keys from public schema; no gold binding",
        "source_of_relation_evidence": "actual PRAGMA foreign_key_list receipt, not string similarity",
        "cases": cases,
        "conclusion": "Consumer-scoped verification runs; ordinary lazy key verification ties every case.",
        "new_model_calls": 0,
        "natural_task_gain_measured": False,
    }
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
