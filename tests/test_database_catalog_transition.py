"""Catalog and review exploration retain the product sampled in this task."""

import json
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
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
PRODUCT = 'PRAGMA table_info(stock_b);'
SAMPLE = 'SELECT ttl,main_cat,prc FROM stock_b LIMIT 5;'
DISCOVERY = 'PRAGMA table_info("feedback_b");'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock_a(ref_id TEXT PRIMARY KEY,ttl TEXT,main_cat TEXT,prc REAL);'
            "INSERT INTO stock_a VALUES ('A','Pencil','All Electronics',60);"
            'CREATE TABLE stock_b(ref_id TEXT PRIMARY KEY,ttl TEXT,main_cat TEXT,prc REAL);'
            "INSERT INTO stock_b VALUES ('B','USB cable','Computers',70);"
            'CREATE TABLE feedback_b(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,rtg REAL,body TEXT);'
            "INSERT INTO feedback_b VALUES (1,'B','A',2,'A USB cable');"
        )
        yield db


def prepare(db, extra, *, fresh=True, candidate=None):
    observations = [receipt(db, sql) for sql in
                    ('PRAGMA table_info(stock_a);', SAMPLE, *extra)]
    return prepare_turn(TASK, 'Help.', receipts=observations,
        sources={'Q0:O1': historical_source(receipt(db, PRODUCT))},
        automatic=True, new_historical_ids=set(),
        new_receipt_ids={f'O{len(observations)}'} if fresh else set(), candidate=candidate)


@pytest.mark.parametrize('extra', [(CATALOG,), (CATALOG, 'SELECT * FROM feedback_b LIMIT 5;')])
def test_catalog_then_review_rows_keep_the_sampled_products_complete_schema(database, extra):
    prepared = prepare(database, extra)
    gap = prepared['gap']
    assert gap['decision'] == 'product_review_relation'
    assert DISCOVERY in gap['objective']
    assert 'Q0:O1' in prepared['historical_source_ids']
    assert 'Q0:O1' in gap['source_ids'] and f'O{2 + len(extra)}' in gap['source_ids']
    assert 'stock_b' in prepared['brief_support']['target_tables']
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['product_table'] == 'stock_b'
    assert relation['state'] == 'structure_unobserved'
    assert not relation.get('semantically_verified')


def test_current_product_sample_selects_pair_after_review_schema(database):
    prepared = prepare(database, (CATALOG, DISCOVERY))
    relation = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'product_review_relation')
    assert relation['product_table'] == 'stock_b' and relation['table'] == 'feedback_b'
    assert relation['state'] == 'relationship_unverified'
    assert 'Q0:O1' in prepared['historical_source_ids']
    assert 'LEFT JOIN' in prepared['gap']['objective']
    assert DISCOVERY not in relation['objective']


def test_consumed_catalog_does_not_restart_the_same_consultation(database):
    assert prepare(database, (CATALOG,), fresh=False)['gap'] is None


def test_explicit_other_product_candidate_keeps_its_own_focus(database):
    prepared = prepare(database, (CATALOG,), candidate={
        'action': 'QUERY', 'content': 'SELECT COUNT(*) FROM stock_a WHERE prc>50;'})
    assert all(item['decision'] != 'product_review_relation'
               or item['product_table'] != 'stock_b' for item in prepared['property_decisions'])


def test_actual_brief_keeps_historical_schema_citable_after_catalog(database):
    model = Model(reply('Suggested query: ' + DISCOVERY
                        + ' The cable sample supports electronics provisionally; '
                        'review structure and its relationship still need observation.',
                        ['Q0:O1', 'O2', 'O3']))
    with EGAB(model).start(TASK, environment_id='clbench-database',
            historical_evidence={'Q0:O1': historical_source(receipt(database, PRODUCT))}) as session:
        for sql in ('PRAGMA table_info(stock_a);', SAMPLE, CATALOG):
            observe_sql(session, database, sql)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and 'Q0:O1' in result.sources
        assert len(model.requests) == 1 and executed == []
        assert 'Q0:O1' in session._visible_sources
        request = json.dumps(model.requests[0])
        assert '[Q0:O1] Historical source:' in request
        assert session.observation_count == 3 and session.brief() is None
