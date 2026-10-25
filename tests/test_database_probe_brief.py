"""Automatic brief keeps observed probe bodies on the selected dataset seam."""

import json
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from scripts.collaboration_domain import DatabaseEvidenceAdapter
from scripts.database_assistance import prepare_turn
from scripts.database_evidence import annotate_receipt
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import observe_sql, prompt_request, reply
from tests.test_database_probe_memory import COVERAGE, DESCRIPTION, RELATIONSHIP, SAMPLE, decisions


def public_receipt(db, sql):
    cursor = db.execute(sql)
    names = [column[0] for column in cursor.description]
    rows = [' | '.join('NULL' if value is None else str(value) for value in row)
            for row in cursor.fetchall()]
    action = {'action': 'QUERY', 'content': sql}
    observation = ('Query result:\n\n' + ' | '.join(names) + '\n'
                   + '+'.join('-' * len(name) for name in names) + '\n' + '\n'.join(rows))
    return {'action': action, 'observation': observation,
            **annotate_receipt(action, observation)}


@pytest.fixture
def database():
    with sqlite3.connect(':memory:') as db:
        db.executescript(
            'CREATE TABLE inventory_g1(title TEXT, main_category TEXT, price_raw INTEGER, price_display REAL);'
            "INSERT INTO inventory_g1 VALUES ('Stapler','Office',1500,15),('Pencil','Office',200,NULL);"
            'CREATE TABLE inventory_g2(title TEXT, main_category TEXT, price_raw INTEGER, price_display REAL);'
            "INSERT INTO inventory_g2 VALUES ('USB cable','Computers',1000,10),('Headphones','Audio',3000,NULL);"
            'CREATE TABLE unrelated(title TEXT, main_category TEXT, price_raw INTEGER, price_display REAL);'
            "INSERT INTO unrelated VALUES ('Unrelated receipt marker','Other',1000,10);"
        )
        yield db


def test_brief_input_reuses_named_table_probe_instead_of_restarting_sampling(database):
    model = Model(reply('The earlier unfiltered records are observed. Suggested query: '
                        + COVERAGE.replace('inventory', 'inventory_g1'),
                        ['Q0:O2']))
    egab = EGAB(model, experience=True)
    with egab.start('Inspect products.', environment_id='clbench-database', environment='current') as previous:
        observe_sql(previous, database, 'PRAGMA table_info(inventory_g1)')
        original = observe_sql(previous, database, SAMPLE.replace('inventory', 'inventory_g1'))
    with egab.start('How many office products cost more than $20?' + DESCRIPTION,
                    environment_id='clbench-database', environment='current') as session:
        observe_sql(session, database, 'PRAGMA table_info(inventory_g1)')
        result = session.brief(context={'queries_remaining': 14})
        assert result is not None and result.status == 'ok'
        prompt = model.requests[0]['messages'][1]['content']
        assert '[Q0:O2] Historical source:' in prompt
        source = json.JSONDecoder().raw_decode(prompt.split('[Q0:O2] Historical source:\n', 1)[1])[0]
        assert source['observation'] == original
        assert 'Stapler' in prompt and 'Pencil' in prompt
        dataset = next(item for item in decisions(prompt) if item['decision'] == 'dataset_representation')
        assert dataset['state'] == 'observed_values_available'
        assert 'Q0:O2' in dataset['source_ids']
        assert session.observation_count == 1
    assert len(model.requests) == 1


def test_brief_keeps_catalog_comparison_probes_and_excludes_unrelated_history(database):
    model = Model(reply('Public comparison records are available. Suggested query: '
                        + SAMPLE.replace('inventory', 'inventory_g1'),
                        ['Q0:O3']))
    egab = EGAB(model, experience=True,
                config=CollaborationConfig(memory_max_chars=30000))
    with egab.start('Inspect product candidates.', environment_id='clbench-database', environment='current') as previous:
        observe_sql(previous, database, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(previous, database, 'PRAGMA table_info(inventory_g2)')
        observed = {}
        for index, sql in enumerate((SAMPLE, COVERAGE, RELATIONSHIP), 3):
            observed[f'Q0:O{index}'] = observe_sql(previous, database, sql.replace('inventory', 'inventory_g2'))
        observe_sql(previous, database, 'PRAGMA table_info(unrelated)')
        observe_sql(previous, database, SAMPLE.replace('inventory', 'unrelated'))
    with egab.start('How many electronics products cost more than $50?' + DESCRIPTION,
                    environment_id='clbench-database', environment='current') as session:
        observe_sql(session, database, 'PRAGMA table_info(inventory_g1)')
        result = session.brief(context={'queries_remaining': 14})
        assert result is not None and result.status == 'ok'
        prompt = model.requests[0]['messages'][1]['content']
        for identifier, observation in observed.items():
            assert f'[{identifier}] Historical source:' in prompt
            assert json.dumps(observation, ensure_ascii=False) in prompt
        assert 'Unrelated receipt marker' not in prompt
        assert '[Q0:O7] Historical source:' not in prompt
        comparison = next(item for item in decisions(prompt)
                          if item['decision'] == 'dataset_representation'
                          and item['table'] == 'inventory_g2')
        assert comparison['state'] == 'observed_values_available'
        assert 'Q0:O3' in comparison['source_ids']
    assert len(model.requests) == 1


def test_automatic_scope_can_use_explicit_probe_without_retained_schema(database):
    sample = public_receipt(database, SAMPLE.replace('inventory', 'inventory_g2'))
    source = {**sample, 'stage': 'current', 'status': 'current', 'source': 'historical_experience'}
    candidate = {'action': 'QUERY', 'content': 'SELECT title FROM inventory_g2 LIMIT 2'}
    prepared = prepare_turn(
        'Inspect electronics inventory_g2 products.' + DESCRIPTION, 'Reuse known records.',
        receipts=[], sources={'Q0:O1': source}, candidate=candidate,
        new_historical_ids={'Q0:O1'}, automatic=True,
    )
    assert prepared['gap']['reason'] == 'exact_historical_information'
    assert prepared['historical_source_ids'] == ['Q0:O1']
    assert prepared['brief_support']['target_tables'] == ['inventory_g2']


def test_catalog_name_alone_does_not_admit_an_arbitrary_historical_aggregate(database):
    catalog = public_receipt(database, "SELECT name FROM sqlite_master WHERE type='table'")
    aggregate = public_receipt(database, 'SELECT AVG(price_raw) FROM inventory_g2')
    sources = {
        'Q0:O1': {**catalog, 'status': 'current'},
        'Q0:O2': {**aggregate, 'status': 'current'},
    }
    current = public_receipt(database, 'PRAGMA table_info(inventory_g1)')
    prepared = prepare_turn(
        'How many electronics products cost more than $50?' + DESCRIPTION, 'Help.',
        receipts=[current], sources=sources, automatic=True,
    )
    assert 'Q0:O2' not in prepared['historical_source_ids']


@pytest.mark.parametrize('retain_product_history', [False, True])
def test_review_title_does_not_replace_the_raw_time_profile(database, retain_product_history):
    profile = ('SELECT typeof(ts), length(CAST(ts AS TEXT)), COUNT(*), MIN(ts), MAX(ts) '
               'FROM feedback GROUP BY typeof(ts), length(CAST(ts AS TEXT));')
    model = Model(reply('Suggested query: ' + profile, ['O1']))
    egab = EGAB(model, experience=True)
    if retain_product_history:
        with egab.start('Inspect products.', environment_id='clbench-database') as previous:
            observe_sql(previous, database, 'PRAGMA table_info(inventory_g1)')
            observe_sql(previous, database, SAMPLE.replace('inventory', 'inventory_g1'))
    database.executescript(
        'CREATE TABLE feedback(id INTEGER PRIMARY KEY, item_id TEXT, ref_id TEXT, uid TEXT, '
        'rtg REAL, ttl TEXT, body TEXT, ts INTEGER, hlp_ct INTEGER, vrf INTEGER);'
        "INSERT INTO feedback VALUES (1,'A','A','U',3,'Review title','Review body',"
        '1640995200000,0,1);')
    with egab.start('How many electronics reviews were posted in 2022?' + DESCRIPTION,
                    environment_id='clbench-database') as session:
        observe_sql(session, database, 'PRAGMA table_info(feedback)')
        result = session.brief(context={'queries_remaining': 14})
        assert result is not None and result.status == 'ok'
        assert profile in result.message and result.cost['model_calls'] == 1
        prompt = model.requests[0]['messages'][1]['content']
        properties = decisions(prompt)
        assert any(item['decision'] == 'time_representation' for item in properties)
        assert not any(item['decision'] == 'dataset_representation'
                       and item['table'] == 'feedback' for item in properties)
        assert 'RAW time fields' in prompt_request(model)
        assert session.observation_count == 1
    assert len(model.requests) == 1


def test_product_dataset_discovery_still_requires_an_unfiltered_title_sample(database):
    adapter = DatabaseEvidenceAdapter(experience=False, config=CollaborationConfig())
    prepared = adapter.prepare_turn(
        'How many electronics products are there?' + DESCRIPTION, 'Help.',
        receipts=[public_receipt(database, 'PRAGMA table_info(inventory_g1)')], sources={},
        automatic=True,
    )
    assert prepared['gap']['decision'] == 'dataset_representation'
    assert prepared['gap']['dataset_observation'] == {
        'table': 'inventory_g1', 'columns': ['title', 'main_category']}
    invalid = {'message': 'Suggested query: SELECT COUNT(*) FROM inventory_g1;'}
    assert 'Dataset identity is still unobserved' in adapter.validate_reply(invalid)
    valid = {'message': 'Suggested query: SELECT title, main_category FROM inventory_g1 LIMIT 5;'}
    assert adapter.validate_reply(valid) is None


@pytest.mark.parametrize('reason', ['candidate_contradiction', 'error', 'investigation_result'])
def test_product_title_does_not_override_an_explicit_time_or_repair_goal(database, reason):
    database.execute('CREATE TABLE product_events(title TEXT, main_category TEXT, ts INTEGER)')
    schema = public_receipt(database, 'PRAGMA table_info(product_events)')
    receipts, candidate, investigation = [schema], None, None
    if reason == 'candidate_contradiction':
        candidate = {'action': 'QUERY', 'content': 'SELECT absent FROM product_events'}
    elif reason == 'error':
        receipts.append({'action': {'action': 'QUERY', 'content': 'SELECT absent FROM product_events'},
                         'observation': 'Query result:\n\nERROR: no such column: absent'})
    else:
        investigation = {'origin_reply_id': 'C1', 'stage': None,
                         'created_after_observation_count': 0, 'proposed_action': schema['action']}
    adapter = DatabaseEvidenceAdapter(experience=False, config=CollaborationConfig())
    prepared = adapter.prepare_turn(
        'How many electronics products were added in 2022?' + DESCRIPTION, 'Help.',
        receipts=receipts, sources={}, candidate=candidate, investigation=investigation,
    )
    assert prepared['gap']['reason'] == reason
    assert 'dataset_observation' not in prepared['gap']
    assert adapter.validate_reply({
        'message': 'Suggested query: SELECT MIN(ts), MAX(ts) FROM product_events;'
    }) is None


@pytest.mark.parametrize('lookup', [
    'SELECT COUNT(*) FROM electronics.products',
    'PRAGMA table_info(electronics_products)',
    "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%electronics%'",
    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE '%electronics%'",
])
def test_a_complete_catalog_supplies_exact_discovery_after_a_failed_name_guess(database, lookup):
    discovery = 'PRAGMA table_info(inventory_g2);'
    model = Model(reply('The observed names support structure discovery. Suggested query: '
                        + discovery, ['Q0:O1']))
    egab = EGAB(model, experience=True)
    with egab.start('Inspect available tables.', environment_id='clbench-database') as previous:
        observe_sql(previous, database, "SELECT name FROM sqlite_master WHERE type='table'")
        observe_sql(previous, database, 'PRAGMA table_info(unrelated)')
        observe_sql(previous, database, SAMPLE.replace('inventory', 'unrelated'))
    with egab.start('How many electronics products have reviews?' + DESCRIPTION,
                    environment_id='clbench-database') as session:
        assert session.brief() is None
        if lookup.startswith(('PRAGMA', 'SELECT name')):
            assert database.execute(lookup).fetchall() == []
            session.observe(action={'action': 'QUERY', 'content': lookup},
                            observation='Query result:\n\n(no results)')
        else:
            observe_sql(session, database, lookup)
        result = session.brief(context={'queries_remaining': 14})
        assert result is not None and result.status == 'ok' and discovery in result.message
        prompt = model.requests[0]['messages'][1]['content']
        source = json.JSONDecoder().raw_decode(prompt.split('[Q0:O1] Historical source:\n', 1)[1])[0]
        assert source['schema'] == {
            'kind': 'table_list', 'tables': ['inventory_g1', 'inventory_g2', 'unrelated'], 'complete': True}
        assert 'Unrelated receipt marker' not in prompt
        assert '[Q0:O2] Historical source:' not in prompt
        assert 'Catalog names do not establish which dataset' in prompt
        assert 'dataset_representation' not in prompt
        assert session.observation_count == 1 and session.brief() is None
    assert len(model.requests) == 1


@pytest.mark.parametrize('qualification', ['partial', 'stale'])
def test_a_partial_or_stale_catalog_does_not_supply_replacement_discovery(database, qualification):
    sql = "SELECT name FROM sqlite_master WHERE type='table'"
    if qualification == 'partial':
        sql += " AND name LIKE 'inventory%'"
    catalog = public_receipt(database, sql)
    prepared = prepare_turn(
        'Count electronics products.' + DESCRIPTION, 'Help.',
        receipts=[{'action': {'action': 'QUERY', 'content': 'SELECT COUNT(*) FROM electronics_products'},
                   'observation': 'Query result:\n\nERROR: no such table: electronics_products'}],
        sources={'Q0:O1': {**catalog, 'status': 'stale' if qualification == 'stale' else 'current'}},
        automatic=True,
    )
    assert prepared['gap'] is None
    assert not prepared['brief_support']['catalog_discovery_source_ids']
