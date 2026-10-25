"""Rating population corrections through the normal collaboration Interface."""

import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, prompt_target, reply


TASK = ('For active office products still in the catalog, bucket list price into four bands: '
        'under $15, $15 up to $30, $30 up to $60, and $60 or more. Within each band, take '
        'the average star rating among verified-purchase reviews only. What is the gap '
        'between the best and worst of those four band-level averages? Round to 2 decimal places.')
CORRECT = (
    'WITH band_averages AS (SELECT CASE WHEN p.price<15 THEN 0 WHEN p.price<30 THEN 1 '
    'WHEN p.price<60 THEN 2 ELSE 3 END AS band, AVG(r.rating) AS avg_rating '
    'FROM products p JOIN reviews r ON p.product_id=r.product_id '
    'WHERE p.active=1 AND r.verified=1 AND p.price IS NOT NULL GROUP BY band) '
    'SELECT ROUND(MAX(avg_rating)-MIN(avg_rating),2) AS gap FROM band_averages'
)
WRONG = (
    'SELECT CASE WHEN price BETWEEN 0 AND 15 THEN 0 WHEN price BETWEEN 15 AND 30 THEN 1 '
    'WHEN price BETWEEN 30 AND 60 THEN 2 ELSE 3 END AS band, AVG(avg_rtg) '
    'FROM products WHERE product_id IN '
    '(SELECT product_id FROM reviews WHERE verified=1) GROUP BY band'
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE products(product_id TEXT PRIMARY KEY, price REAL, avg_rtg REAL, active INTEGER);'
            'CREATE TABLE reviews(product_id TEXT, rating REAL, verified INTEGER);'
            "INSERT INTO products VALUES ('a',14,1,1),('b',14,5,1),('c',15,1,1),"
            "('d',30,5,1),('e',60,1,1),('archived',14,5,0);"
            "INSERT INTO reviews VALUES ('a',1,1),('a',1,1),('a',1,1),('b',5,1),"
            "('c',4,1),('c',1,0),('d',3,1),('e',5,1),('e',1,0),('archived',5,1);"
        )
        yield connection


def test_product_mean_correction_preserves_review_weights_status_and_band_edges(database):
    model = Model(reply('Suggested query: ' + CORRECT + ';', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, WRONG)
        result = session.brief()
        assert result.status == 'ok' and CORRECT in result.message
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        request = prompt_request(model)
        assert 'review' in request and 'product' in request
        assert 'active/catalog status' in request and 'inclusive boundary' in request
        assert 'review_rating_grain_unresolved' in request or 'stored' in request.lower()
        assert session.brief() is None
        observe_sql(session, database, CORRECT)
        assert session.brief() is None
        assert database.execute(CORRECT).fetchone() == (3.0,)
        rows = database.execute(CORRECT.replace(
            'SELECT ROUND(MAX(avg_rating)-MIN(avg_rating),2) AS gap FROM band_averages',
            'SELECT band, avg_rating FROM band_averages ORDER BY band')).fetchall()
        assert rows == [(0, 2.0), (1, 4.0), (2, 3.0), (3, 5.0)]
        assert database.execute(CORRECT.replace('p.active=1 AND ', '')).fetchone() == (2.4,)
        assert database.execute(CORRECT.replace('r.verified=1 AND ', '')).fetchone() != (3.0,)
        assert database.execute(CORRECT.replace('AVG(r.rating)', 'AVG(p.avg_rtg)')).fetchone() != (3.0,)
    assert len(model.requests) == session.model_calls == 1


@pytest.mark.parametrize('sql', [
    'PRAGMA table_info(products)',
    'SELECT COUNT(*) FROM products',
    'SELECT product_id, avg_rtg FROM products LIMIT 5',
    'SELECT AVG(price) FROM products WHERE avg_rtg>4',
])
def test_exploration_does_not_trigger_rating_statistic_gap(database, sql):
    model = Model()
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, sql)
        prepared = prepare_turn(TASK, 'What is unresolved?', receipts=session.public_receipts,
                                sources={})
        assert prepared['gap'] is None or prepared['gap']['reason'] != 'task_statistic_gap'
    assert model.requests == []


def test_missing_verified_predicate_is_in_the_same_rating_gap(database):
    model = Model(reply('Suggested query: ' + CORRECT + ';', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'SELECT AVG(rating) FROM reviews')
        result = session.brief()
        assert result.status == 'ok'
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        assert 'verification predicate' in prompt_request(model)
    assert session.model_calls == 1


def test_helper_cannot_repeat_stored_product_mean_as_review_rating_repair(database):
    model = Model(reply('Suggested query: ' + WRONG + ';', ['O1']),
                  reply('Suggested query: ' + CORRECT + ';', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, WRONG)
        result = session.brief()
        assert result.status == 'ok' and CORRECT in result.message
        assert result.cost['model_calls'] == 2 and session.report()['requests'] == 1
        assert session.observation_count == 1


INDEPENDENT_BANDS = (
    'SELECT AVG(CASE WHEN p.price<15 THEN r.rating END), '
    'AVG(CASE WHEN p.price BETWEEN 15 AND 30 THEN r.rating END), '
    'AVG(CASE WHEN p.price BETWEEN 30 AND 60 THEN r.rating END), '
    'AVG(CASE WHEN p.price>=60 THEN r.rating END) '
    'FROM products p JOIN reviews r ON p.product_id=r.product_id '
    'WHERE p.active=1 AND r.verified=1'
)


@pytest.mark.parametrize('sql, diagnostic', [
    (CORRECT.replace('p.active=1 AND ', ''), 'active/catalog status predicate'),
    (CORRECT.replace('r.verified=1 AND ', ''), 'verification predicate'),
    (INDEPENDENT_BANDS, 'inclusive boundary'),
])
def test_rating_repair_preserves_the_remaining_population_and_independent_band_conditions(database, sql, diagnostic):
    def repair(messages):
        feedback = json.loads(messages[-1]['content'])['observation']['error']
        assert diagnostic in feedback
        return reply('The previous measurement lost a requested condition. Suggested query: ' + CORRECT + ';', ['O1'])

    model = Model(reply('Suggested query: ' + sql + ';', ['O1']), repair)
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, WRONG)
        result = session.brief()
        assert result.status == 'ok' and CORRECT in result.message
        assert result.cost['model_calls'] == 2 and session.report()['requests'] == 1
        assert session.observation_count == 1


@pytest.mark.parametrize('sql', [
    'PRAGMA table_info(products)',
    'SELECT p.product_id, p.active, r.verified, r.rating FROM products p '
    'JOIN reviews r ON p.product_id=r.product_id LIMIT 5',
    'SELECT COUNT(*) FROM reviews WHERE verified=1',
    'SELECT AVG(price) FROM products WHERE avg_rtg>4',
    'SELECT CASE WHEN p.price BETWEEN 0 AND 15 THEN 0 '
    'WHEN p.price BETWEEN 15 AND 30 THEN 1 WHEN p.price BETWEEN 30 AND 60 THEN 2 '
    'ELSE 3 END AS band, AVG(r.rating) FROM products p '
    'JOIN reviews r ON p.product_id=r.product_id '
    'WHERE p.active=1 AND r.verified=1 GROUP BY band',
])
def test_rating_gap_allows_probes_and_does_not_treat_single_ordered_case_as_independent_means(database, sql):
    model = Model(reply('Suggested query: ' + sql + ';', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, WRONG)
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        assert session.observation_count == 1


def test_failed_conditional_product_average_preserves_review_population_before_field_repair(database):
    database.execute('ALTER TABLE products ADD COLUMN price_usd REAL')
    sql = ('SELECT AVG(CASE WHEN price<15 THEN avg_rtg END), '
           'AVG(CASE WHEN price BETWEEN 15 AND 30 THEN avg_rtg END), '
           'AVG(CASE WHEN price BETWEEN 30 AND 60 THEN avg_rtg END), '
           'AVG(CASE WHEN price>=60 THEN avg_rtg END) '
           'FROM products WHERE verified=1')
    model = Model(reply('The review flag belongs on review rows. '
                        'Suggested query: PRAGMA table_info(reviews);', ['O1', 'O2']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(products)')
        failed = observe_sql(session, database, sql)
        assert 'no such column: verified' in failed
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        request = prompt_request(model)
        assert 'no such column: verified' in request
        assert 'A missing review flag on a product table' in request
        assert 'not deleting the filter' in request
        assert 'overlap' in request.lower() and 'active' in request
        assert session.observation_count == 2


def test_all_null_review_means_request_population_evidence_instead_of_a_zero_gap(database):
    sql = INDEPENDENT_BANDS.replace('r.verified=1', 'r.verified=7').replace(
        'BETWEEN 15 AND 30', '>=15 AND p.price<30').replace(
        'BETWEEN 30 AND 60', '>=30 AND p.price<60')
    model = Model(reply('The averages are unavailable. Suggested query: '
                        'SELECT verified, COUNT(*), COUNT(rating) FROM reviews GROUP BY verified;', ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observation = observe_sql(session, database, sql)
        assert 'NULL | NULL | NULL | NULL' in observation
        result = session.brief()
        assert result.status == 'ok' and result.cost['model_calls'] == 1
        request = prompt_request(model)
        assert 'all NULL, not zero' in request
        assert 'joined population' in request and 'shared column names' in request
        assert prompt_target(model)['gap']['reason'] == 'task_statistic_gap'
        assert session.observation_count == 1


def test_a_measured_zero_review_gap_does_not_trigger_null_population_help(database):
    model = Model()
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, CORRECT.replace('MAX(avg_rating)-MIN(avg_rating)',
                                                       'MIN(avg_rating)-MIN(avg_rating)'))
        assert session.brief() is None
    assert model.requests == []
