"""Deterministic public evidence checks must catch regressions conservatively."""

import json
import sqlite3

import pytest

from scripts.database_task_contract import (
    assess_answer, assess_query, build_task_contract, is_review_rating_measurement, mixed_review_year_types,
)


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


@pytest.mark.parametrize('task,grain', [
    ('How many instrument brands have at least one customer review in each of the calendar years 2019, 2020, and 2021?', 'brands'),
    ('How many distinct products have brand information in current feed?', 'products'),
    ('How many active office product reviews were posted in 2022?', 'reviews'),
    ('How many manufacturers have product reviews?', 'unknown'),
])
def test_counted_entity_stops_before_later_predicates(task, grain):
    contract = build_task_contract(task)
    assert contract['grain'] == grain
    target = next((item for item in contract['checklist'] if item['id'] == 'statistical_grain'), None)
    assert (target is None) == (grain == 'unknown')
    if target:
        assert 'have' not in target['task_excerpt']


def test_annual_marginal_counts_do_not_establish_joint_brand_coverage():
    contract = build_task_contract('How many brands have reviews in each of the years 2019, 2020, and 2021?')
    counts = ', '.join(f'COUNT(DISTINCT CASE WHEN review_year={year} THEN product_id END)'
                       for year in (2019, 2020, 2021))
    audit = assess_query(contract, f'SELECT {counts} FROM reviews', [])
    assert 'entity_year_coverage_unresolved' in codes(audit, 'warnings')
    audit = assess_query(contract, f'SELECT {counts} FROM reviews GROUP BY brand HAVING '
                        'COUNT(CASE WHEN review_year=2019 THEN 1 END)>0 AND '
                        'COUNT(CASE WHEN review_year=2020 THEN 1 END)>0 AND '
                        'COUNT(CASE WHEN review_year=2021 THEN 1 END)>0', [])
    assert 'entity_year_coverage_unresolved' not in codes(audit, 'warnings')
    other = build_task_contract('How many reviews were posted in 2019, 2020, and 2021, separately?')
    assert 'entity_year_coverage_unresolved' not in codes(
        assess_query(other, f'SELECT {counts} FROM reviews', []), 'warnings')


@pytest.mark.parametrize('phrase,grain', [
    ('lines of product attribute data', 'attribute_rows'),
    ('rows of product metadata', 'attribute_rows'),
    ('product attribute rows', 'attribute_rows'),
    ('reviews of products', 'reviews'),
    ('brands of products', 'brands'),
    ('reviewers of products', 'reviewers'),
    ('customers of product brands', 'customers'),
    ('product reviews', 'reviews'),
    ('manufacturers of products', 'unknown'),
])
def test_counted_entity_keeps_the_outer_noun_and_original_phrase(phrase, grain):
    contract = build_task_contract(f'How many {phrase} exist in the current feed?')
    assert contract['grain'] == grain
    target = next((item for item in contract['checklist'] if item['id'] == 'statistical_grain'), None)
    assert (target is None) == (grain == 'unknown')
    if target:
        assert phrase in target['task_excerpt']


def test_attribute_data_ratio_counts_rows_instead_of_products():
    contract = build_task_contract(
        'For musical instruments, what is the ratio of how many lines of product attribute data '
        'exist in the current feed to how many exist in the older attribute export? Round to 2 decimal places.')
    assert contract['grain'] == 'attribute_rows' and contract['statistic'] == 'ratio'
    assert contract['format'] == {'kind': 'number', 'decimal_places': 2}
    assert next(item for item in contract['checklist'] if item['id'] == 'statistical_grain')[
        'requirement'].startswith('Count/aggregate attribute_rows;')


def test_brand_year_coverage_preserves_per_brand_and_per_review_requirements():
    contract = build_task_contract('How many instrument brands have at least one customer review in each '
                                   'of the calendar years 2019, 2020, and 2021? Infer the review year '
                                   'from the fields that are actually populated on each review.')
    assert contract['required']['year_coverage'] == ['2019', '2020', '2021']
    requirement = next(item for item in contract['checklist'] if item['id'] == 'entity_year_coverage')
    assert 'Different products of one brand' in requirement['requirement']
    assert "that review's populated fields" in requirement['requirement']
    assert build_task_contract('How many brands received reviews between 2019 and 2021?')[
        'required']['year_coverage'] == []


def test_any_year_count_is_a_diagnostic_but_coverage_forms_and_samples_are_allowed():
    contract = build_task_contract('How many brands have reviews in each of the years 2019, 2020, and 2021?')
    wrong = 'SELECT COUNT(DISTINCT product_id) FROM reviews WHERE review_year IN (2019,2020,2021)'
    audit = assess_query(contract, wrong, [])
    assert 'entity_year_coverage_unresolved' in codes(audit, 'warnings')
    assert audit['blocking_issues'] == []
    for sql in [
        'SELECT product_id, review_year FROM reviews LIMIT 5',
        'SELECT COUNT(*) FROM reviews',
        'SELECT COUNT(*) FROM (SELECT brand FROM linked_reviews WHERE review_year IN (2019,2020,2021) '
        'GROUP BY brand HAVING COUNT(DISTINCT review_year)=3)',
        'SELECT COUNT(*) FROM brands b WHERE EXISTS (SELECT 1 FROM reviews r WHERE r.brand=b.brand '
        'AND review_year=2019) AND EXISTS (SELECT 1 FROM reviews r WHERE r.brand=b.brand AND review_year=2020) '
        'AND EXISTS (SELECT 1 FROM reviews r WHERE r.brand=b.brand AND review_year=2021)',
        'SELECT COUNT(*) FROM (SELECT brand FROM reviews WHERE review_year=2019 INTERSECT '
        'SELECT brand FROM reviews WHERE review_year=2020 INTERSECT SELECT brand FROM reviews WHERE review_year=2021)',
        'SELECT COUNT(DISTINCT b.brand) FROM brands b WHERE b.brand IN '
        '(SELECT brand FROM reviews WHERE review_year=2019) AND b.brand IN '
        '(SELECT brand FROM reviews WHERE review_year=2020) AND b.brand IN '
        '(SELECT brand FROM reviews WHERE review_year=2021)',
    ]:
        assert 'entity_year_coverage_unresolved' not in codes(assess_query(contract, sql, []), 'warnings')


def typed_year_schema(table='reviews', declared_type='INTEGER', source_id='Q21:O5'):
    return {'source_id': source_id, 'schema': {'kind': 'table_schema', 'table': table,
            'columns': [{'name': 'review_year', 'type': declared_type}, {'name': 'ts', 'type': 'TEXT'}],
            'complete': True}}


@pytest.mark.parametrize('sql', [
    "SELECT COALESCE(strftime('%Y', ts), review_year) FROM reviews",
    "SELECT COALESCE(review_year, strftime('%Y', ts)) FROM reviews",
    "WITH years AS (SELECT COALESCE(strftime('%Y', r.ts), r.review_year) AS y FROM reviews r) "
    "SELECT COUNT(DISTINCT y) FROM years",
    "SELECT COALESCE((strftime('%Y', r.ts)), (r.review_year)) FROM reviews r JOIN products p ON p.id=r.id",
])
def test_mixed_year_types_uses_actual_coalesce_branches_and_typed_schema(sql):
    issue = mixed_review_year_types(sql, [typed_year_schema()])
    assert issue['code'] == 'mixed_review_year_types'
    assert issue['confidence'] == 'medium' and issue['evidence_ids'] == ['Q21:O5']


@pytest.mark.parametrize('sql', [
    "SELECT CAST(COALESCE(strftime('%Y', ts), review_year) AS TEXT) FROM reviews",
    "SELECT COALESCE(CAST(strftime('%Y', ts) AS INTEGER), review_year) FROM reviews",
    "SELECT COALESCE(strftime('%Y', ts), CAST(review_year AS TEXT)) FROM reviews",
    "SELECT COALESCE(strftime('%Y', ts), printf('%04d', review_year)) FROM reviews",
    "SELECT strftime('%Y', ts), COALESCE(review_year, 0) FROM reviews",
    "SELECT 'COALESCE(strftime(''%Y'', ts), review_year)' FROM reviews",
    "SELECT COALESCE(strftime('%m', ts), review_year) FROM reviews",
    "SELECT COALESCE(strftime('%Y', ts), review_year) FROM unknown_reviews",
    "SELECT COALESCE(strftime('%Y', u.ts), u.review_year) FROM unknown_reviews u "
    "WHERE EXISTS (SELECT 1 FROM reviews r)",
    "SELECT COALESCE(strftime('%Y', ts), review_year) FROM reviews r JOIN unknown_reviews u ON u.id=r.id",
    "WITH years AS (SELECT review_year, ts FROM reviews) "
    "SELECT COALESCE(strftime('%Y', ts), review_year) FROM years",
])
def test_normalized_or_unresolved_year_expressions_do_not_claim_a_type_mismatch(sql):
    assert mixed_review_year_types(sql, [typed_year_schema()]) is None


def test_year_types_require_public_integer_schema_and_skip_conflicting_types():
    sql = "SELECT COALESCE(strftime('%Y', ts), review_year) FROM reviews"
    assert mixed_review_year_types(sql, []) is None
    assert mixed_review_year_types(sql, [typed_year_schema(declared_type='TEXT')]) is None
    assert mixed_review_year_types(sql, [typed_year_schema(), typed_year_schema(declared_type='TEXT')]) is None


def test_mixed_year_type_diagnostic_explains_an_actual_sqlite_coverage_failure():
    contract = build_task_contract('How many brands have reviews in each of the years 2019, 2020, and 2021?')
    sql = ("WITH years AS (SELECT brand, COALESCE(strftime('%Y', ts), review_year) AS year FROM reviews) "
           "SELECT COUNT(*) FROM (SELECT brand FROM years WHERE year IN ('2019','2020','2021') "
           "GROUP BY brand HAVING COUNT(DISTINCT year)=3)")
    schema = receipt('PRAGMA table_info(reviews)', ['cid', 'name', 'type', 'notnull', 'dflt_value', 'pk'],
                     [[0, 'brand', 'TEXT', 0, 'NULL', 0], [1, 'review_year', 'INTEGER', 0, 'NULL', 0],
                      [2, 'ts', 'TEXT', 0, 'NULL', 0]], 7)
    with sqlite3.connect(':memory:') as database:
        database.execute('CREATE TABLE reviews (brand TEXT, review_year INTEGER, ts TEXT)')
        database.executemany('INSERT INTO reviews VALUES (?, ?, ?)',
                             [('A', 2019, '2019-05-01'), ('A', 2020, None), ('A', 2021, None)])
        assert database.execute(sql).fetchone() == (0,)
        normalized = sql.replace('review_year) AS year', 'CAST(review_year AS TEXT)) AS year')
        assert database.execute(normalized).fetchone() == (1,)
    audit = assess_query(contract, sql, [schema])
    assert not audit['blocking_issues']
    issue = next(item for item in audit['warnings'] if item['code'] == 'mixed_review_year_types')
    assert issue['evidence_ids'] == ['Q0:O7']
    assert 'mixed_review_year_types' not in codes(assess_query(contract, normalized, [schema]), 'warnings')
    terminal_schema = {**schema, 'instance_complete': True}
    assert 'mixed_review_year_types' not in codes(assess_query(contract, sql, [terminal_schema]), 'warnings')
    unrelated = build_task_contract('What is the average price?')
    assert 'mixed_review_year_types' not in codes(assess_query(unrelated, sql, [schema]), 'warnings')


def test_simple_mean_for_median_is_a_discussion_cue_and_valid_median_exploration_stays_allowed():
    contract = build_task_contract('What is the median positive price?')
    assert any(item['id'] == 'statistic' and 'median' in item['requirement'] for item in contract['checklist'])
    simple = assess_query(contract, 'SELECT AVG(price) FROM products WHERE price > 0', [])
    assert 'median_mean_mismatch' in codes(simple, 'warnings') and not simple['blocking_issues']
    for sql in ['SELECT price FROM products ORDER BY price LIMIT 2',
                'WITH ranked AS (SELECT price FROM products ORDER BY price) SELECT AVG(price) FROM ranked',
                'SELECT AVG(price) FROM (SELECT price FROM products ORDER BY price LIMIT 2 OFFSET 4)']:
        assert 'median_mean_mismatch' not in codes(assess_query(contract, sql, []), 'warnings')


@pytest.mark.parametrize('task,group,measure,direction', [
    ('What brand is associated with the most musical instrument products?', 'brand', 'product', 'descending'),
    ('Which reviewer wrote the most reviews?', 'reviewer', 'review', 'descending'),
    ('Which brand has the most products with customer reviews?', 'brand', 'product', 'descending'),
    ('Which supplier has the fewest active orders?', 'supplier', 'order', 'ascending'),
])
def test_count_ranking_retains_the_measured_entity_and_requested_group(task, group, measure, direction):
    contract = build_task_contract(task)
    ranking = contract['required']['ranking']
    assert contract['statistic'] == 'ranked_label'
    assert contract['format']['kind'] == 'label'
    assert (ranking['group'], ranking['measure'], ranking['direction']) == (group, measure, direction)
    condition = next(item for item in contract['checklist'] if item['id'] == 'count_ranking')
    assert condition['task_excerpt'] in task
    assert 'first row' in condition['requirement'] and measure in condition['requirement']


@pytest.mark.parametrize('task', [
    'What brand has the most expensive products?',
    'Which supplier delivered the most recent orders?',
    'How many brands have products?',
])
def test_ambiguous_metrics_and_plain_counts_do_not_become_count_rankings(task):
    assert build_task_contract(task)['required']['ranking'] is None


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


def review_rating_contract():
    return build_task_contract(
        'For active office products still in the catalog, bucket list price into four bands: '
        'under $15, $15 up to $30, $30 up to $60, and $60 or more. Within each band, take '
        'the average star rating among verified-purchase reviews only. What is the gap '
        'between the best and worst of those four band-level averages? Round to 2 decimal places.')


@pytest.mark.parametrize('sql', [
    'SELECT AVG(stars) FROM reviews',
    'SELECT AVG(r.rating) FROM reviews r',
    'SELECT AVG(CAST(r.rtg AS REAL)) FROM reviews r',
    'SELECT AVG(CAST((CAST(r.star_rating AS NUMERIC)) AS REAL)) FROM reviews r',
    'SELECT AVG(DISTINCT stars) FROM reviews',
    'SELECT AVG(avg_rtg) FROM items',
    'WITH bands AS (SELECT stars, price FROM reviews) SELECT AVG(stars) FROM bands',
])
def test_review_rating_measurement_inspects_the_actual_avg_argument(sql):
    contract = review_rating_contract()
    assert contract['grain'] == 'reviews'
    assert is_review_rating_measurement(contract, sql)


@pytest.mark.parametrize('sql', [
    'SELECT AVG(price) FROM reviews WHERE rating > 4',
    'SELECT AVG(CAST(price AS REAL)) FROM reviews WHERE stars > 4',
    'SELECT AVG(CASE WHEN rating > 4 THEN price END) FROM reviews',
    'SELECT AVG(start_date) FROM reviews',
    'SELECT COUNT(rating) FROM reviews',
    'SELECT rating FROM reviews LIMIT 5',
    "SELECT 'AVG(rating)' FROM reviews",
    'SELECT AVG(price) /* AVG(rating) */ FROM reviews',
    'SELECT AVG(avg_rating) FROM pragma_table_info("reviews")',
    'PRAGMA table_info(reviews)',
])
def test_counts_samples_predicate_ratings_and_metadata_are_not_rating_measurements(sql):
    assert not is_review_rating_measurement(review_rating_contract(), sql)


def test_review_rating_measurement_requires_both_review_grain_and_explicit_rating_task():
    sql = 'SELECT AVG(rating) FROM reviews'
    contract = review_rating_contract()
    assert not is_review_rating_measurement({**contract, 'grain': 'products'}, sql)
    assert not is_review_rating_measurement({**contract, 'task': 'What is the average review length?'}, sql)


@pytest.mark.parametrize('expression', [
    'CASE WHEN prc_usd < 15 THEN avg_rtg ELSE NULL END',
    'CASE WHEN prc_usd < 15 THEN CAST(i.avg_rtg AS REAL) END',
    'CASE WHEN prc_usd < 15 THEN NULL ELSE i.avg_rtg END',
    'CASE band WHEN 0 THEN NULL WHEN 1 THEN i.avg_rtg ELSE NULL END',
    'CAST(CASE WHEN prc_usd < 15 THEN (CAST(i.avg_rtg AS REAL)) ELSE NULL END AS REAL)',
    'CASE WHEN (CASE WHEN prc_usd < 15 THEN 1 ELSE 0 END)=1 THEN i.avg_rtg ELSE NULL END',
])
def test_conditional_rating_measurements_use_then_and_else_result_columns(expression):
    sql = f'SELECT AVG({expression}) FROM items i'
    contract = review_rating_contract()
    assert is_review_rating_measurement(contract, sql)
    audit = assess_query(contract, sql, [])
    assert 'review_rating_grain_unresolved' in codes(audit, 'warnings')
    assert not audit['blocking_issues']


@pytest.mark.parametrize('expression', [
    'CASE WHEN avg_rtg > 4 THEN prc_usd ELSE NULL END',
    'CASE WHEN avg_rtg > 4 THEN 1 ELSE 0 END',
    'CASE avg_rtg WHEN 4 THEN 1 ELSE 0 END',
    'CAST(CASE WHEN avg_rtg > 4 THEN CAST(prc_usd AS REAL) ELSE 0 END AS REAL)',
    'CASE WHEN avg_rtg > 4 THEN CASE WHEN prc_usd < 15 THEN 1 ELSE 0 END ELSE prc_usd END',
    'CASE WHEN (CASE WHEN avg_rtg > 4 THEN 1 ELSE 0 END)=1 THEN prc_usd ELSE NULL END',
    "CASE WHEN prc_usd < 15 THEN 'THEN avg_rtg ELSE rating' ELSE NULL END",
    "CASE WHEN prc_usd < 15 THEN printf('%f', avg_rtg) ELSE NULL END",
])
def test_case_conditions_and_nondirect_results_do_not_become_rating_measurements(expression):
    sql = f'SELECT AVG({expression}) FROM items'
    contract = review_rating_contract()
    assert not is_review_rating_measurement(contract, sql)
    assert 'review_rating_grain_unresolved' not in codes(assess_query(contract, sql, []), 'warnings')


def test_four_conditional_band_averages_retain_all_review_population_diagnostics():
    sql = ('SELECT AVG(CASE WHEN prc_usd<15 THEN avg_rtg ELSE NULL END) AS under_15, '
           'AVG(CASE WHEN prc_usd>=15 AND prc_usd<30 THEN avg_rtg ELSE NULL END) AS from_15, '
           'AVG(CASE WHEN prc_usd>=30 AND prc_usd<60 THEN avg_rtg ELSE NULL END) AS from_30, '
           'AVG(CASE WHEN prc_usd>=60 THEN avg_rtg ELSE NULL END) AS from_60 FROM items')
    schema = receipt('PRAGMA table_info(items)', ['cid', 'name', 'type', 'notnull', 'dflt_value', 'pk'],
                     [[0, 'prc_usd', 'REAL', 0, 'NULL', 0], [1, 'avg_rtg', 'REAL', 0, 'NULL', 0]])
    result = receipt(sql, ['under_15', 'from_15', 'from_30', 'from_60'], [[4.2, 4.3, 4.4, 4.1]], 8)
    audit = assess_query(review_rating_contract(), sql, [schema, result])
    assert not audit['blocking_issues']
    assert codes(audit, 'warnings') >= {
        'review_rating_grain_unresolved', 'missing_verification_predicate', 'missing_active_status_predicate'}
    assert sum(item['code'] == 'review_rating_grain_unresolved' for item in audit['warnings']) == 1
    issue = next(item for item in audit['warnings'] if item['code'] == 'review_rating_grain_unresolved')
    assert issue['evidence_ids'] == ['Q0:O1']


@pytest.mark.parametrize('sql', [
    'WITH measured AS (SELECT avg_rating, prc_usd FROM summary) '
    'SELECT AVG(CASE WHEN prc_usd<15 THEN avg_rating ELSE NULL END) FROM measured',
    'SELECT AVG(CASE WHEN prc_usd<15 THEN avg_rating ELSE NULL END) '
    'FROM (SELECT avg_rating, prc_usd FROM summary)',
])
def test_conditional_derived_rating_aliases_still_skip_stored_mean_warning(sql):
    contract = review_rating_contract()
    assert is_review_rating_measurement(contract, sql)
    assert 'review_rating_grain_unresolved' not in codes(assess_query(contract, sql, []), 'warnings')


@pytest.mark.parametrize('column', ['avg_rtg', 'avg_rating', 'average_rating', 'mean_rating'])
def test_preaggregated_rating_names_raise_a_nonblocking_grain_question(column):
    sql = f'SELECT AVG(CAST(i.{column} AS REAL)) FROM items i'
    audit = assess_query(review_rating_contract(), sql, [])
    assert not audit['blocking_issues']
    assert codes(audit, 'warnings') >= {
        'review_rating_grain_unresolved', 'missing_verification_predicate', 'missing_active_status_predicate'}
    issue = next(item for item in audit['warnings'] if item['code'] == 'review_rating_grain_unresolved')
    assert issue['confidence'] == 'medium' and 'may already' in issue['message']


@pytest.mark.parametrize('sql', [
    'SELECT AVG(stars) FROM reviews',
    'SELECT AVG(price) FROM reviews WHERE avg_rating > 4',
    'SELECT COUNT(avg_rating) FROM items',
    'SELECT avg_rating FROM items LIMIT 5',
    'WITH measured AS (SELECT product_id, AVG(stars) AS avg_rating FROM reviews GROUP BY product_id) '
    'SELECT AVG(avg_rating) FROM measured',
    'SELECT AVG(avg_rating) FROM (SELECT product_id, AVG(stars) AS avg_rating FROM reviews GROUP BY product_id)',
])
def test_grain_warning_does_not_guess_the_meaning_of_derived_rating_aliases(sql):
    assert 'review_rating_grain_unresolved' not in codes(assess_query(review_rating_contract(), sql, []), 'warnings')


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
