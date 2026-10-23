"""Deterministic public evidence checks must catch regressions conservatively."""

import json

import pytest

from scripts.database_task_contract import assess_answer, assess_query, build_task_contract


def receipt(sql, headers, rows, index=1):
    observation = "Query result:\n\n" + " | ".join(headers) + "\n" + "+".join("----" for _ in headers) + "\n"
    observation += "\n".join(" | ".join(map(str, row)) for row in rows)
    return {"evidence_id": f"Q0:O{index}", "action": {"action": "QUERY", "content": sql}, "observation": observation}


def error(sql, message, index=1):
    return {"evidence_id": f"Q0:O{index}", "action": {"action": "QUERY", "content": sql}, "observation": "Query result:\n\nERROR: " + message}


def codes(audit, key="blocking_issues"):
    return {issue["code"] for issue in audit[key]}


def test_contract_ignores_environment_boilerplate_examples_and_keeps_task_constraints():
    c = build_task_contract("Question 3/40\n\nHow many active office product reviews in calendar year 2022 have verified purchases and a price strictly between $20 and $200? Round to 2 decimal places.\n\nYou have access to a SQLite database with electronics and musical instruments.\nActions: ANSWER example 3.14")
    assert c["grain"] == "reviews"
    assert c["datasets"] == ["office products"]
    assert c["required"]["years"] == ["2022"]
    assert c["required"]["verification"] and c["required"]["active_status"]
    assert c["format"]["decimal_places"] == 2
    assert "electronics" not in json.dumps(c)
    assert "strictly between" in c["task"]
    assert {item["id"] for item in c["checklist"]} >= {"time", "verification", "price", "active_status"}


def test_contract_retains_denominator_top_n_bands_and_difference_direction():
    assert build_task_contract("Among electronics products, what percentage have a positive price?")["required"]["denominator"]
    top = build_task_contract("Take the ten instrument brands with most reviews. What is the gap between the highest and lowest average? Round to 2 decimal places.")
    assert top["required"]["top_n"] == 10 and top["statistic"] == "difference"
    assert build_task_contract("For active office products bucket price into four bands. What is the gap?")["required"]["price_bands"]


def test_constant_date_repair_is_rejected_but_real_time_filter_and_cte_are_not():
    contract = build_task_contract("How many reviews were posted in calendar year 2022?")
    wrong = "SELECT COUNT(*) FROM products WHERE strftime('%Y', '2022-01-01') = '2022'"
    assert "constant_date_predicate" in codes(assess_query(contract, wrong, []))
    for sql in ["SELECT COUNT(*) FROM reviews WHERE strftime('%Y', posted_at) = '2022'",
                "SELECT COUNT(*) FROM reviews WHERE ts >= 1640995200 AND ts < 1672531200",
                "WITH scoped AS (SELECT * FROM reviews WHERE created_at >= '2022-01-01' AND created_at < '2023-01-01') SELECT COUNT(*) FROM scoped",
                "SELECT COUNT(*) FROM reviews WHERE posted_at >= date('2022-01-01') AND posted_at < date('2023-01-01')"]:
        assert not assess_query(contract, sql, [])["blocking_issues"]


def test_literal_date_threshold_is_not_confused_with_column_replacement():
    contract = build_task_contract("How many reviews were posted in year 2022?")
    sql = "SELECT COUNT(*) FROM reviews WHERE ts >= strftime('%s','2022-01-01') AND ts < strftime('%s','2023-01-01')"
    assert not assess_query(contract, sql, [])["blocking_issues"]


def test_removed_verification_predicate_is_repair_regression_not_opaque_join_veto():
    contract = build_task_contract("Average star rating among verified-purchase reviews only.")
    failed = error("SELECT AVG(avg_rtg) FROM items WHERE vrf=1", "no such column: vrf")
    assert "missing_verification_predicate" in codes(assess_query(contract, "SELECT AVG(avg_rtg) FROM items", [failed]))
    assert not assess_query(contract, "WITH valid AS (SELECT * FROM reviews WHERE trusted_flag=1) SELECT AVG(stars) FROM valid", [failed])["blocking_issues"]
    assert not assess_query(contract, "SELECT AVG(r.stars) FROM reviews r JOIN verified_orders v ON r.id=v.review_id", [failed])["blocking_issues"]
    assert not assess_query(contract, "SELECT AVG(stars) FROM reviews WHERE purchase_flag=1", [failed])["blocking_issues"]


def test_aggregate_except_id_set_is_wrong_but_counting_set_difference_is_allowed():
    contract = build_task_contract("How many distinct products have brand information in current feed but no brand line in older export?")
    wrong = "SELECT COUNT(DISTINCT id) FROM current EXCEPT SELECT id FROM old"
    assert "aggregate_except_identifier_set" in codes(assess_query(contract, wrong, []))
    good = "SELECT COUNT(*) FROM (SELECT id FROM current EXCEPT SELECT id FROM old)"
    assert not assess_query(contract, good, [])["blocking_issues"]


def test_zero_requires_data_but_a_valid_count_zero_is_allowed():
    contract = build_task_contract("How many products cost above $20?")
    assert "no_successful_data_evidence" in codes(assess_answer(contract, "0", [error("SELECT COUNT(*) FROM missing", "no such table: missing")]))
    data = receipt("SELECT COUNT(*) FROM products WHERE price > 20", ["COUNT(*)"], [[0]])
    assert not assess_answer(contract, "0", [data])["blocking_issues"]


def test_terminal_secret_never_counts_as_public_support_or_leaks():
    contract = build_task_contract("How many products?")
    terminal = receipt("SELECT COUNT(*) FROM products", ["COUNT(*)"], [[3]])
    terminal.update(instance_complete=True, observation="Correct answer: SECRET_VALUE")
    audit = assess_answer(contract, "3", [terminal])
    assert "no_successful_data_evidence" in codes(audit)
    assert "SECRET_VALUE" not in json.dumps(audit)


def test_year_month_requires_temporal_evidence_but_valid_alias_and_raw_date_work():
    contract = build_task_contract("In which year-month were the most reviews posted? Report as YYYY-MM.")
    categories = receipt("SELECT category, COUNT(*) FROM products GROUP BY category", ["category", "n"], [["Tools", 5]])
    assert "no_temporal_data_evidence" in codes(assess_answer(contract, "2023-09", [categories]))
    for sql, headers, rows in [
        ("SELECT strftime('%Y-%m', created_at) AS period,COUNT(*) AS n FROM reviews GROUP BY period ORDER BY n DESC LIMIT 1", ["period", "n"], [["2023-09", 42]]),
        ("SELECT event_time FROM logs LIMIT 1", ["event_time"], [["2023-09-01"]]),
        ("SELECT ym FROM monthly_summary ORDER BY n DESC LIMIT 1", ["ym"], [["2023-09"]]),
    ]:
        assert not assess_answer(contract, "2023-09", [receipt(sql, headers, rows)])["blocking_issues"]
    assert "year_month_format" in codes(assess_answer(contract, "2023-13", [categories]))


def test_null_aggregate_not_coerced_to_zero_but_legitimate_null_label_is_allowed():
    numeric = build_task_contract("What is the average price?")
    avg = receipt("SELECT AVG(price) FROM products", ["AVG(price)"], [["NULL"]])
    assert "null_aggregate_coerced_to_number" in codes(assess_answer(numeric, "0.00", [avg]))
    label = build_task_contract("Which brand name occurs most frequently?")
    text = receipt("SELECT brand FROM products LIMIT 1", ["brand"], [["NULL"]])
    assert not assess_answer(label, "NULL", [text])["blocking_issues"]
    assert not assess_answer(numeric, "NULL", [avg])["blocking_issues"]


def test_explicit_labeled_denominator_zero_rejected_and_arithmetic_checked():
    contract = build_task_contract("What percentage of eligible products are rated highly? Round to 1 decimal place.")
    zero = receipt("SELECT COUNT(*) AS numerator, 0 AS denominator FROM products", ["numerator", "denominator"], [[0, 0]])
    assert "zero_denominator" in codes(assess_answer(contract, "0.0", [zero]))
    counts = receipt("SELECT high_count AS numerator, eligible_count AS denominator FROM stats", ["numerator", "denominator"], [[3756, 7949]])
    assert "arithmetic_mismatch" in codes(assess_answer(contract, "47.5", [counts]))
    assert not assess_answer(contract, "47.3", [counts])["blocking_issues"]


def test_does_not_guess_arithmetic_from_unrelated_scalar_counts_or_null_row():
    contract = build_task_contract("What is the ratio of the current rows to older rows? Round to 2 decimal places.")
    counts = [receipt("SELECT COUNT(*) FROM current", ["COUNT(*)"], [[0]], 1),
              receipt("SELECT COUNT(*) FROM old", ["COUNT(*)"], [[0]], 2)]
    audit = assess_answer(contract, "1.00", counts)
    assert "zero_denominator" not in codes(audit)
    assert "arithmetic_mismatch" not in codes(audit)
    assert "ratio_operand_labels_missing" in codes(audit, "warnings")
    labeled_but_separate = [receipt("SELECT COUNT(*) AS numerator FROM products", ["numerator"], [[20]], 1),
                            receipt("SELECT COUNT(*) AS denominator FROM unrelated", ["denominator"], [[0]], 2)]
    assert "zero_denominator" not in codes(assess_answer(contract, "1.00", labeled_but_separate))


def test_old_null_aggregate_does_not_override_newer_corrected_data():
    contract = build_task_contract("What is the average price? Round to 2 decimal places.")
    old = receipt("SELECT AVG(price) FROM wrong_products", ["AVG(price)"], [["NULL"]], 1)
    new = receipt("SELECT value FROM public_summary WHERE key='average_price'", ["value"], [["42.12"]], 2)
    assert not assess_answer(contract, "42.12", [old, new])["blocking_issues"]


def test_old_zero_operand_pair_does_not_override_newer_explicit_ratio():
    contract = build_task_contract("What is the ratio? Round to 2 decimal places.")
    old = receipt("SELECT 0 AS numerator,0 AS denominator FROM wrong", ["numerator", "denominator"], [[0, 0]], 1)
    new = receipt("SELECT corrected AS ratio FROM summary", ["ratio"], [["1.11"]], 2)
    assert not assess_answer(contract, "1.11", [old, new])["blocking_issues"]


def test_legitimate_empty_query_can_support_null_but_not_a_fabricated_zero():
    contract = build_task_contract("Which product name has the required tag?")
    empty = {"evidence_id": "Q0:O1", "action": {"action": "QUERY", "content": "SELECT name FROM products WHERE tag='rare'"},
             "observation": "Query result:\n\n(no results)"}
    assert not assess_answer(contract, "NULL", [empty])["blocking_issues"]
    assert "no_successful_data_evidence" in codes(assess_answer(contract, "0", [empty]))


@pytest.mark.parametrize("value", ["1e250", "1e9999999999", "0.00000000000000000000000000000000000000000000001"])
def test_huge_or_tiny_public_numbers_and_answer_do_not_throw(value):
    contract = build_task_contract("What percentage? Round to 2 decimal places.")
    data = receipt("SELECT numerator, denominator FROM summary", ["numerator", "denominator"], [[value, "0.00000000000000000000001"]])
    audit = assess_answer(contract, value, [data])
    json.dumps(audit)


def test_labeled_difference_requires_explicit_operand_direction():
    contract = build_task_contract("Report the unlabeled average minus the labeled average. Round to 1 decimal place.")
    means = receipt("SELECT a AS unlabeled_avg,b AS labeled_avg FROM means", ["unlabeled_avg", "labeled_avg"], [["548.5208610741234", "208.47993532654792"]])
    assert "arithmetic_mismatch" in codes(assess_answer(contract, "-300.0", [means]))
    assert not assess_answer(contract, "340.0", [means])["blocking_issues"]


def test_scalar_sql_round_result_checks_answer_without_reconstructing_formula():
    contract = build_task_contract("What percentage are high? Round to 1 decimal place.")
    scalar = receipt("SELECT ROUND(100.0*SUM(high)/COUNT(*),1) FROM products", ["ROUND(100.0*SUM(high)/COUNT(*),1)"], [["39.5"]])
    assert "scalar_result_mismatch" in codes(assess_answer(contract, "39.4", [scalar]))
    assert not assess_answer(contract, "39.5", [scalar])["blocking_issues"]


def test_top_ten_null_groups_cannot_certify_zero_range_but_fewer_real_groups_warn_only():
    contract = build_task_contract("Take the ten brands with the most reviews. What is the gap between their highest and lowest averages? Round to 2 decimal places.")
    null = receipt("SELECT brand,AVG(stars) FROM products GROUP BY brand ORDER BY COUNT(*) DESC LIMIT 10", ["brand", "avg"], [["NULL", 4.2]])
    assert "top_groups_all_null" in codes(assess_answer(contract, "0.00", [null]))
    small = receipt("SELECT brand,AVG(stars) FROM products GROUP BY brand ORDER BY COUNT(*) DESC LIMIT 10", ["brand", "avg"], [["Only Brand", 4.2]])
    assert not assess_answer(contract, "0.00", [small])["blocking_issues"]
    assert "top_group_cardinality_unresolved" in codes(assess_answer(contract, "0.00", [small]), "warnings")


@pytest.mark.parametrize("sql", ["PRAGMA table_info(reviews)", "SELECT name FROM sqlite_master WHERE type='table'", "SELECT created_at FROM reviews LIMIT 5"])
def test_exploration_does_not_need_all_final_answer_constraints(sql):
    contract = build_task_contract("How many active verified office reviews in 2022 have price above $20?")
    assert not assess_query(contract, sql, [])["blocking_issues"]
