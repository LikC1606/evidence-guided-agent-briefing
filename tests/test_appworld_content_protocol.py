"""Contracts for bare-prefix provenance and one-shot, same-body advice."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from scripts import appworld_content_protocol as protocol
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint
from test_appworld_prefix import read, source_episode, write


def sealed(value):
    value['plan_sha256'] = fingerprint({k: v for k, v in value.items() if k != 'plan_sha256'})
    return value


@pytest.fixture
def bare(source_episode):
    directory, actions = source_episode
    config = read(directory / 'config.json')
    config.pop('memory')
    config['model'].pop('responses')
    config['model'].update(mode='live', base_url='http://localhost/v1',
                           api_key_env='FIXTURE_KEY', proxy_env=None)
    write(directory / 'config.json', config)
    implementation = read(directory / 'implementation.json')
    baseline = sealed({'schema': 'egab.appworld_bulk_target_baselines.v1', 'arm': 'NO_MEMORY',
        'configs': [{'task_id': config['task_id'], 'config': config}],
        'code': [{'name': 'egab/scripts/appworld_episode.py',
                  'sha256': implementation['adapter_sha256']},
                 *[{'name': 'native/' + name, 'sha256': sha}
                   for name, sha in implementation['native_files'].items()]]})
    return directory, actions, baseline


def test_bare_prefix_keeps_true_outer_plan_and_does_not_invent_memory(bare):
    directory, _, baseline = bare
    capsule = protocol.create_bare_prefix(directory, 3, baseline)
    assert capsule['source_plan_sha256'] == baseline['plan_sha256']
    assert capsule['consumed'] == {'model_calls': 2, 'steps': 2, 'native_api_calls': 3,
        'usage': {'input_tokens': 20, 'output_tokens': 10, 'total_tokens': 30}}
    assert 'memory' not in read(directory / 'config.json')
    with pytest.raises(ValueError, match='original no-memory'):
        prefix.create_prefix(directory, 3)


def test_bare_prefix_reads_only_past_actions_and_pending_request(bare, monkeypatch):
    directory, _, baseline = bare
    original_open = Path.open
    forbidden = {'score.json', 'actor.json', 'episode.json', 'trace.json', 'study-record.json',
                 'calls/003/response.json', 'calls/003/timing.json', 'calls/004/request.json'}

    class PastOnly:
        def __init__(self, stream):
            self.stream, self.lines = stream, 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.stream.close()

        def readline(self):
            assert self.lines < 2, 'read a future action'
            self.lines += 1
            return self.stream.readline()

        def read(self, *args):
            pytest.fail('whole action-file read')

    def guarded_open(path, *args, **kwargs):
        if path.is_relative_to(directory):
            name = path.relative_to(directory).as_posix()
            assert name not in forbidden, name
            if name == 'actions.jsonl':
                return PastOnly(original_open(path, *args, **kwargs))
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded_open)
    assert protocol.create_bare_prefix(directory, 3, baseline)['consumed']['steps'] == 2


def test_sealed_baseline_prefix_inputs_reject_changed_original_without_suffix_reads(bare):
    directory, _, baseline = bare
    names = ['config.json', 'public-task.json', 'implementation.json', 'calls/003/request.json',
             *[f'calls/{i:03d}/{name}' for i in (1, 2)
               for name in ('request.json', 'response.json', 'timing.json')]]
    audit = {'status': 'ok', 'plan_sha256': baseline['plan_sha256'], 'artifact_hashes': {'runs': {
        directory.name + '/' + name: episode.digest(directory / name) for name in names}}}
    protocol._baseline_origin(directory, 3, baseline, audit)
    path = directory / 'calls/001/response.json'
    value = read(path)
    value['model'] = 'changed-original'
    write(path, value)
    with pytest.raises(ValueError, match='original baseline artifact'):
        protocol._baseline_origin(directory, 3, baseline, audit)


@pytest.mark.parametrize('mutation', ['config', 'usage', 'code', 'api', 'messages', 'observation'])
def test_bare_prefix_rejects_inconsistent_history(bare, mutation):
    directory, actions, baseline = bare
    if mutation == 'config':
        config = read(directory / 'config.json')
        config['seed'] += 1
        write(directory / 'config.json', config)
    elif mutation == 'usage':
        response = read(directory / 'calls/001/response.json')
        response['usage'] = None
        write(directory / 'calls/001/response.json', response)
    elif mutation in ('code', 'api', 'observation'):
        if mutation == 'code':
            actions[0]['arguments']['code'] = 'print(apis.spotify.show_song_privates(song_id=1))'
        elif mutation == 'api':
            actions[0]['native_api_calls'][0]['data']['api_name'] = 'changed'
        else:
            actions[0]['observation'] = 'Changed documentation.'
        write_actions = directory / 'actions.jsonl'
        write_actions.write_text('\n'.join(json.dumps(a) for a in actions) + '\n', encoding='utf-8')
    else:
        value = read(directory / 'calls/003/request.json')
        value['messages'][-1]['content'] += 'changed'
        write(directory / 'calls/003/request.json', value)
    with pytest.raises(ValueError):
        protocol.create_bare_prefix(directory, 3, baseline)


def test_remaining_debits_historical_usage_and_only_replaces_wall(bare):
    directory, _, baseline = bare
    capsule = protocol.create_bare_prefix(directory, 3, baseline)
    limits = {**capsule['source_limits'], 'wall_seconds': 90}
    assert protocol.remaining(capsule, limits) == {
        'model_calls': 8, 'steps': 8, 'api_calls': 17, 'total_tokens': 99970, 'wall_seconds': 90}
    with pytest.raises(ValueError, match='non-wall'):
        protocol.remaining(capsule, {**limits, 'max_api_calls': 21})
    with pytest.raises(ValueError):
        protocol.remaining(capsule, {**limits, 'wall_seconds': 0})


@pytest.mark.parametrize('task,role,exception', [
    ('692c77d_2', 'same_scenario_development', False),
    ('692c77d_1', 'same_scenario_development', True),
    ('229360a_3', 'same_scenario_development', True),
    ('aa8502b_2', 'negative_transfer_regression', True),
])
def test_source_overlap_exception_cannot_expand(task, role, exception):
    with pytest.raises(ValueError, match='specific same-scenario'):
        protocol._overlap(task, ['229360a_2', '692c77d_1'], role, exception)


@pytest.mark.parametrize('arm', protocol.ARMS)
def test_one_shot_delivery_binds_actual_request_and_preserves_native_history(arm):
    events = []
    brief = '' if arm == 'NO_MEMORY' else '\n\nOptional advice.\nUse current evidence.\n'
    memory = protocol.OneShotBrief(arm, brief, 'a' * 64, 'fixture_1', events.append)
    messages = [{'role': 'system', 'content': 'native'}, {'role': 'user', 'content': 'current'}]
    original = deepcopy(messages)
    abandoned = memory.prepare(messages, remaining_actions=2)
    prepared = memory.prepare(messages, remaining_actions=2)
    assert events == [] and memory.summary()['opportunities'] == 0
    assert messages == original
    request = {'model': 'fixture', 'input': prepared['messages']}
    memory.submit(prepared, model_call_index=1, request=request)
    assert len(events) == 1 and events[0]['request_sha256'] == fingerprint(request)
    assert events[0]['original_messages_sha256'] == fingerprint(original)
    assert events[0]['brief'] == brief and events[0]['opportunity'] is True
    assert memory.summary()['delivered_calls'] == int(bool(brief))
    assert memory.summary()['opportunities'] == 1
    for stale in (prepared, abandoned):
        with pytest.raises(ValueError, match='fresh'):
            memory.submit(stale, model_call_index=2, request=request)
    next_prepared = memory.prepare(messages, remaining_actions=1)
    assert next_prepared['messages'] == original and next_prepared['brief'] == ''
    memory.submit(next_prepared, model_call_index=2, request={'messages': next_prepared['messages']})
    assert memory.summary()['opportunities'] == 1
    assert memory.summary()['delivered_calls'] == int(bool(brief))
    assert messages == original


@pytest.mark.parametrize('mutation', ['prepared', 'request', 'zero_budget'])
def test_advice_rejects_tampering_before_recording_delivery(mutation):
    events = []
    memory = protocol.OneShotBrief('DOC_STRATEGY', ' advice', 'a' * 64, 'fixture_1', events.append)
    messages = [{'role': 'user', 'content': 'current'}]
    if mutation == 'zero_budget':
        with pytest.raises(ValueError):
            memory.prepare(messages, remaining_actions=0)
    else:
        prepared = memory.prepare(messages, remaining_actions=1)
        request = {'messages': deepcopy(prepared['messages'])}
        if mutation == 'prepared':
            prepared['messages'][0]['content'] += 'changed'
        else:
            request['messages'][0]['content'] += 'changed'
        with pytest.raises(ValueError):
            memory.submit(prepared, model_call_index=1, request=request)
    assert events == [] and memory.summary()['opportunities'] == 0


def test_effective_data_directory_must_resolve_to_manifest_tree(tmp_path):
    old, changed = [tmp_path / name for name in ('old', 'changed')]
    identities = {'data': [{'name': 'data/tasks/fixture_1/dbs/spotify.jsonl',
                           'path': str(old / 'data/tasks/fixture_1/dbs/spotify.jsonl')}],
                  'code': [], 'interpreter': {'path': '/python'}}
    protocol._data_binding({'root': str(old), 'source': '/source', 'python': '/python'}, identities)
    with pytest.raises(ValueError, match='effective runtime data'):
        protocol._data_binding({'root': str(changed), 'source': '/source', 'python': '/python'}, identities)


def test_same_body_has_only_distinct_visible_wrapper_information():
    body = 'Read current observations and verify the requested result.'
    content = {'schema': protocol.TEXT_SCHEMA, 'body': body, 'generic': body,
        'wrappers': {arm: 'Optional advice. Source: ' + arm for arm in protocol.ARMS[1:]},
        'claims': [{'claim_id': 'scope', 'sentence': body, 'basis': 'derived_condition',
                    'evidence': [{'path': '/public/source.json', 'pointer': '/scope', 'value': body}]}]}
    rendered = protocol._content(content)
    assert rendered['NO_MEMORY'] == ''
    for arm in ('DOC_STRATEGY', 'SOURCE_EXPERIENCE'):
        assert rendered[arm] == '\n\n' + content['wrappers'][arm] + '\n' + body + '\n'
    changed = deepcopy(content)
    changed['claims'][0]['sentence'] += ' Extra information.'
    with pytest.raises(ValueError, match='exactly cover'):
        protocol._content(changed)


def test_json_pointer_preserves_structured_values_and_escaped_keys():
    document = {'a/b': [{'~name': {'value': False, 'count': 0}}]}
    assert protocol._pointer(document, '/a~1b/0/~0name') == {'value': False, 'count': 0}
    with pytest.raises(ValueError):
        protocol._pointer(document, '/a~1b/00')


@pytest.fixture
def plan_fixture(bare):
    directory, _, baseline = bare
    capsule = protocol.create_bare_prefix(directory, 3, baseline)
    body = 'Read current observations and verify the requested result.'
    content = {'schema': protocol.TEXT_SCHEMA, 'body': body, 'generic': body,
        'wrappers': {arm: 'Optional advice. Source: ' + arm for arm in protocol.ARMS[1:]},
        'claims': [{'claim_id': 'scope', 'sentence': body, 'basis': 'derived_condition',
                    'evidence': [{'path': '/source/content.json', 'pointer': '/scope', 'value': body}]}]}
    targets = []
    for task_id, role, exception in [('692c77d_2', 'same_scenario_development', True),
                                    ('aa8502b_2', 'negative_transfer_regression', False)]:
        current = deepcopy(capsule)
        current.update(task_id=task_id)
        current['public_task'].update(task_id=task_id, task_group_id=task_id.rsplit('_', 1)[0])
        current['prefix_sha256'] = fingerprint({k: v for k, v in current.items() if k != 'prefix_sha256'})
        targets.append({'task_id': task_id, 'seed': current['seed'], 'role': role,
            'source_overlap': protocol._overlap(task_id, ['229360a_2', '692c77d_1'], role, exception),
            'prefix': current, 'source_dir': '/baseline/runs/' + task_id})
    inputs = {k: '/source/' + k + '.json' for k in protocol._INPUT_FIELDS}
    code = [{'name': 'egab/scripts/' + name, 'path': str(Path(protocol.__file__).with_name(name)), 'sha256': 'a' * 64}
            for name in ('appworld_content_protocol.py', 'appworld_content_probe.py', 'appworld_prefix.py')]
    plan = {'schema': protocol.SCHEMA, 'scope': protocol.SCOPE, 'policies': deepcopy(protocol.POLICIES),
        'arms': list(protocol.ARMS), 'environment': deepcopy(read(directory / 'config.json')['environment']),
        'limits': deepcopy(capsule['source_limits']), 'replay_wall_seconds': 120,
        'source_tasks': ['229360a_2', '692c77d_1'], 'source_plan_sha256': 'a' * 64,
        'baseline_plan_sha256': baseline['plan_sha256'], 'prefix_source_kind': 'bare_baseline_config_without_memory',
        'targets': targets, 'content': content, 'rendered': protocol._content(content),
        'schedule': protocol._schedule(targets), 'guard_helper_path': '/source/guard.py', 'inputs': inputs}
    data_path = Path(plan['environment']['root']) / 'data/version.txt'
    plan['identities'] = {'code': code,
        'data': [{'name': 'data/version.txt', 'path': str(data_path), 'sha256': 'a' * 64}],
        'provenance': [{'name': str(i), 'path': path, 'sha256': 'a' * 64}
                       for i, path in enumerate([*inputs.values(), '/source/content.json', '/source/guard.py'])],
        'dependencies': {}, 'interpreter': {'path': '/python', 'resolved_path': '/python', 'sha256': 'a' * 64}}
    return sealed(plan)


@pytest.mark.parametrize('mutation', ['none', 'rendering', 'missing_negative', 'overlap',
                                     'namespace', 'tokens', 'messages', 'fingerprint'])
def test_plan_contract_rejects_changed_content_schedule_or_prefix(plan_fixture, mutation):
    plan = deepcopy(plan_fixture)
    if mutation == 'none':
        protocol.validate_plan(plan, check_files=False)
        return
    if mutation == 'rendering':
        plan['rendered']['SOURCE_EXPERIENCE'] += 'Extra source knowledge.'
    elif mutation == 'missing_negative':
        plan['schedule'] = [row for row in plan['schedule'] if row['task_index'] == 0]
    elif mutation == 'overlap':
        plan['targets'][1]['source_overlap']['exception'] = True
    else:
        capsule = plan['targets'][0]['prefix']
        if mutation == 'namespace':
            capsule['namespace_names'].append('future_token')
        elif mutation == 'tokens':
            capsule['consumed']['usage']['total_tokens'] += 1
        elif mutation == 'messages':
            capsule['next_messages'][-1]['content'] += 'Changed docs.'
        else:
            plan['plan_sha256'] = 'f' * 64
        capsule['prefix_sha256'] = fingerprint({k: v for k, v in capsule.items() if k != 'prefix_sha256'})
    if mutation != 'fingerprint':
        sealed(plan)
    with pytest.raises(ValueError):
        protocol.validate_plan(plan, check_files=False)


def test_schedule_keeps_native_runtime_paths_clear_of_reserved_memory_substring(plan_fixture):
    entries = protocol._schedule(plan_fixture['targets'])
    assert len(entries) == 8
    assert {row['arm'] for row in entries} == set(protocol.ARMS)
    assert all('memory' not in row['episode_id'] for row in entries)


def test_evidence_outside_original_whitelist_is_rejected_before_open(tmp_path, monkeypatch):
    source_root = tmp_path / 'source'
    source_root.mkdir()
    source = sealed({'contract': {'source_tasks': ['229360a_2', '692c77d_1']}, 'provenance': []})
    audit = {'status': 'ok', 'plan_sha256': source['plan_sha256'], 'records': []}
    baseline = sealed({'source_tasks': source['contract']['source_tasks']})
    write(source_root / 'plan.json', source)
    write(source_root / 'audit.json', audit)
    write(tmp_path / 'baseline.json', baseline)
    body = 'Read current observations and verify the requested result.'
    forbidden = source_root / 'private/ground_truth.json'
    content = {'schema': protocol.TEXT_SCHEMA, 'body': body, 'generic': body,
        'wrappers': {arm: 'Source: ' + arm for arm in protocol.ARMS[1:]},
        'claims': [{'claim_id': 'bad-path', 'sentence': body, 'basis': 'observed_source',
                    'evidence': [{'path': str(forbidden), 'pointer': '/private', 'value': 'never read'}]}]}
    write(tmp_path / 'content.json', content)
    spec = {k: {} for k in protocol._SPEC_FIELDS}
    spec.update(schema=protocol.SPEC_SCHEMA, before_call=3,
        baseline_plan_path=str(tmp_path / 'baseline.json'), baseline_audit_path=str(source_root / 'audit.json'),
        source_plan_path=str(source_root / 'plan.json'), source_audit_path=str(source_root / 'audit.json'),
        content_path=str(tmp_path / 'content.json'))
    write(tmp_path / 'spec.json', spec)
    original_open = Path.open

    def guarded_open(path, *args, **kwargs):
        assert path != forbidden, 'opened invalid evidence before checking its origin'
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded_open)
    with pytest.raises(ValueError, match='whitelist'):
        protocol.freeze(tmp_path / 'spec.json', tmp_path / 'out')
