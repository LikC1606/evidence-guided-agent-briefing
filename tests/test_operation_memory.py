from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from scripts.operation_memory import (
    ADVISORY, DRAFT_SCHEMA, OperationRuntime, _bm25, audit_bank, build_bank, demo, fingerprint,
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


@pytest.mark.parametrize('query,expected', [
    ('alpha', [0.902321773509988, 0.0, 0.64072428455121, 0.0]),
    ('beta gamma', [0.64072428455121, 2.232959360644718, 0.0, 0.0]),
    ('ALPHA alpha beta missing', [1.543046058061198, 0.5565415318364524, 0.64072428455121, 0.0]),
    ('strasse CAF\u00c9', [0.0, 0.0, 2.22583207522442, 0.0]),
    ('', [0.0, 0.0, 0.0, 0.0]),
    ('missing', [0.0, 0.0, 0.0, 0.0]),
])
def test_bm25_preserves_pre_optimization_scores_and_empty_corpora(monkeypatch, query, expected):
    documents = ['Alpha alpha beta', 'beta gamma gamma gamma', 'Stra\u00dfe caf\u00e9 ALPHA', '']

    def render(document, format):
        assert format == 'rule'
        return document

    monkeypatch.setattr('scripts.operation_memory.render_item', render)
    assert _bm25(documents, query) == expected
    assert _bm25([], query) == []
    assert _bm25(['', ''], query) == [0.0, 0.0]


def test_runtime_reuses_only_the_latest_bank_and_query_scores(source, monkeypatch):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    run = runtime(bank, state)
    scored = []

    def score(items, query):
        scored.append(query)
        return _bm25(items, query)

    monkeypatch.setattr('scripts.operation_memory._bm25', score)
    run.prepare('First', state)
    run.prepare('Same query and bank', state)
    changed = deepcopy(state)
    changed['observations']['needs_primary_lookup'] = False
    assert run.prepare('New host observation', changed)['selection']['status'] == 'fallback'
    assert len(scored) == 1
    query = run.query
    run.query = 'no_matching_term_xyz'
    assert run.prepare('New query', state)['selection']['status'] == 'fallback'
    assert len(scored) == 2
    run.query = query
    run.prepare('Return to old query', state)
    assert len(scored) == 3
    run.bank['items'].reverse()
    rehash(run.bank)
    run.prepare('Reordered valid bank', state)
    assert len(scored) == 4
    run.bank['items'][0]['title'] = 'A revised source description'
    rehash(run.bank)
    run.prepare('Changed valid bank', state)
    assert len(scored) == 5
    assert set(run._retrieval_cache) == {'key', 'scores'}
    assert isinstance(run._retrieval_cache['scores'], tuple)
    assert all(type(value) is float for value in run._retrieval_cache['scores'])
    for _ in range(2):
        select_operation(bank, state, query)
    assert len(scored) == 7


def test_runtime_reuses_only_the_latest_bank_and_format_text(source, monkeypatch):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    run = runtime(bank, state, format='compact')
    rendered = []

    def render(item, format='rule'):
        rendered.append((item['item_id'], format))
        return render_item(item, format)

    monkeypatch.setattr('scripts.operation_memory.render_item', render)
    initial = run.prepare('First', state)
    count = len(bank['items'])
    assert len(rendered) == count * 2  # rule for retrieval, compact for delivery
    assert run.prepare('Same bank and format', state)['selection'] == initial['selection']
    assert len(rendered) == count * 2
    run.query = 'no_matching_term_xyz'
    assert run.prepare('New query', state)['selection']['status'] == 'fallback'
    assert len(rendered) == count * 3  # only retrieval renders again
    for format, expected_count in (('raw', 4), ('compact', 5)):
        run.format = format
        run.prepare('Changed format', state)
        assert len(rendered) == count * expected_count
    assert set(run._render_cache) == {'key', 'briefs'}
    assert run._render_cache['key'] == (bank['bank_sha256'], 'compact')
    assert isinstance(run._render_cache['briefs'], tuple)
    assert all(isinstance(text, str) for text in run._render_cache['briefs'])
    other = runtime(bank, state, format='compact')
    other.prepare('Independent runtime', state)
    assert len(rendered) == count * 7
    for _ in range(2):
        select_operation(bank, state, 'primary records', format='compact')
    assert len(rendered) == count * 11  # the public interface remains uncached


def test_cached_retrieval_keeps_full_selection_equal_to_uncached_under_current_host_state(source):
    root, drafts, state = source
    drafts['items'][0]['min_remaining_actions'] = 2
    state['remaining_actions'] = 2
    bank = build_bank(drafts, root)
    before = deepcopy(bank)
    run = runtime(bank, state)
    prompt = 'Original prompt with exact whitespace.  '

    def compare(current):
        expected = select_operation(run.bank, current, run.query, max_chars=run.max_chars,
                                    format=run.format, condition_gate=run.condition_gate)
        prepared = run.prepare(prompt, current)
        assert prepared['selection'] == expected
        assert prepared['prompt'] == render_advisory(prompt, expected)

    compare(state)
    for fields in (
        {'observations': {'needs_primary_lookup': False}},
        {'observations': {'needs_primary_lookup': None}},
        {'phase': 'forced'}, {'available_tools': []},
        {'remaining_actions': 1}, {'remaining_actions': None},
    ):
        compare({**deepcopy(state), **fields})
    for format in ('rule', 'raw', 'workflow', 'compact'):
        run.format = format
        compare(state)
        compare(state)
    exact = len(run.prepare(prompt, state)['selection']['brief'])
    run.max_chars = exact
    compare(state)
    run.max_chars = exact - 1
    compare(state)
    run.max_chars = 1
    compare(state)
    run.max_chars = 4096
    run.condition_gate = False
    compare({**state, 'observations': {'needs_primary_lookup': False}})
    assert bank == before


def test_cached_renderings_follow_valid_bank_changes_without_retaining_mutable_items(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state, format='compact')

    def compare():
        expected = select_operation(run.bank, state, run.query, format=run.format)
        prepared = run.prepare('Original prompt', state)
        assert prepared['selection'] == expected
        assert prepared['prompt'] == render_advisory('Original prompt', expected)
        return prepared

    first = compare()
    first['selection']['brief'] = 'MUTATED RETURN VALUE'
    first['selection']['decisions'][0]['rendered_chars'] = 0
    first['selection']['selected']['item_id'] = 'MUTATED ID'
    compare()
    equivalent = deepcopy(run.bank)
    run.bank = equivalent
    compare()
    run.bank['items'].reverse()
    rehash(run.bank)
    compare()
    run.bank['items'][1]['title'] = 'Revised current primary records workflow'
    run.bank['items'][1]['steps'][0]['instruction'] += ' Check the current publication date.'
    rehash(run.bank)
    revised = compare()
    assert 'Revised current primary records workflow' in revised['prompt']
    assert 'Check the current publication date.' in revised['prompt']
    assert run._render_cache['key'] == (run.bank['bank_sha256'], 'compact')
    assert len(run._render_cache['briefs']) == len(run.bank['items'])


@pytest.mark.parametrize('format', ['rule', 'workflow', 'raw', 'compact'])
def test_render_cache_respects_binding_order_that_is_not_encoded_in_bank_hash(source, format):
    root, drafts, state = source
    drafts['items'][0]['steps'][0]['parameter_sources'] = {
        'query': 'Use the current query.', 'entity': 'Use the current entity.'}
    run = runtime(build_bank(drafts, root), state, format=format)
    first = run.prepare('First', state)
    original_hash = run.bank['bank_sha256']
    bindings = run.bank['items'][0]['steps'][0]['parameter_sources']
    run.bank['items'][0]['steps'][0]['parameter_sources'] = dict(reversed(list(bindings.items())))
    validate_bank(run.bank)
    assert run.bank['bank_sha256'] == original_hash
    expected = select_operation(run.bank, state, run.query, format=format)
    second = run.prepare('Second', state)
    assert second['selection'] == expected
    assert second['prompt'] == render_advisory('Second', expected)
    assert (second['selection']['brief'] != first['selection']['brief']) == (format == 'workflow')


def test_cached_text_remains_bound_to_its_item_when_query_changes_ranking(source):
    root, drafts, state = source
    first = deepcopy(drafts['items'][0])
    second = deepcopy(first)
    first.update(item_id='alpha-item', title='alphauniqueworkflow')
    second.update(item_id='beta-item', title='betauniqueworkflow')
    drafts['items'] = [first, second]
    run = runtime(build_bank(drafts, root), state, format='compact')
    for query, item_id in (('alphauniqueworkflow', 'alpha-item'), ('betauniqueworkflow', 'beta-item'),
                           ('alphauniqueworkflow', 'alpha-item')):
        run.query = query
        prepared = run.prepare('Host prompt', state)
        assert prepared['selection']['selected']['item_id'] == item_id
        assert query in prepared['selection']['brief']
        assert prepared['selection'] == select_operation(run.bank, state, query, format='compact')


def test_empty_runtime_bank_reuses_empty_immutable_text_and_scores(source):
    root, _, state = source
    bank = build_bank({'schema': DRAFT_SCHEMA, 'items': []}, root)
    run = runtime(bank, state, format='compact')
    for _ in range(2):
        prepared = run.prepare('Host prompt', state)
        assert prepared['prompt'] == 'Host prompt'
        assert prepared['selection']['status'] == 'fallback'
        assert prepared['selection']['decisions'] == []
    assert run._render_cache == {'key': (bank['bank_sha256'], 'compact'), 'briefs': ()}
    assert run._retrieval_cache == {'key': (bank['bank_sha256'], run.query), 'scores': ()}


def test_score_cache_rejects_tampering_and_uses_current_items_after_bank_replacement(source):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    run = runtime(bank, state)
    expected = deepcopy(run.prepare('Original', state)['selection'])
    detached = run.bank
    detached['items'][0]['title'] = 'DETACHED_MUTATION'
    with pytest.raises(ValueError, match='hash'):
        run.prepare('Tampered bank must fail even after cache warmup', state)
    run.bank = deepcopy(bank)
    restored = run.prepare('Equivalent replacement', state)
    assert restored['selection'] == expected
    assert 'DETACHED_MUTATION' not in restored['prompt']
    restored['selection']['decisions'][0]['score'] = -999.0
    restored['selection']['brief'] = 'MUTATED_SELECTION'
    assert run.prepare('Independent selection', state)['selection'] == expected


@pytest.mark.parametrize('attribute,value', [
    ('query', []), ('query', {}), ('max_chars', 0), ('max_chars', True),
    ('format', 'unknown'), ('condition_gate', 'true'),
])
def test_warm_runtime_caches_keep_selection_input_validation(source, attribute, value):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state)
    run.prepare('Warm cache', state)
    setattr(run, attribute, value)
    with pytest.raises(ValueError, match='invalid operation selection input'):
        run.prepare('Invalid input', state)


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
    for format in ('raw', 'workflow', 'rule', 'compact'):
        result = select_operation(bank, state, 'primary records', format=format)
        assert result['status'] == 'selected'
        assert 'NEVER_EXPOSE' not in result['brief']
        assert drafts['items'][0]['abstain_if'] in result['brief']
        assert drafts['items'][0]['expected_observation'] in result['brief']
        assert 'needs_primary_lookup' in result['brief']
    assert 'Example Entity primary records' in render_item(bank['items'][0], 'raw')


def test_compact_moves_only_identical_bindings_to_shared_scope(source):
    root, drafts, _ = source
    item = build_bank(drafts, root)['items'][0]
    first = item['steps'][0]
    first['parameter_sources'] = {'entity': 'Current entity', 'query': 'First query'}
    second = deepcopy(first)
    second['instruction'] = 'Inspect the second returned record.'
    second['parameter_sources']['query'] = 'Second query'
    third = deepcopy(first)
    third['instruction'] = 'Inspect the final returned record.'
    third['parameter_sources'] = {'entity': 'Current entity'}
    item['steps'] = [first, second, third]
    item['required_tools'] = ['scienceworld.step']
    for step in item['steps']:
        step['tool'] = 'scienceworld.step'
    before = deepcopy(item)
    compact = render_item(item, 'compact')
    assert 'Tool for all steps: scienceworld.step\n' in compact
    assert compact.count('Current entity') == 1
    assert 'Shared parameter bindings (all steps): {"entity":"Current entity"}' in compact
    assert 'Bind parameters: {"query":"First query"}' in compact
    assert 'Bind parameters: {"query":"Second query"}' in compact
    for step in item['steps']:
        assert step['instruction'] in compact
    for key in ('expected_observation', 'abstain_if'):
        assert item[key] in compact
    assert item == before


def test_compact_uses_lossless_json_and_omits_only_an_unbounded_budget(source):
    root, drafts, _ = source
    item = build_bank(drafts, root)['items'][0]
    assert item['min_remaining_actions'] is None
    compact = render_item(item, 'compact')
    rule = render_item(item, 'rule')
    condition = json.dumps(item['condition'], ensure_ascii=False, sort_keys=True,
                           separators=(',', ':'))
    bindings = json.dumps(item['steps'][0]['parameter_sources'], ensure_ascii=False,
                          sort_keys=True, separators=(',', ':'))

    assert f'Prerequisite: {condition}' in compact
    assert f'Bind parameters: {bindings}' in compact
    assert 'Required remaining actions:' not in compact
    assert 'Required remaining actions: None' in rule
    for step in item['steps']:
        assert step['instruction'] in compact
    assert item['expected_observation'] in compact
    assert item['abstain_if'] in compact
    assert len(compact) < len(rule)

    item['min_remaining_actions'] = 3
    bounded = render_item(item, 'compact')
    assert 'Required remaining actions: 3' in bounded


@pytest.mark.parametrize('tools,shared', [
    (['scienceworld.step'], False),
    (['scienceworld.step'] * 2, False),
    (['scienceworld.step'] * 3, True),
    (['x'] * 7, False),
    (['x'] * 8, True),
    (['scienceworld.step', 'another.step', 'scienceworld.step'], False),
])
def test_compact_shares_only_identical_tools_when_the_complete_body_is_shorter(source, tools, shared):
    root, drafts, _ = source
    item = build_bank(drafts, root)['items'][0]
    first = deepcopy(item['steps'][0])
    item['required_tools'] = list(dict.fromkeys(tools))
    item['steps'] = [dict(deepcopy(first), tool=tool, instruction=f'Perform action {i}.')
                     for i, tool in enumerate(tools, 1)]
    before = deepcopy(item)
    compact = render_item(item, 'compact')
    assert ('Tool for all steps:' in compact) is shared
    if shared:
        assert f'Tool for all steps: {tools[0]}\n' in compact
    for i, step in enumerate(item['steps'], 1):
        prefix = f'{i}. ' if shared else f"{i}. {step['tool']}: "
        assert prefix + step['instruction'] in compact
        assert f"{i}. {step['tool']}: {step['instruction']}" in render_item(item, 'rule')
    for field in ('expected_observation', 'abstain_if'):
        assert item[field] in compact
    assert item == before


def test_compact_does_not_share_missing_or_different_bindings(source):
    root, drafts, _ = source
    item = build_bank(drafts, root)['items'][0]
    first = item['steps'][0]
    first['parameter_sources'] = {'query': 'Current query', 'entity': 'Current entity'}
    second = deepcopy(first)
    second['parameter_sources'] = {'query': 'Other query'}
    item['steps'] = [first, second]
    compact = render_item(item, 'compact')
    assert 'Shared parameter bindings' not in compact
    assert all(value in compact for step in item['steps'] for value in step['parameter_sources'].values())


def test_compact_fits_without_truncation_or_changing_retrieval_and_guards(source):
    root, drafts, state = source
    trace_path = root / 'trace.json'
    trace = json.loads(trace_path.read_text())
    first = drafts['items'][0]['steps'][0]
    for index in range(2, 5):
        event = deepcopy(trace['events'][1])
        event['event_id'] = f'search-{index}'
        trace['events'].append(event)
        step = deepcopy(first)
        step['source_spans'][0]['event_id'] = event['event_id']
        drafts['items'][0]['steps'].append(step)
    trace_path.write_text(json.dumps(trace))
    bank = build_bank(drafts, root)
    before = deepcopy(bank)
    rule = select_operation(bank, state, 'primary records')
    compact = select_operation(bank, state, 'primary records', format='compact')
    assert 'Tool for all steps: search\n' in compact['brief']
    assert len(compact['brief']) < len(rule['brief'])
    assert compact['selected'] == rule['selected']
    assert [d['score'] for d in compact['decisions']] == [d['score'] for d in rule['decisions']]
    size = len(compact['brief'])
    assert select_operation(bank, state, 'primary records', format='compact', max_chars=size) == compact
    assert select_operation(bank, state, 'primary records', format='compact', max_chars=size - 1)['brief'] == ''
    assert select_operation(bank, state, 'primary records', max_chars=size)['status'] == 'fallback'
    state['observations']['needs_primary_lookup'] = None
    assert select_operation(bank, state, 'primary records', format='compact')['brief'] == ''
    assert bank == before


@pytest.mark.parametrize('format', ['rule', 'raw', 'compact'])
def test_feedback_delivery_pauses_on_host_rejection_and_rechecks_after_recovery(source, format):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state, format=format, delivery='feedback')
    proposal = {'tool': 'search', 'arguments': {'query': 'current entity'}}

    def execute(prepared, checks):
        call_id = prepared['call_id']
        run.submit(call_id)
        run.response(call_id, 'Original response', proposal)
        return run.action(call_id, proposal, 'Actual observation', checks=checks)

    first = run.prepare('First', state)
    assert first['selection']['status'] == 'selected'
    rejected = execute(first, {'interaction_ready': False})
    prompt = 'Current parser feedback must remain intact.  '
    paused = run.prepare(prompt, state)
    assert paused['prompt'] is prompt
    assert paused['selection']['selected'] is None
    assert paused['selection']['reason'] == 'host_interaction_repair'
    assert paused['selection']['delivery']['feedback_event_id'] == rejected['event_id']
    assert 'selected' not in [d['reason'] for d in paused['selection']['decisions']]
    unknown = execute(paused, {'interaction_ready': None})
    again = run.prepare(prompt, state)
    assert again['selection']['delivery']['status'] == 'paused'
    assert again['selection']['delivery']['feedback_event_id'] != unknown['event_id']
    recovered = execute(again, {'interaction_ready': True})
    assert recovered['selected'] is None
    state['observations']['needs_primary_lookup'] = False
    assert run.prepare(prompt, state)['selection']['status'] == 'fallback'
    state['observations']['needs_primary_lookup'] = True
    restored = run.prepare('Recovered prompt', state)
    assert restored['selection']['status'] == 'selected'
    assert restored['selection']['delivery']['status'] == 'active'


def test_feedback_delivery_uses_only_validated_actual_actions_and_explicit_recovery(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state, delivery='feedback')
    proposal = {'tool': 'search', 'arguments': {'query': 'q'}}
    run.action(None, proposal, None, error_type='ToolError')
    paused = run.prepare('Prompt', state)
    assert paused['selection']['brief'] == ''
    run.submit(paused['call_id'])
    run.response(paused['call_id'], 'Model claims that recovery succeeded', proposal)
    with pytest.raises(ValueError, match='unconsumed'):
        run.action('c000001', {'tool': 'search', 'arguments': {'query': 'mismatch'}},
                   'Unrelated observation', checks={'interaction_ready': True})
    with pytest.raises(ValueError, match='boolean'):
        run.action(None, proposal, 'Invalid check', checks={'interaction_ready': 1})
    assert run.prepare('Still paused', state)['selection']['brief'] == ''
    run.action(None, proposal, 'No readiness check')
    assert run.prepare('Still unknown', state)['selection']['brief'] == ''
    run.action(None, proposal, 'Actual recovery', checks={'interaction_ready': True})
    assert run.prepare('Recovered', state)['selection']['status'] == 'selected'


def test_continuous_delivery_default_is_compatible_and_policy_is_explicit(source):
    root, drafts, state = source
    bank = build_bank(drafts, root)
    run = runtime(bank, state)
    before = run.prepare('Original', state)['prompt']
    run.action(None, {'tool': 'search', 'arguments': {}}, 'Rejected',
               checks={'interaction_ready': False})
    assert run.prepare('Original', state)['prompt'] == before
    with pytest.raises(ValueError, match='delivery policy'):
        runtime(bank, state, delivery='unknown')


def test_runtime_retains_prompt_hashes_for_late_handoffs_without_copying_full_histories(source):
    root, drafts, state = source
    run = runtime(build_bank(drafts, root), state)
    prompts = [('PRIVATE_HOST_HISTORY_A\n' * 1000), ('PRIVATE_HOST_HISTORY_B\n' * 2000)]
    prepared = [run.prepare(prompt, state) for prompt in prompts]
    retained = json.dumps(run._calls)
    assert 'PRIVATE_HOST_HISTORY_A' not in retained
    assert 'PRIVATE_HOST_HISTORY_B' not in retained
    for original, call in zip(prompts, prepared):
        assert call['prompt'].startswith(original)
        delivered = run.submit(call['call_id'])
        assert delivered['prompt_sha256'] == hashlib.sha256(call['prompt'].encode()).hexdigest()
        assert delivered['advisory_sha256'] == hashlib.sha256(call['selection']['brief'].encode()).hexdigest()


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
    compact = cli('select', '--bank', bank_path, '--state', root / 'state.json',
                  '--query', 'primary records', '--format', 'compact')
    assert compact.returncode == 0, compact.stderr
    assert json.loads(compact.stdout)['format'] == 'compact'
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
