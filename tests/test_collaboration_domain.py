"""Existing database and generic callers share a small evidence interface."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from scripts.collaboration_domain import (
    DatabaseEvidenceAdapter, GenericEvidenceAdapter, make_evidence_adapter,
)
from scripts.collaboration_information import calculate, public_tools


def config(*, retain=True):
    return SimpleNamespace(memory_max_facts=48, memory_max_chars=8000,
                           retain_experience=retain)


def schema_receipt(index=0):
    return {
        'evidence_id': f'Q{index}:O1', 'question_index': index, 'stage': 'before',
        'action': {'action': 'QUERY', 'content': 'PRAGMA table_info(events)'},
        'observation': ('Query result:\n\ncid | name | type | notnull | dflt_value | pk\n'
                        '----+------+------+---------+------------+---\n'
                        '0 | event_id | INTEGER | 0 | NULL | 0'),
    }


def category_receipt(index=0, *, table='inventory', values=('Electronics', 'Office Products')):
    return {
        'evidence_id': f'Q{index}:O1', 'question_index': index, 'stage': 'before',
        'action': {'action': 'QUERY', 'content': f'SELECT DISTINCT main_cat FROM {table} LIMIT 8'},
        'observation': 'Query result:\n\nmain_cat\n--------\n' + '\n'.join(values),
    }


def profile_adapter():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    for index, label in enumerate(('Electronics', 'Books', 'FreshSignal', 'OldSignal', 'PrivateSignal')):
        adapter.observe_receipts(
            [category_receipt(index, table=f'catalog_{index}', values=(label, 'Unrelated'))],
            question_index=index, stage='before')
    return adapter


def profile_tables(snapshot):
    return [fact['knowledge']['table'] for fact in snapshot['facts']
            if fact['knowledge']['kind'] == 'categorical_profile']


@pytest.mark.parametrize('environment, experience, expected', [
    ('clbench-database', True, DatabaseEvidenceAdapter),
    ('clbench-database', False, DatabaseEvidenceAdapter),
    ('collaboration-v1', True, DatabaseEvidenceAdapter),
    ('collaboration-v1', False, GenericEvidenceAdapter),
    ('alfworld-public-v1', True, GenericEvidenceAdapter),
    ('alfworld-public-v1', False, GenericEvidenceAdapter),
    ('unregistered-environment', True, GenericEvidenceAdapter),
])
def test_domain_selection_uses_explicit_existing_environment(environment, experience, expected):
    adapter = make_evidence_adapter(environment, experience, config())
    assert isinstance(adapter, expected)


def test_database_extraction_retention_and_revision_staleness():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    bank = adapter.bank
    receipt = schema_receipt()
    before = deepcopy(receipt)
    annotation = adapter.annotate(receipt['action'], receipt['observation'])
    assert annotation['schema']['table'] == 'events'
    extraction = adapter.observe_receipts([receipt], question_index=0, stage='before')
    assert extraction['added_count'] == 1
    assert receipt == before
    same = make_evidence_adapter('clbench-database', True, config(), bank=bank)
    same.start('before')
    assert same.bank is bank
    snapshot = same.snapshot('Inspect events schema', 'before')
    assert snapshot['facts'][0]['knowledge']['table'] == 'events'
    changed = make_evidence_adapter('clbench-database', True, config(), bank=bank)
    changed.start('after')
    snapshot = changed.snapshot('Inspect events schema', 'after')
    assert snapshot['facts'] == []
    assert snapshot['stale_facts'][0]['status'] == 'stale'
    assert snapshot['stale_facts'][0]['semantically_verified'] is False


def test_no_retention_resets_bank_while_disabled_experience_still_annotates():
    first = make_evidence_adapter('clbench-database', True, config())
    first.start('before')
    first.observe_receipts([schema_receipt()], question_index=0, stage='before')
    reset = make_evidence_adapter('clbench-database', True, config(retain=False), bank=first.bank)
    reset.start('before')
    assert reset.bank is not first.bank
    assert reset.snapshot('events schema', 'before')['facts'] == []
    disabled = make_evidence_adapter('clbench-database', False, config(), bank=first.bank)
    disabled.start('before')
    assert disabled.bank is None
    receipt = schema_receipt()
    assert disabled.annotate(receipt['action'], receipt['observation'])['schema']['table'] == 'events'
    assert disabled.observe_receipts([receipt], question_index=0, stage='before') is None


def test_database_extraction_keeps_mixed_generic_receipts_out_of_parser_input():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    generic = {'action': 'inspect response', 'observation': {'has_next': False},
               'evidence_id': 'Q0:O2'}
    extracted = adapter.observe_receipts([generic, schema_receipt()], question_index=0, stage='before')
    assert extracted['added_count'] == 1 and extracted['errors'] == []


def test_database_preparation_uses_only_the_last_three_public_action_observations():
    adapter = profile_adapter()
    receipts = [
        {'action': {'action': 'QUERY', 'content': 'SELECT 1'}, 'observation': observation,
         'private_evaluator': 'PrivateSignal'}
        for observation in ('OldSignal', 'no match', 'no match', 'FreshSignal')
    ]
    before = deepcopy(receipts)
    snapshot = adapter.prepare_experience('task', 'question', None, receipts, 'before')
    assert profile_tables(snapshot) == ['catalog_2']
    assert adapter.retrieval_diagnostics['omission_counts']['relevance'] == 4
    assert receipts == before


@pytest.mark.parametrize('field', ['task', 'question'])
def test_public_background_cannot_outrank_the_requested_category(field):
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    adapter.observe_receipts([category_receipt(values=('Musical Instruments', 'Music'))],
                             question_index=0, stage='before')
    adapter.observe_receipts([category_receipt(1, table='other_catalog',
                                              values=('Electronics', 'Books', 'Beauty'))],
                             question_index=1, stage='before')
    request = {'task': 'Which brand leads in Musical Instruments?', 'question': 'Check the proposal.'}
    request[field] += ('\n\nYou have access to a SQLite database.\n'
                       'Background categories include Electronics, Books and Beauty.\n'
                       'Actions: QUERY and ANSWER.')
    snapshot = adapter.prepare_experience(**request, candidate=None, receipts=[], stage='before')
    assert profile_tables(snapshot) == ['inventory']
    diagnostics = adapter.retrieval_diagnostics
    assert diagnostics['selected_count'] == 1
    assert diagnostics['omission_counts'] == {
        'relevance': 1, 'stale_limit': 0, 'char_budget': 0, 'fact_limit': 0}


@pytest.mark.parametrize('source', ['candidate', 'receipt_action', 'receipt_observation'])
def test_candidate_and_recent_receipt_values_contribute_to_retrieval(source):
    adapter = profile_adapter()
    candidate, receipts = None, []
    sql = "SELECT label FROM records WHERE label = 'Electronics'"
    if source == 'candidate':
        candidate = {'action': 'QUERY', 'content': sql, 'Books': 'not a category'}
    else:
        receipts = [{'action': {'action': 'QUERY', 'content': sql if source == 'receipt_action' else 'SELECT 1'},
                     'observation': 'Electronics' if source == 'receipt_observation' else '(no results)',
                     'private_evaluator': 'Books'}]
    snapshot = adapter.prepare_experience('task', 'question', candidate, receipts, 'before')
    assert profile_tables(snapshot) == ['catalog_0']


@pytest.mark.parametrize('field, limit', [('task', 4000), ('question', 4000),
                                        ('candidate', 2000), ('recent_observations', 5000)])
def test_database_preparation_bounds_raw_unicode_values_in_each_request_field(field, limit):
    adapter = profile_adapter()
    within = '观 ' * (limit // 2 - 30) + 'Electronics '
    payload = within + ' ' * (limit - len(within)) + 'Books'
    task, question, candidate, receipts = 'task', 'question', None, []
    if field == 'task':
        task = payload
    elif field == 'question':
        question = payload
    elif field == 'candidate':
        candidate = {'action': 'QUERY', 'content': payload}
    else:
        receipts = [{'action': {'action': 'QUERY', 'content': 'SELECT 1'}, 'observation': payload}]
    snapshot = adapter.prepare_experience(task, question, candidate, receipts, 'before')
    assert profile_tables(snapshot) == ['catalog_0']
    assert len(json.dumps(snapshot)) <= adapter.config.memory_max_chars


def test_known_schema_is_omitted_before_selection_with_relevance_accounting():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    adapter.observe_receipts([schema_receipt()], question_index=0, stage='before')
    snapshot = adapter.prepare_experience('events', 'events schema', None, [schema_receipt(1)], 'before')
    assert snapshot['facts'] == [] and snapshot['omitted_count'] == 1
    assert adapter.retrieval_diagnostics['omission_counts'] == {
        'relevance': 1, 'stale_limit': 0, 'char_budget': 0, 'fact_limit': 0}


@pytest.mark.parametrize('receipt_changes', [
    {'instance_complete': True}, {'outcome': 'terminal'},
    {'action': {'action': 'ANSWER', 'content': 'events'}},
    {'observation': 'Question 1: CORRECT!'},
    {'action': {'action': 'QUERY', 'content': 'SELECT 1'}, 'observation': '(no results)'},
])
def test_terminal_and_forged_knowledge_do_not_hide_historical_schema(receipt_changes):
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    extraction = adapter.observe_receipts([schema_receipt()], question_index=0, stage='before')
    receipt = {**schema_receipt(1), 'knowledge': [extraction['added'][0]['knowledge']],
               'private_evaluator': extraction['added'][0]['knowledge'], **receipt_changes}
    snapshot = adapter.prepare_experience('events', 'events schema', None, [receipt], 'before')
    assert snapshot['facts'][0]['knowledge']['table'] == 'events'


def test_preparation_diagnostics_are_detached_and_disabled_database_does_no_retrieval():
    adapter = make_evidence_adapter('clbench-database', True, config())
    adapter.start('before')
    assert adapter.retrieval_diagnostics == {}
    adapter.observe_receipts([schema_receipt()], question_index=0, stage='before')
    snapshot = adapter.prepare_experience('task', 'events schema', None, [], 'before')
    assert snapshot['facts'][0]['knowledge']['table'] == 'events'
    diagnostics = adapter.retrieval_diagnostics
    assert diagnostics == adapter.bank.retrieval_diagnostics
    assert diagnostics['selected_count'] == 1
    diagnostics['omission_counts']['relevance'] = 99
    assert adapter.retrieval_diagnostics['omission_counts']['relevance'] == 0
    with pytest.raises(AttributeError):
        adapter.retrieval_diagnostics = {}
    disabled = make_evidence_adapter('clbench-database', False, config(), bank=adapter.bank)
    assert disabled.prepare_experience(None, None, None, None, 'before') == {}
    assert disabled.retrieval_diagnostics == {}


def test_generic_json_is_detached_and_never_interpreted_as_sql(monkeypatch):
    def unexpected_database_call(*args, **kwargs):
        raise AssertionError('Generic evidence invoked a database interpreter')

    monkeypatch.setattr('scripts.collaboration_domain.annotate_receipt', unexpected_database_call)
    monkeypatch.setattr('scripts.collaboration_domain.ExperienceBank', unexpected_database_call)
    adapter = make_evidence_adapter('alfworld-public-v1', True, config())
    adapter.start('room-revision')
    action = {'action': 'QUERY', 'content': 'PRAGMA table_info(events)', 'extra': ['public']}
    observation = {'visible': ['cabinet 1'], 'has_next': False, 'values': [None, 1, True]}
    preserved = adapter.annotate(action, observation)
    assert preserved == {'action': action, 'observation': observation}
    preserved['observation']['visible'].append('changed')
    assert observation['visible'] == ['cabinet 1']
    assert adapter.bank is None
    assert adapter.snapshot('events', 'room-revision')['automatic_extraction_supported'] is False
    assert adapter.prepare_experience('PRAGMA table_info(events)', 'events', action,
                                      [preserved], 'room-revision') == {
        'stage': 'room-revision', 'facts': [], 'stale_facts': [],
        'automatic_extraction_supported': False, 'experience_enabled': True}
    assert adapter.retrieval_diagnostics == {}
    assert adapter.observe_receipts([preserved], question_index=0, stage='room-revision') == {
        'added_count': 0, 'rejected_count': 0, 'errors': [],
        'automatic_extraction_supported': False, 'experience_enabled': True}


def test_registry_readback_uses_stable_ids_not_insertion_order_and_is_session_owned():
    registry = {
        'O8': {'evidence_id': 'Q3:O8', 'action': 'inspect cabinet',
               'observation': {'visible': ['cabinet 1']}, 'private_evaluator': 'hidden'},
        'M1': {'evidence_id': 'M1', 'source': 'historical_experience', 'status': 'stale',
               'semantically_verified': False, 'evidence_ids': ['Q0:O1']},
    }
    reader = public_tools(registry)[1]
    first = reader.execute({'evidence_id': 'O8'})
    assert first['source']['evidence_id'] == 'O8'
    assert first['source']['observation'] == {'visible': ['cabinet 1']}
    assert 'private_evaluator' not in first['source']
    first['source']['observation']['visible'].append('mutated')
    assert registry['O8']['observation']['visible'] == ['cabinet 1']
    registry.update({'O2': {'observation': 'later registered, earlier number'}})
    assert reader.execute({'evidence_id': 'O2'})['source']['observation'] == 'later registered, earlier number'
    history = reader.execute({'evidence_id': 'M1'})['source']
    assert history['status'] == 'stale' and history['semantically_verified'] is False
    separate_reader = public_tools({})[1]
    with pytest.raises(ValueError, match='Unknown public source'):
        separate_reader.execute({'evidence_id': 'O8'})


@pytest.mark.parametrize('identifier, source', [
    ('O2', {'outcome': 'terminal', 'observation': 'do not expose'}),
    ('Q0:O1', {'instance_complete': True, 'observation': 'do not expose'}),
    ('M1', {'outcome': 'terminal', 'observation': 'do not expose'}),
])
def test_terminal_sources_cannot_be_read(identifier, source):
    reader = public_tools({identifier: source})[1]
    with pytest.raises(ValueError, match='Unknown public source'):
        reader.execute({'evidence_id': identifier})


def test_information_tools_remain_bounded_and_calculation_schema_validated():
    reader = public_tools({'O1': {'observation': 'public text ' * 2000}})[1]
    result = reader.execute({'evidence_id': 'O1'})
    assert result['truncated'] is True
    assert '[public source excerpt truncated]' in result['excerpt']
    assert len(result['excerpt']) < 5600
    calculator = public_tools({})[0]
    assert calculator.execute({'expression': '3756/7949*100', 'decimal_places': 1})['rounded'] == '47.3'
    assert calculate({'expression': '0.1+0.2'})['value'] == '0.3'
    assert calculate({'expression': '-(4-6)/2'})['value'] == '1'
    for expression in ('0/0', '__import__("os")', '2**900', 'x+1', 'True+1', '1e100'):
        with pytest.raises((ValueError, SyntaxError)):
            calculator.execute({'expression': expression})
    with pytest.raises(ValueError):
        calculator.execute({'expression': '1/3', 'decimal_places': 9})


def turn_adapter():
    return make_evidence_adapter('clbench-database', False, config())


def query_receipt(sql, observation, **extra):
    return {'action': {'action': 'QUERY', 'content': sql}, 'observation': observation, **extra}


def historical_schema(table, *, status='current'):
    return {'source': 'historical_experience', 'stage': 'before', 'status': status,
            'schema': {'kind': 'table_schema', 'table': table, 'complete': True,
                       'columns': [{'name': 'event_id', 'type': 'INTEGER'},
                                   {'name': 'observed_value', 'type': 'TEXT'}]}}


def test_prepared_turn_selects_one_candidate_gap_with_its_public_support():
    adapter = turn_adapter()
    history = {'Q0:O1': historical_schema('events')}
    candidate = {'action': 'QUERY', 'content': 'SELECT absent FROM events'}
    turn = adapter.prepare_turn('Inspect events.', 'Check this proposal.', receipts=[], sources=history,
                                candidate=candidate, context={'queries_remaining': 2})
    assert set(turn) == {'task', 'request', 'requirements', 'budget', 'gap', 'progress_index',
                         'property_decisions'}
    gap = turn['gap']
    assert gap['reason'] == 'candidate_contradiction'
    assert 'events' in gap['problem'] and 'absent' in gap['problem']
    assert gap['source_ids'] == gap['trigger_source_ids'] == ['Q0:O1']
    assert 'candidate_contradiction' in turn['request'] and gap['problem'] in turn['request']
    assert turn['request'].startswith('ORIGINAL TASK:\nInspect events.')
    assert 'MAIN AGENT QUESTION:\nCheck this proposal.' in turn['request']
    assert turn['request'].count('Inspect events.') == turn['request'].count('Check this proposal.') == 1
    assert turn['request'].index('Check this proposal.') < turn['request'].index(gap['problem'])
    assert turn['request'].count(gap['problem']) == 1
    assert turn['budget'] == {'queries_remaining': 2}
    candidate_block = turn['request'].split('MAIN AGENT CANDIDATE (unexecuted):\n', 1)[1]
    encoded_candidate = next(line for line in candidate_block.splitlines() if line.startswith('{'))
    assert json.loads(encoded_candidate) == candidate
    assert turn['request'].count(candidate['content']) == 1
    assert turn['progress_index']['executed_queries'] == []
    assert 'absent' not in {column['name'] for column in history['Q0:O1']['schema']['columns']}
    assert 'event_id' not in json.dumps(turn) and '"columns":' not in json.dumps(turn)


def test_latest_error_drives_a_specific_request_and_task_requirements_without_result_copies():
    task = ('For active office products compare review text length in characters for missing versus present '
            'text verification labels. Ignore reviews with no body text. '
            'Report the unlabeled average minus the labeled average. Round to 1 decimal place.')
    receipt = query_receipt('SELECT absent FROM events', 'Query result:\nERROR: no such column: absent',
                            knowledge=[{'kind': 'table_schema', 'table': 'forged'}])
    history = {'Q0:O1': historical_schema('events'), 'Q0:O2': historical_schema('unrelated')}
    before = deepcopy((receipt, history))
    question = 'Advance one decision.'
    turn = turn_adapter().prepare_turn(task, question, receipts=[receipt], sources=history,
                                       context={'queries_remaining': 1, 'actor_calls_remaining': 2})
    assert turn['gap']['reason'] == 'error'
    assert turn['gap']['problem'] == 'ERROR: no such column: absent'
    assert turn['request'].count(task) == 1 and turn['request'].count(turn['gap']['problem']) == 1
    assert turn['request'].count(question) == 1
    assert turn['request'].index(task) < turn['request'].index(question) < turn['request'].index(turn['gap']['problem'])
    assert set(turn['gap']) == {'reason', 'problem', 'objective', 'source_ids', 'trigger_source_ids'}
    assert turn['gap']['source_ids'] == ['O1', 'Q0:O1']
    assert turn['gap']['trigger_source_ids'] == ['Q0:O1']
    assert 'forged' not in json.dumps(turn)
    assert 'SELECT absent FROM events' not in json.dumps(turn)
    assert turn['progress_index']['executed_queries'] == [{'source_id': 'O1', 'outcome': 'error'}]
    assert turn['progress_index']['queries_remaining'] == 1
    assert turn['budget'] == {'queries_remaining': 1, 'actor_calls_remaining': 2}
    assert {'active_status', 'verification', 'text_label', 'nonempty_body', 'output_format'} <= {
        item['id'] for item in turn['requirements']}
    target_block = turn['request'].split('TASK REQUIREMENTS AND CONSULTATION TARGET ', 1)[1].split('\n', 1)[1]
    target = json.JSONDecoder().raw_decode(target_block)[0]
    assert target == {'requirements': turn['requirements'], 'budget': turn['budget'],
                      'gap': {'reason': 'error', 'source_ids': ['O1', 'Q0:O1'],
                              'trigger_source_ids': ['Q0:O1']}}
    assert (receipt, history) == before


@pytest.mark.parametrize('kind', ['candidate', 'query', 'empty'])
def test_repeat_and_empty_targets_refer_to_existing_attempts(kind):
    sql = 'SELECT event_id FROM events'
    observation = '(no results)' if kind == 'empty' else 'Query result:\nevent_id\n--------\n1'
    receipts = [query_receipt(sql, observation)]
    candidate = {'action': 'QUERY', 'content': sql} if kind == 'candidate' else None
    if kind == 'query':
        receipts.append(deepcopy(receipts[0]))
    turn = turn_adapter().prepare_turn('Inspect events.', 'Help.', receipts=receipts, sources={}, candidate=candidate)
    assert turn['gap']['reason'] == {'candidate': 'repeated_candidate', 'query': 'repeated_query', 'empty': 'empty'}[kind]
    assert turn['gap']['source_ids'] == (['O1', 'O2'] if kind == 'query' else ['O1'])
    assert turn['gap']['trigger_source_ids'] == []
    assert turn['progress_index']['candidate_already_executed'] == ('O1' if candidate else None)


@pytest.mark.parametrize('source', ['task', 'candidate', 'pragma'])
def test_explicit_table_association_allows_useful_historical_help(source):
    candidate, receipts = None, []
    task = 'Inspect events.' if source == 'task' else 'Inspect the requested value.'
    if source in {'candidate', 'pragma'}:
        candidate = {'action': 'QUERY', 'content': ('PRAGMA table_info(events)' if source == 'pragma'
                                                   else 'SELECT event_id FROM events')}
    turn = turn_adapter().prepare_turn(task, 'Help.', receipts=receipts, sources={'Q0:O1': historical_schema('events')},
                                       candidate=candidate, new_historical_ids={'Q0:O1'})
    assert turn['gap']['reason'] == 'exact_historical_information'
    assert turn['gap']['source_ids'] == turn['gap']['trigger_source_ids'] == ['Q0:O1']
    assert 'events' in turn['gap']['problem'] and 'exact_historical_information' in turn['request']


def test_successful_query_alone_does_not_make_related_history_an_obstacle():
    history = {'Q0:O1': historical_schema('events')}
    receipts = [query_receipt('SELECT event_id FROM events', 'Query result:\nevent_id\n--------\n1')]
    adapter = turn_adapter()
    turn = adapter.prepare_turn('Inspect the requested value.', 'Help.', receipts=receipts,
                                sources=history, new_historical_ids={'Q0:O1'})
    assert turn['gap'] is None
    assert any(item['source_id'] == 'Q0:O1' for item in turn['progress_index']['known_properties'])

    receipts.append(query_receipt('SELECT absent FROM events', 'ERROR: no such column: absent'))
    failed = adapter.prepare_turn('Inspect the requested value.', 'Help.', receipts=receipts,
                                  sources=history, new_historical_ids=set())
    assert failed['gap']['reason'] == 'error'
    assert failed['gap']['source_ids'] == ['O2', 'Q0:O1']


@pytest.mark.parametrize('task, historical_table', [
    ('Which brand has the highest count?', 'fdbk_g1'),
    ('Inspect g1.', 'fdbk_g1'),
    ('Inspect fdbk_g10.', 'fdbk_g1'),
    ('Inspect a public dataset.', None),
])
def test_no_gap_preserves_task_and_question_when_history_is_unrelated_or_absent(task, historical_table):
    question = 'Explain the limits of these public observations.'
    history = {'Q0:O1': historical_schema(historical_table)} if historical_table else {}
    turn = turn_adapter().prepare_turn(task, question, receipts=[], sources=history,
                                       new_historical_ids=set(history))
    assert turn['gap'] is None and turn['task'] == task
    assert turn['request'].count(task) == turn['request'].count(question) == 1
    assert turn['request'].index(task) < turn['request'].index(question)


@pytest.mark.parametrize('task', [
    'Inspect Office Products.',
    'Inspect office product.',
    'Inspect Music.',
    'Inspect the result.\n\nYou have access to a SQLite database. Background: Office Products.',
])
def test_historical_label_alone_does_not_establish_a_consultation_gap(task):
    history = {'Q0:O1': {'source': 'historical_experience', 'stage': 'before', 'status': 'current',
                        'knowledge': [{'kind': 'categorical_profile', 'table': 'inventory', 'column': 'main_cat',
                                       'values': ['Office Products', 'Musical Instruments']}]}}
    turn = turn_adapter().prepare_turn(task, 'Help.', receipts=[], sources=history, new_historical_ids={'Q0:O1'})
    assert turn['gap'] is None
    assert turn['progress_index']['known_properties'] == [{
        'source_id': 'Q0:O1', 'kind': 'categorical_profile', 'table': 'inventory',
        'column': 'main_cat', 'stage': 'before', 'status': 'current'}]


def test_new_history_selects_its_own_target_instead_of_retriggering_an_old_target():
    history = {'Q0:O1': historical_schema('events'), 'Q0:O2': historical_schema('records'),
               'Q0:O3': historical_schema('unrelated')}
    adapter = turn_adapter()
    turn = adapter.prepare_turn('Inspect events and records.', 'Help.', receipts=[], sources=history,
                                new_historical_ids={'Q0:O2'})
    assert turn['gap']['source_ids'] == turn['gap']['trigger_source_ids'] == ['Q0:O2']
    assert 'records' in turn['gap']['problem'] and 'events' not in turn['gap']['problem']
    silent = adapter.prepare_turn('Inspect events and records.', 'Help.', receipts=[], sources=history,
                                  new_historical_ids={'Q0:O3'})
    assert silent['gap'] is None
    assert adapter.prepare_turn('Inspect events.', 'Help.', receipts=[], sources=history,
                                 new_historical_ids=set())['gap'] is None


def test_stale_or_terminal_evidence_does_not_contradict_a_current_candidate():
    stale = historical_schema('events', status='stale')
    terminal = {**historical_schema('events'), 'outcome': 'terminal'}
    candidate = {'action': 'QUERY', 'content': 'SELECT absent FROM events'}
    turn = turn_adapter().prepare_turn('Inspect events.', 'Help.', receipts=[], sources={'Q0:O1': stale, 'Q0:O2': terminal},
                                       candidate=candidate, new_historical_ids={'Q0:O1', 'Q0:O2'})
    assert turn['gap']['reason'] == 'exact_historical_information'
    assert turn['gap']['source_ids'] == ['Q0:O1']
    assert turn['gap']['trigger_source_ids'] == ['Q0:O1']
    assert stale['status'] == 'stale'


def test_indexes_keep_locators_without_schema_or_result_body_and_do_not_reactivate_a_terminal_receipt():
    receipt = schema_receipt()
    receipt['observation'] += '\n1 | private_result_sentinel | TEXT | 0 | NULL | 0'
    turn = turn_adapter().prepare_turn('Inspect the fields.', 'Help.', receipts=[receipt], sources={})
    assert turn['progress_index']['known_properties'] == [{'source_id': 'O1', 'kind': 'table_schema', 'table': 'events'}]
    assert 'private_result_sentinel' not in json.dumps(turn)
    assert receipt['action']['content'] not in json.dumps(turn)
    terminal_receipts = [query_receipt('SELECT absent FROM events', 'ERROR: no such column: absent'),
                         query_receipt('SELECT 1', 'Question 1: CORRECT!')]
    assert turn_adapter().prepare_turn('Inspect events.', 'Help.', receipts=terminal_receipts, sources={})['gap'] is None


def test_an_exhausted_turn_preserves_zero_budget_and_the_public_error_source():
    turn = turn_adapter().prepare_turn('Inspect events.', 'Explain the error.',
        receipts=[query_receipt('SELECT absent FROM events', 'ERROR: no such column: absent')],
        sources={}, context={'queries_remaining': 0})
    assert turn['gap']['reason'] == 'error'
    assert turn['gap']['problem'] == 'ERROR: no such column: absent'
    assert turn['gap']['source_ids'] == ['O1']
    assert turn['budget'] == {'queries_remaining': 0}
    target_block = turn['request'].split('TASK REQUIREMENTS AND CONSULTATION TARGET ', 1)[1].split('\n', 1)[1]
    target = json.JSONDecoder().raw_decode(target_block)[0]
    assert target['budget'] == {'queries_remaining': 0}


def test_generic_preparation_preserves_opaque_public_inputs_without_database_interpretation(monkeypatch):
    def unexpected(*args, **kwargs):
        raise AssertionError('Generic preparation invoked SQLite interpretation')

    monkeypatch.setattr('scripts.collaboration_domain.prepare_turn', unexpected)
    adapter = make_evidence_adapter('alfworld-public-v1', True, config())
    receipt = {'action': {'action': 'QUERY', 'content': 'opaque input'}, 'observation': {'visible': ['cabinet']}}
    turn = adapter.prepare_turn('Move the object.', 'Help.', receipts=[receipt], sources={},
                                context={'actor_calls_remaining': 2})
    assert turn['task'] == 'Move the object.' and turn['gap']['reason'] == 'new_public_observation'
    assert turn['gap']['source_ids'] == ['O1'] and turn['progress_index'] == {}
    history = {'M1': {'claim': 'Earlier public information.', 'status': 'stale'}}
    historical = adapter.prepare_turn('Move the object.', 'Help.', receipts=[], sources=history,
                                      new_historical_ids={'M1'})
    assert historical['gap']['reason'] == 'new_historical_information'
    assert historical['gap']['trigger_source_ids'] == ['M1']
    assert adapter.prepare_turn('Move the object.', 'Help.', receipts=[], sources=history,
                                 new_historical_ids=set())['gap'] is None
