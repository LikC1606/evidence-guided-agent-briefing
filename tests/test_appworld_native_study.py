"""Optional real-AppWorld checks of the five-arm episode memory boundary."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_memory as memory
from scripts import appworld_study as study
from scripts.operation_memory import ADVISORY, fingerprint, render_item


READINESS_ENV = 'EGAB_APPWORLD_READINESS_ROOT'
TASK_ID = '692c77d_1'
ITEM_ID = 'spotify-current-user-playlist-enumeration'
REQUIRED_DOCS = (
    ('spotify', 'show_playlist_library'),
    ('spotify', 'login'),
    ('supervisor', 'show_account_passwords'),
)
DEPENDENCIES = {
    'code/scripts/__init__.py',
    'code/scripts/appworld_memory.py',
    'code/scripts/operation_memory.py',
    'code/scripts/fire_memory_conditions.py',
}
GUARD_SOURCE = """import builtins
import io
import json
import os
import socket
import sys

original_open = builtins.open
original_io_open = io.open
phase = sys.argv[1] if len(sys.argv) > 1 else 'unknown'

def deny_network(*args, **kwargs):
    with original_open(os.environ['EGAB_NATIVE_TEST_NETWORK_LOG'], 'a') as log:
        log.write('unexpected network connection\\n')
    raise RuntimeError('scripted native test attempted a network connection')

def check_public_path(file):
    if phase != 'actor' or not isinstance(file, (str, bytes, os.PathLike)):
        return
    parts = os.fsdecode(file).replace('\\\\', '/').split('/')
    if {'ground_truth', 'compiled_solutions'} & set(parts):
        with original_open(os.environ['EGAB_NATIVE_TEST_PRIVATE_LOG'], 'a') as log:
            log.write('actor attempted private task data access\\n')
        raise RuntimeError('native actor attempted to read private task data')

def public_open(file, *args, **kwargs):
    check_public_path(file)
    return original_open(file, *args, **kwargs)

def public_io_open(file, *args, **kwargs):
    check_public_path(file)
    return original_io_open(file, *args, **kwargs)

def record_import(event, arguments):
    if event != 'exec':
        return
    filename = arguments[0].co_filename
    suffixes = ('/scripts/__init__.py', '/scripts/appworld_memory.py',
                '/scripts/operation_memory.py', '/scripts/fire_memory_conditions.py')
    if filename == os.path.abspath(sys.argv[0]) or filename.endswith(suffixes):
        with original_open(os.environ['EGAB_NATIVE_TEST_IMPORT_LOG'], 'a') as log:
            log.write(json.dumps({'phase': phase, 'path': os.path.abspath(filename)}) + '\\n')

builtins.open = public_open
io.open = public_io_open
socket.create_connection = deny_network
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network
sys.addaudithook(record_import)
"""


def _responses(docs=REQUIRED_DOCS):
    calls = '\n'.join(
        f'print(apis.api_docs.show_api_doc(app_name={app!r}, api_name={api!r}))'
        for app, api in docs
    )
    return [f'```python\n{calls}\n```', "```python\nprint('continue')\n```",
            "```python\nprint('end')\n```"]


def _read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def _diagnostics(out):
    return '\n'.join(
        f'{phase}: {(out / (phase + "-process.log")).read_text(encoding="utf-8")[-4000:]}'
        for phase in ('actor', 'score')
        if (out / (phase + '-process.log')).is_file()
    )


@pytest.fixture(scope='module')
def readiness_root():
    configured = os.environ.get(READINESS_ENV)
    if configured is None:
        pytest.skip(f'set {READINESS_ENV} to run the external native AppWorld study tests')
    if not configured.strip():
        pytest.fail(f'{READINESS_ENV} was supplied but is empty', pytrace=False)
    root = Path(configured).expanduser().resolve()
    files = [root / '.venv/bin/python', root / 'operation-bank.json',
             root / 'runtime/data/tasks' / TASK_ID / 'specs.json']
    files.extend(root / 'source' / name for name in episode.NATIVE_FILES)
    missing = [str(path) for path in files if not path.is_file()]
    if missing:
        pytest.fail(f'invalid {READINESS_ENV}; missing: {", ".join(missing)}', pytrace=False)
    if not os.access(root / '.venv/bin/python', os.X_OK):
        pytest.fail(f'{READINESS_ENV}/.venv/bin/python is not executable', pytrace=False)
    return root


@pytest.fixture
def native_memory_episode(readiness_root, tmp_path, monkeypatch):
    bank = episode.read(readiness_root / 'operation-bank.json')
    item = next(item for item in bank['items'] if item['item_id'] == ITEM_ID)
    instruction = episode.read(readiness_root / 'runtime/data/tasks' / TASK_ID / 'specs.json')['instruction']
    quote = 'my Spotify playlists'
    assert quote in instruction
    assert TASK_ID not in item['source_task_ids']
    assert TASK_ID.rsplit('_', 1)[0] not in item['source_group_ids']
    task = {'task_id': TASK_ID, 'task_group_id': TASK_ID.rsplit('_', 1)[0],
            'instruction': instruction, 'split': 'development',
            'intent': {'value': True, 'quote': quote}}
    plan_sha256 = fingerprint({'fixture': 'native-study-episode', 'task': task,
                               'bank_sha256': bank['bank_sha256']})
    guard = tmp_path / 'offline'
    guard.mkdir()
    (guard / 'sitecustomize.py').write_text(GUARD_SOURCE, encoding='utf-8')
    pythonpath = os.environ.get('PYTHONPATH')
    monkeypatch.setenv('PYTHONPATH', str(guard) + (os.pathsep + pythonpath if pythonpath else ''))
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')

    def run(arm, docs=REQUIRED_DOCS):
        case = tmp_path / uuid4().hex
        runtime, cache = case / 'runtime', case / 'cache'
        runtime.mkdir(parents=True)
        cache.mkdir()
        (runtime / 'data').symlink_to(readiness_root / 'runtime/data', target_is_directory=True)
        network_log, private_log, import_log = (case / name for name in (
            'network-attempts.log', 'private-read-attempts.log', 'imports.jsonl'))
        monkeypatch.setenv('IPYTHONDIR', str(case / 'ipython'))
        monkeypatch.setenv('EGAB_NATIVE_TEST_NETWORK_LOG', str(network_log))
        monkeypatch.setenv('EGAB_NATIVE_TEST_PRIVATE_LOG', str(private_log))
        monkeypatch.setenv('EGAB_NATIVE_TEST_IMPORT_LOG', str(import_log))
        config = {
            'schema': episode.SCHEMA, 'task_id': TASK_ID,
            'experiment_name': 'pytest-study-' + uuid4().hex, 'seed': 123,
            'environment': {'source': str(readiness_root / 'source'), 'root': str(runtime),
                            'cache': str(cache), 'python': str(readiness_root / '.venv/bin/python')},
            'model': {'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
                      'max_output_tokens': 256, 'timeout_seconds': 10, 'responses': _responses(docs)},
            'limits': {'max_steps': 3, 'max_model_calls': 3, 'max_api_calls': 10,
                       'max_api_calls_per_step': 10, 'max_total_tokens': 200000,
                       'wall_seconds': 120, 'execute_timeout_seconds': 20},
            'memory': {'arm': arm, 'bank': deepcopy(bank), 'item_id': ITEM_ID,
                       'max_chars': 20000, 'plan_sha256': plan_sha256, 'task': deepcopy(task)},
        }
        out = case / 'episode'
        result = episode.run(config, out)
        diagnostics = _diagnostics(out)
        assert not network_log.exists(), diagnostics
        assert not private_log.exists(), diagnostics
        assert result['status'] == 'scored', f'{result}\n{diagnostics}'
        assert result['processes'] == {'actor': 0, 'score': 0}
        assert result['arm'] == arm
        assert episode.read(out / 'actor-claim.json')['pid'] != os.getpid()
        actor, grading = result['actor'], result['native_score']
        assert actor['status'] == 'step_limit'
        assert actor['world_closed'] is True
        assert actor['ground_truth_loaded_in_actor'] is False
        assert actor['model_mode'] == 'scripted'
        assert actor['benchmark_model_calls'] == 0
        assert actor['usage_is_synthetic'] is True
        assert actor['generate_attempts'] == actor['execute_attempts'] == 3
        actions = _read_jsonl(out / 'actions.jsonl')
        assert all(action['status'] == 'completed' for action in actions), [
            action['observation'] for action in actions]
        assert actor['native_api_calls'] == len(docs)
        assert grading == episode.read(out / 'score.json')
        assert grading['actor_was_closed'] is True
        assert grading['has_full_count'] is True
        assert grading['num_tests'] > 0
        assert grading['num_tests'] == grading['total'] == grading['pass'] + grading['fail']
        assert isinstance(result['task_success'], bool)
        assert [len(action['native_api_calls']) for action in actions] == [len(docs), 0, 0]
        assert [(call['data']['app_name'], call['data']['api_name'])
                for call in actions[0]['native_api_calls']] == list(docs)
        assert [action['arguments']['code'] for action in actions] == [
            response.removeprefix('```python\n').removesuffix('\n```') for response in _responses(docs)]
        implementation = episode.read(out / 'implementation.json')
        dependencies = implementation['adapter_dependencies']
        assert set(dependencies) == DEPENDENCIES
        for name, expected_hash in dependencies.items():
            assert hashlib.sha256((out / name).read_bytes()).hexdigest() == expected_hash
        adapter = out / implementation['adapter_snapshot']
        assert hashlib.sha256(adapter.read_bytes()).hexdigest() == implementation['adapter_sha256']
        imports = _read_jsonl(import_log)
        expected_imports = {str(out / name) for name in DEPENDENCIES} | {str(adapter)}
        for phase in ('actor', 'score'):
            assert {event['path'] for event in imports if event['phase'] == phase} == expected_imports
        requests = [episode.read(out / 'calls' / f'{index:03d}' / 'request.json') for index in range(1, 4)]
        assert sorted(path.name for path in (out / 'calls').iterdir()) == ['001', '002', '003']
        native_calls = _read_jsonl(episode.native_task_path(config) / 'logs/lm_calls.jsonl')
        assert len(native_calls) == 3
        events = _read_jsonl(out / 'memory-events.jsonl')
        return SimpleNamespace(result=result, requests=requests, native_calls=native_calls,
                               events=events, item=item, bank=bank, plan_sha256=plan_sha256)

    return run


@pytest.mark.parametrize('arm', memory.ARMS)
def test_five_arms_share_one_real_gate_and_only_one_optional_exposure(native_memory_episode, arm):
    run = native_memory_episode(arm)
    preparations = [event for event in run.events if event['kind'] in ('selected', 'fallback')]
    submitted = [event for event in run.events if event['kind'] == 'delegate_input']
    documents = [event for event in run.events if event['kind'] == 'api_doc_observed']
    assert len(preparations) == len(submitted) == len(documents) == 3
    assert [event['document']['api_call_index'] for event in documents] == [1, 2, 3]
    assert all(event['document']['compatible'] is True for event in documents)
    assert [event['state']['observations'][memory.CONTRACT] for event in preparations] == [None, True, True]
    assert [event['gate_eligible'] for event in submitted] == [False, True, True]
    assert [event['model_call_index'] for event in submitted if event['opportunity_available']] == [2]
    assert all(event['state']['observations'][memory.INTENT] is True for event in preparations)
    brief = (ADVISORY + render_item(run.item, memory.FORMATS[arm]) if arm in memory.FORMATS
             else memory.REMINDER if arm == 'STRONG_REMINDER' else '')
    assert [event['brief'] for event in submitted] == ['', brief, '']
    identity = {'item_id': ITEM_ID, 'content_sha256': run.item['content_sha256']}
    assert [event['selected'] for event in submitted] == [None, identity if arm in memory.FORMATS else None, None]
    if arm == 'STRONG_REMINDER':
        assert ITEM_ID not in brief and 'spotify' not in brief.casefold()
    for index, (preparation, event, request, native) in enumerate(zip(
            preparations, submitted, run.requests, run.native_calls), 1):
        assert event['arm'] == arm and event['plan_sha256'] == run.plan_sha256
        assert event['model_call_index'] == index
        assert event['request_sha256'] == fingerprint(request)
        assert event['messages_sha256'] == fingerprint(request['messages'])
        assert preparation['messages_sha256'] == event['messages_sha256']
        assert preparation['original_messages_sha256'] == fingerprint(native['input']['messages'])
        expected_messages = deepcopy(native['input']['messages'])
        if index == 2 and brief:
            user_index = max(i for i, message in enumerate(expected_messages) if message['role'] == 'user')
            expected_messages[user_index]['content'] += brief
        assert request['messages'] == expected_messages
        if brief:
            assert all(brief not in message['content'] for message in native['input']['messages'])
    summary = run.result['actor']['memory']
    assert summary['arm'] == arm and summary['plan_sha256'] == run.plan_sha256
    assert summary['item_id'] == ITEM_ID and summary['content_sha256'] == identity['content_sha256']
    assert summary['bank_sha256'] == run.bank['bank_sha256']
    assert summary['opportunity_used'] is True
    assert summary['opportunity_call_index'] == 2
    assert summary['submitted_calls'] == 3
    assert summary['delivered_calls'] == (0 if arm == 'NO_MEMORY' else 1)
    assert summary['exposure_call_index'] == (None if arm == 'NO_MEMORY' else 2)
    assert summary['observations'][memory.CONTRACT] is True


def test_missing_one_real_document_keeps_gate_unknown_and_native_input_unchanged(native_memory_episode):
    run = native_memory_episode('RULE', docs=REQUIRED_DOCS[:-1])
    submitted = [event for event in run.events if event['kind'] == 'delegate_input']
    documents = [event for event in run.events if event['kind'] == 'api_doc_observed']
    assert len(submitted) == 3 and len(documents) == 2
    assert all(event['brief'] == '' and event['selected'] is None for event in submitted)
    assert all(event['observations'][memory.CONTRACT] is None for event in submitted)
    assert all(event['opportunity_available'] is False for event in submitted)
    for event, request, native in zip(submitted, run.requests, run.native_calls):
        assert request['messages'] == native['input']['messages']
        assert event['request_sha256'] == fingerprint(request)
    summary = run.result['actor']['memory']
    assert summary['observations'][memory.CONTRACT] is None
    assert summary['opportunity_used'] is False
    assert summary['opportunity_call_index'] is None
    assert summary['delivered_calls'] == 0 and summary['exposure_call_index'] is None


def test_real_study_freeze_audit_run_and_archived_analysis(readiness_root, tmp_path, monkeypatch):
    bank = episode.read(readiness_root / 'operation-bank.json')
    instruction = episode.read(readiness_root / 'runtime/data/tasks' / TASK_ID / 'specs.json')['instruction']
    tasks = {'schema': study.TASKS_SCHEMA, 'tasks': [{
        'task_id': TASK_ID, 'task_group_id': TASK_ID.rsplit('_', 1)[0],
        'instruction': instruction, 'split': 'development', 'item_id': ITEM_ID,
        'intent': {'value': True, 'quote': 'my Spotify playlists'}}]}
    runtime, cache, guard = (tmp_path / name for name in ('runtime', 'cache', 'offline'))
    runtime.mkdir()
    cache.mkdir()
    guard.mkdir()
    (runtime / 'data').symlink_to(readiness_root / 'runtime/data', target_is_directory=True)
    (guard / 'sitecustomize.py').write_text(GUARD_SOURCE, encoding='utf-8')
    network_log, private_log, import_log = (tmp_path / name for name in (
        'network-attempts.log', 'private-read-attempts.log', 'imports.jsonl'))
    pythonpath = os.environ.get('PYTHONPATH')
    monkeypatch.setenv('PYTHONPATH', str(guard) + (os.pathsep + pythonpath if pythonpath else ''))
    monkeypatch.setenv('PYTHONDONTWRITEBYTECODE', '1')
    monkeypatch.setenv('IPYTHONDIR', str(tmp_path / 'ipython'))
    monkeypatch.setenv('EGAB_NATIVE_TEST_NETWORK_LOG', str(network_log))
    monkeypatch.setenv('EGAB_NATIVE_TEST_PRIVATE_LOG', str(private_log))
    monkeypatch.setenv('EGAB_NATIVE_TEST_IMPORT_LOG', str(import_log))
    config = {
        'schema': study.CONFIG_SCHEMA,
        'environment': {'source': str(readiness_root / 'source'), 'root': str(runtime),
                        'cache': str(cache), 'python': str(readiness_root / '.venv/bin/python')},
        'model': {'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
                  'max_output_tokens': 256, 'timeout_seconds': 10, 'responses': _responses()},
        'limits': {'max_steps': 3, 'max_model_calls': 3, 'max_api_calls': 10,
                   'max_api_calls_per_step': 10, 'max_total_tokens': 200000,
                   'wall_seconds': 120, 'execute_timeout_seconds': 20},
        'seeds': [123], 'max_memory_chars': 20000,
        'provenance_paths': [str(readiness_root / name) for name in (
            'downloads.json', 'native-patch-provenance.json', 'requirements-frozen.txt')],
    }
    original_path_open = Path.open

    def public_path_open(path, *args, **kwargs):
        assert not {'ground_truth', 'compiled_solutions'} & set(path.parts), str(path)
        return original_path_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', public_path_open)
    plan = study.freeze(bank, readiness_root / 'sources', tasks, config)
    assert study.audit(plan)['status'] == 'ok'
    assert len(plan['schedule']) == 5
    out = tmp_path / 'study'
    report = study.run(plan, out)
    diagnostics = '\n'.join(_diagnostics(out / 'episodes' / entry['episode_id'])
                            for entry in plan['schedule'])
    assert not network_log.exists(), diagnostics
    assert not private_log.exists(), diagnostics
    assert report['status'] == 'ok', f'{report}\n{diagnostics}'
    assert report == study.analyze(out)
    assert report['expected_episodes'] == report['recorded_episodes'] == 5
    assert report['missing_episodes'] == report['unsealed_incomplete_episodes'] == []
    assert report['target_tasks'] == report['independent_groups'] == report['repetitions_per_task'] == 1
    assert report['model_mode'] == 'scripted'
    assert report['experience_effect'] == 'unmeasured_scripted'
    assert episode.read(out / 'plan.json') == plan
    assert all(row['environment_identity_verified'] is True for row in report['episodes'])
    assert all(row['status'] == 'step_limit' for row in report['episodes'])
    imports = _read_jsonl(import_log)
    expected_imports = set()
    experiment_names, cache_paths = set(), set()
    for entry in plan['schedule']:
        arm = entry['arm']
        summary = report['arms'][arm]
        assert summary['episodes'] == summary['measured_episodes'] == 1
        assert summary['model_calls'] == summary['failed_model_calls'] == 0
        assert summary['generate_attempts'] == summary['native_api_calls'] == 3
        assert summary['opportunities'] == 1
        assert summary['delivered_calls'] == (0 if arm == 'NO_MEMORY' else 1)
        assert summary['total_tokens'] == 6
        directory = out / 'episodes' / entry['episode_id']
        result = episode.read(directory / 'episode.json')
        assert result['processes'] == {'actor': 0, 'score': 0}
        assert result['actor']['world_closed'] is True
        assert result['actor']['ground_truth_loaded_in_actor'] is False
        assert result['native_score']['actor_was_closed'] is True
        assert result['native_score']['has_full_count'] is True
        assert result['actor']['memory']['opportunity_call_index'] == 2
        actions = _read_jsonl(directory / 'actions.jsonl')
        assert [len(action['native_api_calls']) for action in actions] == [3, 0, 0]
        assert all(action['status'] == 'completed' for action in actions)
        implementation = episode.read(directory / 'implementation.json')
        assert set(implementation['adapter_dependencies']) == DEPENDENCIES
        expected_imports.update(str(directory / name) for name in DEPENDENCIES)
        expected_imports.add(str(directory / implementation['adapter_snapshot']))
        episode_config = episode.read(directory / 'config.json')
        experiment_names.add(episode_config['experiment_name'])
        cache_paths.add(episode_config['environment']['cache'])
    assert len(experiment_names) == len(cache_paths) == 5
    for phase in ('actor', 'score'):
        assert {event['path'] for event in imports if event['phase'] == phase} == expected_imports
