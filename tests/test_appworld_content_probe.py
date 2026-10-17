"""Offline content preflight contracts; no AppWorld or provider is imported."""
from copy import deepcopy
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
from types import SimpleNamespace

import pytest

from scripts import appworld_content_probe as probe
from scripts import appworld_content_protocol as protocol
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def write_lines(path, values):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(value) + '\n' for value in values), encoding='utf-8')


def request(model, messages, used_tokens=0):
    output = min(model['max_output_tokens'], 4000 - used_tokens - episode.input_bound(messages))
    if model.get('wire_api') == 'responses':
        return {'model': model['name'], 'input': deepcopy(messages),
                'reasoning': {'effort': model['reasoning_effort']},
                'max_output_tokens': output, 'stream': True, 'store': False}
    return {'model': model['name'], 'messages': deepcopy(messages),
            'temperature': model['temperature'], 'max_tokens': output}


def capsule(task_id='692c77d_2', wire='chat_completions'):
    model = {'mode': 'live', 'name': 'fixture', 'base_url': 'http://offline.invalid/v1',
             'api_key_env': 'FIXTURE_CONTENT_KEY', 'proxy_env': None, 'temperature': 0,
             'max_output_tokens': 2000, 'timeout_seconds': 10, 'wire_api': wire}
    if wire == 'responses':
        model['reasoning_effort'] = 'high'
    messages = [{'role': 'system', 'content': 'Public native prompt.'},
                {'role': 'user', 'content': 'Inspect my playlist library.'}]
    codes = ['print(apis.api_docs.show_api_doc(app_name="spotify", api_name="login"))',
             'for app_name, api_name in [("spotify", "show_playlist_library"), '
             '("spotify", "show_song")]:\n'
             '    print(apis.api_docs.show_api_doc(app_name=app_name, api_name=api_name))']
    calls = [[{'app_name': 'spotify', 'api_name': 'login'}],
             [{'app_name': 'spotify', 'api_name': 'show_playlist_library'},
              {'app_name': 'spotify', 'api_name': 'show_song'}]]
    steps = []
    for index, (code, arguments) in enumerate(zip(codes, calls)):
        content = '```python\n' + code + '\n```'
        response = {'model': model['name'], 'usage': {
            'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15},
            'choices': [{'message': {'role': 'assistant', 'content': content},
                         'finish_reason': 'stop'}]}
        if wire == 'responses':
            response = {'model': model['name'], 'status': 'completed',
                'output': [{'type': 'message', 'content': [
                    {'type': 'output_text', 'text': content}]}],
                'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
        action = {'kind': 'tool_result', 'visibility': 'host_visible', 'tool': 'execute',
            'arguments': {'code': code}, 'observation': f'Public documentation {index + 1}.',
            'status': 'completed', 'error_type': None, 'native_api_calls': [
                {'method': 'get', 'url': '/api_docs/api_doc', 'data': data}
                for data in arguments]}
        steps.append({'request': request(model, messages, 15 * index), 'raw_response': response,
            'action': action, 'timing': {'seconds': 0.1, 'clock': 'clock_gettime(CLOCK_MONOTONIC)'},
            'action_seconds': 0.2})
        messages.extend([{'role': 'assistant', 'content': content + '\n\n'},
                         {'role': 'user', 'content': 'Output:\n```\n'
                          + action['observation'] + '```\n\n'}])
    value = {'schema': prefix.SCHEMA, 'task_id': task_id, 'seed': 123,
        'public_task': {'task_id': task_id, 'task_group_id': task_id.rsplit('_', 1)[0],
            'dataset': 'train', 'instruction': 'Inspect my playlist library.',
            'supervisor': {'first_name': 'Fixture'}},
        'source_arm': 'NO_MEMORY', 'source_plan_sha256': 'a' * 64,
        'source_implementation': {'adapter_sha256': 'a' * 64, 'adapter_snapshot': 'adapter.py',
            'adapter_dependencies': {}, 'environment_id': prefix.ENVIRONMENT_ID,
            'native_files': {name: 'b' * 64 for name in prefix.NATIVE_FILES}},
        'source_model': model, 'source_limits': {'max_steps': 10, 'max_model_calls': 10,
            'max_api_calls': 20, 'max_api_calls_per_step': 10, 'max_total_tokens': 4000,
            'wall_seconds': 60, 'execute_timeout_seconds': 10},
        'steps': steps, 'next_messages': messages,
        'consumed': {'model_calls': 2, 'steps': 2, 'native_api_calls': 3,
            'usage': {'input_tokens': 20, 'output_tokens': 10, 'total_tokens': 30}},
        'namespace_names': ['api_name', 'app_name']}
    value['prefix_sha256'] = fingerprint(value)
    prefix.validate_prefix(value)
    return value


def plan_fixture(tmp_path, wire='chat_completions'):
    targets = [{'task_id': task_id, 'seed': 123, 'prefix': capsule(task_id, wire),
                'source_dir': str(tmp_path / 'source-runs' / task_id)}
               for task_id in ('692c77d_2', 'aa8502b_2')]
    schedule = [{'episode_id': f'{index}-{arm}', 'task_index': index, 'arm': arm,
                 'replicate_id': 0, 'seed': 123}
                for index in range(2) for arm in probe.ARMS]
    root = tmp_path / 'original-runtime'
    (root / 'data').mkdir(parents=True)
    own = Path(probe.__file__).resolve()
    return {'plan_sha256': 'c' * 64, 'targets': targets, 'schedule': schedule,
        'rendered': {'NO_MEMORY': '',
            'GENERIC_REMINDER': '\n\nOptional reminder.\nRead current observations.\n',
            'DOC_STRATEGY': '\n\nOptional advice. Source: docs.\nVerify the requested result.\n',
            'SOURCE_EXPERIENCE': '\n\nOptional advice. Source: experience.\nVerify the requested result.\n'},
        'limits': {**targets[0]['prefix']['source_limits'], 'wall_seconds': 90},
        'environment': {'source': str(tmp_path / 'native-source'), 'root': str(root),
                        'cache': str(tmp_path / 'original-cache'), 'python': sys.executable},
        'replay_wall_seconds': 120,
        'identities': {'code': [{'path': str(own), 'sha256': episode.digest(own)}],
            'interpreter': {'path': sys.executable, 'sha256': episode.digest(sys.executable)}}}


def captured_case(tmp_path, arm, wire='chat_completions'):
    """Build synthetic native artifacts around the real replay and transport."""
    plan = plan_fixture(tmp_path, wire)
    entry = next(row for row in plan['schedule'] if row['task_index'] == 0 and row['arm'] == arm)
    directory = tmp_path / 'case'
    directory.mkdir()
    config = probe._base_config(plan, entry, directory)
    (directory / 'runtime').mkdir()
    (directory / 'runtime/data').symlink_to(Path(plan['environment']['root']) / 'data',
                                          target_is_directory=True)
    capture = directory / 'capture'
    capture.mkdir()
    frozen = plan['targets'][0]['prefix']
    receipt = probe._BriefReceipts(protocol.OneShotBrief(
        arm, plan['rendered'][arm], plan['plan_sha256'], config['task_id'],
        lambda event: episode.append(capture / 'memory-events.jsonl', event)))
    transport = probe.CaptureTransport(config, capture, episode.clock())
    transport.prefix = prefix.PrefixReplay(frozen, directory)
    transport.memory = receipt
    transport.remaining_actions = lambda: 8
    boundaries = []
    transport.prefix_boundary = lambda messages: boundaries.append(deepcopy(messages))
    actions, native_calls = [], []
    messages = deepcopy(frozen['next_messages'])
    try:
        for index, step in enumerate(frozen['steps'], 1):
            response = transport(messages=deepcopy(step['request'].get(
                'messages', step['request'].get('input'))))
            response['cost'] = 0.0
            native_calls.append({'input': {'messages': deepcopy(step['request'].get(
                'messages', step['request'].get('input')))}, 'output': response})
            action = {**deepcopy(step['action']), 'event_id': f'execute-{index:03d}',
                      'model_call_index': transport.calls, 'elapsed_seconds': 0.2}
            transport.prefix.check_action(action)
            actions.append(action)
        with pytest.raises(probe.RequestCaptured):
            transport(messages=messages)
    finally:
        transport.close()
    assert boundaries == [frozen['next_messages']]
    write(directory / 'config.json', config)
    write(directory / 'native-messages.json', messages)
    write(directory / 'brief-receipts.json', receipt.receipts)
    write(directory / 'memory-summary.json', receipt.summary())
    write(directory / 'public-task.json', frozen['public_task'])
    write(directory / 'child-claim.json', {'pid': 12345, 'entry_id': entry['episode_id'],
                                         'plan_sha256': plan['plan_sha256']})
    write_lines(directory / 'guard.jsonl', [{'event': 'start', 'pid': 12345}])
    write(directory / 'plan-audits.json', {phase: {'status': 'ok', 'plan_sha256': plan['plan_sha256']}
                                         for phase in ('before', 'after')})
    write(directory / 'runtime-identity.json', {'status': 'verified', 'python': sys.executable,
        'python_sha256': plan['identities']['interpreter']['sha256'],
        'modules': {'fixture': plan['identities']['code'][0]}})
    write_lines(directory / 'actions.jsonl', actions)
    all_calls = [call for action in actions for call in action['native_api_calls']]
    native_logs = episode.native_task_path(config) / 'logs'
    write_lines(native_logs / 'api_calls.jsonl', all_calls)
    write_lines(native_logs / 'lm_calls.jsonl', native_calls)
    write(directory / 'replay/checkpoint/fixture.json', {'state': 'public fixture'})
    namespace = {}
    for step in frozen['steps']:
        prefix._docs_code(step['action']['arguments']['code'], namespace)
    state = {'checkpoint_files': probe._checkpoint_files(directory / 'replay/checkpoint'),
        'python_rng_sha256': 'd' * 64, 'namespace': namespace,
        'namespace_names': frozen['namespace_names'], 'native_interactions': 2,
        'api_calls_sha256': fingerprint(all_calls), 'messages_sha256': fingerprint(messages),
        'consumed': frozen['consumed'], 'remaining_budget': protocol.remaining(frozen, plan['limits']),
        'max_api_calls_per_step': 10, 'execute_timeout_seconds': 10}
    write(directory / 'prefix-boundary.json', {'schema': 'egab.appworld_content_boundary.v1',
        'task_id': config['task_id'], 'plan_sha256': plan['plan_sha256'],
        'prefix_sha256': frozen['prefix_sha256'], 'probe_only': True, 'reconstruction_seconds': 0.5,
        'state': state, 'state_sha256': fingerprint(state)})
    write(directory / 'summary.json', {'status': 'captured', 'pid': 12345, 'arm': arm,
        'task_id': config['task_id'], 'seed': 123, 'plan_sha256': plan['plan_sha256'],
        'prefix_sha256': frozen['prefix_sha256'], 'experiment_name': config['experiment_name'],
        'environment': config['environment'], 'ground_truth_loaded': False, 'world_closed': True,
        'guard_attempts': deepcopy(probe.ZERO_GUARDS), 'captured_requests': 1,
        'prepare_calls': 1, 'submit_calls': 1, 'provider_calls': 0, 'model_calls': 0,
        'new_execute_attempts': 0, 'scorer_calls': 0, 'provider_usage': deepcopy(probe.ZERO_USAGE),
        'replayed_execute_attempts': 2, 'replayed_model_calls': 2,
        'native_interactions': 2, 'native_api_calls': 3, 'memory': receipt.summary()})
    return plan, entry, directory, transport


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
@pytest.mark.parametrize('arm', probe.ARMS)
def test_real_transport_replays_then_captures_one_raw_request(tmp_path, monkeypatch, arm, wire):
    monkeypatch.delenv('FIXTURE_CONTENT_KEY', raising=False)
    plan, entry, directory, transport = captured_case(tmp_path, arm, wire)
    frozen = plan['targets'][0]['prefix']
    original = deepcopy(frozen['next_messages'])
    expected = deepcopy(original)
    expected[-1]['content'] += plan['rendered'][arm]
    folder = directory / 'capture/calls/001'
    raw = episode.read(folder / 'request.json')
    assert raw == request(frozen['source_model'], expected, used_tokens=30)
    cap = raw.get('max_tokens', raw.get('max_output_tokens'))
    assert 0 < cap < frozen['source_model']['max_output_tokens']
    assert cap + episode.input_bound(expected) + 30 == 4000
    assert episode.read(directory / 'native-messages.json') == frozen['next_messages'] == original
    assert {path.name for path in folder.iterdir()} == {'request.json', 'offline.json', 'timing.json'}
    offline = episode.read(folder / 'offline.json')
    assert offline['sent'] is False and offline['provider_calls'] == 0
    assert offline['provider_response_supplied'] is offline['response_simulated'] is False
    assert offline['provider_usage'] == probe.ZERO_USAGE
    assert transport.calls == 1 and transport.tokens == 0 and transport.usages == []
    assert transport.response_models == set() and transport.token_allowance_exceeded is False
    assert transport.responses_client is None and transport.prefix_verified is True
    assert transport.prefix.index == transport.prefix.action_index == 2
    verified = probe._verify_case(plan, entry, directory, pid=12345)
    assert verified['status'] == 'verified' and verified['native_api_calls'] == 3
    assert verified['historical_model_calls'] == 2
    assert verified['memory']['delivered_calls'] == int(arm != 'NO_MEMORY')
    assert verified['budget']['remaining_after_prefix'] == {
        'model_calls': 8, 'steps': 8, 'api_calls': 17, 'total_tokens': 3970, 'wall_seconds': 90}
    assert all(episode.digest(directory / path) == sha
               for path, sha in verified['raw_artifacts'].items())


@pytest.mark.parametrize('mutation,match', [
    ('history', 'persistent native messages'), ('duplicate_receipt', 'preparation/submission'),
    ('native_api_log', 'native API log'), ('provider_response', 'provider response/failure'),
    ('request_budget', 'first continuation request'), ('delivery_event', 'OneShotBrief receipt')])
def test_raw_verification_rejects_tampered_offline_evidence(tmp_path, mutation, match):
    plan, entry, directory, _ = captured_case(tmp_path, 'SOURCE_EXPERIENCE')
    if mutation == 'history':
        path = directory / 'native-messages.json'
        value = episode.read(path)
        value[-1]['content'] += plan['rendered']['SOURCE_EXPERIENCE']
        write(path, value)
    elif mutation == 'duplicate_receipt':
        path = directory / 'brief-receipts.json'
        value = episode.read(path)
        write(path, value + value[-1:])
    elif mutation == 'native_api_log':
        config = episode.read(directory / 'config.json')
        path = episode.native_task_path(config) / 'logs/api_calls.jsonl'
        value = probe._read_lines(path)
        write_lines(path, value + value[-1:])
    elif mutation == 'provider_response':
        write(directory / 'capture/calls/001/response.json', {'simulated': True})
    elif mutation == 'request_budget':
        path = directory / 'capture/calls/001/request.json'
        value = episode.read(path)
        value['max_tokens'] += 1
        write(path, value)
    else:
        path = directory / 'capture/memory-events.jsonl'
        value = probe._read_lines(path)
        value[0]['opportunity'] = False
        write_lines(path, value)
    with pytest.raises(ValueError, match=match):
        probe._verify_case(plan, entry, directory, pid=12345)


@pytest.mark.parametrize('mutation', ['wall_only', 'unknown_task', 'duplicate_arm',
                                     'extra_entry', 'nonwall_limit', 'code_drift', 'plan_drift'])
def test_frozen_load_additional_probe_restrictions(tmp_path, monkeypatch, mutation):
    plan = plan_fixture(tmp_path)
    expected = deepcopy(plan) if mutation == 'plan_drift' else None
    if mutation == 'unknown_task':
        plan['targets'][0]['task_id'] = 'ffffff0_2'
    elif mutation == 'duplicate_arm':
        plan['schedule'][1]['arm'] = plan['schedule'][0]['arm']
    elif mutation == 'extra_entry':
        plan['schedule'].append(deepcopy(plan['schedule'][0]))
    elif mutation == 'nonwall_limit':
        plan['limits']['max_api_calls'] += 1
    elif mutation == 'code_drift':
        plan['identities']['code'][0]['sha256'] = '0' * 64
    elif mutation == 'plan_drift':
        plan['limits']['wall_seconds'] += 1
    path = tmp_path / 'plan.json'
    write(path, plan)
    validations = []
    monkeypatch.setattr(probe, '_protocol', lambda: SimpleNamespace(
        load_plan=episode.read, remaining=protocol.remaining,
        validate_plan=lambda value, *, check_files: validations.append((deepcopy(value), check_files))))
    if mutation == 'wall_only':
        assert probe._load_checked(path) == plan
        assert plan['limits']['wall_seconds'] != plan['targets'][0]['prefix']['source_limits']['wall_seconds']
    else:
        with pytest.raises(ValueError):
            probe._load_checked(path, expected=expected)
    assert validations == [(plan, True)]


def test_child_environment_has_fresh_paths_and_no_inherited_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv('FIXTURE_CONTENT_KEY', 'fixture-secret')
    monkeypatch.setenv('HTTPS_PROXY', 'http://fixture.invalid')
    monkeypatch.setenv('PYTHONPATH', '/fixture-injected-path')
    environment = probe._child_environment(tmp_path)
    assert not {'FIXTURE_CONTENT_KEY', 'HTTPS_PROXY', 'PYTHONPATH'} & environment.keys()
    for key, name in [('HOME', 'home'), ('TMPDIR', 'tmp'), ('IPYTHONDIR', 'ipython'),
                      ('XDG_CACHE_HOME', 'xdg-cache')]:
        assert environment[key] == str(tmp_path / name)
    assert environment['HF_HUB_OFFLINE'] == environment['PYTHONNOUSERSITE'] == '1'
    assert environment['PYTHONDONTWRITEBYTECODE'] == '1'


@pytest.mark.parametrize('failure,started,verified', [(None, 8, 8), ('child', 3, 2), ('boundary', 2, 1)])
def test_preflight_reserves_fresh_children_and_preserves_partial_failure(
        tmp_path, monkeypatch, failure, started, verified):
    plan = plan_fixture(tmp_path)
    plan_path, out = tmp_path / 'plan.json', tmp_path / 'preflight'
    write(plan_path, plan)
    checks, processes = [], []

    def checked(path, expected=None):
        assert path == plan_path
        assert expected is None or expected == plan
        checks.append(expected)
        return deepcopy(plan)

    class Process:
        def __init__(self, command, **kwargs):
            index = len(processes)
            self.index = index
            self.pid, self.returncode = 30000 + index, None
            processes.append(self)
            self.command, self.options = command, kwargs
            assert kwargs['start_new_session'] is True and kwargs['stdin'] == subprocess.DEVNULL
            assert kwargs['stderr'] == subprocess.STDOUT
            assert kwargs['cwd'] == Path(probe.__file__).resolve().parents[1]
            assert command[:3] == [sys.executable, '-I', '-B'] and command[4] == 'child'
            directory = Path(command[command.index('--out') + 1])
            self.directory = directory
            assert kwargs['env'] == probe._child_environment(directory)
            assert not directory.exists()
            write(directory / 'config.json', {'experiment_name': f'fixture-{self.pid}'})
            write(directory / 'capture/calls/001/request.json', {'fixture': index})
            write_lines(directory / 'actions.jsonl', [{'native_api_calls': [{}, {}]}])
            write_lines(directory / 'guard.jsonl', [{'event': 'start', 'pid': self.pid}])
            if failure == 'child' and index == 2:
                write(directory / 'failure.json', {'error_type': 'FixtureFailure'})

        def wait(self, timeout):
            assert timeout == plan['replay_wall_seconds'] + 60
            self.returncode = 1 if failure == 'child' and self.index == 2 else 0
            return self.returncode

        def poll(self):
            return self.returncode

    def verify(current, entry, directory, pid):
        assert current == plan and directory == processes[-1].directory and pid == processes[-1].pid
        boundary = {'target': entry['task_index']}
        if failure == 'boundary' and len(processes) == 2:
            boundary['drift'] = True
        return {'status': 'verified', 'boundary': boundary}

    monkeypatch.setattr(probe, '_load_checked', checked)
    monkeypatch.setattr(probe.subprocess, 'Popen', Process)
    monkeypatch.setattr(probe, '_verify_case', verify)
    monkeypatch.setattr(probe, '_stop_group', lambda process: pytest.fail(
        'synthetic children must already have exited before verification'))
    report = probe.preflight(plan_path, out)
    assert episode.read(out / 'preflight.json') == report
    assert report['preflight_sha256'] == fingerprint({key: value for key, value in report.items()
                                                    if key != 'preflight_sha256'})
    assert len(checks) == 1 + 2 * started and len(processes) == started
    assert report['started_entries'] == report['captured_requests'] == report['guard_logs_read'] == started
    assert report['verified_entries'] == report['verified_captured_requests'] == verified
    assert report['failed_entries'] == int(failure is not None)
    assert report['not_started_entries'] == 8 - started
    assert report['replayed_execute_attempts'] == started
    assert report['replayed_native_api_calls'] == 2 * started
    assert report['known_guard_attempts'] == report['guard_attempts'] == probe.ZERO_GUARDS
    assert report['raw_count_errors'] == []
    assert report['provider_calls'] == report['new_execute_attempts'] == report['scorer_calls'] == 0
    assert report['provider_usage'] == probe.ZERO_USAGE
    assert (report['status'] == 'ok') is (failure is None)
    assert report['raw_artifacts_verified'] is report['counts_complete'] is (failure is None)
    assert report['all_boundaries_equal_within_target'] is (failure is None)
    for row in report['records'][started:]:
        assert row['status'] == 'not_started' and not Path(row['directory']).exists()
    if failure == 'child':
        assert episode.read(processes[2].directory / 'failure.json') == {'error_type': 'FixtureFailure'}


def test_stop_group_escalates_after_term_timeout(monkeypatch):
    signals, waits = [], []

    class Process:
        pid, returncode = 12345, None

        def wait(self, timeout):
            waits.append(timeout)
            if len(waits) == 1:
                raise subprocess.TimeoutExpired('fixture', timeout)
            self.returncode = -signal.SIGKILL
            return self.returncode

    monkeypatch.setattr(probe.os, 'killpg', lambda pid, sig: signals.append((pid, sig)))
    assert probe._stop_group(Process()) == -signal.SIGKILL
    assert signals == [(12345, signal.SIGTERM), (12345, signal.SIGKILL)]
    assert waits == [10, 10]


@pytest.mark.skipif(os.name != 'posix', reason='process groups require POSIX')
def test_stop_group_terminates_and_reaps_disposable_child_processes():
    code = '''
import signal
import subprocess
import sys
import time

child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

def stop(signum, frame):
    child.wait(timeout=5)
    raise SystemExit(0)

signal.signal(signal.SIGTERM, stop)
print(child.pid, flush=True)
time.sleep(300)
'''
    process = subprocess.Popen([sys.executable, '-I', '-B', '-c', code],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        readable, _, _ = select.select([process.stdout], [], [], 5)
        assert readable, 'disposable group did not become ready'
        child_pid = int(process.stdout.readline())
        assert os.getpgid(child_pid) == process.pid
        assert probe._stop_group(process) == 0
        assert process.poll() == 0
        with pytest.raises(ProcessLookupError):
            os.kill(child_pid, 0)
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()
