"""Zero-review products and price coverage through the existing contract seam."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_task_contract import assess_answer, assess_query, build_task_contract
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, prompt_target, reply
from tests.test_database_product_review_contract import receipt


TASK = ('Among products that have zero reviews, what percentage have a price listed '
        '(non-NULL, non-zero)? Round to 2 decimal places.')
PRICE_COUNTS = (
    'SELECT COUNT(*) AS denominator, '
    'SUM(CASE WHEN p.price IS NOT NULL AND p.price<>0 THEN 1 ELSE 0 END) AS numerator, '
    'ROUND(100.0*SUM(CASE WHEN p.price IS NOT NULL AND p.price<>0 THEN 1 ELSE 0 END)'
    '/NULLIF(COUNT(*),0),2) AS percentage FROM products p '
)
NO_REVIEWS = 'NOT EXISTS(SELECT 1 FROM reviews r WHERE r.product_id=p.product_id)'
CORRECT = PRICE_COUNTS + 'WHERE ' + NO_REVIEWS
STORED_MEAN = PRICE_COUNTS + 'WHERE p.avg_rtg=0'
PRICE_FILTERED = CORRECT + ' AND p.price IS NOT NULL'
STORED_CODE = 'zero_review_stored_mean_substitution'
DENOMINATOR_CODE = 'zero_review_price_filtered_denominator'
ZERO_REVIEW_CODES = {STORED_CODE, DENOMINATOR_CODE}


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE products(product_id TEXT PRIMARY KEY, price REAL, avg_rtg REAL);'
            'CREATE TABLE reviews(review_id INTEGER PRIMARY KEY, product_id TEXT, rating REAL);'
        )
        # Stored averages deliberately disagree with row presence. A real
        # review may have a NULL rating, and an orphan may have no product key.
        connection.executemany('INSERT INTO products VALUES(?,?,?)', [
            ('unreviewed_priced', 10, 0), ('unreviewed_missing_price', None, 4),
            ('unreviewed_zero_price', 0, None), ('reviewed_missing_rating', 20, 0),
            ('reviewed', None, 4),
        ])
        connection.executemany('INSERT INTO reviews VALUES(?,?,?)', [
            (1, 'reviewed_missing_rating', None), (2, 'reviewed', 4), (3, None, 5),
        ])
        yield connection


def warning_codes(report):
    return {issue['code'] for issue in report['warnings']}


@pytest.mark.parametrize('population', [
    'that have zero reviews', 'that have 0 reviews', 'that have no reviews', 'without reviews',
])
def test_zero_review_task_preserves_count_and_price_denominator(population):
    task = TASK.replace('that have zero reviews', population)
    contract = build_task_contract(task)
    condition = contract['required']['product_review_conditions']['review_count']
    assert contract['grain'] == 'products' and contract['statistic'] == 'percentage'
    assert (condition['operator'], condition['value']) == ('=', '0')
    assert condition['task_excerpt'] in task
    checklist = {item['id']: item['requirement'] for item in contract['checklist']}
    assert 'per_product_review_count' in checklist
    denominator = checklist['denominator'].casefold()
    assert 'price' in denominator and ('zero' in denominator or '0' in denominator)
    assert 'null' in denominator


@pytest.mark.parametrize('task', [
    'How many reviews have a zero rating?',
    'How many products have an average rating of zero?',
    'How many products have no zero-star reviews?',
])
def test_rating_zero_does_not_become_zero_review_count(task):
    assert not build_task_contract(task)['required']['product_review_conditions']


def test_synthetic_data_separates_absent_reviews_from_summaries_and_price_filters(database):
    assert database.execute(CORRECT).fetchone() == (3, 1, 33.33)
    assert database.execute(STORED_MEAN).fetchone() == (2, 2, 100.0)
    assert database.execute(PRICE_FILTERED).fetchone() == (2, 1, 50.0)
    # NULL in a review linkage invalidates a naive NOT IN anti-join.
    assert database.execute(
        'SELECT COUNT(*) FROM products WHERE product_id NOT IN '
        '(SELECT product_id FROM reviews)').fetchone() == (0,)
    # COUNT(rating) measures populated ratings, not actual review rows.
    assert database.execute(
        'SELECT COUNT(*) FROM (SELECT p.product_id FROM products p '
        'LEFT JOIN reviews r ON r.product_id=p.product_id '
        'GROUP BY p.product_id HAVING COUNT(r.rating)=0)').fetchone() == (4,)


@pytest.mark.parametrize('sql,code', [
    (STORED_MEAN, STORED_CODE), (PRICE_FILTERED, DENOMINATOR_CODE),
])
def test_wrong_zero_review_measurements_are_diagnostic_without_query_veto(database, sql, code):
    contract = build_task_contract(TASK)
    audit = assess_query(contract, sql, [])
    assert code in warning_codes(audit)
    assert not audit['blocking_issues']
    observed = receipt(database, sql)
    answer = str(database.execute(sql).fetchone()[-1])
    final = assess_answer(contract, answer, [observed])
    assert code in warning_codes(final)
    assert not final['blocking_issues']


def test_combined_stored_mean_and_price_representation_filter_reports_both_gaps(database):
    database.execute('ALTER TABLE products ADD COLUMN price_usd REAL')
    sql = STORED_MEAN + ' AND (p.price IS NOT NULL OR p.price_usd IS NOT NULL)'
    assert database.execute(sql).fetchone() == (2, 2, 100.0)
    audit = assess_query(build_task_contract(TASK), sql, [])
    assert ZERO_REVIEW_CODES <= warning_codes(audit)
    assert not audit['blocking_issues']


@pytest.mark.parametrize('sql,code', [
    (STORED_MEAN, STORED_CODE), (PRICE_FILTERED, DENOMINATOR_CODE),
])
def test_zero_review_measurement_gap_reaches_the_collaboration_helper(database, sql, code):
    model = Model(reply('Suggested query: ' + CORRECT + ';', ['O1', 'O2', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(products)')
        observe_sql(session, database, 'PRAGMA table_info(reviews)')
        observe_sql(session, database, sql)
        result = session.brief()
        assert result is not None and result.status == 'ok'
        assert CORRECT in result.message
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        request = prompt_request(model).casefold()
        assert code in request or ('review' in request and 'price' in request)
        assert 'zero' in request or '= 0' in request
        assert session.observation_count == 3
        assert session.brief() is None
        observe_sql(session, database, CORRECT)
        assert session.observation_count == 4
        assert database.execute(CORRECT).fetchone() == (3, 1, 33.33)
    assert len(model.requests) == session.model_calls == 1


@pytest.mark.parametrize('sql', [
    CORRECT,
    PRICE_COUNTS + 'WHERE (SELECT COUNT(*) FROM reviews r WHERE r.product_id=p.product_id)=0',
    ('WITH absent AS (SELECT p.product_id, p.price FROM products p '
     'LEFT JOIN reviews r ON r.product_id=p.product_id '
     'GROUP BY p.product_id HAVING COUNT(r.review_id)=0) '
     + PRICE_COUNTS.replace('FROM products p', 'FROM absent p')),
    ('WITH absent AS (SELECT p.product_id,p.price FROM products p WHERE ' + NO_REVIEWS + '), '
     'priced AS (SELECT * FROM absent WHERE price IS NOT NULL AND price<>0) '
     'SELECT (SELECT COUNT(*) FROM absent) AS denominator, '
     '(SELECT COUNT(*) FROM priced) AS numerator, '
     'ROUND(100.0*(SELECT COUNT(*) FROM priced)/NULLIF((SELECT COUNT(*) FROM absent),0),2) '
     'AS percentage'),
])
def test_real_zero_review_counts_and_null_safe_anti_joins_are_not_misdiagnosed(database, sql):
    assert database.execute(sql).fetchone() == (3, 1, 33.33)
    contract = build_task_contract(TASK)
    audit = assess_query(contract, sql, [])
    assert not audit['blocking_issues']
    assert not warning_codes(audit) & ZERO_REVIEW_CODES
    observed = receipt(database, sql)
    final = assess_answer(contract, '33.33', [observed])
    assert not final['blocking_issues']
    assert not warning_codes(final) & ZERO_REVIEW_CODES


@pytest.mark.parametrize('sql', [
    'SELECT product_id,avg_rtg FROM products WHERE avg_rtg=0 LIMIT 5',
    'SELECT AVG(price) FROM products WHERE avg_rtg=0',
])
def test_stored_mean_profiles_remain_exploratory(database, sql):
    contract = build_task_contract(TASK)
    audit = assess_query(contract, sql, [])
    assert not audit['blocking_issues']
    assert not warning_codes(audit) & ZERO_REVIEW_CODES


def test_price_eligible_denominator_is_preserved_when_the_original_task_requests_it(database):
    task = ('Among products with a price listed (non-NULL, non-zero), '
            'what percentage have zero reviews? Round to 2 decimal places.')
    sql = ('SELECT ROUND(100.0*SUM(CASE WHEN ' + NO_REVIEWS
           + ' THEN 1 ELSE 0 END)/COUNT(*),2) AS percentage '
           'FROM products p WHERE p.price IS NOT NULL AND p.price<>0')
    assert database.execute(sql).fetchone() == (50.0,)
    audit = assess_query(build_task_contract(task), sql, [])
    assert not audit['blocking_issues']
    assert not warning_codes(audit) & ZERO_REVIEW_CODES
