"""Category relationship advice crosses the public EGAB interface only.

The scripted helper and disposable SQLite fixture test protocol repair and
delivery, without a benchmark database or a real-model call.
"""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import historical_source, receipt


TASK = (
    "Among electronics products in the 'Computers & Accessories' top-level category, "
    'what percentage are priced above the category-wide average? '
    'Round to 2 decimal places. Only consider non-zero-price products.\n\n'
    'You have access to a SQLite database with three separate product datasets. '
    'Each dataset has its own set of tables.'
)
CATALOG = "SELECT name FROM sqlite_master WHERE type='table';"
OBSERVATIONS = (
    'PRAGMA table_info(stock7);',
    'SELECT ref_id,ttl,prc,main_cat FROM stock7 LIMIT 5;',
    'PRAGMA table_info(category_index42);',
    'SELECT ref_id,cat_lvl,cat_nm FROM category_index42 LIMIT 5;',
)
FINAL_FROM_MAIN_CAT = (
    'SELECT ROUND(100.0*SUM(prc>('
    'SELECT AVG(prc) FROM stock7 '
    "WHERE main_cat LIKE '%Computers & Accessories%' AND prc!=0))"
    '/NULLIF(COUNT(*),0),2) AS pct FROM stock7 '
    "WHERE main_cat LIKE '%Computers & Accessories%' AND prc!=0;"
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE stock7(ref_id TEXT PRIMARY KEY,ttl TEXT,prc REAL,main_cat TEXT);'
            "INSERT INTO stock7 VALUES ('A','Laptop',100,'All Electronics'),"
            "('B','USB cable',20,'All Electronics'),('C','Camera',30,'All Electronics');"
            'CREATE TABLE category_index42(ref_id TEXT,cat_lvl INTEGER,cat_nm TEXT);'
            "INSERT INTO category_index42 VALUES ( 'A',0,'Computers & Accessories'),"
            "('B',0,'Computers & Accessories'),('C',0,'Camera & Photo'),"
            "('orphan',0,'Computers & Accessories');"
            'CREATE TABLE category_index73(item TEXT,label TEXT);'
        )
        yield db


def prepare(db):
    observations = [receipt(db, sql) for sql in OBSERVATIONS]
    sources = {'Q0:O1': historical_source(receipt(db, CATALOG))}
    prepared = prepare_turn(
        TASK, 'Advance the original category task.', receipts=observations,
        sources=sources, automatic=True, new_receipt_ids={'O4'}, new_historical_ids=set(),
    )
    category = next(item for item in prepared['property_decisions']
                    if item['decision'] == 'category_representation' and item['table'] == 'stock7')
    assert category['state'] == 'relationship_unverified'
    assert not category.get('relationship_source_ids')
    assert not category.get('semantically_verified')
    return sources, prepared


def test_brief_repairs_main_cat_like_statistic_to_actual_category_product_observation(database):
    sources, prepared = prepare(database)
    target = prepared['gap']['category_relationship_observation']
    sql = target['query']
    assert target['product_table'] == 'stock7' and target['category_table'] == 'category_index42'
    assert target['product_key'] == target['category_key'] == 'ref_id'
    model = Model(
        reply('Suggested query: ' + FINAL_FROM_MAIN_CAT, ['O1', 'O2', 'O3', 'O4']),
        reply('Suggested query: ' + sql, ['O1', 'O2', 'O3', 'O4']),
    )
    with EGAB(model).start(
        TASK, environment_id='clbench-database', historical_evidence=sources,
    ) as session:
        for observed_sql in OBSERVATIONS:
            observe_sql(session, database, observed_sql)
        before = deepcopy(session.public_receipts)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()

        assert result.status == 'ok' and sql in result.message
        assert result.cost['model_calls'] == len(model.requests) == 2
        repair = json.dumps(model.requests[1])
        assert 'candidate relationship to the current product group has not been observed' in repair
        assert 'A main_cat equality or LIKE does not replace that evidence' in repair
        assert session.domain.proposed_observation(result.message)['content'] == sql
        assert executed == [] and session.public_receipts == before
        assert session.observation_count == len(before) == 4
        assert session.brief() is None and len(model.requests) == 2
        database.set_trace_callback(None)

        # Only the test's host executes the proposed measurement. The LEFT JOIN
        # must expose both matched key/title pairs and the orphan's NULLs.
        cursor = database.execute(sql)
        names = [column[0] for column in cursor.description]
        rows = [dict(zip(names, row)) for row in cursor.fetchall()]
        assert names == ['category_key', 'category_value_1', 'category_value_2',
                         'product_key', 'product_title']
        assert [(row['category_key'], row['product_key'], row['product_title']) for row in rows] == [
            ('A', 'A', 'Laptop'), ('B', 'B', 'USB cable'), ('C', 'C', 'Camera'),
            ('orphan', None, None),
        ]
        assert session.public_receipts == before and session.observation_count == 4


def test_relationship_stage_allows_another_real_catalog_schema_without_certifying_pairing(database):
    sources, prepared = prepare(database)
    target = prepared['gap']['category_relationship_observation']
    discovery = 'PRAGMA table_info("category_index73");'
    model = Model(reply('Suggested query: ' + discovery, ['Q0:O1']))
    with EGAB(model).start(
        TASK, environment_id='clbench-database', historical_evidence=sources,
    ) as session:
        for sql in OBSERVATIONS:
            observe_sql(session, database, sql)
        before = deepcopy(session.public_receipts)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.brief()

        assert result.status == 'ok' and discovery in result.message
        assert result.cost['model_calls'] == len(model.requests) == 1
        assert session.domain.proposed_observation(result.message)['content'] == discovery
        assert executed == [] and session.public_receipts == before
        assert session.observation_count == len(before) == 4
        assert session.brief() is None and len(model.requests) == 1
        database.set_trace_callback(None)

        after = prepare_turn(
            TASK, 'Advance the original category task.', receipts=session.public_receipts,
            sources=sources, automatic=True, new_receipt_ids={'O4'}, new_historical_ids=set(),
        )
        category = next(item for item in after['property_decisions']
                        if item['decision'] == 'category_representation' and item['table'] == 'stock7')
        assert category['state'] == 'relationship_unverified'
        assert not category.get('relationship_source_ids') and not category.get('semantically_verified')
        assert after['gap']['category_relationship_observation'] == target
