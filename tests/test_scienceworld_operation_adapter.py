from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.operation_memory import ADVISORY, DRAFT_SCHEMA, build_bank
from scripts.scienceworld_operation_adapter import (
    AMBIGUITY_RECOVERY_INSTRUCTION, CURRENT_FEEDBACK,
    ScienceWorldOperationRuntime, action_feedback,
)

EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'operation-memory'
NAVIGATION = [
    ('go outside', 'You move to the outside.'),
    ('go to greenhouse', 'You move to the greenhouse.'),
]
BROKEN_DEVICE = "The stove appears broken, and can't be activated or deactivated."


@pytest.mark.parametrize('observation,expected', [
    ('No known action matches that input.', 'parser_rejected'),
    (' Unknown action. Type help for actions. ', 'parser_rejected'),
    ('Ambiguous request: Please enter the number\n0: move seed\n1: move seed', 'ambiguous'),
    ('ERROR: Unknown response (move seed)', 'invalid_disambiguation'),
    ('ERROR: Value out of range (9)', 'invalid_disambiguation'),
    ('You move the seed to the flower pot.', None),
    ('The door is closed.', None),
    ('', None),
    (None, None),
])
def test_classifies_only_explicit_public_parser_feedback(observation, expected):
    assert action_feedback(observation) == expected


@pytest.fixture
def native_source(tmp_path):
    drafts = json.loads((EXAMPLE / 'drafts.json').read_text())
    drafts['items'] = drafts['items'][:1]
    item = drafts['items'][0]
    item['required_tools'] = ['scienceworld.step']
    item['steps'][0]['tool'] = 'scienceworld.step'
    trace = json.loads((EXAMPLE / 'trace.json').read_text())
    trace['events'][1].update(tool='scienceworld.step',
                              arguments={'command': 'move source seed to source pot'},
                              observation='You move the source seed to the source pot.')
    (tmp_path / 'trace.json').write_text(json.dumps(trace))
    bank = build_bank(drafts, tmp_path)
    state = json.loads((EXAMPLE / 'state.json').read_text())
    state['available_tools'] = ['scienceworld.step']
    return bank, state


def native_runtime(native_source, **kwargs):
    bank, state = native_source
    return ScienceWorldOperationRuntime(
        bank, **{k: state[k] for k in ('task_id', 'task_group_id', 'environment_id')},
        query='primary records', split='evaluation', **kwargs,
    )


def step(run, prepared, command, observation, *, error_type=None, tool='scienceworld.step', checks=None):
    action = {'tool': tool, 'arguments': {'command': command}}
    run.submit(prepared['call_id'])
    run.response(prepared['call_id'], json.dumps({'action': command}), action)
    return run.action(prepared['call_id'], action, observation, error_type=error_type,
                      checks={'native_task_won': False, **(checks or {})})


def feedback_payload(prepared):
    context = prepared['prompt'].split(CURRENT_FEEDBACK, 1)[1]
    if context.startswith(AMBIGUITY_RECOVERY_INSTRUCTION):
        context = context[len(AMBIGUITY_RECOVERY_INSTRUCTION):]
    return json.loads(context)


def navigate(run, state, movements):
    return [step(run, run.prepare('Common host prompt', state), command, observation)
            for command, observation in movements]


def test_scienceworld_lifecycle_prioritizes_feedback_without_retaining_or_repairing_commands(native_source):
    bank, state = native_source
    before = deepcopy(bank)
    run = native_runtime(native_source)
    initial = run.prepare('Initial native prompt', state)
    assert initial['selection']['format'] == 'compact'
    assert ADVISORY in initial['prompt']
    assert run.initial_selection == initial['selection']
    assert run.retained_brief == ''

    feedback = 'Ambiguous request: Please enter the number\n0: move seed\n1: move seed'
    ambiguous = step(run, initial, 'move seed to flower pot', feedback)
    repair_prompt = 'Original native prompt with current feedback:\n' + feedback
    repair = run.prepare(repair_prompt, state)
    assert repair['prompt'].startswith(repair_prompt + CURRENT_FEEDBACK)
    # Neither the adapter nor the delivery gate chooses a numeric option.
    rejected = step(run, repair, 'move seed to flower pot', 'Unknown action. Type help for actions.')
    assert rejected['action']['arguments']['command'] == 'move seed to flower pot'
    retry = run.prepare('Current native observation: Unknown action.', state)
    assert retry['selection']['brief'] == ''
    recovery = retry['selection']['current_feedback']
    assert recovery['kind'] == 'ambiguous_retry'
    assert recovery['event_id'] == rejected['event_id']
    assert recovery['source_event_ids'] == [ambiguous['event_id'], rejected['event_id']]
    context = retry['prompt'].split(CURRENT_FEEDBACK, 1)[1]
    assert context.startswith(AMBIGUITY_RECOVERY_INSTRUCTION)
    retained = feedback_payload(retry)
    assert retained['action'] == ambiguous['action']
    assert retained['observation'] == feedback
    assert retained['source_event_ids'] == recovery['source_event_ids']
    assert retained['rejected_attempt'] == {
        'event_id': rejected['event_id'],
        'action': rejected['action'],
        'observation': rejected['observation'],
    }
    accepted = step(run, retry, '0', 'You move the seed to the flower pot.')
    assert accepted['action']['arguments']['command'] == '0'
    assert accepted['checks']['native_task_won'] is False
    recovered = run.prepare('Next state', state)
    assert recovered['selection']['status'] == 'selected'
    assert CURRENT_FEEDBACK not in recovered['prompt']
    assert run.retained_brief == ''
    trace = run.source_trace('actual-actions')
    assert [e['arguments']['command'] for e in trace['events']] == [
        'move seed to flower pot', 'move seed to flower pot', '0']
    assert trace['split'] == 'evaluation'
    assert bank == before


def test_invalid_numeric_choice_keeps_ambiguity_and_rejected_attempt(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    feedback = 'Ambiguous request:\n0: source seed\n1: garden seed'
    ambiguous = step(run, run.prepare('Initial', state), 'move seed to flower pot', feedback)
    rejected = step(
        run, run.prepare('Choose from the listed options', state), '9',
        'ERROR: Value out of range (9)',
    )

    prepared = run.prepare('Retry after invalid choice', state)
    recovery = prepared['selection']['current_feedback']
    context = prepared['prompt'].split(CURRENT_FEEDBACK, 1)[1]
    assert recovery['kind'] == 'ambiguous_retry'
    assert recovery['source_event_ids'] == [ambiguous['event_id'], rejected['event_id']]
    assert context.startswith(AMBIGUITY_RECOVERY_INSTRUCTION)
    retained = feedback_payload(prepared)
    assert retained['observation'] == feedback
    assert retained['source_event_ids'] == recovery['source_event_ids']
    assert retained['rejected_attempt']['action'] == rejected['action']
    assert retained['rejected_attempt']['observation'] == 'ERROR: Value out of range (9)'

    rejected_again = step(
        run, prepared, '8', 'ERROR: Value out of range (8)',
    )
    prepared_again = run.prepare('Retry after another invalid choice', state)
    recovery_again = prepared_again['selection']['current_feedback']
    retained_again = feedback_payload(prepared_again)
    assert recovery_again['source_event_ids'] == [
        ambiguous['event_id'], rejected['event_id'], rejected_again['event_id']]
    assert retained_again['observation'] == feedback
    assert retained_again['rejected_attempt']['event_id'] == rejected_again['event_id']
    assert retained_again['rejected_attempt']['observation'] == 'ERROR: Value out of range (8)'

    accepted = step(run, prepared_again, '0', 'You move the seed to the flower pot.')
    assert accepted['action']['arguments']['command'] == '0'
    next_prompt = run.prepare('After successful selection', state)
    assert next_prompt['selection']['delivery']['status'] == 'active'
    assert CURRENT_FEEDBACK not in next_prompt['prompt']


@pytest.mark.parametrize('format', ['raw', 'compact'])
def test_current_feedback_is_complete_latest_and_separate_from_historical_advice(native_source, format):
    _, state = native_source
    run = native_runtime(native_source, format=format)
    first = 'Ambiguous request:\n0: OLD OPTION\n1: old alternative'
    step(run, run.prepare('First', state), 'move seed', first)
    repair = run.prepare('First repair', state)
    latest = 'Ambiguous request:\n0: new seed\n1: other seed\n2: NEW THIRD OPTION'
    execution = step(run, repair, 'move new seed', latest)
    original = 'HOST PROMPT\nCurrent original history stays intact.  '
    prepared = run.prepare(original, state)
    selection = prepared['selection']
    assert selection['selected'] is None
    assert selection['brief'] == ''
    assert ADVISORY not in prepared['prompt']
    assert 'OLD OPTION' not in prepared['prompt']
    assert prepared['prompt'].startswith(original + CURRENT_FEEDBACK)
    context = prepared['prompt'][len(original):]
    assert feedback_payload(prepared) == {
        'action': execution['action'], 'observation': latest}
    metadata = selection['current_feedback']
    assert metadata['event_id'] == execution['event_id']
    assert metadata['kind'] == 'ambiguous'
    assert metadata['status'] == 'included'
    assert metadata['rendered_chars'] == len(context)
    assert metadata['content_sha256'] == hashlib.sha256(context.encode()).hexdigest()
    selected_event = run.events[-1]
    assert selected_event['original_prompt_sha256'] == hashlib.sha256(original.encode()).hexdigest()
    expected_hash = hashlib.sha256(prepared['prompt'].encode()).hexdigest()
    assert selected_event['prompt_sha256'] == expected_hash
    delivered = run.submit(prepared['call_id'])
    assert delivered['selected'] is None
    assert delivered['advisory_sha256'] == hashlib.sha256(b'').hexdigest()
    assert delivered['prompt_sha256'] == expected_hash


def test_feedback_compaction_preserves_verbatim_choices_and_string_whitespace(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    feedback = '  Ambiguous request:\n0: \u79cd\u5b50 "A"\\cabinet\t  \n1: seed B  \n'
    execution = step(run, run.prepare('First', state), 'move "seed A" to pot', feedback)
    prepared = run.prepare('Host prompt', state)
    context = prepared['prompt'].split(CURRENT_FEEDBACK, 1)[1]
    compact_json = context[len(AMBIGUITY_RECOVERY_INSTRUCTION):]
    payload = feedback_payload(prepared)
    assert payload == {'action': execution['action'], 'observation': feedback}
    assert len(compact_json) < len(json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2))
    metadata = prepared['selection']['current_feedback']
    assert metadata['rendered_chars'] == len(CURRENT_FEEDBACK + context)
    assert metadata['content_sha256'] == hashlib.sha256((CURRENT_FEEDBACK + context).encode()).hexdigest()


@pytest.mark.parametrize('observation,error_type', [
    (None, None), ('', None), ('   ', None),
    (None, 'NativeStepError'), ('Ambiguous request:\n0: unconfirmed option', 'NativeStepError'),
])
def test_unknown_observation_or_step_exception_clears_old_choices_but_keeps_pause(
        native_source, observation, error_type):
    _, state = native_source
    run = native_runtime(native_source)
    step(run, run.prepare('First', state), 'move seed', 'Ambiguous request:\n0: STALE OPTION')
    step(run, run.prepare('Repair', state), '0', observation, error_type=error_type)
    original = 'Host prompt after incomplete native observation.'
    prepared = run.prepare(original, state)
    assert prepared['prompt'] is original
    assert prepared['selection']['delivery']['status'] == 'paused'
    assert prepared['selection']['current_feedback']['status'] == 'unavailable'
    assert prepared['selection']['current_feedback']['event_id'] is None


@pytest.mark.parametrize('invalid_checks', [
    {'other_check': 'true'}, {'interaction_ready': 1}, {'native_parser_feedback': 'false'},
    {'native_action_constraint': []}, {'repeated_navigation': 0}, {'': True}, ['interaction_ready'],
])
def test_only_actual_validated_execution_can_replace_or_clear_feedback(native_source, invalid_checks):
    _, state = native_source
    run = native_runtime(native_source)
    step(run, run.prepare('First', state), 'move seed', 'Ambiguous request:\n0: ORIGINAL OPTION')
    pending = run.prepare('Repair', state)
    action = {'tool': 'scienceworld.step', 'arguments': {'command': '0'}}
    run.submit(pending['call_id'])
    run.response(pending['call_id'], 'I have completed the operation.', action)
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(pending['call_id'], {'tool': 'scienceworld.step', 'arguments': {'command': '1'}},
                   'You move the seed.')
    events = deepcopy(run.events)
    with pytest.raises(ValueError, match='boolean'):
        run.action(pending['call_id'], action, 'You move the seed.', checks=invalid_checks)
    assert run.events == events
    assert not run._calls[pending['call_id']]['consumed']
    unchanged = run.prepare('Next prompt', state)
    assert unchanged['selection']['current_feedback'] == pending['selection']['current_feedback']
    run.submit(unchanged['call_id'])
    run.response(unchanged['call_id'], None, error_type='ProviderFailure')
    after_failure = run.prepare('After provider failure', state)
    assert after_failure['selection']['current_feedback'] == pending['selection']['current_feedback']


@pytest.mark.parametrize('host_ready,observation,error_type,expected_ready,delivery', [
    (True, 'You move the seed.', None, True, 'active'),
    (None, 'You move the seed.', None, None, 'paused'),
    (False, 'You move the seed.', None, False, 'paused'),
    (True, 'Unknown action.', None, False, 'paused'),
    (None, 'Unknown action.', None, False, 'paused'),
    (False, 'Unknown action.', None, False, 'paused'),
    (True, None, None, None, 'paused'),
    (None, None, None, None, 'paused'),
    (False, None, None, False, 'paused'),
    (True, 'You move the seed.', 'NativeStepError', None, 'paused'),
])
def test_host_readiness_and_native_feedback_must_both_confirm_recovery(
        native_source, host_ready, observation, error_type, expected_ready, delivery):
    _, state = native_source
    run = native_runtime(native_source)
    step(run, run.prepare('Initial', state), 'move seed', 'Ambiguous request:\n0: STALE OPTION')
    event = step(run, run.prepare('Repair', state), '0', observation, error_type=error_type,
                 checks={'interaction_ready': host_ready})
    assert event['checks']['interaction_ready'] is expected_ready
    prepared = run.prepare('Latest host prompt', state)
    assert prepared['selection']['delivery']['status'] == delivery
    assert (ADVISORY in prepared['prompt']) == (delivery == 'active')
    if observation == 'Unknown action.':
        assert 'STALE OPTION' in prepared['prompt']
        assert prepared['selection']['current_feedback']['kind'] == 'ambiguous_retry'
    else:
        assert 'STALE OPTION' not in prepared['prompt']


def test_unknown_host_readiness_does_not_start_or_clear_a_pause(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    initial = run.prepare('Initial', state)
    event = step(run, initial, 'look around', 'This room is called the kitchen.',
                 checks={'interaction_ready': None})
    assert event['checks']['interaction_ready'] is None
    assert run.prepare('Still active', state)['selection']['delivery']['status'] == 'active'
    blocked = step(run, run.prepare('Host checks', state), 'look around', 'The stove is nearby.',
                   checks={'interaction_ready': False})
    paused = run.prepare('Host is not ready', state)
    assert paused['selection']['current_feedback']['kind'] == 'host_interaction_not_ready'
    assert paused['selection']['current_feedback']['event_id'] == blocked['event_id']
    assert feedback_payload(paused) == {
        'action': blocked['action'], 'observation': blocked['observation']}
    step(run, paused, 'look around', 'This room is called the kitchen.', checks={'interaction_ready': None})
    unknown = run.prepare('Host still unknown', state)
    assert unknown['selection']['delivery']['status'] == 'paused'
    assert unknown['selection']['current_feedback']['status'] == 'unavailable'
    step(run, unknown, 'look around', 'This room is called the kitchen.', checks={'interaction_ready': True})
    assert run.prepare('Confirmed recovery', state)['selection']['delivery']['status'] == 'active'


@pytest.mark.parametrize('verb', ['activate', 'turn on', 'deactivate', 'turn off'])
@pytest.mark.parametrize('target,observation,kind', [
    ('stove', BROKEN_DEVICE, 'device_unavailable'),
    ('metal pot', 'The metal pot is not something that can be activated.', 'device_not_activatable'),
])
def test_explicit_device_constraint_pauses_advice_without_changing_execution_status(
        native_source, verb, target, observation, kind):
    _, state = native_source
    run = native_runtime(native_source)
    command = f'{verb} {target}'
    # A host readiness assertion cannot override an explicit native constraint.
    event = step(run, run.prepare('Device action', state), command, observation,
                 checks={'interaction_ready': True})
    assert event['checks']['native_parser_feedback'] is False
    assert action_feedback(observation) is None
    assert event['checks']['native_action_constraint'] is True
    assert event['checks']['interaction_ready'] is False
    assert event['status'] == 'completed'
    assert event['error_type'] is None
    assert event['executed'] is True
    assert event['causal_credit'] == 'unmeasured'
    trace = run.source_trace('device-constraint')['events']
    assert trace[-1]['arguments']['command'] == command
    assert trace[-1]['observation'] == observation
    assert trace[-1]['status'] == 'completed'
    prepared = run.prepare('Current host prompt', state)
    assert prepared['selection']['selected'] is None
    assert ADVISORY not in prepared['prompt']
    assert prepared['selection']['current_feedback']['kind'] == kind
    assert prepared['selection']['current_feedback']['event_id'] == event['event_id']
    assert feedback_payload(prepared) == {
        'action': event['action'], 'observation': observation}
    step(run, prepared, 'look around', 'This room is called the kitchen.')
    recovered = run.prepare('Next interaction', state)
    assert recovered['selection']['delivery']['status'] == 'active'
    assert CURRENT_FEEDBACK not in recovered['prompt']


@pytest.mark.parametrize('command,observation,tool', [
    ('look at stove', BROKEN_DEVICE, 'scienceworld.step'),
    ('look around', BROKEN_DEVICE, 'scienceworld.step'),
    ('task', BROKEN_DEVICE, 'scienceworld.step'),
    ('0', BROKEN_DEVICE, 'scienceworld.step'),
    ('activate', BROKEN_DEVICE, 'scienceworld.step'),
    ('activate stove', BROKEN_DEVICE, 'another.step'),
    ('activate stove', 'Description: ' + BROKEN_DEVICE, 'scienceworld.step'),
    ('activate stove', BROKEN_DEVICE + '\nYou inspect it.', 'scienceworld.step'),
    ('activate stove', 'The stove is now activated.', 'scienceworld.step'),
    ('activate stove', 'The stove is already activated.', 'scienceworld.step'),
    ('deactivate stove', 'The stove is already deactivated.', 'scienceworld.step'),
    ('close drawer', 'The drawer is closed.', 'scienceworld.step'),
])
def test_device_constraints_require_the_native_command_family_and_complete_message(
        native_source, command, observation, tool):
    _, state = native_source
    run = native_runtime(native_source)
    event = step(run, run.prepare('Initial', state), command, observation, tool=tool)
    assert event['checks']['native_action_constraint'] is False
    prepared = run.prepare('Next interaction', state)
    assert prepared['selection']['delivery']['status'] == 'active'
    assert CURRENT_FEEDBACK not in prepared['prompt']


def test_unexecuted_or_stale_device_feedback_cannot_replace_current_feedback(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    step(run, run.prepare('Initial', state), 'move seed', 'Ambiguous request:\n0: ORIGINAL OPTION')
    old = run.prepare('Old proposal', state)
    action = {'tool': 'scienceworld.step', 'arguments': {'command': 'activate stove'}}
    run.submit(old['call_id'])
    run.response(old['call_id'], BROKEN_DEVICE, action)
    current = run.prepare('No actual device execution', state)
    assert current['selection']['current_feedback'] == old['selection']['current_feedback']
    events = deepcopy(run.events)
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(old['call_id'], action, BROKEN_DEVICE)
    assert run.events == events
    after = run.prepare('Stale execution rejected', state)
    assert after['selection']['current_feedback'] == current['selection']['current_feedback']


@pytest.mark.parametrize('command,observation,checks,kind', [
    ('activate stove', BROKEN_DEVICE, {}, 'device_unavailable'),
    ('look around', 'This room is called the kitchen.', {'interaction_ready': False},
     'host_interaction_not_ready'),
])
def test_baseline_raw_and_compact_share_device_and_host_feedback(native_source, command, observation, checks, kind):
    bank, state = native_source
    empty = build_bank({'schema': DRAFT_SCHEMA, 'items': []}, EXAMPLE)
    contexts = []
    for current_bank, format in ((empty, 'compact'), (bank, 'raw'), (bank, 'compact')):
        run = native_runtime((current_bank, state), format=format)
        step(run, run.prepare('Common host prompt', state), command, observation, checks=checks)
        prepared = run.prepare('Common host history', state)
        assert prepared['selection']['selected'] is None
        assert prepared['selection']['current_feedback']['kind'] == kind
        contexts.append(prepared['prompt'])
    assert contexts[0] == contexts[1] == contexts[2]


def test_feedback_budget_never_truncates_native_choices_and_can_disable_focus(native_source):
    _, state = native_source
    feedback = 'Ambiguous request:\n0: first seed\n1: last choice must survive'

    def prepare(max_chars):
        run = native_runtime(native_source, max_feedback_chars=max_chars)
        step(run, run.prepare('Initial', state), 'move seed', feedback)
        return run.prepare('Host prompt', state)

    full = prepare(4096)
    size = full['selection']['current_feedback']['rendered_chars']
    assert prepare(size)['prompt'] == full['prompt']
    for budget, status in ((size - 1, 'over_character_budget'), (0, 'disabled')):
        skipped = prepare(budget)
        assert skipped['prompt'] == 'Host prompt'
        assert skipped['selection']['current_feedback']['status'] == status
        assert skipped['selection']['delivery']['status'] == 'paused'
        assert skipped['selection']['current_feedback']['rendered_chars'] == size
    for invalid in (-1, True, 1.5):
        with pytest.raises(ValueError, match='nonnegative integer'):
            native_runtime(native_source, max_feedback_chars=invalid)


def test_returned_execution_is_not_a_mutable_handle_to_current_feedback(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    executed = step(run, run.prepare('First', state), 'move seed', 'Ambiguous request:\n0: ORIGINAL')
    executed['action']['arguments']['command'] = 'MUTATED COMMAND'
    executed['observation'] = 'Unknown action. MUTATED FEEDBACK'
    prepared = run.prepare('Host prompt', state)
    context = feedback_payload(prepared)
    assert context['action']['arguments']['command'] == 'move seed'
    assert context['observation'] == 'Ambiguous request:\n0: ORIGINAL'
    assert 'MUTATED' not in prepared['prompt']


def test_empty_bank_baseline_can_share_identical_live_feedback_without_historical_advice(native_source):
    bank, state = native_source
    empty = build_bank({'schema': DRAFT_SCHEMA, 'items': []}, EXAMPLE)
    feedback = 'Ambiguous request:\n0: seed in first plant\n1: seed in second plant'
    contexts = []
    for current_bank in (empty, bank):
        run = native_runtime((current_bank, state))
        initial = run.prepare('Common host prompt', state)
        assert (ADVISORY in initial['prompt']) == bool(current_bank['items'])
        step(run, initial, 'move seed', feedback)
        repair = run.prepare('Common native history', state)
        contexts.append(repair['prompt'])
        assert repair['selection']['selected'] is None
        assert repair['selection']['current_feedback']['status'] == 'included'
    assert contexts[0] == contexts[1]


@pytest.mark.parametrize('format', ['raw', 'compact'])
def test_repeated_confirmed_navigation_pauses_advice_with_exact_execution_provenance(native_source, format):
    _, state = native_source
    run = native_runtime(native_source, format=format)
    executions = navigate(run, state, (NAVIGATION * 3)[:-1])
    before = run.prepare('Before third return', state)
    assert before['selection']['delivery']['status'] == 'active'
    executions.append(step(run, before, *NAVIGATION[-1]))
    assert executions[-1]['checks']['repeated_navigation'] is True
    assert executions[-1]['checks']['native_parser_feedback'] is False
    assert executions[-1]['checks']['interaction_ready'] is False

    prepared = run.prepare('Current host prompt', state)
    assert prepared['selection']['delivery']['status'] == 'paused'
    assert prepared['selection']['selected'] is None
    assert ADVISORY not in prepared['prompt']
    payload = feedback_payload(prepared)
    assert payload['action'] == executions[-1]['action']
    assert payload['observation'] == NAVIGATION[-1][1]
    assert payload['navigation_cycle'] == {
        'period': 2, 'repetitions': 3,
        'sequence': [{'action': event['action'], 'observation': event['observation']}
                     for event in executions[:2]],
        'source_event_ids': [event['event_id'] for event in executions],
    }
    metadata = prepared['selection']['current_feedback']
    assert metadata['event_id'] == executions[-1]['event_id']
    assert metadata['kind'] == 'navigation_cycle'
    assert metadata['status'] == 'included'
    expected_hash = hashlib.sha256(prepared['prompt'].encode()).hexdigest()
    assert run.events[-1]['prompt_sha256'] == expected_hash
    run.submit(prepared['call_id'])
    assert run.events[-1]['prompt_sha256'] == expected_hash

    action = {'tool': 'scienceworld.step', 'arguments': {'command': 'go to kitchen'}}
    run.response(prepared['call_id'], json.dumps({'action': 'go to kitchen'}), action)
    run.action(prepared['call_id'], action, 'You move to the kitchen.')
    recovered = run.prepare('New movement', state)
    assert recovered['selection']['delivery']['status'] == 'active'
    assert recovered['selection']['status'] == 'selected'
    assert CURRENT_FEEDBACK not in recovered['prompt']
    assert [event['arguments']['command'] for event in run.source_trace('navigation')['events']] == [
        command for command, _ in NAVIGATION * 3] + ['go to kitchen']


@pytest.mark.parametrize('period', [1, 3, 4])
def test_navigation_requires_three_complete_cycles_at_supported_periods(native_source, period):
    _, state = native_source
    run = native_runtime(native_source)
    cycle = [(f'go to room {i}', f'You move to the room {i}.') for i in range(period)]
    navigate(run, state, (cycle * 3)[:-1])
    assert run.prepare('Before complete repeat', state)['selection']['delivery']['status'] == 'active'
    navigate(run, state, cycle[-1:])
    prepared = run.prepare('After complete repeat', state)
    assert prepared['selection']['current_feedback']['kind'] == 'navigation_cycle'
    payload = feedback_payload(prepared)
    assert payload['navigation_cycle']['period'] == period
    assert len(payload['navigation_cycle']['source_event_ids']) == period * 3


@pytest.mark.parametrize('command,observation,error_type,tool', [
    ('wait1', 'Time passes.', None, 'scienceworld.step'),
    ('pour water into flower pot', 'You pour the water.', None, 'scienceworld.step'),
    ('go outside', 'The door is closed.', None, 'scienceworld.step'),
    ('go outside', 'Ambiguous request:\n0: door', None, 'scienceworld.step'),
    ('go outside', None, None, 'scienceworld.step'),
    ('go outside', '', None, 'scienceworld.step'),
    ('go outside', 'You move to the outside.', 'NativeStepError', 'scienceworld.step'),
    ('go outside', 'You move to the outside.', None, 'another.step'),
])
def test_non_navigation_or_unconfirmed_result_breaks_the_consecutive_window(
        native_source, command, observation, error_type, tool):
    _, state = native_source
    run = native_runtime(native_source)
    navigate(run, state, NAVIGATION * 2)
    step(run, run.prepare('Interrupt', state), command, observation, error_type=error_type, tool=tool)
    assert not run._navigation_history
    navigate(run, state, (NAVIGATION * 3)[:-1])
    assert run.prepare('Not three fresh repeats yet', state)['selection']['delivery']['status'] == 'active'
    navigate(run, state, NAVIGATION[-1:])
    assert run.prepare('Three fresh repeats', state)['selection']['current_feedback']['kind'] == 'navigation_cycle'


@pytest.mark.parametrize('last_moves', [
    [('go to outside', 'You move to the outside.'), NAVIGATION[1]],
    [NAVIGATION[0], ('go to greenhouse', ' You move to the greenhouse. ')],
])
def test_navigation_comparison_preserves_literal_commands_and_observations(native_source, last_moves):
    _, state = native_source
    run = native_runtime(native_source)
    navigate(run, state, NAVIGATION * 2 + last_moves)
    assert run.prepare('Different literal sequence', state)['selection']['delivery']['status'] == 'active'


def test_stale_proposals_invalid_checks_and_model_claims_do_not_advance_navigation(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    navigate(run, state, (NAVIGATION * 3)[:-1])
    pending = run.prepare('Sixth move proposed', state)
    action = {'tool': 'scienceworld.step', 'arguments': {'command': NAVIGATION[-1][0]}}
    run.submit(pending['call_id'])
    run.response(pending['call_id'], 'I have moved to the greenhouse.', action)
    with pytest.raises(ValueError, match='boolean'):
        run.action(pending['call_id'], action, NAVIGATION[-1][1], checks={'confirmed': 'true'})
    unchanged = run.prepare('No sixth execution', state)
    assert unchanged['selection']['delivery']['status'] == 'active'
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(pending['call_id'], action, NAVIGATION[-1][1])
    run.submit(unchanged['call_id'])
    run.response(unchanged['call_id'], None, error_type='ProviderFailure')
    assert len(run._navigation_history) == 5
    final = run.prepare('After failed model call', state)
    assert final['selection']['delivery']['status'] == 'active'
    step(run, final, *NAVIGATION[-1])
    assert run.prepare('After actual move', state)['selection']['current_feedback']['kind'] == 'navigation_cycle'


def test_navigation_window_is_bounded_and_returned_events_cannot_mutate_it(native_source):
    _, state = native_source
    run = native_runtime(native_source)
    unique = [(f'go room {i}', f'You move to the room {i}.') for i in range(20)]
    navigate(run, state, unique)
    assert len(run._navigation_history) == 12
    assert run.prepare('Unique route', state)['selection']['delivery']['status'] == 'active'
    executions = navigate(run, state, (NAVIGATION * 3)[:-1])
    executions[0]['action']['arguments']['command'] = 'MUTATED'
    executions[0]['observation'] = 'MUTATED'
    last = navigate(run, state, NAVIGATION[-1:])[0]
    last['action']['arguments']['command'] = 'MUTATED'
    prepared = run.prepare('Original route facts', state)
    assert len(run._navigation_history) == 12
    assert prepared['selection']['current_feedback']['kind'] == 'navigation_cycle'
    assert 'MUTATED' not in prepared['prompt']


def test_navigation_feedback_replaces_its_window_and_obeys_whole_context_budget(native_source):
    _, state = native_source

    def prepare(budget):
        run = native_runtime(native_source, max_feedback_chars=budget)
        events = navigate(run, state, NAVIGATION * 4)
        return run.prepare('Host prompt', state), events

    full, events = prepare(4096)
    payload = feedback_payload(full)
    assert payload['navigation_cycle']['source_event_ids'] == [event['event_id'] for event in events[-6:]]
    size = full['selection']['current_feedback']['rendered_chars']
    assert prepare(size)[0]['prompt'] == full['prompt']
    for budget, status in ((size - 1, 'over_character_budget'), (0, 'disabled')):
        skipped, _ = prepare(budget)
        assert skipped['prompt'] == 'Host prompt'
        assert skipped['selection']['current_feedback']['status'] == status
        assert skipped['selection']['delivery']['status'] == 'paused'


def test_navigation_detection_can_be_disabled_without_disabling_parser_recovery(native_source):
    _, state = native_source
    run = native_runtime(native_source, detect_navigation_cycles=False)
    executions = navigate(run, state, NAVIGATION * 4)
    assert executions[-1]['checks']['repeated_navigation'] is None
    assert not run._navigation_history
    prepared = run.prepare('No navigation intervention', state)
    assert prepared['selection']['delivery']['status'] == 'active'
    assert ADVISORY in prepared['prompt']
    step(run, prepared, 'move seed', 'Ambiguous request:\n0: seed')
    assert run.prepare('Parser recovery stays enabled', state)['selection']['current_feedback']['kind'] == 'ambiguous'
    for invalid in (None, 0, 'false'):
        with pytest.raises(ValueError, match='must be boolean'):
            native_runtime(native_source, detect_navigation_cycles=invalid)


def test_baseline_raw_and_compact_share_the_same_navigation_feedback(native_source):
    bank, state = native_source
    empty = build_bank({'schema': DRAFT_SCHEMA, 'items': []}, EXAMPLE)
    contexts = []
    for current_bank, format in ((empty, 'compact'), (bank, 'raw'), (bank, 'compact')):
        run = native_runtime((current_bank, state), format=format)
        navigate(run, state, NAVIGATION * 3)
        prepared = run.prepare('Common host prompt', state)
        assert prepared['selection']['selected'] is None
        assert prepared['selection']['current_feedback']['kind'] == 'navigation_cycle'
        contexts.append(prepared['prompt'])
    assert contexts[0] == contexts[1] == contexts[2]
