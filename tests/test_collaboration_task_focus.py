"""Input/delivery checks with scripted helpers, not advice-quality measurements."""

import json
import sqlite3

import pytest

from egab import CollaborationConfig, EGAB
from tests.test_collaboration_agent import Model
from tests.test_collaboration_progress import (
    observe_sql, prompt_obstacle, prompt_progress, prompt_receipts, prompt_request, prompt_target, query, reply,
)


TASK = (
    'For office products that are still active in the catalog, compare average '
    'review text length in characters between reviews that are missing a text '
    'verification label and reviews that have one. Ignore reviews with no body '
    'text. Report the unlabeled average minus the labeled average. Round to 1 '
    'decimal place.'
)
BENCHMARK_BACKGROUND = (
    '\n\nYou have access to a SQLite database. PUBLIC_BACKGROUND_SENTINEL lists '
    'office products, electronics, and musical instruments.\n'
    'You may run up to 15 exploratory SQL queries.\n'
    'Actions:\nQUERY or ANSWER\n\nQueries used so far this question: 0/15'
)


@pytest.fixture
def database():
    connection = sqlite3.connect(':memory:')
    connection.executescript(
        'CREATE TABLE fdbk_g1(id INTEGER, ref_id TEXT, body TEXT, vrf INTEGER, verified_status TEXT);'
        'CREATE TABLE items_g1(ref_id TEXT, main_cat TEXT, status TEXT, str_nm TEXT);'
        'CREATE TABLE hidden_rows(hidden_label TEXT);')
    yield connection
    connection.close()


def prompt(model, turn=0):
    return model.requests[turn]['messages'][1]['content']


def walk(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def prompt_objects(text):
    decoder = json.JSONDecoder()
    for line in text.splitlines():
        if line.startswith(('{', '[')):
            try:
                value, _ = decoder.raw_decode(line)
            except json.JSONDecodeError:  # Receipt headings such as [O1].
                continue
            yield value


def historical_body(text, source_id):
    body = text.split(f'[{source_id}] Historical source:\n', 1)[1]
    return json.JSONDecoder().raw_decode(body)[0]


def schema_columns(observation):
    return {fields[1]: fields[2] for line in observation.splitlines()
            if len(fields := line.split(' | ')) >= 3 and fields[0].isdigit()}


def test_focus_keeps_text_label_active_population_subtraction_and_precision(database):
    model = Model(reply(sources=['O1', 'O2']))
    session = EGAB(model).start(TASK + BENCHMARK_BACKGROUND, environment_id='clbench-database',
                                environment='after', observations={'stage': 'after'})
    observe_sql(session, database, 'PRAGMA table_info(fdbk_g1)')
    observe_sql(session, database, 'PRAGMA table_info(items_g1)')
    assert model.requests == []

    result = session.chat('Suggest one useful observation.', context={'queries_remaining': 1})

    assert result.status == 'ok' and result.sources == ['O1', 'O2']
    text = prompt(model)
    assert text.count(TASK) == 1
    assert text.index(TASK) < text.index('Suggest one useful observation.')
    assert text.count('PUBLIC_BACKGROUND_SENTINEL') == 1
    assert 'Queries used so far this question: 0/15' not in text
    assert 'SQLite' in prompt_request(model).split('DATABASE ENVIRONMENT:\n', 1)[1]
    requirements = {item.get('id') for root in prompt_objects(text) for item in walk(root)
                    if isinstance(item, dict) and item.get('source') == 'public_task'}
    assert {'dataset_identity', 'verification', 'active_status', 'nonempty_body',
            'difference_direction', 'output_format'} <= requirements
    identity = next(item for item in prompt_target(model)['requirements'] if item['id'] == 'dataset_identity')
    assert 'office products' in identity['requirement']
    assert 'electronics' not in identity['requirement'] and 'musical instruments' not in identity['requirement']
    receipts = prompt_receipts(text)
    assert {'vrf': 'INTEGER', 'verified_status': 'TEXT', 'body': 'TEXT'}.items() <= (
        schema_columns(receipts['O1']['observation']).items())
    assert {'status': 'TEXT', 'main_cat': 'TEXT'}.items() <= (
        schema_columns(receipts['O2']['observation']).items())
    # Full schema appears once. A derived encoding target may name its one
    # field, but neither progress nor decisions copies a schema/value body.
    decisions = json.JSONDecoder().raw_decode(text.split('PROPERTY DECISIONS ', 1)[1].split('\n', 1)[1])[0]
    assert all(text.count(identifier) == 1 + sum(item.get('column') == identifier for item in decisions)
               for identifier in ('verified_status', 'vrf', 'str_nm', 'main_cat'))
    assert any(item.get('queries_remaining') == 1 for root in prompt_objects(text)
               for item in walk(root) if isinstance(item, dict))
    assert session.observation_count == 2 and result.cost['model_calls'] == 1


def test_brand_count_and_median_survive_the_session_interface():
    model = Model(reply('The counted entities remain brands, not reviews.'),
                  reply('The successful mean is only exploratory; a median is still unresolved.', ['O1']))
    brand = EGAB(model).start(
        'How many instrument brands have at least one customer review in each of the calendar years 2019, 2020, and 2021?',
        environment_id='clbench-database')
    assert brand.chat('Which entity must be counted?').status == 'ok'
    requirements = {item['id']: item for item in prompt_target(model)['requirements']}
    assert 'brands' in requirements['statistical_grain']['requirement']
    assert 'aggregate reviews' not in prompt_request(model)
    assert requirements['statistical_grain']['task_excerpt'] == 'instrument brands'

    median = EGAB(model).start('What is the median positive product price?', environment_id='clbench-database')
    median.observe(action=query('SELECT AVG(price) FROM products WHERE price > 0'),
                   observation='Query result:\n\nAVG(price)\n----------\n12.5')
    calls = len(model.requests)
    assert median.observation_count == 1 and calls == 1
    result = median.brief(context={'queries_remaining': 5, 'actor_calls_remaining': 5})
    assert result is not None and result.status == 'ok'
    assert len(model.requests) == calls + 1
    target = prompt_target(model, 1)
    assert target['gap']['reason'] == 'task_statistic_gap'
    assert any(item['id'] == 'statistic' and 'median' in item['requirement'] for item in target['requirements'])
    assert 'original task remains authoritative' in prompt_request(model, 1)
    assert median.brief(context={'queries_remaining': 5}) is None
    assert result.delivery['adoption'] == 'not_observed'


def test_contradicted_candidate_is_marked_for_replacement_and_clean_task_stays_first(database):
    task = 'What brand is associated with the most musical instrument products?'
    model = Model(reply('Inspect the observed str_nm values before treating it as a brand.', ['O1']))
    session = EGAB(model).start(task + BENCHMARK_BACKGROUND, environment_id='clbench-database')
    observe_sql(session, database, 'PRAGMA table_info(items_g1)')
    candidate_sql = ('SELECT brand FROM items_g1 GROUP BY brand '
                     'ORDER BY COUNT(*) DESC LIMIT 1')

    result = session.chat('Discuss this proposal.', candidate=query(candidate_sql),
                          context={'queries_remaining': 8})

    assert result.status == 'ok' and session.observation_count == 1
    text = prompt(model)
    assert text.count(task) == 1
    assert 'unexecuted' in text[:text.index(candidate_sql)].casefold()
    request = prompt_request(model)
    diagnostic = prompt_obstacle(model)
    assert 'items_g1' in diagnostic and 'brand' in diagnostic
    assert request.index(task) < request.index('Discuss this proposal.') < request.index(diagnostic)
    assert request.count(diagnostic) == 1
    candidate_block = text.split('MAIN AGENT CANDIDATE (unexecuted):\n', 1)[1]
    encoded_candidate = next(line for line in candidate_block.splitlines() if line.startswith('{'))
    assert json.loads(encoded_candidate) == query(candidate_sql)
    assert text.count(candidate_sql) == 1
    target = prompt_target(model)
    assert target['gap']['source_ids'] == ['O1']
    assert target['gap']['reason'] == 'candidate_contradiction'
    assert set(target['gap']) == {'reason', 'source_ids', 'trigger_source_ids'}
    columns = schema_columns(prompt_receipts(text)['O1']['observation'])
    assert 'brand' not in columns and 'str_nm' in columns
    _, progress = prompt_progress(model)
    assert [attempt['source_id'] for attempt in progress['executed_queries']] == ['O1']
    assert all(receipt['action']['content'] != candidate_sql
               for receipt in prompt_receipts(text).values())


@pytest.mark.parametrize('entry', ['chat', 'brief'])
def test_unrelated_error_is_silent_automatically_and_preserves_task_in_explicit_discussion(entry):
    main_question = 'What next observation helps distinguish the requested review label groups?'
    model = Model(reply('The unrelated lookup is insufficient to resolve the review-label question.', ['O1']),
                  reply('The public error still leaves the review-label meaning unresolved.', ['O1']))
    session = EGAB(model).start(TASK + BENCHMARK_BACKGROUND, environment_id='clbench-database')
    failed_sql = 'SELECT name FROM audit_events LIMIT 100'
    error = 'ERROR: no such column: name'
    session.observe(action=query(failed_sql), observation='Query result:\n\n' + error)

    if entry == 'brief':
        assert session.brief(context={'queries_remaining': 1}) is None
        assert model.requests == [] and session.jobs == []
    result = session.chat(main_question, context={'queries_remaining': 1})

    assert result is not None and result.status == 'ok' and result.cost['model_calls'] == 1
    text = prompt(model)
    request = prompt_request(model)
    recorded_requests = [item for item in session.history if item['kind'] == 'main_request']
    assert len(recorded_requests) == 1 and len(session.jobs) == 1
    recorded_question = recorded_requests[0]['message']
    assert session.jobs[0]['question'] == recorded_question
    assert recorded_question == main_question
    assert request.index(TASK) < request.index(recorded_question) < request.index(error)
    assert text.count(TASK) == 1 and request.count(recorded_question) == 1
    assert request.count(error) == 1
    assert request.count('PUBLIC_BACKGROUND_SENTINEL') == 1
    assert failed_sql not in request
    target = prompt_target(model)
    assert target['gap'] == {'reason': 'error', 'source_ids': ['O1'], 'trigger_source_ids': []}
    assert target['budget']['queries_remaining'] == 1
    assert prompt_receipts(text)['O1']['action'] == query(failed_sql)
    assert session.observation_count == 1

    followup_question = 'Which part of the public evidence is still unresolved?'
    followup = session.chat(followup_question, context={'queries_remaining': 1})

    assert followup.status == 'ok' and followup.cost['model_calls'] == 1
    followup_text = prompt(model, 1)
    followup_request = prompt_request(model, 1)
    assert followup_text.count(TASK) == 1
    assert followup_text.count('KNOWN OBSTACLE ') == 1
    assert followup_request.index(TASK) < followup_request.index(followup_question)
    dialogue_block = followup_text.split(
        'COLLABORATION DIALOGUE (requests and advice, not executed actions):\n', 1)[1]
    dialogue = json.JSONDecoder().raw_decode(dialogue_block)[0]
    expected_questions = [recorded_question, followup_question]
    assert [item['message'] for item in dialogue if item['kind'] == 'main_request'] == [recorded_question]
    assert [item['message'] for item in session.history if item['kind'] == 'main_request'] == expected_questions
    assert [job['question'] for job in session.jobs] == expected_questions
    assert session.observation_count == 1


def test_generic_session_keeps_opaque_actions_and_sources_without_database_rules():
    task = 'Move the red mug to the open cabinet.'
    question = 'Which visible destination can I use?'
    candidate = {'action': 'move', 'target': 'cabinet 2'}
    observation = {'visible': ['cabinet 1', 'cabinet 2'], 'open': ['cabinet 1']}
    model = Model(reply(sources=['O1']))
    session = EGAB(model).start(task, environment_id='alfworld-public-v1')
    action = {'action': 'look', 'target': 'room'}
    session.observe(action=action, observation=observation)

    result = session.chat(question, candidate=candidate, context={'actor_calls_remaining': 2})

    assert result.status == 'ok' and result.cost['model_calls'] == 1
    text = prompt(model)
    request = prompt_request(model)
    assert text.count(task) == 1 and request.index(task) < request.index(question)
    assert candidate in list(prompt_objects(request))
    assert any(item.get('actor_calls_remaining') == 2 for root in prompt_objects(request)
               for item in walk(root) if isinstance(item, dict))
    assert all(term not in text.casefold() for term in ('sqlite', 'sql query', 'missing column',
                                                       'complete schema', 'table role'))
    assert 'TASK REQUIREMENTS AND CONSULTATION TARGET' not in request
    assert 'CURRENT TASK PROGRESS' not in request
    assert result.sources == ['O1']
    source = result.delivered_evidence[0]
    assert source['action'] == action and source['observation'] == observation
    assert 'schema' not in source and 'knowledge' not in source
    assert session.observation_count == 1


def test_visible_historical_schema_keeps_stale_stage_and_incomplete_scope(database):
    historical_schema = {'kind': 'table_schema', 'table': 'fdbk_g1',
                         'columns': [{'name': 'body', 'type': 'TEXT'},
                                     {'name': 'vrf', 'type': 'INTEGER'}], 'complete': False}
    model = Model(reply('The old projection is incomplete; current schema includes the text label.',
                        ['Q0:O1', 'O1']))
    session = EGAB(model).start(
        TASK, environment_id='clbench-database', environment='after', observations={'stage': 'after'},
        historical_evidence={'Q0:O1': {'schema': historical_schema, 'stage': 'before',
                                      'status': 'stale', 'semantically_verified': False}})
    observe_sql(session, database, 'PRAGMA table_info(fdbk_g1)')

    result = session.chat('Compare what is currently known with this older projection.')

    assert result.status == 'ok' and result.sources == ['Q0:O1', 'O1']
    text = prompt(model)
    historical = historical_body(text, 'Q0:O1')
    assert historical['schema'] == historical_schema
    assert historical['stage'] == 'before' and historical['status'] == 'stale'
    schema_bodies = [item for root in prompt_objects(text) for item in walk(root)
                     if isinstance(item, dict) and item.get('kind') == 'table_schema'
                     and 'columns' in item]
    assert schema_bodies == [historical_schema]
    delivered = {source['evidence_id']: source for source in result.delivered_evidence}
    assert delivered['Q0:O1']['stage'] == 'before'
    assert delivered['Q0:O1']['status'] == 'stale'
    assert delivered['Q0:O1']['semantically_verified'] is False
    assert 'verified_status' in delivered['O1']['observation']


@pytest.mark.parametrize('read_source', [False, True])
def test_omitted_receipt_stays_uncitable_until_readback_despite_progress_index(database, read_source):
    outputs = ([{'tool': 'read_public_evidence', 'arguments': {'evidence_id': 'O1'}},
                reply('The original public schema is available.', ['O1'])] if read_source else
               [reply('The original public schema is available.', ['O1']),
                reply('Read O1 before using it as a source.')])
    model = Model(*outputs)
    session = EGAB(model, config=CollaborationConfig(max_history_chars=2000,
        max_steps=2, max_model_calls=2)).start('Inspect hidden_rows fields.', environment_id='clbench-database')
    original = observe_sql(session, database, 'PRAGMA table_info(hidden_rows)')
    session.observe(action=query('SELECT body FROM fdbk_g1'),
                    observation='Query result:\n\nbody\n----\n' + 'recent public body ' * 300)

    result = session.chat('Discuss only sources that are actually visible.')

    assert result.status == 'ok' and result.cost['model_calls'] == 2
    assert '[O1] Action:' not in prompt(model)
    assert result.sources == (['O1'] if read_source else [])
    if read_source:
        assert result.delivered_evidence[0]['observation'] == original
    else:
        feedback = json.loads(model.requests[1]['messages'][-1]['content'])['observation']
        assert 'Unknown or omitted public evidence source: O1' in feedback['error']
        assert result.delivered_evidence == []
    assert session.observation_count == 2
