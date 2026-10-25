"""Ordered suffix means must remain discussable without rejecting valid medians."""

import sqlite3

import pytest

from scripts.database_task_contract import assess_query, build_task_contract


def median_warning(sql, task="What is the median positive price?"):
    audit = assess_query(build_task_contract(task), sql, [])
    assert not audit["blocking_issues"]
    return [issue for issue in audit["warnings"] if issue["code"] == "median_mean_mismatch"]


@pytest.mark.parametrize("sql", [
    "SELECT AVG(price) FROM (SELECT price FROM products WHERE price>0 ORDER BY price LIMIT 1763 OFFSET 881) AS sample",
    "SELECT AVG(p.amount) AS result FROM (SELECT price AS amount FROM products ORDER BY price LIMIT 9 OFFSET 4) p;",
    'SELECT AVG("price") FROM (SELECT "price" FROM "products" ORDER BY "price" DESC /* slice */ LIMIT 8 OFFSET 3)',
])
def test_wide_literal_ordered_slice_is_a_warning_only(sql):
    warnings = median_warning(sql)
    assert len(warnings) == 1
    assert warnings[0]["confidence"] == "medium"
    assert "central one or two" in warnings[0]["message"]
    assert "exploratory" in warnings[0]["message"]


@pytest.mark.parametrize("sql", [
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 1 OFFSET 4)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 2 OFFSET 4)",
    "SELECT price FROM products ORDER BY price LIMIT 1 OFFSET 4",
    "WITH ranked AS (SELECT price, ROW_NUMBER() OVER (ORDER BY price) AS rn, COUNT(*) OVER () AS n FROM products) SELECT AVG(price) FROM ranked WHERE rn IN ((n+1)/2, (n+2)/2)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 2-(SELECT COUNT(*) FROM products)%2 OFFSET (SELECT (COUNT(*)-1)/2 FROM products))",
    "SELECT AVG(price) FROM (SELECT price, ROW_NUMBER() OVER (ORDER BY price) AS rn FROM products ORDER BY price LIMIT 9 OFFSET 0) WHERE rn=5",
    "SELECT AVG(CASE WHEN rn=5 THEN price END) FROM (SELECT price, ROW_NUMBER() OVER (ORDER BY price) AS rn FROM products ORDER BY price LIMIT 9 OFFSET 0)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3 OFFSET 4) WHERE price<7",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT ? OFFSET ?)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 1+1 OFFSET 4)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3 OFFSET 4+1)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3.5 OFFSET 4)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3e2 OFFSET 4)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3 OFFSET 4.5)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 3 OFFSET 4e2)",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 4, 3)",
    "SELECT AVG(price) FROM (SELECT price FROM products LIMIT 9 OFFSET 4)",
    "SELECT AVG(price) FROM (SELECT price FROM products WHERE note='ORDER BY price LIMIT 9 OFFSET 4')",
    "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 2 OFFSET 4) /* LIMIT 9 OFFSET 4 */",
])
def test_central_rows_and_unrecognized_median_methods_are_not_rejected(sql):
    assert not median_warning(sql)


def test_ordered_slice_mean_is_allowed_when_the_task_requests_a_mean():
    assert not median_warning(
        "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 9 OFFSET 4)",
        task="What is the average price in the upper half of the sorted products?",
    )


def test_suffix_mean_differs_from_a_median_and_legal_odd_even_windows_still_work():
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE products(price REAL)")
        db.executemany("INSERT INTO products VALUES (?)", [(value,) for value in range(1, 10)])
        suffix = "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 9 OFFSET 4)"
        odd = "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 1 OFFSET 4)"
        assert db.execute(suffix).fetchone()[0] == 7.0
        assert db.execute(odd).fetchone()[0] == 5.0
        assert median_warning(suffix)
        assert not median_warning(odd)
        db.execute("INSERT INTO products VALUES (10)")
        even = "SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 2 OFFSET 4)"
        assert db.execute(even).fetchone()[0] == 5.5
        assert not median_warning(even)
