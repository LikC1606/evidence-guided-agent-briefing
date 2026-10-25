"""Public progress reaches scripted helpers without granting execution or citations.

These checks cover input/delivery behavior, not a real model's advice quality.
"""

import json
import re
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from tests.test_collaboration_agent import Model


@pytest.fixture
def database():
    connection = sqlite3.connect(':memory:')
    connection.executescript(
        "CREATE TABLE events(event_id INTEGER PRIMARY KEY, label TEXT);"
        "INSERT INTO events VALUES (1, 'red'), (2, 'blue');")
    yield connection
    connection.close()


def query(sql):
    return {'action': 'QUERY', 'content': sql}


def observe_sql(session, database, sql):
    try:
        cursor = database.execute(sql)
        names = [column[0] for column in cursor.description]
        rows = [' | '.join('NULL' if value is None else str(value) for value in row)
                for row in cursor.fetchall()]
        observation = ('Query result:\n\n' + ' | '.join(names) + '\n'
                       + '+'.join('-' * len(name) for name in names) + '\n'
                       + '\n'.join(rows))
    except sqlite3.Error as error:
        observation = 'Query result:\n\nERROR: ' + str(error)
    session.observe(action=query(sql), observation=observation)
    return observation


def reply(message='Use the public observations.', sources=()):
    return {'tool': 'respond_to_main_agent',
            'arguments': {'message': message, 'sources': list(sources)}}


def prompt_progress(model, turn=0):
    prompt = model.requests[turn]['messages'][1]['content']
    progress_text = prompt.split('CURRENT TASK PROGRESS ', 1)[1].split('\n', 1)[1]
    progress, _ = json.JSONDecoder().raw_decode(progress_text)
    return prompt, progress


def prompt_target(model, turn=0):
    text = model.requests[turn]['messages'][1]['content']
    target_text = text.split('TASK REQUIREMENTS AND CONSULTATION TARGET ', 1)[1].split('\n', 1)[1]
    return json.JSONDecoder().raw_decode(target_text)[0]


def prompt_request(model, turn=0):
    text = model.requests[turn]['messages'][1]['content']
    return text.split('CURRENT REQUEST:\n', 1)[1].split('\nYOUR INFORMATION CAPABILITIES:', 1)[0]


def prompt_obstacle(model, turn=0):
    request = prompt_request(model, turn)
    return request.split('KNOWN OBSTACLE ', 1)[1].split('\n', 1)[1].split('\n\n', 1)[0]


def prompt_receipts(text):
    """Read the original public action/result pairs shown to the helper."""
    return {match['source_id']: {'action': json.loads(match['action']),
                                 'observation': json.loads(match['observation'])}
            for match in re.finditer(
                r'^\[(?P<source_id>O\d+)\] Action: (?P<action>.+)\n'
                r'Observation: (?P<observation>.+)$', text, re.MULTILINE)}


def test_sql_schema_counts_failures_and_repetition_reach_the_helper(database):
    model = Model(reply('The observed count is 2; brand remains unresolved.', ['O1', 'O2', 'O3']))
    session = EGAB(model).start('Find the leading brand.', environment_id='clbench-database')
    schema_sql = 'PRAGMA table_info(events)'
    count_sql = 'SELECT COUNT(*) AS n FROM events'
    bad_sql = 'SELECT brand FROM events'
    observe_sql(session, database, schema_sql)
    count_observation = observe_sql(session, database, count_sql)
    observe_sql(session, database, bad_sql)
    observe_sql(session, database, count_sql)

    result = session.chat('What information is still missing?', candidate=query(bad_sql),
                          context={'queries_remaining': 1})

    assert result.status == 'ok' and result.cost['model_calls'] == 1
    text, progress = prompt_progress(model)
    receipts = prompt_receipts(text)
    assert list(receipts) == ['O1', 'O2', 'O3', 'O4']
    assert [receipt['action']['content'] for receipt in receipts.values()] == [
        schema_sql, count_sql, bad_sql, count_sql]
    assert 'event_id | INTEGER' in receipts['O1']['observation']
    assert 'label | TEXT' in receipts['O1']['observation']
    assert any(entry['source_id'] == 'O1' for entry in progress['known_properties'])
    assert all('property' not in entry for entry in progress['known_properties'])
    attempts = progress['executed_queries']
    assert [attempt['source_id'] for attempt in attempts] == ['O1', 'O2', 'O3', 'O4']
    assert all(set(attempt) == {'source_id', 'outcome'} for attempt in attempts)
    assert receipts['O2']['observation'] == count_observation
    assert attempts[2]['outcome'] == 'error'
    assert 'no such column: brand' in receipts['O3']['observation']
    assert any(entry['source_id'] == 'O4' and entry['previous_source_id'] == 'O2'
               for entry in progress['repeated_queries'])
    assert progress['candidate_already_executed'] == 'O3'
    target = prompt_target(model)
    request = prompt_request(model)
    assert request.index('Find the leading brand.') < request.index('What information is still missing?')
    assert request.count('Find the leading brand.') == 1
    diagnostic = prompt_obstacle(model)
    assert 'missing_column' in diagnostic and request.count(diagnostic) == 1
    assert target['budget']['queries_remaining'] == 1
    assert set(target['gap']) == {'reason', 'source_ids', 'trigger_source_ids'}
    assert target['gap']['reason'] == 'candidate_contradiction'
    assert 'O3' in target['gap']['source_ids']
    assert receipts['O3']['action'] == query(bad_sql)
    assert 'candidate_problem' not in progress
    delivered = {entry['evidence_id']: entry for entry in result.delivered_evidence}
    assert delivered['O2']['observation'] == count_observation
    assert session.observation_count == 4  # The consultation executes no additional SQL.


def test_candidate_becomes_an_executed_attempt_only_after_a_public_receipt(database):
    model = Model(reply(sources=['O1']), reply(sources=['O2']))
    session = EGAB(model).start('Count events.', environment_id='clbench-database')
    observe_sql(session, database, 'PRAGMA table_info(events)')
    count_sql = 'SELECT COUNT(*) AS n FROM events'

    first = session.chat('Can this proposal answer the question?', candidate=query(count_sql))
    assert first.status == 'ok'
    prompt, before = prompt_progress(model)
    assert 'MAIN AGENT CANDIDATE (unexecuted)' in prompt
    assert [attempt['source_id'] for attempt in before['executed_queries']] == ['O1']
    assert count_sql not in [receipt['action']['content']
                             for receipt in prompt_receipts(prompt).values()]
    assert before['candidate_already_executed'] is None
    assert session.observation_count == 1

    observation = observe_sql(session, database, count_sql)
    second = session.chat('Discuss the actual result.', candidate=query(count_sql))
    assert second.status == 'ok'
    text, after = prompt_progress(model, 1)
    assert [attempt['source_id'] for attempt in after['executed_queries']] == ['O1', 'O2']
    assert [receipt['action']['content']
            for receipt in prompt_receipts(text).values()].count(count_sql) == 1
    assert after['candidate_already_executed'] == 'O2'
    assert second.delivered_evidence[0]['observation'] == observation
    assert session.observation_count == 2


def test_progress_includes_qualified_historical_structure_without_copying_its_body(database):
    def historical_schema(table, **qualifications):
        return {'schema': {'kind': 'table_schema', 'table': table,
                           'columns': [{'name': 'historical_field', 'type': 'TEXT'}],
                           'complete': True},
                'action': query(f'PRAGMA table_info({table})'),
                'observation': 'Query result:\n\nHISTORICAL_RESULT_SENTINEL',
                **qualifications}

    historical = {
        'M1': {'knowledge': {'kind': 'table_schema', 'table': 'audit_records'},
               'evidence_ids': ['Q0:O1'], 'stage': 'after', 'status': 'current'},
        'Q0:O1': historical_schema('audit_records', stage='after', status='current',
                                  semantically_verified=False),
        'Q0:O2': historical_schema('legacy_records'),
        'Q0:O3': historical_schema('stale_records', stage='before', status='stale'),
        'Q0:O4': historical_schema('truncated_records', truncated=True),
        'Q0:O5': historical_schema('terminal_records', outcome='terminal'),
        'Q0:O6': historical_schema('completed_records', instance_complete=True),
    }
    model = Model(reply(sources=['Q0:O1', 'Q0:O2', 'O1']))
    session = EGAB(model).start('Compare the available public structures.',
        environment_id='clbench-database', environment='after',
        observations={'stage': 'after'}, historical_evidence=historical)
    schema_sql = 'PRAGMA table_info(events)'
    count_sql = 'SELECT COUNT(*) AS n FROM events'
    observe_sql(session, database, schema_sql)
    observe_sql(session, database, count_sql)

    result = session.chat('Which structures are already known?')

    assert result.status == 'ok' and result.cost['model_calls'] == 1
    text, progress = prompt_progress(model)
    known = progress['known_properties']
    schemas = [item for item in known if item['kind'] == 'table_schema']
    assert {(item['source_id'], item['table']) for item in schemas} == {
        ('O1', 'events'), ('Q0:O1', 'audit_records'), ('Q0:O2', 'legacy_records')}
    assert len(schemas) == 3  # M1 indexes Q0:O1; it is not another observation.
    assert {item['source_id'] for item in known} == {'O1', 'Q0:O1', 'Q0:O2'}
    assert next(item for item in schemas if item['source_id'] == 'Q0:O1') == {
        'source_id': 'Q0:O1', 'kind': 'table_schema', 'table': 'audit_records',
        'stage': 'after', 'status': 'current', 'semantically_verified': False}
    for item in schemas:
        if item['source_id'] == 'O1':
            assert not {'stage', 'status', 'semantically_verified'} & item.keys()
            continue
        body = text.split(f"[{item['source_id']}] Historical source:\n", 1)[1]
        source, _ = json.JSONDecoder().raw_decode(body)
        # The session supplies a default semantic qualification; it must not
        # manufacture stage/status for sources that did not provide them.
        assert {key: item[key] for key in ('stage', 'status', 'semantically_verified') if key in item} == {
            key: source[key] for key in ('stage', 'status', 'semantically_verified') if key in source}
    assert progress['executed_queries'] == [
        {'source_id': 'O1', 'outcome': 'success'}, {'source_id': 'O2', 'outcome': 'success'}]
    assert all(set(item) <= {'source_id', 'kind', 'table', 'column', 'relation_type',
                             'stage', 'status', 'semantically_verified'} for item in known)
    request = prompt_request(model)
    assert all(body not in request for body in (schema_sql, count_sql,
        historical['Q0:O1']['action']['content'], 'historical_field',
        'HISTORICAL_RESULT_SENTINEL', 'event_id'))
    assert prompt_receipts(text)['O1']['action'] == query(schema_sql)
    assert session.observation_count == 2


@pytest.mark.parametrize('read_omitted_source', [False, True])
def test_progress_index_needs_readback_before_citing_an_omitted_source(database, read_omitted_source):
    if read_omitted_source:
        outputs = [{'tool': 'read_public_evidence', 'arguments': {'evidence_id': 'O1'}},
                   reply('The original schema is available.', ['O1'])]
    else:
        outputs = [reply('The original schema is available.', ['O1']),
                   reply('Read the original source before citing it.')]
    model = Model(*outputs)
    session = EGAB(model, config=CollaborationConfig(
        max_history_chars=2000, max_steps=2, max_model_calls=2)).start(
            'Inspect event fields.', environment_id='clbench-database')
    schema_observation = observe_sql(session, database, 'PRAGMA table_info(events)')
    session.observe(action=query('SELECT label FROM events'),
                    observation='Query result:\n\nlabel\n-----\n' + 'recent observation ' * 300)

    result = session.chat('Use the known schema if its source is available.')

    assert result.status == 'ok' and result.cost['model_calls'] == 2
    prompt, progress = prompt_progress(model)
    assert any(entry['source_id'] == 'O1' for entry in progress['known_properties'])
    assert '[O1] Action:' not in prompt and '[O1] INCOMPLETE RECEIPT' not in prompt
    assert result.sources == (['O1'] if read_omitted_source else [])
    if read_omitted_source:
        assert result.delivered_evidence[0]['observation'] == schema_observation
    else:
        feedback = json.loads(model.requests[1]['messages'][-1]['content'])['observation']
        assert 'Unknown or omitted public evidence source: O1' in feedback['error']
        assert result.delivered_evidence == []
    assert session.observation_count == 2
