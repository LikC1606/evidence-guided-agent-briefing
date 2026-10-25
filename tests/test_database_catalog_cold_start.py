"""A failed metadata name search can recover before any business table is known."""

import json

import pytest

from egab import EGAB
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import reply


TASK = ('How many office product reviews have dates in 2031 or later?\n\n'
        'You have access to a SQLite database with three separate product datasets. '
        'Each dataset has its own set of tables.')
LIST = "SELECT name FROM sqlite_master WHERE type='table';"
EMPTY = 'Query result:\n\n(no results)'
ZERO = 'Query result:\n\nCOUNT(*)\n--------\n0'
CATALOG = 'Query result:\n\nname\n----\nrecords\nfeedback'


def receipt(sql, observation):
    return {'action': {'action': 'QUERY', 'content': sql}, 'observation': observation}


@pytest.mark.parametrize(('sql', 'observation'), [
    ("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%office%'", EMPTY),
    ("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE '%office%'", ZERO),
    ("SELECT name FROM main.sqlite_schema WHERE type='table' AND name LIKE '%review%'", EMPTY),
])
def test_first_empty_catalog_search_can_brief_without_business_evidence(sql, observation):
    model = Model(reply('The scoped name search found no matches, so list actual names. '
                        'Suggested query: ' + LIST, ['O1']))
    with EGAB(model, experience=True).start(TASK, environment_id='clbench-database') as session:
        assert session.brief(context={'queries_remaining': 15}) is None
        session.observe(**receipt(sql, observation))
        result = session.brief(context={'queries_remaining': 14})
        assert result is not None and result.status == 'ok' and LIST in result.message
        prompt = model.requests[0]['messages'][1]['content']
        assert 'catalog_name_search_empty' in prompt
        assert 'positive business evidence is not required' in prompt
        assert 'Do not guess a replacement business table' in prompt
        assert session.observation_count == 1
        assert result.cost['model_calls'] == 1
        assert session.brief(context={'queries_remaining': 14}) is None
        assert len(model.requests) == 1


def test_observed_complete_catalog_is_reused_instead_of_broadened():
    model = Model(reply('Use the observed exact table name for structure discovery. '
                        'Suggested query: PRAGMA table_info(records);', ['O1']))
    with EGAB(model, experience=True).start(TASK, environment_id='clbench-database') as session:
        session.observe(**receipt(LIST, CATALOG))
        session.observe(**receipt("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%office%'", EMPTY))
        result = session.brief(context={'queries_remaining': 13})
        assert result is not None and result.status == 'ok'
        prompt = model.requests[0]['messages'][1]['content']
        assert 'complete public catalog already supplies actual table names' in prompt
        assert 'catalog_name_search_empty' not in prompt
        assert len(model.requests) == 1 and session.observation_count == 2


@pytest.mark.parametrize(('sql', 'observation'), [
    ("SELECT name FROM records WHERE name LIKE '%office%'", EMPTY),
    ("SELECT COUNT(*) FROM records WHERE name LIKE '%office%'", ZERO),
    ('SELECT name FROM records', 'Query result:\n\nERROR: no such table: records'),
    ("SELECT table_name FROM sqlite_master WHERE type='table'", 'Query result:\n\nERROR: no such column: table_name'),
])
def test_ordinary_empty_or_error_does_not_invent_discovery_support(sql, observation):
    model = Model()
    with EGAB(model, experience=True).start(TASK, environment_id='clbench-database') as session:
        session.observe(**receipt(sql, observation))
        assert session.brief(context={'queries_remaining': 14}) is None
        assert model.requests == []


def test_old_empty_catalog_result_does_not_retrigger_without_a_fresh_receipt():
    value = receipt("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%office%'", EMPTY)
    prepared = prepare_turn(TASK, 'Help.', receipts=[value], sources={},
                            new_receipt_ids=[], automatic=True)
    assert prepared['gap'] is None
    assert prepared['brief_support']['new_source_ids'] == []


def test_stale_complete_catalog_cannot_supply_active_table_names():
    old = receipt(LIST, CATALOG)
    source = {**old, **annotate_receipt(**old), 'stage': 'pre_migration', 'status': 'stale'}
    value = receipt("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%office%'", EMPTY)
    prepared = prepare_turn(TASK, 'Help.', receipts=[value], sources={'Q0:O1': source},
                            new_receipt_ids=['O1'], automatic=True)
    assert prepared['gap']['reason'] == 'catalog_name_search_empty'
    support = prepared['brief_support']
    assert support['source_ids'] == support['new_source_ids'] == ['O1']
    assert support['target_tables'] == ['sqlite_master']
    assert support['historical_source_ids'] == support['catalog_discovery_source_ids'] == []
    assert 'records' not in json.dumps(support)
