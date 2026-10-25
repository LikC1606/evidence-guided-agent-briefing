"""Actual link comparisons keep their objective after an enlarged prefix."""

import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import normalize_sql
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_query_focus import historical_source, receipt


DESCRIPTION = ('\n\nYou have access to a SQLite database with three separate product datasets. '
               'Each dataset has its own set of tables.')
TASK = ('How many office product reviews were posted in calendar year 2022 for products '
        'whose catalog list price is strictly between $20 and $200?' + DESCRIPTION)
CONVERSION = ("SELECT ts,datetime(ts,'unixepoch') AS seconds_date,"
              "datetime(ts/1000.0,'unixepoch') AS milliseconds_date FROM feedback_rows LIMIT 5;")
COMPARISON = (
    'SELECT r.id AS review_row_id,r.item_id AS link_1,r.ref_id AS link_2,r.ttl AS review_title,'
    'substr(r.body,1,240) AS review_excerpt,p1.ref_id AS product_key_1,p1.ttl AS product_title_1,'
    'p1.prc AS product_price_1,p2.ref_id AS product_key_2,p2.ttl AS product_title_2,'
    'p2.prc AS product_price_2 FROM feedback_rows r '
    'LEFT JOIN catalog_entries p1 ON r.item_id=p1.ref_id '
    'LEFT JOIN catalog_entries p2 ON r.ref_id=p2.ref_id '
    'WHERE r.item_id IS NOT r.ref_id ORDER BY r.id LIMIT 5;'
)
COVERAGE = (
    'SELECT COUNT(*) AS review_rows,'
    'SUM(EXISTS(SELECT 1 FROM catalog_entries p WHERE p.ref_id=r.item_id)) AS item_matches,'
    'SUM(EXISTS(SELECT 1 FROM catalog_entries p WHERE p.ref_id=r.ref_id)) AS ref_matches '
    'FROM feedback_rows r;'
)
MEASUREMENT = (
    'SELECT COUNT(*) FROM feedback_rows r JOIN catalog_entries p ON r.ref_id=p.ref_id '
    "WHERE p.prc>20 AND p.prc<200 AND r.ts>=strftime('%s','2022-01-01')*1000 "
    "AND r.ts<strftime('%s','2023-01-01')*1000;"
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL,main_cat TEXT);'
            "INSERT INTO catalog_entries VALUES ('A','Wall key and mail rack',18.76,'Office'),"
            "('B','Office chair caster wheels',30,'Office'),('C','Laminating pouches',20,'Office'),"
            "('D','Desk organizer',200,'Office'),('E','Ring binder',35,'Office');"
            'CREATE TABLE feedback_rows(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,'
            'ttl TEXT,body TEXT,ts INTEGER);'
            "INSERT INTO feedback_rows VALUES (1,'old-A','A','Sturdy key rack','The key hooks hold our mail.',1640995200000),"
            "(2,'old-B','B','Rolls smoothly','These wheels fit my office chair.',1640995200000),"
            "(3,'old-C','C','Good pouches','The laminating pouches have no bubbles.',1651363200000),"
            "(4,'old-D','D','Organized desk','My desk organizer is useful.',1651363200000),"
            "(5,'old-E','E','Good binder','The rings work well.',1672531199999),"
            "(6,'old-E','E','Good binder','New year review.',1672531200000);"
            'CREATE TABLE other_catalog(ref_id TEXT PRIMARY KEY,ttl TEXT,prc INTEGER,prc_usd REAL);'
            "INSERT INTO other_catalog VALUES ('U','USB cable',1000,10);"
        )
        yield db


def observed(db):
    return [receipt(db, 'PRAGMA table_info(catalog_entries)'),
            receipt(db, 'PRAGMA table_info(feedback_rows)'), receipt(db, CONVERSION)]


def prepare(observations, **kwargs):
    return prepare_turn(TASK, 'Advance the actual comparison.', receipts=observations,
                        sources=kwargs.pop('sources', {}), automatic=True, **kwargs)


@pytest.mark.parametrize('sql', [COMPARISON, COVERAGE])
def test_latest_repeated_comparison_or_coverage_keeps_relation_target(database, sql):
    enlarged = sql.replace('LIMIT 5', 'LIMIT 20')
    assert normalize_sql(sql) == normalize_sql(enlarged)
    observations = [*observed(database), receipt(database, sql), receipt(database, enlarged)]
    history = {'Q0:O1': historical_source(receipt(database, 'PRAGMA table_info(other_catalog)'))}
    prepared = prepare(observations, sources=history, new_historical_ids=set(), new_receipt_ids={'O5'})
    assert prepared['progress_index']['repeated_queries'][-1] == {
        'source_id': 'O5', 'previous_source_id': 'O4'}
    gap = prepared['gap']
    assert gap['decision'] == 'product_review_relation'
    assert 'O5' in gap['source_ids']
    assert 'other_catalog' not in gap['objective']
    assert not any(key in gap for key in ('dataset_observation', 'price_coverage_observation',
                                          'price_relationship_observation'))
    assert 'O5' in prepared['brief_support']['new_source_ids']


def test_comparison_calls_for_examples_then_measurement_with_existing_conditions(database):
    rows = database.execute(COMPARISON).fetchall()
    assert rows[0][3] == 'Sturdy key rack' and rows[0][5:8] == (None, None, None)
    assert rows[0][9] == 'Wall key and mail rack'
    assert rows[1][3] == 'Rolls smoothly' and rows[1][5:8] == (None, None, None)
    assert rows[1][9] == 'Office chair caster wheels'
    prepared = prepare([*observed(database), receipt(database, COMPARISON)], new_receipt_ids={'O4'})
    gap = prepared['gap']
    assert gap['decision'] == 'product_review_relation'
    objective = gap['objective']
    assert 'exactly two short row locators' in objective
    assert 'BOTH candidate product titles/prices' in objective and 'NULL matches' in objective
    assert 'working link interpretation' in objective and 'DIFFERENT measurement' in objective
    assert '1-2 short sentences TOTAL' in objective and 'Do not copy full product/review titles' in objective
    assert 'Lead with one complete Suggested query:' in objective
    assert 'Increasing LIMIT over the same ORDER BY' in objective
    assert 'Reuse the observed time conversion at ["O3"]' in objective
    assert 'half-open >= year-start and < next-year-start' in objective
    assert 'product-price comparisons > 20 and < 200' in objective
    assert database.execute(MEASUREMENT).fetchone()[0] == 2
    # The real fixture distinguishes strict boundaries and the next-year boundary.
    assert database.execute(MEASUREMENT.replace('p.prc>20 AND p.prc<200', 'p.prc BETWEEN 20 AND 200')).fetchone()[0] == 4
    assert database.execute(MEASUREMENT.replace("r.ts<strftime('%s','2023-01-01')", "r.ts<=strftime('%s','2023-01-01')")).fetchone()[0] == 3


def test_actual_brief_keeps_working_interpretation_after_actor_enlarges_prefix(database):
    interpretation = (
        'Suggested query: ' + MEASUREMENT + '\n'
        'Review 1 agrees with key-rack content and review 2 with chair-wheel content through ref_id; '
        'both item_id alternatives are NULL, supporting ref_id as a working interpretation within this sample.')
    model = Model(reply('Suggested query: ' + COMPARISON, ['O1', 'O2', 'O3']),
                  reply(interpretation, ['O3', 'O4']), reply(interpretation, ['O3', 'O5']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, database, 'PRAGMA table_info(feedback_rows)')
        observe_sql(session, database, CONVERSION)
        assert session.brief() is not None
        observe_sql(session, database, COMPARISON)
        assert session.brief() is not None
        observe_sql(session, database, COMPARISON.replace('LIMIT 5', 'LIMIT 20'))
        result = session.brief()
        assert result is not None and result.status == 'ok' and MEASUREMENT in result.message
        assert session.domain._reply_context[2]['decision'] == 'product_review_relation'
        request = prompt_request(model, turn=2)
        assert 'exactly two short row locators' in request
        assert 'Office chair caster wheels' in json.dumps(model.requests[2])
        assert all(title not in result.message for title in ('Office chair caster wheels', 'Wall key and mail rack'))
        action = session.domain.proposed_observation(result.message)
        assert action is not None and action['action'] == 'QUERY'
        assert database.execute(action['content']).fetchone()[0] == 2
        assert session.observation_count == 5 and session.brief() is None
        assert len(model.requests) == session.requests == 3


@pytest.mark.parametrize('latest_kind', ['repeat', 'error'])
def test_unrelated_repeat_or_error_cannot_be_taken_over_by_old_relation(database, latest_kind):
    ordinary = 'SELECT ttl,prc FROM catalog_entries ORDER BY ref_id LIMIT 2;'
    observations = [*observed(database), receipt(database, COMPARISON), receipt(database, ordinary)]
    observations.append(receipt(database, ordinary) if latest_kind == 'repeat' else {
        'action': {'action': 'QUERY', 'content': 'SELECT missing FROM catalog_entries'},
        'observation': 'Query result:\n\nERROR: no such column: missing'})
    # A still-fresh older comparison must not let an unrelated latest result steal the target.
    prepared = prepare(observations, new_receipt_ids={'O4', 'O6'})
    assert prepared['gap']['reason'] == ('repeated_query' if latest_kind == 'repeat' else 'error')
    assert prepared['gap'].get('decision') != 'product_review_relation'


def test_no_fresh_comparison_result_does_not_restart_the_relation_objective(database):
    prepared = prepare([*observed(database), receipt(database, COMPARISON),
                        receipt(database, COMPARISON.replace('LIMIT 5', 'LIMIT 20'))],
                       new_historical_ids=set(), new_receipt_ids=set())
    assert prepared['gap'] is None


@pytest.mark.parametrize('unavailable', [{'status': 'stale'}, {'truncated': True}])
def test_repeated_comparison_does_not_reactivate_unavailable_schema(database, unavailable):
    schema = receipt(database, 'PRAGMA table_info(catalog_entries)')
    history = {'Q0:O1': {**historical_source(schema), **unavailable}}
    prepared = prepare([*observed(database)[1:], receipt(database, COMPARISON),
                        receipt(database, COMPARISON.replace('LIMIT 5', 'LIMIT 20'))],
                       sources=history, new_historical_ids=set(), new_receipt_ids={'O4'})
    assert not any(item['decision'] == 'product_review_relation' for item in prepared['property_decisions'])


def test_objective_uses_the_original_task_bounds_instead_of_fixture_constants(database):
    task = TASK.replace('2022', '2024').replace('$200', '$90').replace('$20', '$30')
    prepared = prepare_turn(task, 'Advance the comparison.', sources={},
                            receipts=[*observed(database), receipt(database, COMPARISON)],
                            automatic=True, new_receipt_ids={'O4'})
    assert 'product-price comparisons > 30 and < 90' in prepared['gap']['objective']
    assert '> 20 and < 200' not in prepared['gap']['objective']
