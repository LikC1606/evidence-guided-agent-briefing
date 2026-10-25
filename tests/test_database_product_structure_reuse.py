"""Known product structure cannot be rediscovered to obtain review records."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = ('How many products priced above $50 have at least 5 reviews '
        'and an average review rating below 3.0?')
PRODUCT_SCHEMA = 'PRAGMA table_info(catalog_entries);'
REVIEW_SCHEMA = 'PRAGMA table_info(feedback_entries);'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE catalog_entries(ref_id TEXT PRIMARY KEY,title TEXT,price REAL,avg_rating REAL);'
            "INSERT INTO catalog_entries VALUES ('A','USB cable',60,4);"
            'CREATE TABLE feedback_entries(id INTEGER PRIMARY KEY,ref_id TEXT,rating REAL,body TEXT);'
        )
        yield db


def adapter(db, *, task=TASK, source=None):
    model = Model()
    session = EGAB(model).start(task, environment_id='clbench-database')
    known = source if source is not None else historical_source(receipt(db, PRODUCT_SCHEMA))
    session.domain.prepare_turn(task, 'Help with missing review information.', receipts=[],
                                sources={'Q0:O1': known})
    return session, known


@pytest.mark.parametrize('sql', [PRODUCT_SCHEMA, 'PRAGMA table_xinfo("catalog_entries");'])
def test_known_product_schema_reply_requests_review_side_observation(database, sql):
    session, source = adapter(database)
    with session:
        reason = session.domain.validate_reply({'message': 'Suggested query: ' + sql,
                                                'sources': ['Q0:O1']}, sources={'Q0:O1': source})
        assert reason and 'already visible' in reason
        assert 'review-side records' in reason and 'stored' in reason
        assert 'Q0:O1' in reason
        assert session.model_calls == 0


def test_actual_reply_repair_reuses_current_schema_and_accepts_missing_review_structure(database):
    model = Model(reply('Suggested query: ' + PRODUCT_SCHEMA, ['O1']),
                  reply('Suggested query: ' + REVIEW_SCHEMA, ['Q0:O1']))
    catalog = historical_source(receipt(database, "SELECT name FROM sqlite_master WHERE type='table'"))
    with EGAB(model).start(TASK, environment_id='clbench-database',
                           historical_evidence={'Q0:O1': catalog}) as session:
        observe_sql(session, database, PRODUCT_SCHEMA)
        result = session.chat('Obtain the missing actual review counts and means.')
        assert result.status == 'ok' and REVIEW_SCHEMA in result.message
        assert result.cost['model_calls'] == 2 and session.observation_count == 1
        assert 'already visible' in json.dumps(model.requests[1])
        assert session.domain.proposed_observation(result.message)['content'] == REVIEW_SCHEMA


@pytest.mark.parametrize('unavailable', ['stale', 'truncated', 'partial', 'truncated_projection'])
def test_unavailable_product_structure_does_not_block_discovery(database, unavailable):
    source = historical_source(receipt(database, PRODUCT_SCHEMA))
    if unavailable == 'stale':
        source['status'] = 'stale'
    elif unavailable == 'truncated':
        source['truncated'] = True
    elif unavailable == 'partial':
        source['schema']['complete'] = False
    else:
        source['projections'] = [{**deepcopy(source), 'truncated': True}]
    session, source = adapter(database, source=source)
    with session:
        assert session.domain.validate_reply({'message': 'Suggested query: ' + PRODUCT_SCHEMA,
                                              'sources': ['Q0:O1']}, sources={'Q0:O1': source}) is None


def test_unknown_or_review_structure_and_other_tasks_keep_their_existing_behavior(database):
    session, source = adapter(database)
    with session:
        assert session.domain.validate_reply({'message': 'Suggested query: ' + REVIEW_SCHEMA,
                                              'sources': []}, sources={'Q0:O1': source}) is None
        review = historical_source(receipt(database, REVIEW_SCHEMA))
        assert session.domain.validate_reply({'message': 'Suggested query: ' + REVIEW_SCHEMA,
                                              'sources': ['Q0:O2']}, sources={'Q0:O2': review}) is None
    session, source = adapter(database, task='Find the median product price.')
    with session:
        assert session.domain.validate_reply({'message': 'Suggested query: ' + PRODUCT_SCHEMA,
                                              'sources': ['Q0:O1']}, sources={'Q0:O1': source}) is None
