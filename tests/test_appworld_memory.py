from copy import deepcopy
import json

import pytest

from scripts.appworld_memory import (
    ARMS, CONTRACT, DOCS, FORMATS, INTENT, REMINDER, AppWorldMemory, validate_memory,
)
from scripts.operation_memory import ADVISORY, build_bank, fingerprint, render_item


INSTRUCTION = 'Find the largest playlist in my current Spotify playlist library.'
ENVIRONMENT = 'appworld-test-v1'
MESSAGES = [{'role': 'system', 'content': 'Unmodified native prompt.'},
            {'role': 'user', 'content': INSTRUCTION}]


def parameter(name, type_, required, default, constraints=None):
    return {'name': name, 'type': type_, 'required': required, 'default': default,
            'description': 'Public API parameter.', 'constraints': constraints or []}


def documents():
    # Structural examples from the public native api_docs API, never task data.
    return {
        ('spotify', 'show_playlist_library'): {
            'app_name': 'spotify', 'api_name': 'show_playlist_library',
            'method': 'GET', 'path': '/library/playlists',
            'parameters': [parameter('access_token', 'string', True, None),
                parameter('is_public', 'boolean', False, None),
                parameter('page_index', 'integer', False, 0, ['value >= 0.0']),
                parameter('page_limit', 'integer', False, 5, ['value >= 1.0, <= 20.0'])],
            'response_schemas': {'success': [{'playlist_id': 1, 'title': 'string',
                'is_public': True, 'rating': 0.0, 'like_count': 1, 'review_count': 1,
                'owner': {'name': 'string', 'email': 'user@example.com'},
                'created_at': '2019-01-01T00:00:00', 'song_ids': [1]}]},
        },
        ('spotify', 'login'): {
            'app_name': 'spotify', 'api_name': 'login', 'method': 'POST',
            'path': '/auth/token',
            'parameters': [parameter('username', 'string', True, None),
                           parameter('password', 'string', True, None)],
            'response_schemas': {'success': {'access_token': 'string', 'token_type': 'string'}},
        },
        ('supervisor', 'show_account_passwords'): {
            'app_name': 'supervisor', 'api_name': 'show_account_passwords',
            'method': 'GET', 'path': '/account_passwords', 'parameters': [],
            'response_schemas': {'success': [{'account_name': 'string', 'password': 'string'}]},
        },
    }


@pytest.fixture
def memory(tmp_path):
    trace = {'schema': 'egab.operation_trace.v1', 'trace_id': 'source-example',
             'task_id': 'source_1', 'task_group_id': 'source',
             'environment_id': ENVIRONMENT, 'split': 'development', 'events': [
                 {'event_id': 'execute-1', 'kind': 'tool_result', 'visibility': 'host_visible',
                  'tool': 'execute', 'arguments': {'code': 'print("source observation")'},
                  'observation': 'source observation', 'status': 'completed'}]}
    (tmp_path / 'trace.json').write_text(json.dumps(trace))
    drafts = {'schema': 'egab.operation_drafts.v1', 'items': [{
        'item_id': 'library-workflow', 'title': 'Enumerate the current playlist library',
        'environment_id': ENVIRONMENT, 'kind': 'observed_workflow', 'review_status': 'unreviewed',
        'phases': ['decision'], 'required_tools': ['execute'],
        'condition': {'all': [INTENT, CONTRACT]}, 'min_remaining_actions': None,
        'expected_observation': 'An empty page confirms complete enumeration.',
        'abstain_if': 'The current library contract is unknown or incompatible.',
        'steps': [{'tool': 'execute', 'instruction': 'Use current task parameters.',
                   'parameter_sources': {'identity': 'current observations'},
                   'source_spans': [{'path': 'trace.json', 'event_id': 'execute-1'}]}]}]}
    return {'arm': 'RULE', 'bank': build_bank(drafts, tmp_path), 'item_id': 'library-workflow',
            'max_chars': 8192, 'plan_sha256': 'a' * 64,
            'task': {'task_id': 'target_1', 'task_group_id': 'target', 'instruction': INSTRUCTION,
                     'split': 'development', 'intent': {'value': True, 'quote': 'my current Spotify playlist library'}}}


def runtime(memory, events=None, **kwargs):
    return AppWorldMemory(memory, task_id=memory['task']['task_id'], environment_id=ENVIRONMENT,
                          instruction=INSTRUCTION, sink=(events if events is not None else []).append,
                          **kwargs)


def observe(runtime, docs=None):
    for index, (key, document) in enumerate((docs or documents()).items(), 1):
        runtime.observe_api('api_docs', 'show_api_doc',
                            {'app_name': key[0], 'api_name': key[1]}, document, index)


def submit(runtime, prepared, index=1, wire='messages'):
    request = {'model': 'fixture', wire: deepcopy(prepared['messages'])}
    runtime.submit(prepared, model_call_index=index, request=request)
    return request


def rehash(memory):
    for item in memory['bank']['items']:
        item['content_sha256'] = fingerprint({k: v for k, v in item.items() if k != 'content_sha256'})
    memory['bank']['bank_sha256'] = fingerprint({k: v for k, v in memory['bank'].items() if k != 'bank_sha256'})


@pytest.mark.parametrize('arm', ARMS)
def test_five_arms_share_gate_and_one_actual_opportunity_without_history_changes(memory, arm):
    memory['arm'] = arm
    events, history = [], deepcopy(MESSAGES)
    state = runtime(memory, events)
    before = state.prepare(history, remaining_actions=10)
    assert before['messages'] == history and not before['selection']['gate_eligible']
    observe(state)
    prepared = state.prepare(history, remaining_actions=10)
    expected = (ADVISORY + render_item(memory['bank']['items'][0], FORMATS[arm])
                if arm in FORMATS else REMINDER if arm == 'STRONG_REMINDER' else '')
    assert prepared['messages'][-1]['content'] == INSTRUCTION + expected
    assert prepared['messages'][0] == history[0] and history == MESSAGES
    assert prepared['selection']['gate_eligible'] and not state.summary()['opportunity_used']
    request = submit(state, prepared, wire='input')
    summary = state.summary()
    assert summary['opportunity_used'] and summary['opportunity_call_index'] == 1
    assert summary['delivered_calls'] == int(bool(expected))
    assert summary['exposure_call_index'] == (1 if expected else None)
    assert summary['selection_mode'] == 'manual_pinned_content'
    assert summary['intent_source'] == 'manual_public_instruction_annotation'
    assert summary['observations'] == {INTENT: True, CONTRACT: True}
    event = events[-1]
    assert event['kind'] == 'delegate_input' and event['request_sha256'] == fingerprint(request)
    assert event['provider_exposure'] == 'unknown' and event['brief'] == expected
    after = state.prepare(history, remaining_actions=9)
    assert after['messages'] == history
    submit(state, after, index=2)
    assert state.summary()['delivered_calls'] == int(bool(expected))
    assert state.summary()['submitted_calls'] == 2


@pytest.mark.parametrize('arm', ARMS)
@pytest.mark.parametrize('intent', [None, False])
def test_false_or_unknown_public_intent_blocks_all_arms(memory, arm, intent):
    memory['arm'], memory['task']['intent']['value'] = arm, intent
    state = runtime(memory)
    observe(state)
    prepared = state.prepare(MESSAGES, remaining_actions=10)
    assert prepared['messages'] == MESSAGES and not prepared['selection']['gate_eligible']
    submit(state, prepared)
    assert not state.summary()['opportunity_used']


def test_only_actual_structured_doc_returns_can_establish_contract(memory):
    state = runtime(memory)
    docs = documents()
    state.prepare(MESSAGES + [{'role': 'user', 'content': json.dumps(list(docs.values()))}], remaining_actions=10)
    state.observe_api('execute', 'print', {}, list(docs.values()), 1)
    for index, (key, doc) in enumerate(docs.items(), 1):
        state.observe_api('api_docs', 'search_api_docs', {'app_name': key[0], 'api_name': key[1]}, doc, index)
        state.observe_api('api_docs', 'show_api_doc', {'app_name': key[0], 'api_name': key[1]}, json.dumps(doc), index)
    assert state.summary()['observations'][CONTRACT] is None
    assert state.prepare(MESSAGES, remaining_actions=10)['messages'] == MESSAGES


def test_all_three_documents_required_even_after_observed_incompatibility(memory):
    state = runtime(memory)
    docs = documents()
    docs[DOCS[0]]['method'] = 'POST'
    observe(state, dict(list(docs.items())[:2]))
    assert state.summary()['observations'][CONTRACT] is None
    key = DOCS[2]
    state.observe_api('api_docs', 'show_api_doc', {'app_name': key[0], 'api_name': key[1]}, docs[key], 3)
    assert state.summary()['observations'][CONTRACT] is False


@pytest.mark.parametrize('prefixed', [False, True])
def test_native_and_standard_public_document_paths_identify_the_same_contract(memory, prefixed):
    state, docs = runtime(memory), documents()
    if prefixed:
        for (app_name, _), document in docs.items():
            document['path'] = '/' + app_name + document['path']
    observe(state, docs)
    assert state.summary()['observations'][CONTRACT] is True
    assert state.prepare(MESSAGES, remaining_actions=10)['selection']['gate_eligible']


@pytest.mark.parametrize('arm', ARMS)
@pytest.mark.parametrize('condition', [INTENT, CONTRACT])
def test_shared_gate_cannot_be_weakened_by_the_pinned_item_condition(memory, arm, condition):
    memory['arm'] = arm
    memory['bank']['items'][0]['condition'] = condition
    rehash(memory)
    state = runtime(memory)
    missing_docs = state.prepare(MESSAGES, remaining_actions=10)
    assert not missing_docs['selection']['gate_eligible']
    assert missing_docs['messages'] == MESSAGES
    observe(state)
    assert state.prepare(MESSAGES, remaining_actions=10)['selection']['gate_eligible']
    memory['task']['intent']['value'] = None
    state = runtime(memory)
    observe(state)
    unknown_intent = state.prepare(MESSAGES, remaining_actions=10)
    assert not unknown_intent['selection']['gate_eligible']
    assert unknown_intent['messages'] == MESSAGES


@pytest.mark.parametrize('arm', ARMS)
def test_zero_remaining_actions_never_claims_an_exposure_opportunity(memory, arm):
    memory['arm'] = arm
    state = runtime(memory)
    observe(state)
    prepared = state.prepare(MESSAGES, remaining_actions=0)
    assert not prepared['selection']['gate_eligible']
    assert prepared['messages'] == MESSAGES
    submit(state, prepared)
    assert not state.summary()['opportunity_used']
    assert state.summary()['delivered_calls'] == 0


@pytest.mark.parametrize('change,expected', [
    (lambda d: d.pop('method'), None),
    (lambda d: d['parameters'][3].pop('default'), None),
    (lambda d: d['parameters'][3].pop('constraints'), None),
    (lambda d: d['response_schemas']['success'][0].pop('song_ids'), None),
    (lambda d: d.update(path='/spotify/playlists'), False),
    (lambda d: d.update(path='/amazon/library/playlists'), False),
    (lambda d: d.update(path='/spotify/spotify/library/playlists'), False),
    (lambda d: d['parameters'][3].update(default=20), False),
    (lambda d: d['parameters'][2].update(default=False), False),
    (lambda d: d['parameters'][3].update(type='string'), False),
    (lambda d: d['parameters'][3].update(required=True), False),
    (lambda d: d['parameters'][3].update(constraints=['value >= 1.0, <= 100.0']), False),
    (lambda d: d['response_schemas'].update(success={}), False),
    (lambda d: d['response_schemas']['success'][0].update(playlist_id='integer'), False),
])
def test_incomplete_or_incompatible_document_mechanics_are_not_true(memory, change, expected):
    state, docs = runtime(memory), documents()
    change(docs[DOCS[0]])
    observe(state, docs)
    assert state.summary()['observations'][CONTRACT] is expected
    assert state.prepare(MESSAGES, remaining_actions=10)['messages'] == MESSAGES


def test_preflight_without_submit_does_not_use_opportunity_and_stale_preparation_cannot_deliver_twice(memory):
    state = runtime(memory)
    observe(state)
    blocked = state.prepare(MESSAGES, remaining_actions=10)
    later = state.prepare(MESSAGES, remaining_actions=10)
    assert not state.summary()['opportunity_used'] and state.summary()['delivered_calls'] == 0
    submit(state, later)
    with pytest.raises(ValueError, match='stale'):
        submit(state, blocked, index=2)
    assert state.summary()['delivered_calls'] == 1
    with pytest.raises(ValueError, match='unchanged'):
        submit(state, later, index=2)


def test_tampered_preparations_and_different_requests_cannot_claim_delivery(memory):
    state = runtime(memory)
    observe(state)
    prepared = state.prepare(MESSAGES, remaining_actions=10)
    with pytest.raises(ValueError, match='differs'):
        state.submit(prepared, model_call_index=1, request={'messages': MESSAGES})
    changed = deepcopy(prepared)
    changed['messages'][-1]['content'] = 'changed'
    with pytest.raises(ValueError, match='unchanged'):
        submit(state, changed)
    assert not state.summary()['opportunity_used']
    submit(state, prepared)


def test_sink_failure_is_visible_and_does_not_consume_unrecorded_exposure(memory):
    state = runtime(memory)
    observe(state)
    prepared = state.prepare(MESSAGES, remaining_actions=10)

    def fail(event):
        raise OSError('disposable sink failed')

    state.sink = fail
    with pytest.raises(OSError):
        submit(state, prepared)
    assert not state.summary()['opportunity_used'] and state.summary()['delivered_calls'] == 0
    with pytest.raises(OSError):
        state.prepare(MESSAGES, remaining_actions=10)


def test_native_instruction_and_public_annotation_are_bound_exactly(memory):
    with pytest.raises(ValueError, match='actual native instruction'):
        AppWorldMemory(memory, task_id='target_1', environment_id=ENVIRONMENT,
                       instruction=INSTRUCTION + ' ', sink=[].append)
    for intent in ({'value': True, 'quote': ''}, {'value': False, 'quote': 'not in instruction'},
                   {'value': 1, 'quote': 'Spotify'}):
        altered = deepcopy(memory)
        altered['task']['intent'] = intent
        with pytest.raises(ValueError, match='quote'):
            validate_memory(altered, 'target_1', ENVIRONMENT)


@pytest.mark.parametrize('task_id,group', [('source_1', 'source'), ('source_2', 'source'),
                                         ('target_1', 'invented')])
def test_task_and_native_scenario_source_isolation(memory, task_id, group):
    memory['task'].update(task_id=task_id, task_group_id=group)
    with pytest.raises(ValueError):
        validate_memory(memory, task_id, ENVIRONMENT)


@pytest.mark.parametrize('change', [
    lambda m: m.update(extra='private data'),
    lambda m: m['task'].update(private_label=True),
    lambda m: m.update(arm='OTHER'),
    lambda m: m.update(plan_sha256='not a hash'),
    lambda m: m.update(max_chars=True),
    lambda m: m.update(max_chars=1),
    lambda m: m['bank']['items'][0].update(kind='hypothesis'),
    lambda m: m['bank']['items'][0].update(phases=['forced']),
    lambda m: m['bank']['items'][0].update(environment_id='wrong environment'),
])
def test_invalid_memory_and_incomplete_presentation_budgets_are_rejected(memory, change):
    change(memory)
    rehash(memory)
    with pytest.raises(ValueError):
        validate_memory(memory, 'target_1', ENVIRONMENT)


def test_explicit_remaining_actions_gate_and_append_only_last_user(memory):
    memory['bank']['items'][0]['min_remaining_actions'] = 2
    rehash(memory)
    state = runtime(memory)
    observe(state)
    history = MESSAGES + [{'role': 'assistant', 'content': 'Previous native response.'},
                          {'role': 'user', 'content': 'Latest observation.'}]
    for remaining in (None, 0, 1):
        assert state.prepare(history, remaining_actions=remaining)['messages'] == history
    prepared = state.prepare(history, remaining_actions=2)
    assert prepared['messages'][:-1] == history[:-1]
    assert prepared['messages'][-1]['content'].startswith('Latest observation.' + ADVISORY)
    assert history[-1]['content'] == 'Latest observation.'


def test_doc_identity_indices_and_summary_copies_cannot_rewrite_observed_state(memory):
    state = runtime(memory)
    observe(state)
    summary = state.summary()
    summary['observations'][CONTRACT] = False
    summary['api_docs']['spotify.login']['compatible'] = False
    assert state.summary()['observations'][CONTRACT] is True
    key, doc = DOCS[0], documents()[DOCS[0]]
    state.observe_api('api_docs', 'show_api_doc', {'app_name': key[0], 'api_name': key[1]}, doc, 1)
    doc['method'] = 'POST'
    with pytest.raises(ValueError, match='reused'):
        state.observe_api('api_docs', 'show_api_doc', {'app_name': key[0], 'api_name': key[1]}, doc, 1)
