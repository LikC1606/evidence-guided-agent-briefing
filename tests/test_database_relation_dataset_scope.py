"""Candidate-link work must retain the product group's observed applicability."""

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
CATALOG = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;"
PRODUCT_SCHEMA = 'PRAGMA table_info(product_rows7);'
REVIEW_SCHEMA = 'PRAGMA table_info(feedback_rows7);'
SAMPLE = 'SELECT ttl,main_cat,prc FROM product_rows7 LIMIT 5;'
DISCOVERY = 'PRAGMA table_info("product_rows9");'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE product_rows7(ref_id TEXT PRIMARY KEY,ttl TEXT,main_cat TEXT,prc REAL);'
            "INSERT INTO product_rows7 VALUES ('A','Pencil','All Electronics',60),"
            "('B','Badge holder','All Electronics',70);"
            'CREATE TABLE feedback_rows7(id INTEGER PRIMARY KEY,item_id TEXT,ref_id TEXT,rtg REAL,body TEXT);'
            'CREATE TABLE product_rows9(ref_id TEXT PRIMARY KEY,ttl TEXT,main_cat TEXT,prc REAL);'
        )
        yield db


def history(db):
    return {f'Q0:O{i}': historical_source(receipt(db, sql))
            for i, sql in enumerate((CATALOG, REVIEW_SCHEMA, SAMPLE), 1)}


@pytest.mark.parametrize('latest_review', [False, True])
def test_relation_objective_checks_observed_dataset_before_candidate_links(database, latest_review):
    observations = [receipt(database, PRODUCT_SCHEMA)]
    if latest_review:
        observations.append(receipt(database, REVIEW_SCHEMA))
    prepared = prepare_turn(TASK, 'Help.', receipts=observations, sources=history(database),
                            automatic=True, new_receipt_ids={f'O{len(observations)}'},
                            new_historical_ids=set())
    gap = prepared['gap']
    assert gap['decision'] == ('product_review_relation' if latest_review else 'dataset_representation')
    if latest_review:
        assert gap['objective'].startswith('Check dataset applicability FIRST.')
        assert 'Only for a group supported as the requested dataset:' in gap['objective']
    else:
        assert 'candidate-link objective' not in gap['objective']
        assert 'SELECT r.' not in prepared['request']
        encoded = prepared['request'].split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1]
        decisions = json.JSONDecoder().raw_decode(encoded)[0]
        relation = next(item for item in decisions if item['decision'] == 'product_review_relation')
        assert 'comparison_query' not in relation and 'objective' not in relation
    assert 'Representative product titles are already observed' in gap['objective']
    assert 'DIFFERENT rows' in gap['objective']
    assert 'requested dataset is ["electronics"]' in gap['objective']
    assert 'product_rows9' in gap['objective'] and DISCOVERY.replace('"', '\\"') in gap['objective']
    assert 'Q0:O3' in gap['source_ids']
    assert 'Q0:O3' in prepared['historical_source_ids']
    assert gap['dataset_category_columns'] == ['main_cat']
    # Preparing advice never labels a table as electronics or chooses a link.
    assert all(not decision.get('semantically_verified') for decision in prepared['property_decisions'])


def test_actual_brief_can_leave_a_group_after_interpreting_its_titles(database):
    model = Model(reply('Suggested query: ' + DISCOVERY
                        + ' Pencil and badge-holder titles support office products within this '
                        'sample; inspect another catalog candidate for electronics.', ['Q0:O1', 'Q0:O3']))
    executed = []
    sources = history(database)
    with EGAB(model).start(TASK, environment_id='clbench-database',
                           historical_evidence=sources) as session:
        observe_sql(session, database, PRODUCT_SCHEMA)
        database.set_trace_callback(executed.append)
        result = session.brief()
        assert result.status == 'ok' and DISCOVERY in result.message
        prompt = json.dumps(model.requests[0], ensure_ascii=False)
        assert session.domain._reply_context[2]['decision'] == 'dataset_representation'
        assert 'candidate-link objective' not in prompt
        assert 'Pencil' in prompt and 'Badge holder' in prompt
        assert session.domain.proposed_observation(result.message)['content'] == DISCOVERY
        assert len(model.requests) == 1 and executed == []
        assert session.observation_count == 1 and session.brief() is None


def test_dataset_scope_does_not_restart_a_consumed_relation_brief(database):
    prepared = prepare_turn(TASK, 'Help.', receipts=[receipt(database, PRODUCT_SCHEMA)],
                            sources=history(database), automatic=True,
                            new_receipt_ids=set(), new_historical_ids=set())
    assert prepared['gap'] is None
