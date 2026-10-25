"""Time observations reach the helper before an untested date aggregate."""

import json
import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply


@pytest.mark.parametrize('sql_type,value', [
    ('INTEGER', 2019686400000), ('INTEGER', 2019686400), ('TEXT', '2034-01-01'),
])
def test_time_structure_starts_value_observation_and_its_result_continues_the_same_goal(sql_type, value):
    model = Model(reply('The time encoding is unobserved. Suggested query: '
                        'SELECT ts FROM feedback LIMIT 3;', ['O1']),
                  reply('Use the raw values to test the conversion before counting dates.', ['O1', 'O2']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute(f'CREATE TABLE feedback(ts {sql_type}, body TEXT)')
        connection.execute('INSERT INTO feedback VALUES (?, ?)', (value, 'sample'))
        with EGAB(model, experience=True).start(
                'How many reviews have dates in 2034 or later?', environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(feedback)')
            assert session.model_calls == 0
            first = session.brief(context={'queries_remaining': 14})
            assert first.status == 'ok' and first.sources == ['O1']
            request = prompt_request(model)
            assert 'time_representation' in request
            assert 'RAW time fields' in request and 'do not establish units' in request
            assert 'mixed encodings' in request
            assert session.brief() is None
            observe_sql(session, connection, 'SELECT ts FROM feedback LIMIT 3')
            second = session.brief(context={'queries_remaining': 13})
            assert second.status == 'ok' and second.sources == ['O1', 'O2']
            assert str(value) in json.dumps(model.requests[1])
            assert 'unixepoch expects seconds' in prompt_request(model, 1)
            assert session.observation_count == 2
            assert session.brief() is None
    assert len(model.requests) == 2


def test_a_time_column_does_not_start_an_unrelated_task_investigation():
    model = Model()
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE feedback(ts INTEGER, body TEXT)')
        with EGAB(model).start('How many reviews are present?', environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(feedback)')
            assert session.brief() is None
    assert model.requests == []


def test_catalog_ddl_and_pragma_supply_the_same_time_discovery_prerequisites():
    model = Model(reply('Suggested query: SELECT MIN(ts), MAX(ts) FROM feedback;', ['O1']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE feedback(ts INTEGER, body TEXT)')
        with EGAB(model).start('How many reviews were posted in 2034?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, "SELECT sql FROM sqlite_master WHERE name='feedback'")
            assert session.brief().status == 'ok'
            assert 'time_representation' in prompt_request(model)
            assert session.observation_count == 1


def test_a_raw_range_answers_the_information_goal_even_when_actor_simplifies_the_suggested_query():
    model = Model(reply('Suggested query: SELECT typeof(ts), length(ts), MIN(ts), MAX(ts) '
                        'FROM feedback GROUP BY typeof(ts), length(ts);', ['O1']),
                  reply('The observed range needs a conversion that preserves future outliers.', ['O2']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE feedback(ts INTEGER)')
        connection.executemany('INSERT INTO feedback VALUES (?)', [(2019686400000,), (999499485000000,)])
        with EGAB(model).start('How many reviews have dates in 2034 or later?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(feedback)')
            assert session.brief().status == 'ok'
            observe_sql(session, connection, 'SELECT MIN(ts), MAX(ts) FROM feedback')
            assert session.brief().status == 'ok'
            request = prompt_request(model, 1)
            assert 'observed_values_available' in request
            assert 'outside their supported calendar range' in request
            assert '999499485000000' in json.dumps(model.requests[1])
            observe_sql(session, connection, 'SELECT COUNT(*) FROM feedback')
            assert session.brief() is None
    assert len(model.requests) == 2


def test_an_actor_aggregate_does_not_discharge_an_unexecuted_time_profile():
    model = Model(reply('Suggested query: SELECT MIN(ts), MAX(ts) FROM feedback;', ['O1']),
                  reply('The time encoding is still unobserved; the count cannot establish the date condition.',
                        ['O1', 'O2']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE feedback(ts INTEGER)')
        connection.execute('INSERT INTO feedback VALUES (2019686400000)')
        with EGAB(model).start('How many reviews were posted in 2034 or later?',
                               environment_id='clbench-database') as session:
            observe_sql(session, connection, 'PRAGMA table_info(feedback)')
            assert session.brief().status == 'ok'
            observe_sql(session, connection, 'SELECT COUNT(*) FROM feedback WHERE ts >= 2034000000')
            assert session.brief().status == 'ok'
            assert 'task_statistic_gap' in prompt_request(model, 1)
            assert 'has not executed' in prompt_request(model, 1)
            assert session.brief() is None
