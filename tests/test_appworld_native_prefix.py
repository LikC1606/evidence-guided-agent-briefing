"""Optional offline native checks of a shared, verified intermediate prefix."""

from copy import deepcopy
import hashlib
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_memory as memory
from scripts import appworld_study as study
from scripts.operation_memory import ADVISORY, fingerprint, render_item
from test_appworld_native_study import (
    GUARD_SOURCE, ITEM_ID, REQUIRED_DOCS, TASK_ID, _diagnostics, _read_jsonl,
    _responses, readiness_root,
)


def _prefix_responses():
    responses = _responses()
    responses[0] = responses[0].replace(
        '```python\n', "```python\nprefix_marker = ['public', 123]\n", 1)
    return responses


@pytest.fixture
def native_prefix_case(readiness_root, tmp_path, monkeypatch):
    from scripts import appworld_prefix as prefix

    bank = episode.read(readiness_root / 'operation-bank.json')
    item = next(item for item in bank['items'] if item['item_id'] == ITEM_ID)
    instruction = episode.read(
        readiness_root / 'runtime/data/tasks' / TASK_ID / 'specs.json')['instruction']
    task = {'task_id': TASK_ID, 'task_group_id': TASK_ID.rsplit('_', 1)[0],
            'instruction': instruction, 'split': 'development',
            'intent': {'value': True, 'quote': 'my Spotify playlists'}}
    plan_sha256 = fingerprint({'fixture': 'native-prefix', 'task': task,
                               'bank_sha256': bank['bank_sha256']})
    guard = tmp_path / 'offline'
    guard.mkdir()
    guard_source = GUARD_SOURCE.replace(
        "'/scripts/operation_memory.py', '/scripts/fire_memory_conditions.py')",
        "'/scripts/operation_memory.py', '/scripts/fire_memory_conditions.py', "
        "'/scripts/appworld_prefix.py')")
    (guard / 'sitecustomize.py').write_text(guard_source, encoding='utf-8')
    pythonpath = os.environ.get('PYTHONPATH')
    monkeypatch.setenv('PYTHONPATH', str(guard) + (os.pathsep + pythonpath if pythonpath else ''))
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    network_log, private_log, import_log = (tmp_path / name for name in (
        'network-attempts.log', 'private-read-attempts.log', 'imports.jsonl'))
    monkeypatch.setenv('EGAB_NATIVE_TEST_NETWORK_LOG', str(network_log))
    monkeypatch.setenv('EGAB_NATIVE_TEST_PRIVATE_LOG', str(private_log))
    monkeypatch.setenv('EGAB_NATIVE_TEST_IMPORT_LOG', str(import_log))

    def config_for(arm, *, capsule=None, expected_state=None, probe_only=False):
        case = tmp_path / uuid4().hex
        runtime, cache = case / 'runtime', case / 'cache'
        runtime.mkdir(parents=True)
        cache.mkdir()
        (runtime / 'data').symlink_to(readiness_root / 'runtime/data', target_is_directory=True)
        config = {
            'schema': episode.SCHEMA, 'task_id': TASK_ID,
            'experiment_name': 'pytest-prefix-' + uuid4().hex, 'seed': 123,
            'environment': {'source': str(readiness_root / 'source'), 'root': str(runtime),
                            'cache': str(cache), 'python': str(readiness_root / '.venv/bin/python')},
            'model': {'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
                      'max_output_tokens': 256, 'timeout_seconds': 10,
                      'responses': _prefix_responses() if capsule is None else _prefix_responses()[1:]},
            'limits': {'max_steps': 3, 'max_model_calls': 3, 'max_api_calls': 10,
                       'max_api_calls_per_step': 10, 'max_total_tokens': 200000,
                       'wall_seconds': 120, 'execute_timeout_seconds': 20},
            'memory': {'arm': arm, 'bank': deepcopy(bank), 'item_id': ITEM_ID,
                       'max_chars': 20000, 'plan_sha256': plan_sha256, 'task': deepcopy(task)},
        }
        if capsule is not None:
            config['prefix'] = {'capsule': deepcopy(capsule), 'replay_wall_seconds': 120,
                                'expected_state_sha256': expected_state, 'probe_only': probe_only}
        return config, case

    def run(arm, *, capsule=None, expected_state=None, probe_only=False):
        config, case = config_for(arm, capsule=capsule, expected_state=expected_state,
                                 probe_only=probe_only)
        monkeypatch.setenv('IPYTHONDIR', str(case / 'ipython'))
        out = case / 'episode'
        result = episode.run(config, out)
        diagnostics = _diagnostics(out)
        assert not network_log.exists(), diagnostics
        assert not private_log.exists(), diagnostics
        assert result['actor'] is not None, f'{result}\n{diagnostics}'
        assert result['actor']['world_closed'] is True, f'{result}\n{diagnostics}'
        assert result['actor']['ground_truth_loaded_in_actor'] is False
        assert result['actor']['model_mode'] == 'scripted'
        assert result['actor']['benchmark_model_calls'] == 0
        assert result['actor']['usage_is_synthetic'] is True
        assert episode.read(out / 'actor-claim.json')['pid'] != os.getpid()
        implementation = episode.read(out / 'implementation.json')
        for name, sha256 in implementation['adapter_dependencies'].items():
            assert hashlib.sha256((out / name).read_bytes()).hexdigest() == sha256
        if capsule is not None:
            dependency = 'code/scripts/appworld_prefix.py'
            assert dependency in implementation['adapter_dependencies']
            imports = _read_jsonl(import_log)
            assert str(out / dependency) in {
                event['path'] for event in imports if event['phase'] == 'actor'}
        actions = _read_jsonl(out / 'actions.jsonl') if (out / 'actions.jsonl').exists() else []
        events = _read_jsonl(out / 'memory-events.jsonl')
        return SimpleNamespace(config=config, out=out, result=result, actions=actions,
                               events=events, diagnostics=diagnostics)

    source = run('NO_MEMORY')
    assert source.result['status'] == 'scored', source.diagnostics
    capsule = prefix.create_prefix(source.out, before_call=2)
    probe = run('NO_MEMORY', capsule=capsule, probe_only=True)
    assert probe.result['status'] == 'prefix_ready', f'{probe.result}\n{probe.diagnostics}'
    assert probe.result['processes'] == {'actor': 0}
    assert not (probe.out / 'calls').exists()
    assert not (probe.out / 'score.json').exists()
    assert probe.result['native_score'] is None and probe.result['task_success'] is None
    probe_actor = probe.result['actor']
    assert probe_actor['generate_attempts'] == 0
    assert probe_actor['execute_attempts'] == 1
    assert probe_actor['native_api_calls'] == len(REQUIRED_DOCS)
    assert probe_actor['usage_complete'] is True
    assert probe_actor['usage'] == {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
    assert not any(event['kind'] in ('selected', 'fallback', 'delegate_input')
                   for event in probe.events)
    boundary = episode.read(probe.out / 'prefix-boundary.json')
    assert boundary['prefix_sha256'] == capsule['prefix_sha256']
    assert boundary['messages_sha256'] == fingerprint(capsule['next_messages'])
    assert boundary['state_sha256'] == fingerprint(boundary['state'])
    assert boundary['consumed'] == capsule['consumed']
    assert boundary['consumed']['steps'] == boundary['consumed']['model_calls'] == 1
    assert boundary['consumed']['native_api_calls'] == 3
    assert boundary['consumed']['usage']['total_tokens'] == 2
    assert boundary['remaining_budget'] == {
        'max_steps': 2, 'max_model_calls': 2, 'max_api_calls': 7,
        'max_total_tokens': 199998, 'wall_seconds': 120}
    assert boundary['state']['observations'] == {memory.INTENT: True, memory.CONTRACT: True}
    assert boundary['state']['checkpoint_files']
    assert boundary['state']['namespace'] == {'prefix_marker': ['public', 123]}
    assert len(boundary['state']['python_rng_sha256']) == 64
    return SimpleNamespace(run=run, config_for=config_for, capsule=capsule, probe=probe,
                           boundary=boundary, source=source, item=item)


def test_native_five_arms_continue_from_one_verified_prefix_without_replay_costs(native_prefix_case):
    case = native_prefix_case
    for arm in memory.ARMS:
        run = case.run(arm, capsule=case.capsule,
                       expected_state=case.boundary['state_sha256'])
        result, actor = run.result, run.result['actor']
        assert result['status'] == 'scored', f'{result}\n{run.diagnostics}'
        assert result['processes'] == {'actor': 0, 'score': 0}
        assert actor['status'] == 'step_limit'
        assert actor['error_type'] is None
        assert actor['prefix']['verified'] is True
        assert actor['prefix']['replayed_calls'] == 1
        boundary = episode.read(run.out / 'prefix-boundary.json')
        assert actor['prefix']['boundary'] == boundary
        for key in ('prefix_sha256', 'messages_sha256', 'state', 'state_sha256',
                    'consumed', 'remaining_budget'):
            assert boundary[key] == case.boundary[key], (arm, key)
        assert actor['generate_attempts'] == 2
        assert actor['execute_attempts'] == 3
        assert actor['native_api_calls'] == 3
        assert actor['usage_complete'] is True
        assert actor['usage'] == {'input_tokens': 2, 'output_tokens': 2, 'total_tokens': 4}
        assert sorted(path.name for path in (run.out / 'calls').iterdir()) == ['001', '002']
        assert sorted(path.name for path in (run.out / 'replay/calls').iterdir()) == ['001']
        assert episode.read(run.out / 'replay/calls/001/request.json') == episode.read(
            case.source.out / 'calls/001/request.json')
        assert episode.read(run.out / 'replay/calls/001/response.json') == episode.read(
            case.source.out / 'calls/001/response.json')
        requests = [episode.read(run.out / 'calls' / f'{index:03d}/request.json')
                    for index in (1, 2)]
        native_calls = _read_jsonl(episode.native_task_path(run.config) / 'logs/lm_calls.jsonl')
        assert len(native_calls) == 3
        assert native_calls[1]['input']['messages'] == case.capsule['next_messages']
        assert [len(action['native_api_calls']) for action in run.actions] == [3, 0, 0]
        assert all(action['status'] == 'completed' for action in run.actions)
        assert [action['arguments']['code'] for action in run.actions] == [
            response.removeprefix('```python\n').removesuffix('\n```')
            for response in _prefix_responses()]
        preparations = [event for event in run.events if event['kind'] in ('selected', 'fallback')]
        submitted = [event for event in run.events if event['kind'] == 'delegate_input']
        docs = [event for event in run.events if event['kind'] == 'api_doc_observed']
        assert len(docs) == 3
        assert [event['document']['api_call_index'] for event in docs] == [1, 2, 3]
        assert len(preparations) == len(submitted) == 2
        assert [event['model_call_index'] for event in submitted] == [1, 2]
        assert [event['opportunity_available'] for event in submitted] == [True, False]
        brief = (ADVISORY + render_item(case.item, memory.FORMATS[arm])
                 if arm in memory.FORMATS else memory.REMINDER if arm == 'STRONG_REMINDER' else '')
        assert [event['brief'] for event in submitted] == [brief, '']
        expected_messages = deepcopy(case.capsule['next_messages'])
        user_index = max(i for i, message in enumerate(expected_messages) if message['role'] == 'user')
        expected_messages[user_index]['content'] += brief
        assert requests[0]['messages'] == expected_messages
        assert requests[1]['messages'] == native_calls[2]['input']['messages']
        for preparation, event, request in zip(preparations, submitted, requests):
            assert event['request_sha256'] == fingerprint(request)
            assert event['messages_sha256'] == fingerprint(request['messages'])
            assert preparation['messages_sha256'] == event['messages_sha256']
        if brief:
            assert all(brief not in message['content']
                       for native_call in native_calls for message in native_call['input']['messages'])
        summary = actor['memory']
        assert summary['opportunity_used'] is True
        assert summary['opportunity_call_index'] == 1
        assert summary['submitted_calls'] == 2
        assert summary['delivered_calls'] == (0 if arm == 'NO_MEMORY' else 1)
        assert summary['exposure_call_index'] == (None if arm == 'NO_MEMORY' else 1)
        assert summary['observations'] == {memory.INTENT: True, memory.CONTRACT: True}
        assert result['native_score']['actor_was_closed'] is True


def test_native_prefix_mismatch_stops_before_any_continuation_request(native_prefix_case):
    case = native_prefix_case
    altered = deepcopy(case.capsule)
    altered['next_messages'][-1]['content'] += '\nUnexpected prefix message.'
    altered.pop('prefix_sha256')
    altered['prefix_sha256'] = fingerprint(altered)
    invalid_config, invalid_directory = case.config_for(
        'RULE', capsule=altered, expected_state=case.boundary['state_sha256'])
    with pytest.raises(ValueError, match='boundary messages'):
        episode.run(invalid_config, invalid_directory / 'episode')
    assert not (invalid_directory / 'episode').exists()
    altered['steps'][0]['action']['observation'] += '\nUnexpected prefix observation.'
    altered['next_messages'][-1]['content'] = (
        'Output:\n```\n' + altered['steps'][0]['action']['observation'] + '```\n\n')
    altered.pop('prefix_sha256')
    altered['prefix_sha256'] = fingerprint(altered)
    for capsule, state_hash in ((altered, case.boundary['state_sha256']),
                                (case.capsule, '0' * 64)):
        run = case.run('RULE', capsule=capsule, expected_state=state_hash)
        result, actor = run.result, run.result['actor']
        assert result['status'] == 'incomplete', f'{result}\n{run.diagnostics}'
        assert actor['status'] == 'actor_failure'
        assert actor['error_type'] == 'ValueError'
        assert actor['generate_attempts'] == 0
        assert actor['execute_attempts'] == 1
        assert actor['native_api_calls'] == 3
        assert actor['usage'] == {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
        assert not (run.out / 'calls').exists()
        assert actor['memory']['submitted_calls'] == actor['memory']['delivered_calls'] == 0
        assert actor['memory']['opportunity_used'] is False
        assert not any(event['kind'] in ('selected', 'fallback', 'delegate_input')
                       for event in run.events)


def test_native_prefix_study_freezes_shared_state_and_recomputes_only_continuation_costs(
        native_prefix_case, readiness_root, tmp_path, monkeypatch):
    case = native_prefix_case
    episode_config, directory = case.config_for('NO_MEMORY', capsule=case.capsule,
                                               expected_state=case.boundary['state_sha256'])
    capsule_path = directory / 'capsule.json'
    episode.write(capsule_path, case.capsule)
    boundary_path = case.probe.out / 'prefix-boundary.json'
    tasks = {'schema': study.TASKS_SCHEMA, 'tasks': [{
        **deepcopy(episode_config['memory']['task']), 'item_id': ITEM_ID}]}
    config = {
        'schema': study.CONFIG_SCHEMA,
        **{key: deepcopy(episode_config[key]) for key in ('environment', 'model', 'limits')},
        'seeds': [123], 'max_memory_chars': 20000,
        'provenance_paths': [str(readiness_root / name) for name in (
            'downloads.json', 'native-patch-provenance.json', 'requirements-frozen.txt')],
        'prefixes': [{'task_id': TASK_ID, 'seed': 123, 'path': str(capsule_path),
                      'boundary_path': str(boundary_path)}],
        'replay_wall_seconds': 120,
    }
    original_path_open = Path.open

    def public_path_open(path, *args, **kwargs):
        assert not {'ground_truth', 'compiled_solutions'} & set(path.parts), str(path)
        return original_path_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', public_path_open)
    plan = study.freeze(episode_config['memory']['bank'], readiness_root / 'sources', tasks, config)
    assert plan['prefixes'] == [{'capsule': case.capsule, 'boundary': case.boundary}]
    assert study.audit(plan)['status'] == 'ok'
    assert len(plan['schedule']) == len(memory.ARMS)
    out = tmp_path / 'study'
    report = study.run(plan, out)
    diagnostics = '\n'.join(_diagnostics(out / 'episodes' / entry['episode_id'])
                            for entry in plan['schedule'])
    assert not (tmp_path / 'network-attempts.log').exists(), diagnostics
    assert not (tmp_path / 'private-read-attempts.log').exists(), diagnostics
    assert report['status'] == 'ok', f'{report}\n{diagnostics}'
    assert report == study.analyze(out)
    assert report['scope'] == plan['scope']
    assert report['experience_effect'] == 'unmeasured_scripted'
    assert report['expected_episodes'] == report['recorded_episodes'] == 5
    assert report['missing_episodes'] == report['unsealed_incomplete_episodes'] == []
    for arm in memory.ARMS:
        summary = report['arms'][arm]
        assert summary['episodes'] == summary['measured_episodes'] == 1
        assert summary['model_calls'] == summary['failed_model_calls'] == 0
        assert summary['generate_attempts'] == 2
        assert summary['native_api_calls'] == summary['known_partial_native_api_calls'] == 0
        assert summary['total_tokens'] == summary['known_partial_total_tokens'] == 4
        assert summary['opportunities'] == 1
        assert summary['delivered_calls'] == (0 if arm == 'NO_MEMORY' else 1)
    for row in report['episodes']:
        assert row['environment_identity_verified'] is True
        assert row['status'] == 'step_limit'
        assert row['prefix']['verified'] is True
        assert row['prefix']['prefix_sha256'] == case.capsule['prefix_sha256']
        assert row['prefix']['state_sha256'] == case.boundary['state_sha256']
        costs = row['costs']
        assert costs['native_api_calls'] == 0
        assert costs['logical_native_api_calls'] == costs['reconstruction_native_api_calls'] == 3
        assert costs['historical_prefix_usage'] == {
            'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2}
        assert costs['total_tokens'] == 4 and costs['logical_total_tokens'] == 6
        assert costs['actor_seconds'] == row['prefix']['continuation_seconds']
        assert costs['total_actor_seconds_including_reconstruction'] >= costs['actor_seconds']
    assert study.audit(plan)['status'] == 'ok'
    capsule_path.unlink()
    boundary_path.unlink()
    assert report == study.analyze(out)
