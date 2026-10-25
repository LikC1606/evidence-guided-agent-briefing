"""Product samples must lead to missing review structure, not repeat themselves."""

import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = ('How many electronics products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?\n\n'
        'You have access to a SQLite database with three separate product datasets. '
        'Each dataset has its own set of tables.')
SCHEMA = 'PRAGMA table_info(stock7);'
SAMPLE = 'SELECT ttl,prc FROM stock7 LIMIT 5;'
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
DISCOVERY = 'PRAGMA table_info("feedback9");'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock7(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL,avg_rtg REAL);'
            "INSERT INTO stock7 VALUES ('A','USB cable',60,2),('B','Camera',70,2);"
            'CREATE TABLE feedback9(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,rtg REAL,body TEXT);'
        )
        yield db


def prepare(db, *, catalog=True, extra=(), fresh='O2', task=TASK):
    return prepare_turn(task, 'Help.',
        receipts=[receipt(db, sql) for sql in (SCHEMA, SAMPLE, *extra)],
        sources={'Q0:O1': historical_source(receipt(db, CATALOG))} if catalog else {},
        automatic=True, new_receipt_ids={fresh}, new_historical_ids=set())


def test_observed_product_values_advance_missing_review_structure(database):
    prepared = prepare(database)
    gap = prepared['gap']
    assert gap['decision'] == 'product_review_relation'
    assert DISCOVERY in gap['objective']
    assert 'actual per-product review counts and review-rating means' in gap['objective']
    assert 'Representative product titles are already observed' in gap['objective']
    assert not any(gap.get(key) for key in ('dataset_observation', 'price_relationship_observation'))
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert 'feedback9' in prepared['brief_support']['target_tables']
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'structure_unobserved'
    assert relation['product_table'] == 'stock7' and relation['table'] == 'feedback9'
    assert relation['candidate_columns'] == [] and not relation.get('semantically_verified')


def test_missing_catalog_is_an_explicit_discovery_gap(database):
    prepared = prepare(database, catalog=False)
    assert CATALOG in prepared['gap']['objective']
    assert 'Recover the physical catalog' in prepared['gap']['objective']
    assert 'feedback9' not in prepared['request']


def test_populated_price_followup_keeps_the_review_prerequisite_current(database):
    sample = 'SELECT ttl,prc FROM stock7 WHERE prc IS NOT NULL LIMIT 5;'
    prepared = prepare(database, extra=(sample,), fresh='O3')
    assert prepared['gap']['decision'] == 'product_review_relation'
    assert 'O3' in prepared['gap']['source_ids']
    assert DISCOVERY in prepared['gap']['objective']


def test_filtered_titles_alone_do_not_complete_dataset_observation(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, SCHEMA),
        receipt(database, "SELECT ttl,prc FROM stock7 WHERE ttl='Camera' LIMIT 5;")], sources={})
    assert all(item['decision'] != 'product_review_relation' for item in prepared['property_decisions'])


def test_review_schema_success_advances_actual_link_comparison(database):
    prepared = prepare(database, extra=(DISCOVERY,), fresh='O3')
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['state'] == 'relationship_unverified'
    assert relation['candidate_columns'] == ['item_id', 'ref_id']
    assert 'LEFT JOIN' in prepared['gap']['objective']
    assert 'structure discovery candidate' not in prepared['gap']['objective']
    assert DISCOVERY not in prepared['gap']['objective']


def test_actual_brief_delivers_one_review_discovery_without_executing_it(database):
    model = Model(reply('Suggested query: ' + DISCOVERY
                        + ' Cable and camera titles support an electronics working interpretation; '
                        'review structure and its relationship remain unresolved.', ['O1', 'O2', 'Q0:O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database',
                           historical_evidence={'Q0:O1': historical_source(receipt(database, CATALOG))}) as session:
        observe_sql(session, database, SCHEMA)
        observe_sql(session, database, SAMPLE)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and DISCOVERY in result.message
        assert result.cost['model_calls'] == 1 and executed == []
        assert session.observation_count == 2 and session.brief() is None


def test_plain_product_rating_task_does_not_invent_review_prerequisite(database):
    prepared = prepare(database, task='Count electronics products with stored average rating below 3.0.')
    assert all(item['decision'] != 'product_review_relation' for item in prepared['property_decisions'])


def test_contradicted_candidate_uses_its_own_dataset_evidence(database):
    database.executescript('CREATE TABLE other_stock(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL);'
                          "INSERT INTO other_stock VALUES ('C','Pencil',2),('D','Stapler',3);")
    sources = {f'Q0:O{i}': historical_source(receipt(database, sql))
               for i, sql in enumerate((SCHEMA, SAMPLE, CATALOG), 1)}
    prepared = prepare_turn(TASK, 'Help.',
        receipts=[receipt(database, 'PRAGMA table_info(other_stock);'),
                  receipt(database, 'SELECT ttl,prc FROM other_stock LIMIT 5;')],
        sources=sources, candidate={'action': 'QUERY', 'content':
            'SELECT COUNT(*) FROM stock7 WHERE prc>50 AND rtg_ct>=5;'})
    gap = prepared['gap']
    assert gap['reason'] == 'candidate_contradiction'
    assert 'Q0:O2' in gap['source_ids']
    target = next(item for item in prepared['property_decisions']
                  if item['decision'] == 'dataset_representation' and item['table'] == 'stock7')
    assert target['objective'] in gap['objective']
    other = next((item for item in prepared['property_decisions']
                  if item['decision'] == 'dataset_representation' and item['table'] == 'other_stock'), None)
    assert other is None or other['objective'] not in gap['objective']
