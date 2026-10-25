"""Compound task briefs retain time evidence already tied to current records."""

import json
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from scripts.database_assistance import prepare_turn
from scripts.collaboration_evidence import historical_sources
from scripts.experience_memory import ExperienceBank, RetrievalIntent
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_probe_memory import DESCRIPTION, receipt
from tests.test_database_raw_time_memory import PROFILE


TASK = ('How many office product reviews were posted in calendar year 2022 for products '
        'priced strictly between $20 and $200?' + DESCRIPTION)
HISTORY = (
    'PRAGMA table_info(feedback)', PROFILE,
    'PRAGMA table_info(inventory_g1)', 'SELECT title, main_cat, prc FROM inventory_g1 LIMIT 5',
    'PRAGMA table_info(inventory_g2)',
    'SELECT title, main_cat, prc, prc_usd FROM inventory_g2 LIMIT 5',
)


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE feedback(id INTEGER PRIMARY KEY, ts INTEGER, ttl TEXT, body TEXT);'
            "INSERT INTO feedback VALUES (1,1640995200000,'Review title','Review body'),"
            "(2,999499485000000,'Other review','Other body');"
            'CREATE TABLE inventory_g1(title TEXT, main_cat TEXT, prc REAL);'
            "INSERT INTO inventory_g1 VALUES ('Pencil','Office',25);"
            'CREATE TABLE inventory_g2(title TEXT, main_cat TEXT, prc INTEGER, prc_usd REAL);'
            "INSERT INTO inventory_g2 VALUES ('USB cable','Computers',1000,10);"
        )
        yield db


def sources_for(database, current, task=TASK):
    bank = ExperienceBank(max_chars=8000)
    history = [receipt(database, sql, index) for index, sql in enumerate(HISTORY, 1)]
    bank.observe_receipts(history, question_index=0, stage='current')
    snapshot = bank.snapshot(RetrievalIntent(task, 'Help.', recent_observations=tuple(current)), 'current')
    assert len(json.dumps(snapshot, sort_keys=True)) <= 8000
    return historical_sources(snapshot)


def test_actual_brief_keeps_review_time_after_the_latest_query_moves_to_products(database):
    model = Model(reply('The raw time groups are already observed. Suggested query: '
                        'PRAGMA foreign_key_list(feedback);', ['O1', 'Q0:O2']))
    egab = EGAB(model, experience=True, config=CollaborationConfig(memory_max_chars=8000))
    with egab.start('Inspect public representations.', environment_id='clbench-database',
                    environment='current') as previous:
        originals = [observe_sql(previous, database, sql) for sql in HISTORY]
    with egab.start(TASK, environment_id='clbench-database', environment='current') as session:
        observe_sql(session, database, 'PRAGMA table_info(feedback)')
        observe_sql(session, database, 'SELECT id FROM feedback LIMIT 2')
        observe_sql(session, database, 'PRAGMA table_info(inventory_g1)')
        result = session.brief(context={'queries_remaining': 12})
        assert result is not None and result.status == 'ok'
        prompt = model.requests[0]['messages'][1]['content']
        source = json.JSONDecoder().raw_decode(prompt.split('[Q0:O2] Historical source:\n', 1)[1])[0]
        assert source['action']['content'] == PROFILE and source['observation'] == originals[1]
        assert '999499485000000' in prompt
        assert session.observation_count == 3 and session.brief() is None
    assert len(model.requests) == 1


@pytest.mark.parametrize('observed', ['schema', 'records'])
def test_old_time_profile_remains_supported_by_an_earlier_successful_current_prerequisite(database, observed):
    time_sql = ('PRAGMA table_info(feedback)' if observed == 'schema'
                else 'SELECT id, ts FROM feedback LIMIT 2')
    current = [receipt(database, time_sql), receipt(database, 'PRAGMA table_info(inventory_g1)', 2)]
    sources = sources_for(database, current)
    prepared = prepare_turn(TASK, 'Help.', receipts=current, sources=sources, automatic=True,
                            new_historical_ids=set(), new_receipt_ids={'O2'})
    assert 'Q0:O2' in prepared['historical_source_ids']
    assert 'feedback' in prepared['brief_support']['target_tables']
    assert 'Q0:O2' not in prepared['brief_support']['new_source_ids']
    assert prepared['gap'] is not None  # The new product schema still supplies the fresh work.
    repeated = prepare_turn(TASK, 'Help.', receipts=current, sources=sources, automatic=True,
                            new_historical_ids=set(), new_receipt_ids=set())
    assert repeated['gap'] is None
    assert repeated['brief_support']['new_source_ids'] == []


@pytest.mark.parametrize('association', ['unobserved_table', 'failed_schema', 'no_time_requirement'])
def test_unrelated_history_or_an_error_cannot_create_a_cross_table_time_target(database, association):
    current = []
    if association == 'failed_schema':
        current.append({'action': {'action': 'QUERY', 'content': 'SELECT missing FROM feedback'},
                        'observation': 'Query result:\n\nERROR: no such column: missing'})
    elif association == 'no_time_requirement':
        current.append(receipt(database, 'PRAGMA table_info(feedback)'))
    current.append(receipt(database, 'PRAGMA table_info(inventory_g1)', 2))
    task = ('How many office products cost above $20?' + DESCRIPTION
            if association == 'no_time_requirement' else TASK)
    sources = sources_for(database, current, task)
    assert 'Q0:O2' in sources  # The support filter, rather than extraction, makes this decision.
    prepared = prepare_turn(task, 'Help.', receipts=current, sources=sources, automatic=True,
                            new_historical_ids=set(sources), new_receipt_ids={f'O{len(current)}'})
    assert 'Q0:O2' not in prepared['historical_source_ids']
    assert 'feedback' not in prepared['brief_support']['target_tables']
