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
    calls = []
    expected = {'facts': [], 'stale_facts': [], 'stage': 'before'}
    bank = SimpleNamespace(snapshot=lambda query, stage: calls.append((query, stage)) or expected)
    adapter = make_evidence_adapter('clbench-database', True, config(), bank=bank)
    receipts = [
        {'action': {'step': index}, 'observation': f'public {index}',
         'private_evaluator': 'must not enter the retrieval query'}
        for index in range(4)
    ]
    before = deepcopy(receipts)
    snapshot = adapter.prepare_experience('task', 'question', {'answer': 3}, receipts, 'before')
    assert snapshot is expected
    assert len(calls) == 1 and calls[0][1] == 'before'
    assert json.loads(calls[0][0]) == {
        'question': 'question', 'candidate': {'answer': 3}, 'task': 'task',
        'recent_observations': [{'action': {'step': index}, 'observation': f'public {index}'}
                                for index in (1, 2, 3)],
    }
    assert receipts == before


def test_database_preparation_preserves_request_and_unicode_excerpt_budgets():
    calls = []
    bank = SimpleNamespace(snapshot=lambda query, stage: calls.append(query) or {})
    adapter = make_evidence_adapter('clbench-database', True, config(), bank=bank)
    receipts = [{'action': 'inspect', 'observation': '观测' * 3000}]
    adapter.prepare_experience('任务' * 3000, '问题' * 3000, {'proposal': '候选' * 2000},
                               receipts, 'before')
    query = json.loads(calls[0])
    assert query['task'] == '任务' * 2000
    assert query['question'] == '问题' * 2000
    for key, limit in [('candidate', 2000), ('recent_observations', 5000)]:
        assert query[key]['truncated'] is True
        assert len(query[key]['excerpt']) == limit
    assert query['candidate']['excerpt'].startswith('{"proposal": "候选')
    assert query['recent_observations']['excerpt'].startswith('[{"action": "inspect", "observation": "观测')
    assert '\\u' not in calls[0]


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
