from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts.operation_memory import (
    ADVISORY, OperationRuntime, audit_bank, build_bank, demo, fingerprint,
    render_advisory, render_item, select_operation, validate_bank,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples' / 'operation-memory'


@pytest.fixture
def source(tmp_path):
    root = tmp_path / 'source'
    shutil.copytree(EXAMPLE, root)
    drafts = json.loads((root / 'drafts.json').read_text())
    state = json.loads((root / 'state.json').read_text())
    return root, drafts, state


def rehash(bank):
    for item in bank['items']:
        item['content_sha256'] = fingerprint({k: v for k, v in item.items() if k != 'content_sha256'})
    bank['bank_sha256'] = fingerprint({k: v for k, v in bank.items() if k != 'bank_sha256'})


def runtime(bank, state, **kwargs):
    return OperationRuntime(bank, **{k: state[k] for k in
                            ('task_id', 'task_group_id', 'environment_id')},
                            query='search primary records', **kwargs)


def test_build_audit_bind_actual_actions_and_preserve_hypotheses(source):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    assert audit_bank(bank, root)['status'] == 'ok'
    span = bank['items'][0]['steps'][0]['source_spans'][0]
    assert span['event']['arguments']['query'] == 'Example Entity primary records'
    assert span['event_id'] == 'search-1'
    assert len(span['trace_sha256']) == 64
    assert bank['items'][1]['kind'] == 'hypothesis'
    result = select_operation(bank, state, 'missing primary records repair')
    assert result['selected']['item_id'] == 'primary-record-lookup'
    assert any(d['reason'] == 'hypothesis_not_selectable' for d in result['decisions'])
    assert all(i['semantic_verification'] == 'not_established' for i in bank['items'])
    assert all(i['target_utility'] == 'unmeasured' for i in bank['items'])


def test_selection_is_exactly_reproducible_across_process_hash_seeds(source):
    root, _, _ = source
    program = (
        'import json,sys; from pathlib import Path; '
        'from scripts.operation_memory import build_bank,render_item,select_operation; '
        'root=Path(sys.argv[1]); '
        'bank=build_bank(json.loads((root/"drafts.json").read_text()),root); '
        'state=json.loads((root/"state.json").read_text()); '
        'print(json.dumps(select_operation(bank,state,render_item(bank["items"][0],"rule")),'
        'sort_keys=True))'
    )
    results = []
    for seed in ('0', '1', '42', '123'):
        result = subprocess.run([sys.executable, '-c', program, str(root)], cwd=ROOT,
                                env={**os.environ, 'PYTHONHASHSEED': seed},
                                capture_output=True, text=True, check=True)
        results.append(result.stdout)
    assert len(set(results)) == 1


@pytest.mark.parametrize('event_id', ['proposal-2', 'context-1', 'nonexistent', 'success'])
def test_success_and_proposals_cannot_be_bound_as_executed_steps(source, event_id):
    root, drafts, _ = source
    trace = json.loads((root / 'trace.json').read_text())
    trace['events'].append({'event_id': 'success', 'kind': 'terminal',
                            'visibility': 'host_visible', 'success': True})
    (root / 'trace.json').write_text(json.dumps(trace))
    drafts['items'][0]['steps'][0]['source_spans'][0]['event_id'] = event_id
    with pytest.raises(ValueError):
        build_bank(drafts, root)


def test_changed_source_and_tampered_bank_fail_audit(source):
    root, drafts, _ = source
    bank = build_bank(drafts, root)
    trace = json.loads((root / 'trace.json').read_text())
    trace['events'][1]['arguments']['query'] = 'Changed query'
    (root / 'trace.json').write_text(json.dumps(trace))
    assert audit_bank(bank, root)['status'] == 'failed'
    bank['items'][0]['title'] = 'Changed memory'
    with pytest.raises(ValueError, match='hash'):
        validate_bank(bank)
    assert audit_bank([], root)['status'] == 'failed'


def test_sources_are_development_only_visible_and_confined_to_root(source, tmp_path):
    root, drafts, _ = source
    trace_path = root / 'trace.json'
    original = trace_path.read_text()
    for change in ('confirmation', 'private'):
        trace = json.loads(original)
        if change == 'confirmation':
            trace['split'] = change
        else:
            trace['events'][1]['visibility'] = change
        trace_path.write_text(json.dumps(trace))
        with pytest.raises(ValueError):
            build_bank(drafts, root)
    trace_path.write_text(original)
    for bad in ('../trace.json', str(trace_path), 'escape.json'):
        changed = deepcopy(drafts)
        changed['items'][0]['steps'][0]['source_spans'][0]['path'] = bad
        if bad == 'escape.json':
            (tmp_path / 'outside.json').write_text(original)
            (root / bad).symlink_to(tmp_path / 'outside.json')
        with pytest.raises(ValueError):
            build_bank(changed, root)


def test_multistep_workflow_requires_complete_ordered_source(source):
    root, drafts, _ = source
    first = drafts['items'][0]['steps'][0]
    drafts['items'][0]['steps'].append(deepcopy(first))
    with pytest.raises(ValueError, match='order'):
        build_bank(drafts, root)
    trace = json.loads((root / 'trace.json').read_text())
    trace.update(trace_id='second-trace', task_id='another-task', task_group_id='another-group')
    (root / 'second.json').write_text(json.dumps(trace))
    drafts['items'][0]['steps'][1]['source_spans'][0]['path'] = 'second.json'
    with pytest.raises(ValueError, match='entire workflow'):
        build_bank(drafts, root)


@pytest.mark.parametrize('value,reason', [(None, 'condition_unknown'), (False, 'condition_false'),
                                        ('true', 'invalid_condition_or_observation')])
def test_condition_fallback_preserves_prompt_and_bank(source, value, reason):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    before = deepcopy(bank)
    state['observations']['needs_primary_lookup'] = value
    result = select_operation(bank, state, 'primary records')
    assert result['status'] == 'fallback'
    prompt = 'Unchanged prompt\nwith exact whitespace.  '
    assert render_advisory(prompt, result) is prompt
    assert reason in [d['reason'] for d in result['decisions']]
    assert bank == before


def test_invalid_condition_skips_current_use_and_control_explicitly_bypasses(source):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    bank['items'][0]['condition'] = {'bad': ['condition']}
    rehash(bank)
    assert select_operation(bank, state, 'primary records')['status'] == 'fallback'
    assert select_operation(bank, state, 'primary records', condition_gate=False)['status'] == 'selected'


@pytest.mark.parametrize('field,value,reason', [
    ('task_group_id', 'synthetic-source-entity', 'source_target_overlap'),
    ('task_id', 'synthetic-source-task', 'source_target_overlap'),
    ('environment_id', 'other-env', 'environment_mismatch'),
    ('phase', 'forced', 'phase_mismatch'),
    ('available_tools', [], 'required_tool_unavailable_or_unknown'),
    ('task_group_id', None, 'unknown_host_context'),
])
def test_hard_context_checks_are_also_enforced_for_retrieval_control(source, field, value, reason):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    state[field] = value
    result = select_operation(bank, state, 'primary records', condition_gate=False)
    assert result['status'] == 'fallback'
    assert reason in [d['reason'] for d in result['decisions']]


def test_budget_requires_host_knowledge_and_skips_whole_operation(source):
    root, drafts, state = source
    drafts['items'][0]['min_remaining_actions'] = 2
    bank = build_bank(drafts, root)
    for remaining in (None, True, 0, 1):
        state['remaining_actions'] = remaining
        assert select_operation(bank, state, 'primary records')['status'] == 'fallback'
    state['remaining_actions'] = 2
    result = select_operation(bank, state, 'primary records')
    assert result['status'] == 'selected'
    exact = len(result['brief'])
    assert result['brief'].startswith(ADVISORY)
    assert select_operation(bank, state, 'primary records', max_chars=exact)['brief'] == result['brief']
    smaller = select_operation(bank, state, 'primary records', max_chars=exact - 1)
    assert smaller['brief'] == ''
    assert smaller['status'] == 'fallback'


def test_raw_snapshots_do_not_copy_private_metadata_and_all_formats_keep_guards(source):
    root, drafts, state = source
    trace = json.loads((root / 'trace.json').read_text())
    trace['gold_answer'] = 'NEVER_EXPOSE_GOLD'
    trace['events'][1]['private_label'] = 'NEVER_EXPOSE_LABEL'
    (root / 'trace.json').write_text(json.dumps(trace))
    bank = build_bank(drafts, root)
    for format in ('raw', 'workflow', 'rule'):
        result = select_operation(bank, state, 'primary records', format=format)
        assert result['status'] == 'selected'
        assert 'NEVER_EXPOSE' not in result['brief']
        assert drafts['items'][0]['abstain_if'] in result['brief']
        assert drafts['items'][0]['expected_observation'] in result['brief']
        assert 'needs_primary_lookup' in result['brief']
    assert 'Example Entity primary records' in render_item(bank['items'][0], 'raw')


def test_runtime_distinguishes_selection_handoff_proposal_execution_and_host_checks(source):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    original = deepcopy(bank)
    persisted = []
    run = runtime(bank, state, sink=persisted.append, split='development')
    prepared = run.prepare('Original prompt', state)
    assert [e['kind'] for e in run.events] == ['selected']
    with pytest.raises(ValueError, match='submitted'):
        run.response(prepared['call_id'], 'proposed')
    handoff = run.submit(prepared['call_id'])
    assert handoff['exposure_scope'] == 'delegate_input'
    assert handoff['provider_exposure'] == 'unknown'
    proposal = {'tool': 'search', 'arguments': {'query': 'current entity primary records'}}
    run.response(prepared['call_id'], json.dumps({'search_query': proposal['arguments']['query']}), proposal)
    assert [e['kind'] for e in run.events] == ['selected', 'delivered', 'proposed']
    action = deepcopy(proposal)
    action['arguments']['locale'] = 'en'
    executed = run.action(prepared['call_id'], action, 'Actual tool observation',
                          checks={'parameter_valid': True, 'task_complete': None})
    assert executed['selected'] == prepared['selection']['selected']
    assert executed['causal_credit'] == executed['adherence'] == 'unmeasured'
    assert executed['checks']['task_complete'] is None
    assert persisted == run.events
    assert bank == original
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(prepared['call_id'], action, 'Cannot credit a second execution')
    exported = run.source_trace('target-trace')
    assert exported['split'] == 'development'
    assert len(exported['events']) == 1
    assert exported['events'][0]['arguments']['locale'] == 'en'


def test_unexecuted_stale_and_failed_proposals_never_become_source_actions(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state, split='confirmation')
    proposal = {'tool': 'search', 'arguments': {'query': 'q'}}
    first = run.prepare('First', state)['call_id']
    run.submit(first)
    run.response(first, 'Search proposed', proposal)
    second = run.prepare('Second', state)['call_id']
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(first, proposal, 'Stale')
    run.submit(second)
    run.response(second, None, error_type='ProviderFailure')
    assert run.source_trace('confirmation-trace')['events'] == []
    assert run.source_trace('confirmation-trace')['split'] == 'confirmation'
    run.action(None, proposal, None, error_type='SearchFailure')
    assert run.events[-1]['status'] == 'error'
    assert run.events[-1]['selected'] is None
    assert run.source_trace('confirmation-trace')['events'][0]['status'] == 'error'


def test_late_response_cannot_reactivate_old_call_or_discard_current_proposal(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state)
    proposal = {'tool': 'search', 'arguments': {'query': 'q'}}
    first = run.prepare('First', state)['call_id']
    run.submit(first)
    second = run.prepare('Second', state)['call_id']
    run.submit(second)
    run.response(second, 'Current response', proposal)
    run.response(first, 'Late response', proposal)
    assert run.events[-1]['current_for_action'] is False
    with pytest.raises(ValueError, match='unconsumed'):
        run.action(first, proposal, 'Old action')
    event = run.action(second, proposal, 'Current observation')
    assert event['call_id'] == second
    assert run.source_trace('unspecified-trace')['split'] == 'unspecified'


def test_null_and_boolean_parameters_are_not_matched_to_missing_or_numeric_values(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state)
    proposal = {'tool': 'search', 'arguments': {'filter': None, 'exact': True}}
    call = run.prepare('Prompt', state)['call_id']
    run.submit(call)
    run.response(call, 'Proposed action', proposal)
    for arguments in ({'exact': True}, {'filter': None, 'exact': 1}):
        with pytest.raises(ValueError, match='unconsumed'):
            run.action(call, {'tool': 'search', 'arguments': arguments}, 'Mismatch')
    assert run.action(call, proposal, 'Matched')['call_id'] == call


@pytest.mark.parametrize('split', ['confirmation', 'evaluation', 'unspecified'])
def test_exported_nondevelopment_actions_cannot_become_build_sources(source, split):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state, split=split)
    run.action(None, {'tool': 'search', 'arguments': {'query': 'q'}}, 'Actual result')
    trace = run.source_trace('nondevelopment')
    (root / 'export.json').write_text(json.dumps(trace))
    draft = deepcopy(drafts)
    draft['items'] = draft['items'][:1]
    draft['items'][0]['steps'][0]['source_spans'] = [
        {'path': 'export.json', 'event_id': trace['events'][0]['event_id']}]
    with pytest.raises(ValueError, match='development'):
        build_bank(draft, root)


def test_cli_build_audit_select_and_refuses_overwrite(source, tmp_path):
    root, _, _ = source
    bank_path = tmp_path / 'bank.json'

    def cli(*args):
        return subprocess.run([sys.executable, str(ROOT / 'egab.py'), 'operation-memory', *map(str, args)],
                              cwd=tmp_path, capture_output=True, text=True)

    build = cli('build', '--sources', root, '--drafts', root / 'drafts.json', '--out', bank_path)
    assert build.returncode == 0, build.stderr
    content = bank_path.read_bytes()
    assert cli('audit', '--sources', root, '--bank', bank_path).returncode == 0
    selected = cli('select', '--bank', bank_path, '--state', root / 'state.json',
                   '--query', 'primary records', '--format', 'raw')
    assert selected.returncode == 0, selected.stderr
    assert json.loads(selected.stdout)['status'] == 'selected'
    duplicate = cli('build', '--sources', root, '--drafts', root / 'drafts.json', '--out', bank_path)
    assert duplicate.returncode == 1
    assert bank_path.read_bytes() == content
    assert cli('--help').returncode == 0


def test_demo_runs_real_adapter_without_model_or_network_and_refuses_overwrite(tmp_path):
    out = tmp_path / 'demo'
    report = demo(out)
    assert report['status'] == 'ok'
    assert report['performance_improvement'] == 'unmeasured'
    assert report['model_calls'] == 2
    events = json.loads((out / 'events.json').read_text())
    assert [e['kind'] for e in events] == [
        'selected', 'delivered', 'proposed', 'executed',
        'fallback', 'delivered', 'proposed', 'executed']
    assert [e['action']['tool'] for e in events if e['kind'] == 'executed'] == ['search', 'final_answer']
    assert all(e['call_id'] for e in events if e['kind'] == 'executed')
    prompts = json.loads((out / 'requests.json').read_text())
    assert ADVISORY in prompts[0]
    assert ADVISORY not in prompts[1]
    with pytest.raises(FileExistsError):
        demo(out)
