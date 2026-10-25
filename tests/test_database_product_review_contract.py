"""Public product/review conditions across exploration and answer seams."""

import sqlite3

import pytest

from scripts.database_task_contract import assess_answer, assess_query, build_task_contract


PRODUCT_TASK = ('How many electronics products priced above $50 have at least 5 reviews '
                'and an average review rating below 3.0?')
DIFFERENCE_TASK = ('For how many office products does the stored average rating differ from '
                   'the actual mean of its review scores by more than 1 full star?')
PRODUCT_SQL = ('SELECT COUNT(*) FROM (SELECT p.product_id FROM products p JOIN reviews r '
               'ON r.product_id=p.product_id WHERE p.price>50 GROUP BY p.product_id '
               'HAVING COUNT(*)>=5 AND AVG(r.rating)<3.0)')
DIFFERENCE_SQL = ('SELECT COUNT(*) FROM products p WHERE ABS(p.avg_rating - '
                  '(SELECT AVG(r.rating) FROM reviews r WHERE r.product_id=p.product_id))>1')


def receipt(database, sql, index=1):
    cursor = database.execute(sql)
    headers = [column[0] for column in cursor.description]
    rows = cursor.fetchall()
    observation = 'Query result:\n\n' + ' | '.join(headers) + '\n' + '+'.join('----' for _ in headers) + '\n'
    observation += '\n'.join(' | '.join(str(value) for value in row) for row in rows)
    return {'evidence_id': f'Q0:O{index}', 'action': {'action': 'QUERY', 'content': sql},
            'observation': observation}


def codes(report, key='warnings'):
    return {issue['code'] for issue in report[key]}


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE products(product_id TEXT PRIMARY KEY, price REAL, avg_rating REAL);'
            'CREATE TABLE reviews(review_id INTEGER PRIMARY KEY, product_id TEXT, rating REAL);'
        )
        # Boundaries matter: five reviews, mean exactly three, difference
        # exactly one, and prices at both strict interval endpoints.
        for product, price, stored, ratings in [
            ('five', 60, 4, [2]*5), ('six', 70, 4, [2]*6),
            ('mean_edge', 80, 4, [3]*5), ('price_edge', 50, 4, [2]*5),
            ('low', 20, 2, [2]), ('high', 200, 2, [2]),
        ]:
            connection.execute('INSERT INTO products VALUES(?,?,?)', (product, price, stored))
            connection.executemany('INSERT INTO reviews(product_id,rating) VALUES(?,?)',
                                   [(product, value) for value in ratings])
        yield connection


def test_task_keeps_per_product_conditions_and_original_thresholds():
    contract = build_task_contract(PRODUCT_TASK)
    conditions = contract['required']['product_review_conditions']
    assert contract['grain'] == 'products' and contract['statistic'] == 'count'
    assert (conditions['review_count']['operator'], conditions['review_count']['value']) == ('>=', '5')
    assert (conditions['review_mean']['operator'], conditions['review_mean']['value']) == ('<', '3.0')
    assert {item['id'] for item in contract['checklist']} >= {
        'per_product_review_count', 'per_product_review_mean'}
    assert conditions['review_count']['task_excerpt'] in PRODUCT_TASK
    difference = build_task_contract(DIFFERENCE_TASK)
    bound = difference['required']['product_review_conditions']['stored_mean_difference']
    assert bound['absolute'] and (bound['operator'], bound['value']) == ('>', '1')
    other = build_task_contract('How many products have at least ten customer reviews and a mean review score under 2.5?')
    assert other['required']['product_review_conditions']['review_count']['value'] == '10'
    assert other['required']['product_review_conditions']['review_mean']['value'] == '2.5'
    assert not build_task_contract('How many reviews have a rating below 3?')['required']['product_review_conditions']


@pytest.mark.parametrize('correct,wrong,task,code', [
    (PRODUCT_SQL, PRODUCT_SQL.replace('COUNT(*)>=5', 'COUNT(*)>5'), PRODUCT_TASK,
     'per_product_review_count_bound_mismatch'),
    (PRODUCT_SQL, PRODUCT_SQL.replace('AVG(r.rating)<3.0', 'AVG(r.rating)<=3.0'), PRODUCT_TASK,
     'per_product_review_mean_bound_mismatch'),
    (DIFFERENCE_SQL, DIFFERENCE_SQL.replace('))>1', '))>=1'), DIFFERENCE_TASK,
     'per_product_stored_mean_difference_bound_mismatch'),
])
def test_actual_boundary_errors_remain_explorable_but_final_count_is_rejected(database, correct, wrong, task, code):
    contract = build_task_contract(task)
    assert database.execute(correct).fetchone() != database.execute(wrong).fetchone()
    proposed = assess_query(contract, wrong, [])
    assert not proposed['blocking_issues'] and code in codes(proposed)
    wrong_receipt = receipt(database, wrong)
    answer = str(database.execute(wrong).fetchone()[0])
    assert code in codes(assess_answer(contract, answer, [wrong_receipt]), 'blocking_issues')
    corrected = receipt(database, correct, 2)
    result = assess_answer(contract, str(database.execute(correct).fetchone()[0]), [wrong_receipt, corrected])
    assert not result['blocking_issues']


def test_equivalent_integer_count_and_cte_or_correlated_forms_are_legal(database):
    contract = build_task_contract(PRODUCT_TASK)
    queries = [PRODUCT_SQL.replace('COUNT(*)>=5', 'COUNT(*)>4'),
               'WITH qualifying AS (' + PRODUCT_SQL.partition('FROM (')[2][:-1] + ') SELECT COUNT(*) FROM qualifying',
               ('SELECT COUNT(*) FROM products p WHERE p.price>50 '
                'AND (SELECT COUNT(*) FROM reviews r WHERE r.product_id=p.product_id)>=5 '
                'AND (SELECT AVG(r.rating) FROM reviews r WHERE r.product_id=p.product_id)<3')]
    for sql in queries:
        assert database.execute(sql).fetchone() == database.execute(PRODUCT_SQL).fetchone()
        assert not assess_query(contract, sql, [])['blocking_issues']
        assert not assess_answer(contract, '2', [receipt(database, sql)])['blocking_issues']


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM products',
    'SELECT product_id, avg_rating FROM products LIMIT 5',
    'SELECT product_id, COUNT(*), AVG(rating) FROM reviews GROUP BY product_id',
    'SELECT product_id, COUNT(*) FROM reviews GROUP BY product_id HAVING COUNT(*)>5',
])
def test_exploratory_profiles_are_never_vetoed(database, sql):
    contract = build_task_contract(PRODUCT_TASK)
    assert not assess_query(contract, sql, [])['blocking_issues']
    assert not assess_answer(contract, '1', [receipt(database, sql)])['blocking_issues']


def test_missing_actual_mean_or_opaque_alias_is_only_a_diagnostic(database):
    contract = build_task_contract(DIFFERENCE_TASK)
    database.execute('ALTER TABLE products ADD COLUMN other_avg REAL DEFAULT 2')
    sql = 'SELECT COUNT(*) FROM products WHERE ABS(avg_rating-other_avg)>1'
    audit = assess_answer(contract, '1', [receipt(database, sql)])
    assert 'per_product_stored_mean_difference_unresolved' in codes(audit)
    assert not audit['blocking_issues']


def test_strict_price_endpoints_are_preserved_without_forbidding_profiles(database):
    contract = build_task_contract('How many product reviews have a price strictly between $20 and $200?')
    correct = ('SELECT COUNT(*) FROM reviews r JOIN products p ON p.product_id=r.product_id '
               'WHERE p.price>20 AND p.price<200')
    wrong = correct.replace('p.price>20 AND p.price<200', 'p.price BETWEEN 20 AND 200')
    assert database.execute(correct).fetchone() != database.execute(wrong).fetchone()
    assert not assess_query(contract, wrong, [])['blocking_issues']
    assert 'price_bound_mismatch' in codes(assess_answer(contract, '1', [receipt(database, wrong)]), 'blocking_issues')
    assert not assess_answer(contract, '1', [receipt(database, correct)])['blocking_issues']


def test_distinct_product_like_key_warns_and_unknown_linkage_never_vetoes(database):
    contract = build_task_contract('How many product reviews exist?')
    wrong = 'SELECT COUNT(DISTINCT product_id) FROM reviews'
    assert database.execute(wrong).fetchone() != database.execute('SELECT COUNT(*) FROM reviews').fetchone()
    audit = assess_answer(contract, '6', [receipt(database, wrong)])
    assert 'review_row_count_distinct_key_unresolved' in codes(audit)
    assert not audit['blocking_issues']
    assert 'review_row_count_distinct_key_unresolved' not in codes(
        assess_query(contract, 'SELECT COUNT(DISTINCT review_id) FROM reviews', []))


def test_averaging_stored_product_summaries_is_not_an_actual_review_mean(database):
    sql = ('SELECT COUNT(*) FROM products p WHERE ABS(p.avg_rating - '
           '(SELECT AVG(other.avg_rating) FROM products other))>=1')
    audit = assess_answer(build_task_contract(DIFFERENCE_TASK), '1', [receipt(database, sql)])
    assert 'per_product_stored_mean_difference_unresolved' in codes(audit)
    assert not audit['blocking_issues']


def test_inner_distinct_product_set_does_not_collapse_the_outer_review_count(database):
    sql = ('SELECT COUNT(*) FROM reviews WHERE product_id IN (SELECT product_id FROM reviews '
           'GROUP BY product_id HAVING COUNT(DISTINCT product_id)>0)')
    audit = assess_query(build_task_contract('How many reviews exist?'), sql, [])
    assert 'review_row_count_distinct_key_unresolved' not in codes(audit)


def test_public_primary_key_can_identify_review_rows_despite_product_like_spelling(database):
    database.execute('CREATE TABLE legacy_reviews(ref_id INTEGER PRIMARY KEY, rating REAL)')
    database.execute('INSERT INTO legacy_reviews VALUES(1,4)')
    schema = receipt(database, 'PRAGMA table_info(legacy_reviews)')
    sql = 'SELECT COUNT(DISTINCT ref_id) FROM legacy_reviews'
    assert 'review_row_count_distinct_key_unresolved' not in codes(
        assess_query(build_task_contract('How many reviews exist?'), sql, [schema]))
