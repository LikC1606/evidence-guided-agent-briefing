"""An initial catalog opens exact discovery through the existing brief seam."""

from copy import deepcopy
import json
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from scripts import benchmark_database as host_database
from scripts.database_assistance import prepare_turn
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, reply
from tests.test_database_probe_brief import public_receipt
from tests.test_database_replay_parity import (ANSWER, Transport, compare_requests,
                                               configuration, public_task, query, record)


# Public environment wording from the native q02 episode, without its results.
ENVIRONMENT = (
    '\n\nYou have access to a SQLite database that contains three separate product datasets '
    'covering different categories: office products, electronics, and musical instruments. '
    'Each dataset has its own set of tables. You will need to explore the schema to determine '
    'which tables belong to which product category.'
)
TASK = ('How many office product reviews were posted in calendar year 2022 for products whose '
        'catalog list price is strictly between $20 and $200 (exclude products priced exactly '
        'at those boundaries)?' + ENVIRONMENT)
CATALOG_SQL = "SELECT name FROM sqlite_master WHERE type='table'"
DISCOVERY = 'PRAGMA table_info(inventory_g1);'
STAGE = 'pre_migration'


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as connection:
        connection.executescript(
            'CREATE TABLE inventory_g1(ref_id TEXT, title TEXT, price REAL);'
            'CREATE TABLE feedback_g1(ref_id TEXT, ts INTEGER);'
            'CREATE TABLE unrelated(scope_sentinel TEXT);'
            "INSERT INTO unrelated VALUES ('unrelated row sentinel');"
            'CREATE TABLE product_attributes_x(item_id TEXT, attr_key TEXT);'
            'CREATE TABLE attrs_x_legacy(item_id TEXT, attr_key TEXT);'
        )
        yield connection


def source(database, sql=CATALOG_SQL):
    return {**public_receipt(database, sql), 'stage': STAGE, 'status': 'current'}


def initial_turn(sources, *, task=TASK, receipts=(), candidate=None,
                 new_historical_ids=None, context=None):
    return prepare_turn(
        task, 'Help advance the original task.', receipts=list(receipts), sources=sources,
        candidate=candidate, context={'stage': STAGE} if context is None else context,
        new_historical_ids=set(sources) if new_historical_ids is None else new_historical_ids,
        new_receipt_ids=[f'O{i}' for i in range(1, len(receipts) + 1)], automatic=True,
    )


@pytest.mark.parametrize('environment', [
    ENVIRONMENT,
    '\n\nYou have access to a SQLite database. Explore its schema before choosing a table.',
])
def test_initial_brief_delivers_one_catalog_before_any_action_without_executing_sql(database, environment):
    model = Model(reply('The listed names support structure discovery. Suggested query: '
                        + DISCOVERY, ['Q0:O1']),
                  reply('The catalog supports the same structure discovery.', ['Q0:O1']))
    egab = EGAB(model, experience=True,
                config=CollaborationConfig(max_model_calls=2, max_requests=2, max_steps=1))
    with egab.start('Inspect actual tables.', environment_id='clbench-database',
                    environment=STAGE) as previous:
        observe_sql(previous, database, CATALOG_SQL)
        observe_sql(previous, database, 'PRAGMA table_info(unrelated)')
        observe_sql(previous, database, 'SELECT scope_sentinel FROM unrelated')
    aggregate = source(database, 'SELECT COUNT(*) AS aggregate_sentinel FROM inventory_g1')
    executed = []
    database.set_trace_callback(executed.append)
    with egab.start(TASK.split('\n\n', 1)[0] + environment, environment_id='clbench-database',
                    environment=STAGE, observations={'stage': STAGE},
                    historical_evidence={'Q0:O99': aggregate}) as session:
        assert session.observation_count == 0 and not model.requests
        result = session.brief(context={'queries_remaining': 15, 'actor_calls_remaining': 32})
        assert result is not None and result.status == 'ok' and DISCOVERY in result.message
        assert result.sources == ['Q0:O1']
        assert [item['evidence_id'] for item in result.delivered_evidence] == ['Q0:O1']
        prompt = json.dumps(model.requests[0], ensure_ascii=False)
        assert 'initial_catalog_discovery' in prompt and 'inventory_g1' in prompt
        assert all(hidden not in prompt for hidden in (
            'scope_sentinel', 'unrelated row sentinel', 'aggregate_sentinel', 'Q0:O99'))
        assert session.public_receipts == [] and executed == []
        assert session.brief() is None
        assert session.report()['remaining_model_calls'] == 1
        assert session.model_calls == session.requests == len(model.requests) == 1
        assert session.chat('Discuss this same discovery.').status == 'ok'
        assert session.chat('Discuss this same discovery.').status in {'call_limit', 'request_limit'}
        assert session.model_calls == session.requests == len(model.requests) == 2


@pytest.mark.parametrize('qualification', [
    'no_catalog', 'partial', 'stale', 'wrong_stage', 'missing_stage',
    'truncated_source', 'truncated_projection', 'discussed',
])
def test_initial_discovery_requires_a_fresh_complete_current_same_stage_catalog(database, qualification):
    catalog = source(database, CATALOG_SQL + " AND name LIKE 'inventory%'" if qualification == 'partial'
                     else CATALOG_SQL)
    sources, new_ids, context = {'Q0:O1': catalog}, {'Q0:O1'}, {'stage': STAGE}
    if qualification == 'no_catalog':
        sources = {}
    elif qualification == 'stale':
        catalog['status'] = 'stale'
    elif qualification == 'wrong_stage':
        catalog['stage'] = 'post_migration'
    elif qualification == 'missing_stage':
        context = {}
    elif qualification == 'truncated_source':
        catalog['truncated'] = True
    elif qualification == 'truncated_projection':
        catalog['projections'] = [{**deepcopy(catalog), 'truncated': True}]
    elif qualification == 'discussed':
        new_ids = set()
    prepared = initial_turn(sources, new_historical_ids=new_ids, context=context)
    assert prepared['gap'] is None
    assert prepared['brief_support']['initial_catalog_discovery_source_ids'] == []


@pytest.mark.parametrize('situation', ['no_exploration_requirement', 'no_environment', 'current', 'candidate'])
def test_initial_catalog_does_not_replace_an_existing_action_or_unrequested_exploration(database, situation):
    arguments = {}
    if situation == 'no_exploration_requirement':
        arguments['task'] = 'Count office products.\n\nYou have access to a SQLite database with separate product datasets.'
    elif situation == 'no_environment':
        arguments['task'] = 'Explore the schema and count office products.'
    elif situation == 'current':
        arguments['receipts'] = [public_receipt(database, 'SELECT 1')]
    elif situation == 'candidate':
        arguments['candidate'] = {'action': 'QUERY', 'content': DISCOVERY}
    prepared = initial_turn({'Q0:O1': source(database)}, **arguments)
    assert prepared['brief_support']['initial_catalog_discovery_source_ids'] == []


def test_catalog_names_do_not_open_historical_aggregates_or_choose_attribute_statistics(database):
    sources = {
        'Q0:O1': source(database),
        'Q0:O2': source(database, 'PRAGMA table_info(product_attributes_x)'),
        'Q0:O3': source(database, 'SELECT COUNT(*) AS aggregate_sentinel FROM attrs_x_legacy'),
    }
    prepared = initial_turn(sources, task=(
        'What is the ratio of how many lines of product attribute data exist in the current '
        'feed to how many exist in the older attribute export? Round to 2 decimal places.' + ENVIRONMENT))
    assert prepared['gap']['reason'] == 'initial_catalog_discovery'
    assert prepared['gap']['source_ids'] == prepared['gap']['trigger_source_ids'] == ['Q0:O1']
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert prepared['property_decisions'] == []
    assert 'aggregate_sentinel' not in json.dumps(prepared)
    assert 'physical names only' in prepared['gap']['objective']


def test_an_explicit_known_table_keeps_its_existing_history_target(database):
    sources = {'Q0:O1': source(database),
               'Q0:O2': source(database, 'PRAGMA table_info(inventory_g1)')}
    prepared = initial_turn(sources, task='Inspect inventory_g1.' + ENVIRONMENT)
    assert prepared['brief_support']['initial_catalog_discovery_source_ids'] == []
    assert prepared['gap']['reason'] == 'exact_historical_information'
    assert 'Q0:O2' in prepared['gap']['source_ids']


@pytest.mark.parametrize('remaining', ['queries_remaining', 'actor_calls_remaining'])
def test_initial_catalog_keeps_existing_budget_exhaustion_silent(database, remaining):
    model = Model()
    with EGAB(model).start(TASK, environment_id='clbench-database', environment=STAGE,
                           observations={'stage': STAGE},
                           historical_evidence={'Q0:O1': source(database)}) as session:
        assert session.brief(context={remaining: 0}) is None
        assert not model.requests and session.requests == session.model_calls == 0


def test_initial_catalog_matches_live_and_replay_before_the_first_actor_call(database, tmp_path, monkeypatch):
    monkeypatch.setattr(host_database.time, 'monotonic', lambda: 100.0)
    catalog = source(database)
    prior = public_task(0, [(catalog['action'], catalog['observation'])])
    current = {**public_task(1), 'prompt': TASK}
    host, result, calls = compare_requests(
        tmp_path, current, history=[prior],
        helpers=[reply('Suggested query: ' + DISCOVERY, ['Q0:O1'])],
    )
    assert [call['role'] for call in calls] == ['helper', 'actor']
    assert host.current['consultations'][0]['receipt_count'] == 0
    assert result['new_reply']['sources'] == ['Q0:O1']
    assert result['reconstructed_actor_calls'] == 0


def test_initial_catalog_leaves_baseline_and_entry_control_actor_inputs_identical(database, tmp_path):
    catalog = source(database)
    prior = public_task(0, [(catalog['action'], catalog['observation'])])
    current = {**public_task(1), 'prompt': TASK}
    initial_inputs = []
    for arm in ('baseline', host_database.ENTRY_CONTROL_ARM):
        output = tmp_path / arm
        output.mkdir()
        transport = Transport([catalog['action'], ANSWER, ANSWER])
        host = host_database.DatabaseSession(transport, configuration(), arm, 0, output)
        action, _ = host.respond(query(prior))
        record(host, action, catalog['observation'])
        action, _ = host.respond(query(prior))
        assert action == ANSWER
        record(host, action, 'Completed prior public task.', terminal=True)
        action, _ = host.respond(query(current))
        assert action == ANSWER
        initial_inputs.append(transport.calls[-1]['messages'])
        assert host.collaboration is None and host.helper is None
        assert all(call['role'] == 'actor' for call in transport.calls)
    assert initial_inputs[0] == initial_inputs[1]
