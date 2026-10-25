"""Automatic help needs a relevant positive source, not an error alone."""

import json
import sqlite3

import pytest

from egab import EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply


def start(egab, task='Inspect the available records.'):
    return egab.start(task, environment_id='clbench-database', environment='current')


def history(egab, connection):
    with start(egab) as earlier:
        observe_sql(earlier, connection, 'PRAGMA table_info(inventory_a)')
        observe_sql(earlier, connection, 'PRAGMA table_info(inventory_b)')


@pytest.mark.parametrize('sql', ['PRAGMA table_info(absent)', 'SELECT missing FROM absent'])
def test_unrelated_history_cannot_turn_a_failed_lookup_into_automatic_help(sql):
    model = Model(reply('The earlier structure is available for explicit discussion.', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE inventory_a(item_id TEXT); CREATE TABLE inventory_b(other_id TEXT);')
        history(egab, connection)
        with start(egab) as session:
            observe_sql(session, connection, sql)
            assert session.brief() is None
            assert model.requests == [] and session.model_calls == 0
            assert session.chat('Explain the limits of the earlier structure.').status == 'ok'
            assert 'inventory_a' in json.dumps(model.requests)


def test_automatic_context_and_readback_exclude_other_tables_but_chat_keeps_them():
    model = Model(reply('Use the observed item_id field.', ['Q0:O1']),
                  reply('The other table has its own observed structure.', ['Q0:O2']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE inventory_a(item_id TEXT); '
                                 'CREATE TABLE inventory_b(unrelated_sentinel TEXT);')
        history(egab, connection)
        with start(egab) as session:
            observe_sql(session, connection, 'SELECT missing FROM inventory_a')
            result = session.brief()
            assert result.status == 'ok' and result.sources == ['Q0:O1']
            automatic = json.dumps(model.requests[0])
            assert 'inventory_a' in automatic
            assert all(text not in automatic for text in ('inventory_b', 'unrelated_sentinel', 'Q0:O2'))
            assert session.brief() is None
            assert session.chat('Discuss the other historical structure.').status == 'ok'
            assert 'unrelated_sentinel' in json.dumps(model.requests[1])
            assert session.observation_count == 1


def test_hidden_history_remains_new_when_the_actor_later_queries_its_table():
    model = Model(reply('The first table has item_id.', ['Q0:O1']),
                  reply('The second table has other_id.', ['Q0:O2']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE inventory_a(item_id TEXT); CREATE TABLE inventory_b(other_id TEXT);')
        history(egab, connection)
        with start(egab) as session:
            observe_sql(session, connection, 'SELECT missing FROM inventory_a')
            assert session.brief().status == 'ok'
            observe_sql(session, connection, 'SELECT missing FROM inventory_b')
            assert session.brief().status == 'ok'
            assert 'Q0:O2' in json.dumps(model.requests[1])
            # Another failure supplies no new positive property or measurement.
            observe_sql(session, connection, 'SELECT also_missing FROM inventory_b')
            assert session.brief() is None
            assert len(model.requests) == 2


def test_older_registry_sources_cannot_bypass_a_narrower_automatic_snapshot(monkeypatch):
    model = Model(reply('Use the observed item_id field.', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE inventory_a(item_id TEXT); CREATE TABLE inventory_b(other_id TEXT);')
        history(egab, connection)
        with start(egab) as session:
            session._refresh_experience('Inspect the available records.', None)
            assert 'Q0:O2' in session.source_registry
            prepare = session.domain.prepare_experience

            def narrower(*args, **kwargs):
                snapshot = prepare(*args, **kwargs)
                snapshot['facts'] = [fact for fact in snapshot['facts']
                                     if fact.get('knowledge', {}).get('table') != 'inventory_b']
                return snapshot

            monkeypatch.setattr(session.domain, 'prepare_experience', narrower)
            observe_sql(session, connection, 'SELECT missing FROM inventory_a')
            assert session.brief().status == 'ok'
            assert 'Q0:O2' in session.source_registry
            assert 'Q0:O2' not in session.historical_evidence
            assert 'Q0:O2' not in json.dumps(model.requests[0])


def test_catalog_backed_comparison_survives_an_empty_lookup_for_a_different_table():
    model = Model(reply('Suggested query: SELECT COUNT(*) FROM product_attributes_x '
                        'UNION ALL SELECT COUNT(*) FROM attrs_x_legacy;', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.executescript('CREATE TABLE product_attributes_x(item_id TEXT, attr_key TEXT); '
                                 'CREATE TABLE attrs_x_legacy(item_id TEXT, attr_key TEXT);')
        with start(egab) as earlier:
            observe_sql(earlier, connection, "SELECT name FROM sqlite_master WHERE type='table'")
        task = ('What is the ratio of how many lines of product attribute data exist in the current feed '
                'to how many exist in the older attribute export? Round to 2 decimal places.')
        with start(egab, task) as session:
            assert session.brief() is None
            session.observe(action={'action': 'QUERY', 'content': 'PRAGMA table_info(products)'},
                            observation='Query result:\n\n(no results)')
            receipts = list(session.public_receipts)
            result = session.brief()
            assert result.status == 'ok' and result.sources == ['Q0:O1']
            assert session.public_receipts == receipts
            request = json.dumps(model.requests[0])
            assert 'product_attributes_x' in request and 'attrs_x_legacy' in request
            assert 'AUTOMATIC CONSULTATION SUPPORT' in request
            assert result.delivered_evidence[0]['evidence_id'] == 'Q0:O1'


def test_stale_structure_cannot_justify_an_automatic_replacement():
    model = Model(reply('This older structure needs current confirmation.', ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE inventory_a(item_id TEXT)')
        with start(egab) as earlier:
            observe_sql(earlier, connection, 'PRAGMA table_info(inventory_a)')
        with egab.start('Inspect the available records.', environment_id='clbench-database',
                        environment='changed') as session:
            observe_sql(session, connection, 'SELECT missing FROM inventory_a')
            assert session.brief() is None and model.requests == []
            assert session.chat('Explain the stale structure.').status == 'ok'


def test_catalog_supports_structure_discovery_for_the_actual_failed_table():
    model = Model(reply('The catalog contains this table, but its columns are unobserved. '
                        'Suggested query: PRAGMA table_info(feedback);', ['O1', 'O2']))
    with sqlite3.connect(':memory:') as connection:
        connection.execute('CREATE TABLE feedback(ts INTEGER)')
        with start(EGAB(model), 'How many reviews were posted in 2034?') as session:
            observe_sql(session, connection, "SELECT name FROM sqlite_master WHERE type='table'")
            assert session.brief() is None
            observe_sql(session, connection, 'SELECT timestamp FROM feedback')
            result = session.brief()
            assert result.status == 'ok'
            assert 'feedback' in json.dumps(model.requests[0])
            assert session.observation_count == 2
            observe_sql(session, connection, 'SELECT timestamp FROM absent')
            assert session.brief() is None
    assert len(model.requests) == 1
