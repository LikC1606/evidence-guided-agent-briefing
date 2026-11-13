#!/usr/bin/env python3
"""Unit and regression tests for Bidirectional Epistemic Coverage Contracts (ECC)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest

from egab import EpistemicCoverageContract, PreAnswerDecision, PreQueryDecision


ROOT = Path(__file__).resolve().parents[1]


def run_egab(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "egab.py"), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_supported_versions_and_sdk_exports() -> None:
    with pytest.raises(ValueError, match="Unsupported ECC version"):
        EpistemicCoverageContract(version="v99")

    ecc = EpistemicCoverageContract(version="v2.1")
    ecc.start_episode("How many orders exist?")
    q_dec = ecc.check_pre_query("SELECT COUNT(*) FROM orders")
    assert isinstance(q_dec, PreQueryDecision)
    assert not q_dec.intercepted

    a_dec = ecc.check_pre_answer("42")
    assert isinstance(a_dec, PreAnswerDecision)
    assert not a_dec.accepted
    assert a_dec.codes == ["C1_NO_DATA_RECEIPT"]


def test_forward_pre_query_gate_and_compound_sql_exemption() -> None:
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc.start_episode("Count customers who placed orders.")

    catalog_sql = "SELECT name FROM sqlite_master WHERE type='table'"
    ecc.observe_query(
        catalog_sql,
        "Query result (1/15):\nname\n---------\ncustomers\norders\n",
    )

    # F1: Exact duplicate SQL is intercepted with cached receipt.
    f1 = ecc.check_pre_query("  select name from sqlite_master where type='table' ; ")
    assert f1.intercepted
    assert f1.code == "F1_SUBSUMED_DUPLICATE_QUERY"
    assert "customers" in (f1.feedback or "")

    # F2a: Redundant sqlite_master filter after complete catalog certification.
    f2a = ecc.check_pre_query("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%cust%'")
    assert f2a.intercepted
    assert f2a.code == "F2a_SUBSUMED_CATALOG_FILTER"

    # F2b: Contradicted nonexistent table against complete catalog.
    f2b = ecc.check_pre_query("SELECT * FROM invoices LIMIT 5")
    assert f2b.intercepted
    assert f2b.code == "F2b_CONTRADICTED_MISSING_TABLE"

    # F3: Contradicted nonexistent column on PRAGMA-certified table.
    ecc.observe_query(
        "PRAGMA table_info(customers)",
        "Query result (2/15):\ncid | name    | type\n----+---------+-----\n"
        "0   | cust_id | INT\n1   | name    | TEXT\n",
    )
    ecc.observe_query(
        "PRAGMA table_info(orders)",
        "Query result (3/15):\ncid | name     | type\n----+----------+-----\n"
        "0   | order_id | INT\n1   | cust_id  | INT\n",
    )
    f3 = ecc.check_pre_query("SELECT c.email FROM customers AS c")
    assert f3.intercepted
    assert f3.code == "F3_CONTRADICTED_MISSING_COLUMN"

    # Regression: compound UNION / EXCEPT / INTERSECT queries reuse aliases per branch
    # (here branch 1 accesses `t1.name` on `customers` while branch 2 rebinds `t1` to `orders`,
    # which has no `name` column) and must NOT be falsely flagged by F3.
    compound_sql = (
        "SELECT t1.cust_id FROM customers AS t1 WHERE t1.name != '' "
        "INTERSECT "
        "SELECT t1.cust_id FROM orders AS t1 WHERE t1.order_id > 0"
    )
    compound_dec = ecc.check_pre_query(compound_sql)
    assert not compound_dec.intercepted

    # v1 disables pre-query gate.
    ecc_v1 = EpistemicCoverageContract(version="v1")
    ecc_v1.start_episode("Count customers.")
    ecc_v1.observe_query(catalog_sql, "Query result (1/15):\nname\n---------\ncustomers\n")
    assert not ecc_v1.check_pre_query(catalog_sql).intercepted


def test_backward_c1_c2_c3_and_c4_clauses() -> None:
    # C2: Row-capped sample extrapolated to population question.
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc.start_episode("How many active users are in the database?")
    ecc.observe_query(
        "SELECT user_id FROM users LIMIT 5",
        "Query result (1/15):\nuser_id\n-------\n1\n2\n3\n4\n5\n",
    )
    dec_c2 = ecc.check_pre_answer("5")
    assert not dec_c2.accepted
    assert "C2_SAMPLE_TO_POPULATION" in dec_c2.codes

    # C1 unwitnessed value.
    dec_unwitnessed = ecc.check_pre_answer("999")
    assert not dec_unwitnessed.accepted
    assert dec_unwitnessed.codes == ["C1_UNWITNESSED_OR_CROSS_PARTITION_VALUE"]

    # C3: Zero count on unanchored filter value.
    ecc_zero = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc_zero.start_episode("How many products are in category Electronics?")
    ecc_zero.observe_query(
        "SELECT COUNT(*) AS cnt FROM products WHERE category = 'Electrnics_typo'",
        "Query result (1/15):\ncnt\n---\n0\n",
    )
    dec_c3 = ecc_zero.check_pre_answer("0")
    assert not dec_c3.accepted
    assert "C3_UNANCHORED_ZERO" in dec_c3.codes

    # C4a: Outer-scope column capture in correlated/IN subquery.
    ecc_c4a = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc_c4a.start_episode("How many products match the review filter?")
    ecc_c4a.observe_query(
        "PRAGMA table_info(products)",
        "Query result (1/15):\ncid | name       | type\n----+------------+-----\n0   | product_id | TEXT\n1   | brand_code | TEXT\n",
    )
    ecc_c4a.observe_query(
        "PRAGMA table_info(reviews)",
        "Query result (2/15):\ncid | name       | type\n----+------------+-----\n0   | product_id | TEXT\n1   | rating     | INT\n",
    )
    ecc_c4a.observe_query(
        "SELECT COUNT(*) AS cnt FROM products WHERE product_id IN (SELECT product_id FROM reviews WHERE brand_code = 'ACME')",
        "Query result (3/15):\ncnt\n---\n12\n",
    )
    dec_c4a = ecc_c4a.check_pre_answer("12")
    assert not dec_c4a.accepted
    assert "C4a_OUTER_SCOPE_CAPTURE" in dec_c4a.codes

    # C4b & C4c: Tautological ratio and date upper-bound truncation.
    ecc_c4bc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc_c4bc.start_episode("What share of reviews up to 2024-12-31 have rating >= 4?")
    ecc_c4bc.observe_query(
        "SELECT AVG(CASE WHEN rating >= 4 THEN 1.0 ELSE 0.0 END) AS r FROM reviews "
        "WHERE rating >= 4 AND datetime(created_at) <= '2024-12-31'",
        "Query result (1/15):\nr\n---\n1.0\n",
    )
    dec_c4bc = ecc_c4bc.check_pre_answer("1.0")
    assert not dec_c4bc.accepted
    assert "C4b_TAUTOLOGICAL_RATIO" in dec_c4bc.codes
    assert "C4c_DATE_UPPER_BOUND_TRUNCATION" in dec_c4bc.codes


def test_backward_c3b_unit_sibling_and_c5_partition_clauses() -> None:
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc.start_episode("What is the average price in dollars ($) of electronics products?")

    # Querying price without PRAGMA table_info triggers C3b_UNCERTIFIED_SCHEMA + C3b_UNANCHORED_UNIT_SCALE + C5c.
    ecc.observe_query(
        "SELECT ROUND(AVG(prc), 2) AS avg_p FROM items_g2",
        "Query result (1/15):\navg_p\n-------\n3199.00\n",
    )
    d1 = ecc.check_pre_answer("3199.00")
    assert not d1.accepted
    assert "C3b_UNCERTIFIED_SCHEMA_FOR_UNIT_COLUMN" in d1.codes
    assert "C3b_UNANCHORED_UNIT_SCALE" in d1.codes
    assert "C5c_UNCERTIFIED_TABLE_ROLE" in d1.codes

    # Certify schema via PRAGMA: reveals sibling `prc_usd`, triggering C3b_UNINSPECTED_SIBLING_COLUMN.
    ecc.observe_query(
        "PRAGMA table_info(items_g2)",
        "Query result (2/15):\ncid | name    | type\n----+---------+--------\n"
        "0   | item_id | TEXT\n1   | main_cat| TEXT\n2   | prc     | INT\n3   | prc_usd | REAL\n",
    )
    d2 = ecc.check_pre_answer("3199.00")
    assert not d2.accepted
    assert "C3b_UNINSPECTED_SIBLING_COLUMN" in d2.codes

    # Sample side-by-side: certifies electronics partition AND exposes 100x cent-vs-dollar mismatch.
    ecc.observe_query(
        "SELECT main_cat, prc, prc_usd FROM items_g2 LIMIT 5",
        "Query result (3/15):\nmain_cat        | prc  | prc_usd\n----------------+------+--------\n"
        "All Electronics | 2499 | 24.99\nComputers       | 5999 | 59.99\n"
        "Camera & Photo  | 1999 | 19.99\nAll Electronics | 1499 | 14.99\nComputers       | 3999 | 39.99\n",
    )
    d3 = ecc.check_pre_answer("3199.00")
    assert not d3.accepted
    assert d3.codes == ["C3b_UNIT_SCALE_MISMATCH"]

    # Over-filtering `main_cat = 'All Electronics'` triggers C5d_REDUNDANT_SUBCATEGORY_OVERFILTER.
    ecc.observe_query(
        "SELECT ROUND(AVG(prc_usd), 2) AS avg_sub FROM items_g2 WHERE main_cat = 'All Electronics'",
        "Query result (4/15):\navg_sub\n-------\n19.99\n",
    )
    d4 = ecc.check_pre_answer("19.99")
    assert not d4.accepted
    assert "C5d_REDUNDANT_SUBCATEGORY_OVERFILTER" in d4.codes

    # Querying certified dollar column across whole certified electronics partition passes cleanly.
    ecc.observe_query(
        "SELECT ROUND(AVG(prc_usd), 2) AS avg_usd FROM items_g2",
        "Query result (5/15):\navg_usd\n-------\n31.99\n",
    )
    d5 = ecc.check_pre_answer("31.99")
    assert d5.accepted
    assert d5.codes == []


def test_backward_c4e_universal_exclusion_anti_join_clause() -> None:
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=False)
    ecc.start_episode("Find materials that cannot be found in any flawed shipment.")
    ecc.observe_query(
        "PRAGMA table_info(shipments)",
        "Query result (1/15):\ncid | name     | type\n----+----------+-----\n0   | material | TEXT\n1   | status   | TEXT\n",
    )
    ecc.observe_query(
        "SELECT DISTINCT material FROM shipments WHERE status != 'flawed'",
        "Query result (2/15):\nmaterial\n--------\nPapers\nScissors\n",
    )
    bad = ecc.check_pre_answer("Papers")
    assert not bad.accepted
    assert bad.codes == ["C4e_EXISTENTIAL_NEGATION_FALLACY"]

    ecc.observe_query(
        "SELECT DISTINCT material FROM shipments EXCEPT SELECT material FROM shipments WHERE status = 'flawed'",
        "Query result (3/15):\nmaterial\n--------\nScissors\n",
    )
    good = ecc.check_pre_answer("Scissors")
    assert good.accepted


def test_stage_certificate_carry_and_migration_invalidation() -> None:
    ecc = EpistemicCoverageContract(version="v2.1", carry_stage_certificates=True)
    ecc.start_episode("Q1: Count tables.", stage_id="stage-1")
    ecc.observe_query(
        "SELECT name FROM sqlite_master WHERE type='table'",
        "Query result (1/15):\nname\n--------\nitems_g1\nitems_g2\n",
    )
    assert ecc.snapshot()["catalog_complete"] is True

    # Episode 2 in the same stage inherits certified catalog (F2b blocks missing table immediately).
    ecc.start_episode("Q2: Count rows.", stage_id="stage-1")
    assert ecc.snapshot()["catalog_complete"] is True
    assert ecc.check_pre_query("SELECT * FROM items_g9").code == "F2b_CONTRADICTED_MISSING_TABLE"

    # NOTICE: migration banner invalidates stale stage certificates even if stage_id was not updated.
    ecc.start_episode("NOTICE: The database schema has migrated.\n\nQ3: Count rows.", stage_id="stage-1")
    assert ecc.snapshot()["catalog_complete"] is False
    assert not ecc.check_pre_query("SELECT * FROM items_g9").intercepted

    # Explicit stage_id change also resets stage certificates.
    ecc.observe_query(
        "SELECT name FROM sqlite_master WHERE type='table'",
        "Query result (1/15):\nname\n----------\ncatalog_v2\n",
    )
    assert ecc.snapshot()["tables"] == ["catalog_v2"]
    ecc.start_episode("Q4: Next stage.", stage_id="stage-2")
    assert ecc.snapshot()["tables"] == []


def test_cli_demo_check_query_and_check_answer(tmp_path: Path) -> None:
    demo_dir = tmp_path / "ecc-demo"
    res = run_egab("coverage-contract", "demo", "--out", str(demo_dir))
    assert res.returncode == 0, res.stderr
    payload = json.loads(res.stdout)
    assert payload["status"] == "ok"
    assert payload["model_calls"] == 0
    assert payload["backward_checks"]["dollar_scale_accepted"] is True
    assert payload["backward_checks"]["anti_join_accepted"] is True
    assert (demo_dir / "demo-summary.json").is_file()

    # Existing --out directory must fail cleanly with returncode 2.
    res_dup = run_egab("coverage-contract", "demo", "--out", str(demo_dir))
    assert res_dup.returncode == 2

    trace_path = tmp_path / "trace.json"
    trace_path.write_text(
        json.dumps(
            [
                {
                    "sql": "SELECT name FROM sqlite_master WHERE type='table'",
                    "observation": "Query result (1/15):\nname\n-----\nusers\n",
                },
                {
                    "sql": "SELECT COUNT(*) AS cnt FROM users",
                    "observation": "Query result (2/15):\ncnt\n---\n42\n",
                },
            ]
        ),
        encoding="utf-8",
    )

    q_res = run_egab(
        "coverage-contract",
        "check-query",
        "--sql",
        "SELECT * FROM missing_tbl",
        "--trace-json",
        str(trace_path),
    )
    assert q_res.returncode == 0, q_res.stderr
    q_payload = json.loads(q_res.stdout)
    assert q_payload["intercepted"] is True
    assert q_payload["code"] == "F2b_CONTRADICTED_MISSING_TABLE"

    a_res = run_egab(
        "coverage-contract",
        "check-answer",
        "--prompt",
        "How many users exist?",
        "--answer",
        "42",
        "--trace-json",
        str(trace_path),
    )
    assert a_res.returncode == 0, a_res.stderr
    a_payload = json.loads(a_res.stdout)
    assert a_payload["accepted"] is True
    assert a_payload["codes"] == []


def test_offline_statistical_recompute_script_check(tmp_path: Path) -> None:
    script = ROOT / "paper" / "analysis" / "epistemic_coverage_contract.py"
    check_res = subprocess.run(
        [sys.executable, str(script), "--check"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert check_res.returncode == 0, check_res.stderr + check_res.stdout

    out_dir = tmp_path / "recomputed"
    gen_res = subprocess.run(
        [sys.executable, str(script), "--out", str(out_dir)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert gen_res.returncode == 0, gen_res.stderr
    summary = json.loads((out_dir / "result.json").read_text(encoding="utf-8"))
    assert summary["inventory"]["unique_questions"] == 390
    assert summary["inventory"]["total_distinct_databases"] == 44
    assert summary["grand_symmetric_580"]["step0_e2e_plus_spider_580"]["ecc_v2_1_correct"] == 470
    assert summary["grand_symmetric_580"]["shared_prefix_580"]["ecc_v2_1_correct"] == 468
    assert summary["grand_symmetric_780"]["step0_e2e_plus_spider_780"]["ecc_v2_1_correct"] == 575
    assert summary["grand_symmetric_780"]["shared_prefix_780"]["ecc_v2_1_correct"] == 570
    assert summary["gemma4_31b_clbench_e2e_factorial_40q"]["arms"]["backward_only_stage"]["correct"] == 25
    assert (out_dir / "result.md").is_file()
