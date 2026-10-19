"""Optional integration checks against a separately installed native AppWorld."""

import json
import os
from pathlib import Path
from uuid import uuid4

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_procedure as procedure_module


READINESS_ENV = 'EGAB_APPWORLD_READINESS_ROOT'
RESET_AND_CALL = """```python
for _ in range(20):
    requester.reset_requests()
    apis.api_docs.show_app_descriptions(track=False)
```"""
UNUSED_RESPONSE = """```python
raise AssertionError('response after API exhaustion must not be generated')
```"""


@pytest.fixture(scope='module')
def readiness_root():
    configured = os.environ.get(READINESS_ENV)
    if configured is None:
        pytest.skip(f'set {READINESS_ENV} to run the external native AppWorld integration tests')
    if not configured.strip():
        pytest.fail(f'{READINESS_ENV} was supplied but is empty', pytrace=False)
    root = Path(configured).expanduser().resolve()
    required_files = [root / '.venv/bin/python']
    required_files.extend(root / 'source' / name for name in episode.NATIVE_FILES)
    missing = [str(path) for path in required_files if not path.is_file()]
    if not (root / 'runtime/data').is_dir():
        missing.append(str(root / 'runtime/data'))
    if missing:
        pytest.fail(f'invalid {READINESS_ENV}; missing: {", ".join(missing)}', pytrace=False)
    if not os.access(root / '.venv/bin/python', os.X_OK):
        pytest.fail(f'{READINESS_ENV}/.venv/bin/python is not executable', pytrace=False)
    return root


def _process_diagnostics(out):
    return '\n'.join(
        f'{phase}: {(out / (phase + "-process.log")).read_text(encoding="utf-8")[-4000:]}'
        for phase in ('actor', 'score')
        if (out / (phase + '-process.log')).is_file()
    )


@pytest.fixture
def native_episode(readiness_root, tmp_path, monkeypatch):
    runtime, cache = tmp_path / 'runtime', tmp_path / 'cache'
    runtime.mkdir()
    cache.mkdir()
    (runtime / 'data').symlink_to(readiness_root / 'runtime/data', target_is_directory=True)
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    monkeypatch.setenv('IPYTHONDIR', str(tmp_path / 'ipython'))

    # The native APIs use an in-process TestClient; neither phase needs sockets.
    guard = tmp_path / 'offline'
    guard.mkdir()
    network_log = tmp_path / 'network-attempts.log'
    (guard / 'sitecustomize.py').write_text(
        'import os\n'
        'import socket\n'
        'def deny_network(*args, **kwargs):\n'
        '    with open(os.environ["EGAB_NATIVE_TEST_NETWORK_LOG"], "a") as log:\n'
        '        log.write("unexpected network connection\\n")\n'
        '    raise RuntimeError("scripted native test attempted a network connection")\n'
        'socket.create_connection = deny_network\n'
        'socket.socket.connect = deny_network\n'
        'socket.socket.connect_ex = deny_network\n',
        encoding='utf-8',
    )
    pythonpath = os.environ.get('PYTHONPATH')
    monkeypatch.setenv('PYTHONPATH', str(guard) + (os.pathsep + pythonpath if pythonpath else ''))
    monkeypatch.setenv('EGAB_NATIVE_TEST_NETWORK_LOG', str(network_log))

    def run(responses, *, procedure=None, **limits):
        config = {
            'schema': episode.SCHEMA,
            'task_id': '82e2fac_1',
            'experiment_name': 'pytest-native-' + uuid4().hex,
            'seed': 123,
            'environment': {
                'source': str(readiness_root / 'source'),
                'root': str(runtime),
                'cache': str(cache),
                'python': str(readiness_root / '.venv/bin/python'),
            },
            'model': {
                'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
                'max_output_tokens': 256, 'timeout_seconds': 10, 'responses': responses,
            },
            'limits': {
                'max_steps': 4, 'max_model_calls': 4, 'max_api_calls': 3,
                'max_api_calls_per_step': 20, 'max_total_tokens': 100000,
                'wall_seconds': 120, 'execute_timeout_seconds': 20,
                **limits,
            },
        }
        if procedure is not None:
            config['procedure'] = procedure
        out = tmp_path / 'episode'
        result = episode.run(config, out)
        diagnostics = _process_diagnostics(out)
        assert not network_log.exists(), diagnostics
        assert result['status'] == 'scored', f'{result}\n{diagnostics}'
        assert result['processes'] == {'actor': 0, 'score': 0}
        assert episode.read(out / 'actor-claim.json')['pid'] != os.getpid()
        actor = result['actor']
        assert actor['world_closed'] is True
        assert actor['model_mode'] == 'scripted'
        assert actor['benchmark_model_calls'] == 0
        assert actor['usage_is_synthetic'] is True
        assert actor['ground_truth_loaded_in_actor'] is False
        assert actor['error_type'] is None
        grading = episode.read(out / 'score.json')
        assert grading == result['native_score']
        assert grading['actor_was_closed'] is True
        assert grading['has_full_count'] is True
        assert grading['num_tests'] > 0
        assert grading['num_tests'] == grading['total'] == grading['pass'] + grading['fail']
        assert isinstance(grading['success'], bool)
        events = [json.loads(line) for line in (out / 'actions.jsonl').read_text().splitlines()]
        trace = episode.read(out / 'trace.json')
        assert trace['events'] == events
        assert trace['actor_model_calls'] == 0
        assert trace['ground_truth_loaded_in_actor'] is False
        logs = episode.native_task_path(config) / 'logs'
        for name in ('environment_io.md', 'api_calls.jsonl', 'lm_calls.jsonl'):
            assert (logs / name).is_file()
        return result, events, logs, out

    return run


@pytest.mark.parametrize('arm', procedure_module.ARMS)
def test_procedure_full_task_preserves_native_history_and_is_snapshotted(native_episode, arm):
    trace = {'schema': 'egab.operation_trace.v1', 'task_id': 'b7a9ee9_1',
             'ground_truth_loaded_in_actor': False, 'events': [{
                 'event_id': 'execute-001', 'tool': 'execute', 'visibility': 'host_visible',
                 'status': 'completed', 'arguments': {'code': 'apis.spotify.show_playlist_library()'},
                 'native_api_calls': [], 'observation': 'fixture-only source'}]}
    exported = procedure_module.export_source({'task_id': 'b7a9ee9_1', 'model': {'mode': 'live'}},
                                              trace, {'adapter': 'fixture'})
    bank = procedure_module.build_bank([(exported, {'items': [{
        'title': 'Read the complete collection', 'description': 'Inspect the complete Spotify playlist collection.',
        'content': 'Check pagination before selecting playlist records.',
        'applicability': 'A collection endpoint supports pagination.',
        'evidence_event_ids': ['execute-001']} ]})])
    config = {'schema': procedure_module.SCHEMA, 'arm': arm, 'bank': bank, 'plan_sha256': 'a' * 64}
    response = '```python\nprint(1)\n```'
    result, events, logs, out = native_episode([response, response], max_steps=2, procedure=config)
    assert result['arm'] == arm and result['actor']['generate_attempts'] == 2
    first = episode.read(out / 'calls/001/request.json')['messages']
    second = episode.read(out / 'calls/002/request.json')['messages']
    actual_instruction = episode.read(out / 'public-task.json')['instruction']
    assert actual_instruction in first[-1]['content']
    assert any(message['role'] == 'assistant' and response in message['content'] for message in second)
    expected_wrapper = (procedure_module.HISTORICAL if arm == 'EXPERIENCE' else procedure_module.NEUTRAL)
    if arm == 'NATIVE':
        assert not result['actor']['memory']['injection_submitted']
    else:
        assert expected_wrapper in first[-1]['content']
        assert result['actor']['memory']['injection_submitted']
    assert procedure_module.HISTORICAL not in json.dumps(second)
    assert procedure_module.NEUTRAL not in json.dumps(second)
    implementation = episode.read(out / 'implementation.json')
    assert 'code/scripts/appworld_procedure.py' in implementation['adapter_dependencies']
    assert not (out / 'code/scripts/appworld_memory.py').exists()
    receipts = [json.loads(line) for line in (out / 'memory-events.jsonl').read_text().splitlines()]
    assert len(receipts) == 2
    assert receipts[1]['added_utf8_bytes'] == 0


def test_text_without_python_persists_native_logs_and_is_independently_scored(native_episode):
    response = 'No executable code in this response.'
    result, events, logs, out = native_episode([response], max_steps=1)
    actor = result['actor']
    assert actor['status'] == 'step_limit'
    assert actor['generate_attempts'] == actor['execute_attempts'] == 1
    assert actor['native_interactions'] == actor['native_api_calls'] == 0
    assert len(events) == 1
    assert events[0]['arguments']['code'] == ''
    assert events[0]['status'] == 'error'
    assert events[0]['observation'] == 'No code available to execute.'
    assert events[0]['native_api_calls'] == []
    environment_io = (logs / 'environment_io.md').read_text()
    assert 'Environment Interaction 1' in environment_io
    assert '```python\n\n```' in environment_io
    assert 'No code available to execute.' in environment_io
    assert response in (logs / 'lm_calls.jsonl').read_text()
    assert episode.read(out / 'calls/001/response.json')['choices'][0]['message']['content'] == response


def test_tracker_resets_and_untracked_calls_cannot_bypass_atomic_total_cap(native_episode):
    result, events, logs, out = native_episode([RESET_AND_CALL, UNUSED_RESPONSE])
    actor = result['actor']
    assert actor['status'] == 'budget_exhausted'
    assert actor['budget_reason'] == 'API limit reached before model request'
    assert actor['generate_attempts'] == actor['execute_attempts'] == 1
    assert actor['native_api_calls'] == 3
    assert actor['native_tracked_api_calls'] == 0
    assert len(events) == 1
    assert len(events[0]['native_api_calls']) == 3
    assert events[0]['status'] == 'error'
    assert 'atomic API allowance exhausted' in events[0]['observation']
    assert not (logs / 'api_calls.jsonl').read_text().strip()
    assert sorted(path.name for path in (out / 'calls').iterdir()) == ['001']


def test_step_allowance_resets_while_total_allowance_remains_cumulative(native_episode):
    result, events, _, out = native_episode(
        [RESET_AND_CALL, RESET_AND_CALL, UNUSED_RESPONSE], max_api_calls_per_step=2,
    )
    actor = result['actor']
    assert actor['status'] == 'budget_exhausted'
    assert actor['budget_reason'] == 'API limit reached before model request'
    assert actor['generate_attempts'] == actor['execute_attempts'] == 2
    assert actor['native_api_calls'] == 3
    assert actor['native_tracked_api_calls'] == 0
    assert [len(event['native_api_calls']) for event in events] == [2, 1]
    assert all(event['status'] == 'error' for event in events)
    assert all('atomic API allowance exhausted' in event['observation'] for event in events)
    assert sorted(path.name for path in (out / 'calls').iterdir()) == ['001', '002']


def test_sigterm_caught_in_native_cell_still_stops_dispatch_and_generation(native_episode):
    # Native safety checks disable os.kill and reject a static signal import.
    response = """```python
sig = __import__('signal')
try:
    sig.raise_signal(sig.SIGTERM)
except Exception:
    pass
apis.api_docs.show_app_descriptions(track=False)
```"""
    result, events, _, out = native_episode([response, UNUSED_RESPONSE])
    actor = result['actor']
    assert actor['status'] == 'budget_exhausted'
    assert actor['budget_reason'] == 'actor wall deadline reached'
    assert actor['parent_deadline_exceeded'] is True
    assert actor['deadline_exceeded'] is True
    assert actor['generate_attempts'] == actor['execute_attempts'] == 1
    assert actor['native_api_calls'] == 0
    assert actor['usage_complete'] is True
    assert result['task_success'] is False
    assert len(events) == 1
    assert events[0]['status'] == 'error'
    assert events[0]['error_type'] == 'BudgetExhausted'
    assert events[0]['native_api_calls'] == []
    assert 'actor wall deadline reached' in events[0]['observation']
    assert sorted(path.name for path in (out / 'calls').iterdir()) == ['001']
