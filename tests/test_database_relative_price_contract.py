"""Relative mean-price bounds retain their population and equality boundary."""

import sqlite3

import pytest

from scripts.database_task_contract import assess_answer, assess_query, build_task_contract


TASK = ('How many electronics products have a list price at least 15% higher than '
        'the mean list price across all electronics with a positive list price?')
QUERY = ('SELECT COUNT(*) FROM catalog WHERE prc > 0 AND prc >= '
         '(SELECT AVG(prc) * 1.15 FROM catalog WHERE prc > 0);')


def codes(report, key='warnings'):
    return {item['code'] for item in report[key]}


def receipt(db, sql):
    cursor = db.execute(sql)
    value, = cursor.fetchone()
    return {'action': {'action': 'QUERY', 'content': sql},
            'observation': f'Query result:\n\nCOUNT(*)\n--------\n{value}'}


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE catalog(prc REAL)')
        # The positive-price mean is exactly 20, whose 15%-higher boundary is
        # exactly 23 in this SQLite calculation. Zero/NULL do not enter it.
        db.executemany('INSERT INTO catalog VALUES(?)', [(17,), (20,), (23,), (0,), (None,)])
        yield db


@pytest.mark.parametrize('phrase,operator,multiplier', [
    ('at least 15% higher than the mean', '>=', '1.15'),
    ('more than 15 percent above the average', '>', '1.15'),
    ('at most 12.5% higher than the mean', '<=', '1.125'),
])
def test_relative_percentage_keeps_mean_population_and_operator(phrase, operator, multiplier):
    task = ('How many electronics products have a list price ' + phrase
            + ' list price across all electronics with a positive list price?')
    contract = build_task_contract(task)
    condition = contract['required']['relative_price_mean']
    assert condition['operator'] == operator and condition['multiplier'] == multiplier
    assert condition['population'] == 'positive_price_mean'
    assert contract['required']['price_bounds'] == []
    requirement = next(item for item in contract['checklist'] if item['id'] == 'relative_price_mean')
    assert operator + ' ' + multiplier in requirement['requirement']
    assert 'SAME price field' in requirement['requirement']
    assert 'positive price' in requirement['requirement']
    assert condition['task_excerpt'] in task


@pytest.mark.parametrize('task', [
    'How many products have a price at least 15% higher than the median price?',
    'How many products have a price at least 15 percent higher than another price?',
])
def test_unsupported_relative_meanings_never_become_absolute_prices(task):
    contract = build_task_contract(task)
    assert contract['required']['price_bounds'] == []
    assert 'relative_price_mean' not in contract['required']


def test_absolute_price_bound_remains_separate():
    contract = build_task_contract('How many products have a price at least $15?')
    assert contract['required']['price_bounds'][0]['operator'] == '>='
    assert contract['required']['price_bounds'][0]['value'] == '15'
    assert 'relative_price_mean' not in contract['required']
    mixed = build_task_contract(TASK[:-1] + ' and a price above $10?')
    assert mixed['required']['price_bounds'][0]['value'] == '10'
    assert mixed['required']['relative_price_mean']['multiplier'] == '1.15'


def test_actual_equal_boundary_changes_count_and_reaches_answer_review(database):
    contract = build_task_contract(TASK)
    strict = QUERY.replace('prc >=', 'prc >')
    assert database.execute('SELECT AVG(prc)*1.15 FROM catalog WHERE prc>0').fetchone() == (23.0,)
    assert database.execute(QUERY).fetchone() == (1,)
    assert database.execute(strict).fetchone() == (0,)
    query_audit = assess_query(contract, strict, [])
    assert not query_audit['blocking_issues']
    issue, = query_audit['warnings']
    assert issue['code'] == 'relative_price_mean_bound_mismatch' and issue['confidence'] == 'high'
    assert '> 1.15' in issue['message'] and '>= 1.15' in issue['message']
    assert 'relative_price_mean_bound_mismatch' in codes(
        assess_answer(contract, '0', [receipt(database, strict)]), 'blocking_issues')
    correct = assess_answer(contract, '1', [receipt(database, QUERY)])
    assert correct['blocking_issues'] == [] and correct['warnings'] == []
    assert 'price_bound_mismatch' not in codes(query_audit)


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) FROM catalog p WHERE p.prc>= '
    '(SELECT 1.15*AVG(q.prc) FROM catalog q WHERE q.prc>0)',
    'SELECT COUNT(*) FROM "catalog" AS p WHERE p."prc">='
    '(SELECT AVG(q."prc")*1.15 FROM "catalog" AS q WHERE q."prc">0.0) AND p."prc">0',
])
def test_clear_aliases_and_commuted_multiplier_preserve_the_same_condition(database, sql):
    contract = build_task_contract(TASK)
    assert database.execute(sql).fetchone() == (1,)
    assert assess_query(contract, sql, [])['warnings'] == []
    wrong = sql.replace('>=', '>')
    assert database.execute(wrong).fetchone() == (0,)
    assert 'relative_price_mean_bound_mismatch' in codes(assess_query(contract, wrong, []))


@pytest.mark.parametrize('sql', [
    QUERY.replace('WHERE prc > 0);', ');'),
    QUERY.replace('AVG(prc)', 'AVG(other_price)'),
    QUERY.replace('AVG(prc)', 'AVG(DISTINCT prc)'),
    QUERY.replace('AVG(prc) * 1.15', 'AVG(prc) * 1.05'),
    QUERY.replace('FROM catalog WHERE prc > 0);', 'FROM other_catalog WHERE prc > 0);'),
    'SELECT COUNT(*) FROM catalog p WHERE p.prc > '
    '(SELECT AVG(p.prc)*1.15 FROM catalog q WHERE q.prc>0)',
    'WITH m AS (SELECT AVG(prc)*1.15 AS threshold FROM catalog WHERE prc>0) '
    'SELECT COUNT(*) FROM catalog,m WHERE prc>0 AND prc>=threshold',
])
def test_ambiguous_population_or_complex_expression_stays_diagnostic(sql):
    audit = assess_query(build_task_contract(TASK), sql, [])
    assert audit['blocking_issues'] == []
    assert 'relative_price_mean_bound_mismatch' not in codes(audit)
    issue = next(item for item in audit['warnings'] if item['code'] == 'relative_price_mean_unresolved')
    assert issue['confidence'] == 'medium'


def test_profiles_remain_exploratory_and_strict_tasks_keep_their_own_boundary():
    contract = build_task_contract(TASK)
    assert assess_query(contract, 'SELECT COUNT(prc) FROM catalog', [])['warnings'] == []
    strict = build_task_contract(TASK.replace('at least', 'more than'))
    assert 'relative_price_mean_bound_mismatch' in codes(assess_query(strict, QUERY, []))
    assert assess_query(strict, QUERY.replace('prc >=', 'prc >'), [])['warnings'] == []
