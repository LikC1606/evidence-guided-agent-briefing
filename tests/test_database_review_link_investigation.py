"""Public candidate-link comparisons reach EGAB without certifying a key."""
import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = 'How many reviews are there for products whose price is strictly between $20 and $200?'
COMPARISON = (
    'SELECT r.id AS review_row_id,r.item_id AS link_1,r.ref_id AS link_2,r.ttl AS review_title,'
    'substr(r.body,1,240) AS review_excerpt,p1.ref_id AS product_key_1,p1.ttl AS product_title_1,'
    'p1.prc AS product_price_1,p2.ref_id AS product_key_2,p2.ttl AS product_title_2,'
    'p2.prc AS product_price_2 FROM feedback_rows r '
    'LEFT JOIN catalog_entries p1 ON p1.ref_id=r.item_id '
    'LEFT JOIN catalog_entries p2 ON p2.ref_id=r.ref_id '
    'WHERE r.item_id IS NOT r.ref_id ORDER BY r.id LIMIT 5;'
)
COUNT = ('SELECT COUNT(*) FROM feedback_rows r JOIN catalog_entries p ON p.ref_id=r.item_id '
         'WHERE p.prc>20 AND p.prc<200')


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
            "INSERT INTO catalog_entries VALUES('A','Refillable pen',30),('B','Notebook',10);"
            'CREATE TABLE feedback_rows(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,ttl TEXT,body TEXT,ts INTEGER);'
            "INSERT INTO feedback_rows VALUES(1,'A','B','Pen review','The refillable pen writes well.',1640995200000),"
            "(2,'B','A','Notebook review','This notebook has lined pages.',1651363200000);"
        )
        yield db


def structures(db):
    return [receipt(db, 'PRAGMA table_info(catalog_entries)'),
            receipt(db, 'PRAGMA table_info(feedback_rows)')]


def relation(prepared):
    return next((item for item in prepared['property_decisions']
                 if item['decision'] == 'product_review_relation'), None)


def test_two_fully_matching_keys_need_actual_records_and_the_result_continues_once(database):
    assert database.execute('SELECT COUNT(*) FROM feedback_rows WHERE item_id IN '
                            '(SELECT ref_id FROM catalog_entries)').fetchone()[0] == 2
    assert database.execute('SELECT COUNT(*) FROM feedback_rows WHERE ref_id IN '
                            '(SELECT ref_id FROM catalog_entries)').fetchone()[0] == 2
    assert database.execute(COUNT).fetchone()[0] == 1
    row = database.execute(COMPARISON).fetchone()
    assert row[5:] == ('A', 'Refillable pen', 30.0, 'B', 'Notebook', 10.0)
    model = Model(reply('Suggested query: ' + COMPARISON, ['O1', 'O2']),
                  reply('The two keys can match different products; the observed review text '
                        'supports interpreting this sample, while a table-wide association remains unresolved.',
                        ['O1', 'O2', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, database, 'PRAGMA table_info(feedback_rows)')
        first = session.brief()
        assert first is not None and first.status == 'ok'
        request = prompt_request(model)
        assert 'product_review_relation' in request
        assert 'coverage' in request and 'do not establish' in request
        assert 'review_excerpt' in request and 'LIMIT 5' in request
        assert session.brief() is None
        observe_sql(session, database, COMPARISON)
        second = session.brief()
        assert second is not None and second.status == 'ok'
        target = session.domain._reply_context[2]
        decision = next(item for item in session.domain._reply_context[3]
                        if item['decision'] == 'product_review_relation')
        assert target['decision'] == 'product_review_relation'
        assert decision['state'] == 'comparison_observed'
        assert decision['comparison_source_ids'] == ['O3']
        assert 'Interpret the actual comparison' in target['objective']
        assert 'Refillable pen' in json.dumps(model.requests[1])
        assert session.observation_count == 3 and session.brief() is None
    assert len(model.requests) == 2


def test_observed_declared_foreign_key_is_used_before_lexical_candidates(database):
    database.execute('ALTER TABLE feedback_rows RENAME TO archived_rows')
    database.execute('CREATE TABLE feedback_rows(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT '
                     'REFERENCES catalog_entries(ref_id),ttl TEXT,body TEXT,ts INTEGER)')
    observations = [*structures(database), receipt(database, 'PRAGMA foreign_key_list(feedback_rows)')]
    prepared = prepare_turn(TASK, 'Help.', receipts=observations, sources={})
    decision = relation(prepared)
    assert decision and decision['state'] == 'declared_relation_available'
    assert decision['declared_relations'][0]['columns'] == ['ref_id']
    assert decision['declared_relations'][0]['referenced_columns'] == ['ref_id']
    assert 'O3' in decision['source_ids']
    assert 'declared foreign key' in decision['objective']
    assert 'Do not request another schema' in decision['objective']


def test_observed_full_coverage_still_requests_disagreement_records(database):
    coverage = (
        'SELECT COUNT(*) AS review_rows,'
        'SUM(EXISTS(SELECT 1 FROM catalog_entries p WHERE p.ref_id=r.item_id)) AS item_matches,'
        'SUM(EXISTS(SELECT 1 FROM catalog_entries p WHERE p.ref_id=r.ref_id)) AS ref_matches '
        'FROM feedback_rows r;'
    )
    assert database.execute(coverage).fetchone() == (2, 2, 2)
    prepared = prepare_turn(TASK, 'Help.', receipts=[*structures(database), receipt(database, coverage)],
                            sources={}, automatic=True, new_receipt_ids={'O3'})
    decision = relation(prepared)
    assert decision['state'] == 'coverage_observed'
    assert decision['coverage_source_ids'] == ['O3']
    assert not decision['comparison_source_ids']
    assert prepared['gap']['decision'] == 'product_review_relation'
    assert '100% coverage' in prepared['gap']['objective']
    assert 'LIMIT 5' in prepared['gap']['objective']


@pytest.mark.parametrize('task', [
    'How many reviews exist?', 'What is the median product price?',
    'Inspect the observed structures.', 'How many reviews were posted in 2022?',
])
def test_unrelated_tasks_do_not_invent_product_review_relation(database, task):
    assert relation(prepare_turn(task, 'Help.', receipts=structures(database), sources={})) is None


def test_one_candidate_or_missing_row_or_product_primary_key_stays_outside_this_investigation(database):
    for table in ('single_link', 'no_row_key', 'no_product_key'):
        database.execute({
            'single_link': 'CREATE TABLE single_link(id INTEGER PRIMARY KEY,item_id TEXT,body TEXT)',
            'no_row_key': 'CREATE TABLE no_row_key(id INTEGER,item_id TEXT,ref_id TEXT,body TEXT)',
            'no_product_key': 'CREATE TABLE no_product_key(ref_id TEXT,ttl TEXT,prc REAL)',
        }[table])
    for product, review in [('catalog_entries', 'single_link'), ('catalog_entries', 'no_row_key'),
                            ('no_product_key', 'feedback_rows')]:
        prepared = prepare_turn(TASK, 'Help.', sources={}, receipts=[
            receipt(database, 'PRAGMA table_info(' + product + ')'),
            receipt(database, 'PRAGMA table_info(' + review + ')')])
        assert relation(prepared) is None


def test_more_than_two_candidate_links_are_not_silently_reduced_to_two(database):
    database.execute('ALTER TABLE feedback_rows ADD COLUMN product_id TEXT')
    assert relation(prepare_turn(TASK, 'Help.', receipts=structures(database), sources={})) is None


@pytest.mark.parametrize('unavailable', [{'truncated': True}, {'outcome': 'error'}])
def test_incomplete_or_failed_historical_structure_does_not_supply_relation(database, unavailable):
    product, review = structures(database)
    sources = {'Q0:O1': {**historical_source(product), **unavailable}}
    prepared = prepare_turn(TASK, 'Help.', receipts=[review, receipt(database, COUNT)], sources=sources,
                            automatic=True, new_receipt_ids={'O2'})
    assert relation(prepared) is None


def test_current_pair_reuses_eligible_historical_schema_and_avoids_other_price_objectives(database):
    product, review = structures(database)
    database.execute('CREATE TABLE other_catalog(ref_id TEXT PRIMARY KEY,ttl TEXT,prc INTEGER,prc_usd REAL)')
    history = {'Q0:O1': historical_source(product), 'Q0:O2': historical_source(review),
               'Q0:O3': historical_source(receipt(database, 'PRAGMA table_info(other_catalog)'))}
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, COUNT)], sources=history,
                            automatic=True, new_historical_ids=set(), new_receipt_ids={'O1'})
    decision = relation(prepared)
    assert decision and decision['product_table'] == 'catalog_entries'
    assert prepared['gap']['decision'] == 'product_review_relation'
    assert {'Q0:O1', 'Q0:O2', 'O1'} <= set(prepared['gap']['source_ids'])
    assert {'Q0:O1', 'Q0:O2'} <= set(prepared['historical_source_ids'])
    assert 'other_catalog' not in prepared['gap']['objective']
    for source in ('Q0:O1', 'Q0:O2'):
        invalid = {key: dict(value) for key, value in history.items()}
        invalid[source]['status'] = 'stale'
        assert relation(prepare_turn(TASK, 'Help.', receipts=[receipt(database, COUNT)], sources=invalid,
                                    automatic=True, new_historical_ids=set(), new_receipt_ids={'O1'})) is None


def test_experience_bank_reuses_both_schema_bodies_for_new_actual_count(database):
    model = Model()
    egab = EGAB(model, experience=True)
    with egab.start('Inspect the observed structures.', environment_id='clbench-database',
                    environment='current') as earlier:
        observe_sql(earlier, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(earlier, database, 'PRAGMA table_info(feedback_rows)')
    with egab.start(TASK, environment_id='clbench-database', environment='current') as session:
        observe_sql(session, database, COUNT)
        session._refresh_experience('Help advance the current count.', None)
        prepared = session.domain.prepare_turn(
            session.task, 'Help advance the current count.', receipts=session.public_receipts,
            sources=session.historical_evidence, new_historical_ids=set(), new_receipt_ids={'O1'},
            automatic=True)
        assert prepared['gap']['decision'] == 'product_review_relation'
        assert {'Q0:O1', 'Q0:O2'} <= set(prepared['historical_source_ids'])
        for identifier, table in [('Q0:O1', 'catalog_entries'), ('Q0:O2', 'feedback_rows')]:
            body = session.tools['read_public_evidence'].execute({'evidence_id': identifier})
            assert not body['truncated']
            projections = body['source'].get('projections', [body['source']])
            assert any(item.get('schema', {}).get('table') == table
                       and item['schema']['complete'] for item in projections)
            assert any(entry['relation_type'] == 'primary_key'
                       for item in projections for entry in item.get('knowledge', []))
            assert body['source']['status'] == 'current'
        assert session.observation_count == 1
    assert model.requests == []


def test_time_investigation_runs_first_then_actual_conversion_result_advances_to_relation(database):
    conversion = "SELECT ts,datetime(ts,'unixepoch'),datetime(ts/1000.0,'unixepoch') FROM feedback_rows LIMIT 3;"
    model = Model(reply('Suggested query: ' + conversion, ['O1', 'O2']),
                  reply('The conversion sample is observed. Suggested query: ' + COMPARISON, ['O1', 'O2', 'O3']))
    with EGAB(model).start('How many reviews were posted in 2022 for products priced strictly between '
                           '$20 and $200?', environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, database, 'PRAGMA table_info(feedback_rows)')
        assert session.brief() is not None
        assert session.domain._reply_context[2]['decision'] == 'time_representation'
        observe_sql(session, database, conversion)
        assert session.brief() is not None
        gap = session.domain._reply_context[2]
        assert gap['decision'] == 'product_review_relation'
        assert 'actual time conversion' in gap['objective']
        assert 'matching' in gap['objective'] and 'item_id' in gap['objective']
        assert session.brief() is None


def test_an_executed_count_does_not_discharge_unobserved_candidate_relation(database):
    model = Model(reply('The candidate relation is unresolved.', ['O1', 'O2']),
                  reply('Executing a count does not verify the relationship. Suggested query: '
                        + COMPARISON, ['O1', 'O2', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(catalog_entries)')
        observe_sql(session, database, 'PRAGMA table_info(feedback_rows)')
        assert session.brief() is not None
        observe_sql(session, database, COUNT)
        assert session.brief() is not None
        gap = session.domain._reply_context[2]
        assert gap['decision'] == 'product_review_relation'
        assert 'count' in gap['problem'].lower() and 'does not' in gap['problem']
        assert relation({'property_decisions': session.domain._reply_context[3]})['state'] == 'relationship_unverified'
        assert session.brief() is None
