"""A new suggestion must not repeat an already visible successful observation."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import EGAB
from scripts.collaboration_agent import CollaborationConfig
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_query_focus import receipt


TASK = 'Inspect the public records without assuming their meaning.'
SAMPLE = "SELECT label FROM entries WHERE label='Red' LIMIT 2;"
SCHEMA = 'PRAGMA table_info(entries);'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript('CREATE TABLE entries(id INTEGER PRIMARY KEY,label TEXT,value REAL);'
                         "INSERT INTO entries VALUES (1,'Red',3),(2,'Red',4),(3,'Blue',5);")
        yield db


def prepared_adapter(observations, *, context=None):
    adapter = DatabaseEvidenceAdapter(experience=False, config=CollaborationConfig())
    adapter.prepare_turn(TASK, 'Choose the next observation.', receipts=observations, sources={}, context=context)
    sources = {f'O{i}': {**deepcopy(value), 'source': 'main_observation'}
               for i, value in enumerate(observations, 1)}
    return adapter, sources


@pytest.mark.parametrize('executed,suggested', [
    (SAMPLE, SAMPLE),
    (SAMPLE, "select /* same */ label from entries where label='Red' limit 2"),
    (SCHEMA, SCHEMA),
    (SCHEMA, 'PRAGMA table_info("entries");'),
    ('PRAGMA table_info("entries");  ', SCHEMA),
])
def test_repeating_a_complete_current_observation_names_its_source(database, executed, suggested):
    adapter, sources = prepared_adapter([receipt(database, executed)])
    reason = adapter.validate_reply({'message': 'Suggested query: `' + suggested + '`'}, sources=sources)
    assert reason and 'already succeeded' in reason and 'already visible at O1' in reason
    assert 'Interpret that result' in reason and 'different Suggested query:' in reason


@pytest.mark.parametrize('sql', [
    "SELECT label FROM entries WHERE label='Blue' LIMIT 2;",
    "SELECT label FROM entries WHERE label='red' LIMIT 2;",
    "SELECT label FROM entries WHERE label='Red' LIMIT 3;",
    "SELECT label FROM entries WHERE label='Red' LIMIT 2 OFFSET 1;",
    "SELECT label FROM entries WHERE label='Red' LIMIT 2 OFFSET 0;",
    "SELECT label FROM entries WHERE label='Red';",
    'SELECT COUNT(*) FROM entries;',
    'PRAGMA table_info(entries);',
])
def test_changed_conditions_limits_offsets_and_new_observations_are_allowed(database, sql):
    adapter, sources = prepared_adapter([receipt(database, SAMPLE)])
    assert adapter.validate_reply({'message': 'Suggested query: ' + sql}, sources=sources) is None


def test_double_quoted_values_keep_their_case(database):
    adapter, sources = prepared_adapter([receipt(database, 'SELECT "Red" FROM entries LIMIT 2;')])
    assert adapter.validate_reply({'message': 'Suggested query: SELECT "red" FROM entries LIMIT 2;'},
                                  sources=sources) is None


@pytest.mark.parametrize('sql', [
    'SELECT COUNT(*) AS result FROM entries;',
    'SELECT AVG(value) AS answer FROM entries;',
    'SELECT MAX(value)-MIN(value) AS difference FROM entries;',
    'SELECT ROUND(AVG(value), 1) FROM entries;',
])
def test_answer_review_can_reuse_an_observed_explicit_scalar_without_a_gap(database, sql):
    adapter, sources = prepared_adapter([receipt(database, sql)], context={'trigger': 'answer_check'})
    assert adapter._reply_context[2] is None
    assert adapter.validate_reply({'message': 'Suggested query: ' + sql}, sources=sources) is None


@pytest.mark.parametrize('sql', [
    SCHEMA,
    'SELECT label FROM entries LIMIT 1;',
    'SELECT COUNT(*) AS sample_count FROM entries;',
    'SELECT label AS result FROM entries LIMIT 2;',
    'SELECT COUNT(*) AS result, AVG(value) AS mean FROM entries;',
])
def test_answer_review_does_not_allow_repeated_structure_samples_or_diagnostics(database, sql):
    adapter, sources = prepared_adapter([receipt(database, sql)], context={'trigger': 'answer_check'})
    reason = adapter.validate_reply({'message': 'Suggested query: ' + sql}, sources=sources)
    assert reason and 'already visible at O1' in reason


@pytest.mark.parametrize('context', [
    {'trigger': 'brief'},
    {'trigger': 'answer_check', 'last_answer_diagnostic': {
        'blocking_issues': [{'message': 'A required public observation is missing.'}]}},
])
def test_observed_scalar_does_not_bypass_an_unfinished_observation_or_answer_gap(database, context):
    sql = 'SELECT COUNT(*) AS result FROM entries;'
    adapter, sources = prepared_adapter([receipt(database, sql)], context=context)
    reason = adapter.validate_reply({'message': 'Suggested query: ' + sql}, sources=sources)
    assert reason and 'already visible at O1' in reason


@pytest.mark.parametrize('change', ['failed', 'empty', 'truncated_receipt', 'truncated_source',
                                  'terminal_receipt', 'terminal_source', 'omitted', 'historical'])
def test_only_successful_complete_visible_current_receipts_block_a_repeat(database, change):
    value = receipt(database, SAMPLE)
    if change == 'failed':
        value['observation'] = 'Query result:\n\nERROR: query exceeded timeout'
    elif change == 'empty':
        value['observation'] = 'Query result:\n\n(no results)'
    elif change == 'truncated_receipt':
        value['truncated'] = True
    elif change == 'terminal_receipt':
        value['instance_complete'] = True
    adapter, sources = prepared_adapter([value])
    if change == 'truncated_source':
        sources['O1']['truncated'] = True
    elif change == 'terminal_source':
        sources['O1']['instance_complete'] = True
    elif change == 'omitted':
        sources = {}
    elif change == 'historical':
        sources = {'Q0:O1': {**sources['O1'], 'source': 'historical_experience'}}
    assert adapter.validate_reply({'message': 'Suggested query: ' + SAMPLE}, sources=sources) is None


@pytest.mark.parametrize('message', [
    'O1 already executed `' + SAMPLE + '`; interpret the returned rows.',
    'The previous query was `' + SAMPLE + '`; its rows remain available.',
    'The SQL `' + SAMPLE + '` produced the O1 result.',
    'Previously Suggested query: ' + SAMPLE + ' That observation is already available.',
    'Do not repeat Suggested query: ' + SAMPLE,
    'O1 already executed `' + SAMPLE + '`; Suggested query: SELECT COUNT(*) FROM entries;',
])
def test_discussing_old_sql_is_not_a_new_observation_request(database, message):
    adapter, sources = prepared_adapter([receipt(database, SAMPLE)])
    assert adapter.validate_reply({'message': message}, sources=sources) is None


def test_actual_reply_repair_preserves_the_cursor_and_does_not_execute_advice(database):
    different = SAMPLE.replace('LIMIT 2', 'LIMIT 3')
    model = Model(reply('Suggested query: ' + SAMPLE, ['O1']),
                  reply('O1 is already available. Suggested query: ' + different, ['O1']))
    with EGAB(model).start(TASK, environment_id='clbench-database') as session:
        observe_sql(session, database, SAMPLE)
        executed = []
        database.set_trace_callback(executed.append)
        result = session.chat('Use the observed result to advance the next decision.')
        assert result.status == 'ok' and different in result.message
        assert result.cost['model_calls'] == 2 and session.observation_count == 1
        assert 'already visible at O1' in json.dumps(model.requests[1])
        assert executed == []
