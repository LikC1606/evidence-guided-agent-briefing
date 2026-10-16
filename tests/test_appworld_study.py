"""Native-study contracts, using disposable public data and an offline episode double."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_memory as memory
from scripts import appworld_study as study
from scripts.operation_memory import build_bank, fingerprint


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


@pytest.fixture
def inputs(tmp_path, monkeypatch):
    source, runtime, traces = [tmp_path / value for value in ('source', 'runtime', 'traces')]
    for name in episode.NATIVE_FILES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('PUBLIC_NATIVE = 1\n', encoding='utf-8')
    data = runtime / 'data'
    (data / 'datasets').mkdir(parents=True)
    (data / 'version.txt').write_text('0.1.0\n', encoding='utf-8')
    (data / 'datasets/train.txt').write_text('aaaa_1\naaaa_2\nbbbb_1\ncccc_1\n', encoding='utf-8')
    for name in ('base_dbs/supervisor.db', 'api_docs/standard/spotify.json'):
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('public fixture', encoding='utf-8')
    instruction = 'Inspect my Spotify playlist library.'
    for task_id in ('aaaa_1', 'aaaa_2', 'bbbb_1'):
        write(data / 'tasks' / task_id / 'specs.json', {'instruction': instruction})
        db = data / 'tasks' / task_id / 'dbs/spotify.db'
        db.parent.mkdir(parents=True, exist_ok=True)
        db.write_bytes(b'public fixture database')
        # The freeze must not open or fingerprint this private tree.
        private = data / 'tasks' / task_id / 'ground_truth'
        private.mkdir()
        (private / 'do-not-read').write_text('private fixture', encoding='utf-8')
    write(traces / 'trace.json', {'schema': 'egab.operation_trace.v1', 'trace_id': 'source',
        'task_id': 'cccc_1', 'task_group_id': 'cccc', 'environment_id': episode.ENVIRONMENT_ID,
        'split': 'development', 'events': [{'event_id': 'execute-1', 'kind': 'tool_result',
            'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': 'public()'},
            'observation': 'public result', 'status': 'completed'}]})
    drafts = {'schema': 'egab.operation_drafts.v1', 'items': [{
        'item_id': 'playlist', 'title': 'Inspect current playlists',
        'environment_id': episode.ENVIRONMENT_ID, 'kind': 'observed_workflow',
        'review_status': 'unreviewed', 'phases': ['decision'], 'required_tools': ['execute'],
        'condition': {'all': [memory.INTENT, memory.CONTRACT]}, 'min_remaining_actions': 1,
        'steps': [{'tool': 'execute', 'instruction': 'Inspect all current-user pages.',
                   'parameter_sources': {'access_token': 'Use the current account token.'},
                   'source_spans': [{'path': 'trace.json', 'event_id': 'execute-1'}]}],
        'expected_observation': 'Read current playlist records.',
        'abstain_if': 'Skip when the current task does not require playlists.'}]}
    provenance = tmp_path / 'download-provenance.json'
    write(provenance, {'source': 'offline-fixture', 'patch': 'fixture'})
    tasks = {'schema': study.TASKS_SCHEMA, 'tasks': [{
        'task_id': 'aaaa_1', 'task_group_id': 'aaaa', 'instruction': instruction,
        'split': 'development', 'item_id': 'playlist',
        'intent': {'value': True, 'quote': 'my Spotify playlist library'}}]}
    config = {'schema': study.CONFIG_SCHEMA, 'environment': {
        'source': str(source), 'root': str(runtime), 'cache': str(tmp_path / 'cache'),
        'python': sys.executable}, 'model': {'mode': 'scripted', 'name': 'offline-fixture',
        'temperature': 0, 'max_output_tokens': 100, 'timeout_seconds': 10,
        'responses': ['offline response']}, 'limits': {'max_steps': 4, 'max_model_calls': 3,
        'max_api_calls': 20, 'max_api_calls_per_step': 20, 'max_total_tokens': 10000,
        'wall_seconds': 60, 'execute_timeout_seconds': 10}, 'seeds': [17, 29],
        'max_memory_chars': 20000, 'provenance_paths': [str(provenance)]}
    monkeypatch.setattr(study, '_dependencies', lambda python: {
        'python_version': 'offline-fixture', 'distributions': [['AppWorld', '0.1.0']]})
    return build_bank(drafts, traces), traces, tasks, config


def fake_runner(monkeypatch, transform=None):
    seen = []

    def run(config, out):
        seen.append(deepcopy(config))
        state = transform(config) if transform else {}
        if isinstance(state, BaseException):
            raise state
        out = Path(out)
        out.mkdir(parents=True, exist_ok=False)
        write(out / 'config.json', config)
        shutil.copyfile(episode.__file__, out / 'adapter.py')
        native = {name: episode.digest(Path(config['environment']['source']) / name)
                  for name in episode.NATIVE_FILES}
        dependencies = {}
        package = out / 'code/scripts'
        package.mkdir(parents=True)
        (package / '__init__.py').touch()
        dependencies['code/scripts/__init__.py'] = episode.digest(package / '__init__.py')
        for name in ('appworld_memory', 'operation_memory', 'fire_memory_conditions'):
            target = package / (name + '.py')
            shutil.copyfile(Path(episode.__file__).with_name(name + '.py'), target)
            dependencies['code/scripts/' + name + '.py'] = episode.digest(target)
        write(out / 'implementation.json', {'adapter_sha256': episode.digest(out / 'adapter.py'),
              'adapter_snapshot': 'adapter.py', 'native_files': native,
              'adapter_dependencies': dependencies, 'environment_id': episode.ENVIRONMENT_ID})
        events = []
        hook = memory.AppWorldMemory(config['memory'], task_id=config['task_id'],
            environment_id=episode.ENVIRONMENT_ID,
            instruction=config['memory']['task']['instruction'], sink=events.append)
        prepared = hook.prepare([{'role': 'user', 'content': 'public instruction'}],
                                remaining_actions=config['limits']['max_steps'])
        request = {'model': config['model']['name'], 'messages': prepared['messages'],
                   'temperature': config['model']['temperature'], 'max_tokens': 100}
        write(out / 'calls/001/request.json', request)
        hook.submit(prepared, model_call_index=1, request=request)
        unknown = state.get('unknown', False)
        usage = None if unknown else {'prompt_tokens': 10, 'completion_tokens': 3, 'total_tokens': 13}
        write(out / 'calls/001/response.json', {'model': config['model']['name'],
            'choices': [{'message': {'content': 'offline response'}}], 'usage': usage})
        write(out / 'calls/001/timing.json', {'seconds': 0.25})
        if unknown:
            write(out / 'calls/001/error.json', {'error_type': 'UsageUnavailable'})
        action = {'event_id': 'execute-001', 'kind': 'tool_result', 'visibility': 'host_visible',
                  'tool': 'execute', 'arguments': {'code': 'public()'}, 'observation': 'public result',
                  'status': 'completed', 'model_call_index': 1,
                  'native_api_calls': [{'method': 'get', 'url': '/spotify/library/playlists', 'data': {}}
                                       for _ in range(state.get('apis', 2))]}
        call_count = 1
        if state.get('docs'):
            action['native_api_calls'] = []
            for app_name, api_name in memory.DOCS:
                contract = memory._CONTRACTS[(app_name, api_name)]
                document = {'app_name': app_name, 'api_name': api_name,
                    'method': contract['method'], 'path': contract['path'],
                    'parameters': [{'name': name, **deepcopy(parameters)}
                                   for name, parameters in contract['parameters'].items()],
                    'response_schemas': {'success': deepcopy(contract['success'])}}
                arguments = {'app_name': app_name, 'api_name': api_name}
                action['native_api_calls'].append({'method': 'get', 'url': '/api_docs/api_doc',
                                                   'data': arguments})
                hook.observe_api('api_docs', 'show_api_doc', arguments, document,
                                 len(action['native_api_calls']))
            prepared = hook.prepare([{'role': 'user', 'content': 'current native observations'}],
                                    remaining_actions=config['limits']['max_steps'] - 1)
            request = {**request, 'messages': prepared['messages']}
            write(out / 'calls/002/request.json', request)
            hook.submit(prepared, model_call_index=2, request=request)
            write(out / 'calls/002/response.json', {'model': config['model']['name'],
                'choices': [{'message': {'content': 'offline response'}}], 'usage': usage})
            write(out / 'calls/002/timing.json', {'seconds': 0.5})
            call_count = 2
        (out / 'actions.jsonl').write_text(json.dumps(action) + '\n', encoding='utf-8')
        (out / 'memory-events.jsonl').write_text(''.join(json.dumps(event) + '\n' for event in events),
                                                encoding='utf-8')
        actor = {'schema': 'egab.appworld_actor.v1', 'task_id': config['task_id'],
            'task_group_id': config['task_id'].rsplit('_', 1)[0],
            'experiment_name': config['experiment_name'], 'environment_id': episode.ENVIRONMENT_ID,
            'environment_seed': config['seed'], 'status': state.get('status', 'supervisor_complete'),
            'model_mode': config['model']['mode'], 'requested_model': config['model']['name'],
            'world_closed': True, 'ground_truth_loaded_in_actor': False,
            'generate_attempts': call_count,
            'benchmark_model_calls': call_count * int(config['model']['mode'] == 'live'),
            'execute_attempts': 1, 'native_api_calls': len(action['native_api_calls']),
            'usage_complete': not unknown,
            'usage': {'input_tokens': 10 * call_count, 'output_tokens': 3 * call_count,
                      'total_tokens': 13 * call_count} if not unknown else {
                'input_tokens': None, 'output_tokens': None, 'total_tokens': None},
            'deadline_exceeded': False, 'token_allowance_exceeded': False,
            'elapsed_seconds': 2.0, 'memory': hook.summary()}
        write(out / 'actor.json', actor)
        write(out / 'trace.json', {'events': [action]})
        write(out / 'public-task.json', config['memory']['task'])
        success = state.get('success', True)
        grading = {'schema': 'egab.appworld_score.v1', 'task_id': config['task_id'],
                   'num_tests': 2, 'total': 2, 'pass': 2 if success else 1,
                   'fail': 0 if success else 1, 'has_full_count': True,
                   'success': success, 'actor_was_closed': True, 'elapsed_seconds': 0.5}
        write(out / 'score.json', grading)
        complete = actor['status'] in study.MEASURED_STATUSES and not unknown
        result = {'schema': 'egab.appworld_episode.v1', 'task_id': config['task_id'],
            'experiment_name': config['experiment_name'], 'arm': config['memory']['arm'],
            'status': 'scored' if complete else 'incomplete', 'actor': actor, 'native_score': grading,
            'task_success': success if complete else None, 'processes': {'actor': 0, 'score': 0},
            'actor_deadline_exceeded': False, 'elapsed_seconds': 3.0}
        write(out / 'episode.json', result)
        return result

    monkeypatch.setattr(study.appworld_episode, 'run', run)
    return seen


def test_five_arms_have_common_model_budgets_seed_and_fresh_native_state(inputs, tmp_path, monkeypatch):
    seen = fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    assert study.audit(plan)['status'] == 'ok'
    original = deepcopy(plan)
    out = tmp_path / 'run'
    report = study.run(plan, out)
    assert report['status'] == 'ok'
    assert report['recorded_episodes'] == 10
    assert report['independent_groups'] == 1
    assert report['experience_effect'] == 'unmeasured_scripted'
    assert len({config['experiment_name'] for config in seen}) == 10
    assert len({config['environment']['cache'] for config in seen}) == 10
    assert all(config['limits'] == plan['config']['limits'] for config in seen)
    assert all(config['model'] == plan['config']['model'] for config in seen)
    for seed in plan['config']['seeds']:
        selected = [config for config in seen if config['seed'] == seed]
        assert {config['memory']['arm'] for config in selected} == set(study.ARMS)
    for arm in study.ARMS:
        assert report['arms'][arm]['native_api_calls'] == 4
        assert report['arms'][arm]['model_calls'] == 0
        assert report['arms'][arm]['generate_attempts'] == 2
        assert report['arms'][arm]['total_tokens'] == 26
        assert report['arms'][arm]['model_seconds'] == 0.5
        assert report['arms'][arm]['actor_seconds'] == 4
        assert report['arms'][arm]['dollars'] is None
    assert report['paired_vs_raw']['RULE']['paired_episodes'] == 2
    assert report['paired_vs_strong_reminder']['RULE']['paired_groups'] == 1
    assert report['paired_vs_no_memory']['RULE']['exposed_pairs'] == 0
    assert plan == original
    assert report == study.analyze(out)
    with pytest.raises(FileExistsError):
        study.run(plan, out)
    second = study.run(plan, tmp_path / 'second')
    assert second['status'] == 'ok'
    assert len({config['experiment_name'] for config in seen}) == 20


@pytest.mark.parametrize('change', ['instruction', 'group', 'split', 'private_field', 'intent', 'outside_train'])
def test_freeze_accepts_only_exact_public_train_contract(inputs, change):
    bank, sources, tasks, config = inputs
    task = tasks['tasks'][0]
    if change == 'instruction':
        task['instruction'] += ' changed'
    elif change == 'group':
        task['task_group_id'] = 'misleading'
    elif change == 'split':
        task['split'] = 'confirmation'
    elif change == 'private_field':
        task['private_label'] = True
    elif change == 'intent':
        task['intent']['quote'] = ''
    else:
        task.update(task_id='dddd_1', task_group_id='dddd')
    with pytest.raises(ValueError):
        study.freeze(bank, sources, tasks, config)


def test_all_bank_sources_are_excluded_even_when_a_different_item_is_pinned(inputs):
    bank, sources, tasks, config = inputs
    extra = deepcopy(bank['items'][0])
    extra['item_id'] = 'unselected'
    extra['source_task_ids'] = ['aaaa_2']
    extra['source_group_ids'] = ['aaaa']
    for step in extra['steps']:
        for span in step['source_spans']:
            span.update(task_id='aaaa_2', task_group_id='aaaa')
    extra['content_sha256'] = fingerprint({key: value for key, value in extra.items()
                                          if key != 'content_sha256'})
    bank['items'].append(extra)
    bank['bank_sha256'] = fingerprint({key: value for key, value in bank.items() if key != 'bank_sha256'})
    # Structural checks apply to the whole bank before any source files are opened.
    with pytest.raises(ValueError, match='source task or group'):
        study._check_tasks(tasks, bank, config)


@pytest.mark.parametrize('relative', ['data/version.txt', 'data/base_dbs/supervisor.db',
    'data/api_docs/standard/spotify.json', 'data/tasks/aaaa_1/specs.json',
    'data/tasks/aaaa_1/dbs/spotify.db', 'data/datasets/train.txt'])
def test_audit_detects_public_data_drift(inputs, relative):
    plan = study.freeze(*inputs)
    path = Path(plan['config']['environment']['root']) / relative
    path.write_bytes(path.read_bytes() + b' ')
    assert study.audit(plan)['status'] == 'failed'


def test_audit_binds_code_provenance_dependencies_and_complete_directory_membership(inputs, monkeypatch):
    plan = study.freeze(*inputs)
    source = Path(plan['config']['environment']['source'])
    added = source / 'src/appworld/extra.py'
    added.write_text('NEW = True\n', encoding='utf-8')
    assert study.audit(plan)['status'] == 'failed'
    added.unlink()
    provenance = Path(plan['config']['provenance_paths'][0])
    original = provenance.read_bytes()
    provenance.write_bytes(original + b' ')
    assert study.audit(plan)['status'] == 'failed'
    provenance.write_bytes(original)
    monkeypatch.setattr(study, '_dependencies', lambda _: {'python_version': 'changed', 'distributions': []})
    assert study.audit(plan)['status'] == 'failed'


def test_private_ground_truth_is_outside_identity_and_order_is_recomputed(inputs):
    plan = study.freeze(*inputs)
    private = Path(plan['config']['environment']['root']) / 'data/tasks/aaaa_1/ground_truth/do-not-read'
    private.write_text('private changed', encoding='utf-8')
    assert study.audit(plan)['status'] == 'ok'
    assert not any('ground_truth' in row['name'] for row in plan['data'])
    plan['schedule'][0], plan['schedule'][1] = plan['schedule'][1], plan['schedule'][0]
    plan['plan_sha256'] = fingerprint({key: value for key, value in plan.items() if key != 'plan_sha256'})
    assert study.audit(plan)['status'] == 'failed'


def test_complete_formats_cannot_be_truncated_to_fit(inputs):
    bank, sources, tasks, config = inputs
    config['max_memory_chars'] = 1
    with pytest.raises(ValueError, match='complete'):
        study.freeze(bank, sources, tasks, config)


def test_unknown_usage_stops_future_episodes_and_never_becomes_zero_or_a_loss(inputs, tmp_path, monkeypatch):
    seen = fake_runner(monkeypatch, lambda config: {'unknown': True, 'status': 'provider_failure'})
    plan = study.freeze(*inputs)
    report = study.run(plan, tmp_path / 'run')
    assert report['status'] == 'incomplete' and len(seen) == 1
    assert len(report['missing_episodes']) == 9
    arm = plan['schedule'][0]['arm']
    assert report['arms'][arm]['measured_episodes'] == 0
    assert report['arms'][arm]['total_tokens'] is None
    assert report['arms'][arm]['correct_episodes'] == 0
    assert report['arms'][arm]['status_counts'] == {'infrastructure_failure': 1}
    assert all(row['paired_episodes'] == 0 for row in report['paired_vs_no_memory'].values())


def test_exception_is_archived_without_retry_and_can_be_analyzed(inputs, tmp_path, monkeypatch):
    seen = fake_runner(monkeypatch, lambda config: RuntimeError('do not retain sensitive exception detail'))
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    report = study.run(plan, out)
    assert report['status'] == 'incomplete' and len(seen) == 1
    record = read(out / 'episodes' / plan['schedule'][0]['episode_id'] / 'study-record.json')
    assert record['run_error_type'] == 'RuntimeError'
    assert 'sensitive exception detail' not in json.dumps(record)
    assert report == study.analyze(out)


def test_budget_stops_are_measured_and_do_not_abort_the_study(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch, lambda config: {'status': 'budget_exhausted', 'success': False})
    report = study.run(study.freeze(*inputs), tmp_path / 'run')
    assert report['status'] == 'ok'
    for arm in study.ARMS:
        assert report['arms'][arm]['measured_episodes'] == 2
        assert report['arms'][arm]['correct_episodes'] == 0
    assert report['paired_vs_no_memory']['RULE']['paired_episodes'] == 2


@pytest.mark.parametrize('name', ['config.json', 'actor.json', 'score.json', 'calls/001/response.json',
                                'memory-events.jsonl', 'adapter.py'])
def test_analyze_rejects_any_changed_episode_artifact(inputs, tmp_path, monkeypatch, name):
    fake_runner(monkeypatch)
    out = tmp_path / 'run'
    plan = study.freeze(*inputs)
    study.run(plan, out)
    path = out / 'episodes' / plan['schedule'][0]['episode_id'] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError, match='artifact hash'):
        study.analyze(out)


def reseal(directory):
    record = read(directory / 'study-record.json')
    record['artifacts'] = study._artifacts(directory)
    record['record_sha256'] = fingerprint({key: value for key, value in record.items()
                                           if key != 'record_sha256'})
    write(directory / 'study-record.json', record)


@pytest.mark.parametrize('change', ['tokens', 'apis', 'score'])
def test_analysis_recomputes_raw_costs_and_native_grade_after_forged_wrapper(inputs, tmp_path, monkeypatch, change):
    fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    study.run(plan, out)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    actor = read(directory / 'actor.json')
    result = read(directory / 'episode.json')
    if change in ('tokens', 'apis'):
        if change == 'tokens':
            actor['usage']['total_tokens'] = 0
        else:
            actor['native_api_calls'] = 0
        write(directory / 'actor.json', actor)
        result['actor'] = actor
    else:
        grade = read(directory / 'score.json')
        grade['success'] = False
        write(directory / 'score.json', grade)
        result['native_score'] = grade
        result['task_success'] = False
    write(directory / 'episode.json', result)
    reseal(directory)
    with pytest.raises(ValueError, match='raw calls|native success'):
        study.analyze(out)


def test_analysis_is_independent_of_original_source_and_data_locations(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    report = study.run(plan, out)
    Path(plan['config']['environment']['source']).rename(tmp_path / 'moved-source')
    Path(plan['config']['environment']['root']).rename(tmp_path / 'moved-runtime')
    Path(plan['source_root']).rename(tmp_path / 'moved-traces')
    assert report == study.analyze(out)


def test_seed_average_then_task_group_average_avoids_counting_instances_as_independent(inputs, tmp_path, monkeypatch):
    bank, sources, tasks, config = inputs
    first = tasks['tasks'][0]
    for task_id in ('aaaa_2', 'bbbb_1'):
        task = deepcopy(first)
        task.update(task_id=task_id, task_group_id=task_id.rsplit('_', 1)[0])
        tasks['tasks'].append(task)

    def outcome(value):
        success = (value['memory']['arm'] == 'RULE' and
                   (value['task_id'] == 'bbbb_1' or (value['task_id'] == 'aaaa_1' and value['seed'] == 17)))
        return {'success': success}

    fake_runner(monkeypatch, outcome)
    report = study.run(study.freeze(bank, sources, tasks, config), tmp_path / 'run')
    comparison = report['paired_vs_no_memory']['RULE']
    assert report['target_tasks'] == 3 and report['independent_groups'] == 2
    assert comparison['paired_episodes'] == 6 and comparison['paired_groups'] == 2
    assert comparison['mean_task_success_delta'] == pytest.approx(0.5)
    assert comparison['mean_group_success_delta'] == pytest.approx(0.625)


def test_cli_incomplete_status_has_nonzero_exit(inputs, tmp_path, monkeypatch, capsys):
    fake_runner(monkeypatch, lambda config: {'unknown': True})
    plan = study.freeze(*inputs)
    plan_path = tmp_path / 'plan.json'
    write(plan_path, plan)
    out = tmp_path / 'run'
    assert study.main(['run', '--plan', str(plan_path), '--out', str(out)]) == 1
    assert json.loads(capsys.readouterr().out)['status'] == 'incomplete'
    assert study.main(['analyze', '--run', str(out)]) == 1
    assert json.loads(capsys.readouterr().out)['status'] == 'incomplete'


def test_actual_doc_gate_opportunity_and_delivery_receipts_are_separate(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch, lambda config: {'docs': True})
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    report = study.run(plan, out)
    for arm in study.ARMS:
        assert report['arms'][arm]['opportunities'] == 2
        assert report['arms'][arm]['delivered_calls'] == (0 if arm == 'NO_MEMORY' else 2)
    for entry in plan['schedule']:
        directory = out / 'episodes' / entry['episode_id']
        first = read(directory / 'calls/001/request.json')
        second = read(directory / 'calls/002/request.json')
        brief = plan['rendered'][entry['task_index']]['arms'][entry['arm']]
        assert first['messages'][-1]['content'] == 'public instruction'
        assert second['messages'][-1]['content'] == 'current native observations' + brief
    assert report['paired_vs_no_memory']['RULE']['exposed_pairs'] == 2


def test_partial_completed_seed_pairs_survive_an_infrastructure_failure(inputs, tmp_path, monkeypatch):
    seen = fake_runner(monkeypatch, lambda config: {'unknown': config['seed'] == 29})
    report = study.run(study.freeze(*inputs), tmp_path / 'run')
    assert len(seen) == 6 and report['status'] == 'incomplete'
    assert all(row['paired_episodes'] == 1 for row in report['paired_vs_no_memory'].values())
    assert len(report['missing_episodes']) == 4


def test_running_environment_drift_invalidates_result_and_stops_the_next_episode(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch)
    original = study.appworld_episode.run

    def drift(config, out):
        result = original(config, out)
        changed = Path(config['environment']['root']) / 'data/base_dbs/supervisor.db'
        changed.write_bytes(changed.read_bytes() + b' changed during execution')
        return result

    monkeypatch.setattr(study.appworld_episode, 'run', drift)
    plan = study.freeze(*inputs)
    report = study.run(plan, tmp_path / 'run')
    assert report['status'] == 'incomplete' and report['recorded_episodes'] == 1
    assert report['episodes'][0]['task_success'] is None
    assert report['episodes'][0]['environment_identity_verified'] is False
    assert report['episodes'][0]['infrastructure_error_type'] == 'FrozenEnvironmentDrift'


def test_analysis_checks_actual_request_model_and_single_call_allowance(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    study.run(plan, out)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    request = read(directory / 'calls/001/request.json')
    request['model'] = 'different-provider-model'
    write(directory / 'calls/001/request.json', request)
    events = study._json_lines(directory / 'memory-events.jsonl')
    events[-1]['request_sha256'] = fingerprint(request)
    (directory / 'memory-events.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in events),
                                                    encoding='utf-8')
    reseal(directory)
    with pytest.raises(ValueError, match='frozen model'):
        study.analyze(out)


def test_raw_usage_cannot_hide_an_output_overflow_behind_a_false_actor_flag(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    study.run(plan, out)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    response = read(directory / 'calls/001/response.json')
    response['usage'] = {'prompt_tokens': 10, 'completion_tokens': 101, 'total_tokens': 111}
    write(directory / 'calls/001/response.json', response)
    actor = read(directory / 'actor.json')
    actor['usage'] = {'input_tokens': 10, 'output_tokens': 101, 'total_tokens': 111}
    write(directory / 'actor.json', actor)
    wrapper = read(directory / 'episode.json')
    wrapper['actor'] = actor
    write(directory / 'episode.json', wrapper)
    reseal(directory)
    with pytest.raises(ValueError, match='raw calls'):
        study.analyze(out)


def test_analyze_rejects_self_consistent_but_unfrozen_helper_snapshot(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch)
    plan = study.freeze(*inputs)
    out = tmp_path / 'run'
    study.run(plan, out)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    dependency = directory / 'code/scripts/appworld_memory.py'
    dependency.write_bytes(dependency.read_bytes() + b'\nUNFROZEN = True\n')
    implementation = read(directory / 'implementation.json')
    implementation['adapter_dependencies']['code/scripts/appworld_memory.py'] = episode.digest(dependency)
    write(directory / 'implementation.json', implementation)
    reseal(directory)
    with pytest.raises(ValueError, match='frozen implementation'):
        study.analyze(out)


def test_actor_summary_loss_preserves_known_delivered_memory_and_unknown_api_total(inputs, tmp_path, monkeypatch):
    fake_runner(monkeypatch, lambda config: {'docs': True})
    original = study.appworld_episode.run

    def interrupted(config, out):
        original(config, out)
        for name in ('actor.json', 'episode.json', 'score.json'):
            (Path(out) / name).unlink()
        raise KeyboardInterrupt()

    monkeypatch.setattr(study.appworld_episode, 'run', interrupted)
    plan = study.freeze(*inputs)
    # Select a known content arm for this interruption without changing schedule.
    first = plan['schedule'][0]['arm']
    report = study.run(plan, tmp_path / 'run')
    assert report['status'] == 'incomplete'
    assert report['arms'][first]['opportunities'] == 1
    assert report['arms'][first]['delivered_calls'] == (0 if first == 'NO_MEMORY' else 1)
    assert report['arms'][first]['native_api_calls'] is None
    assert report['arms'][first]['known_partial_native_api_calls'] == 3


def test_missing_live_credentials_fail_explicitly_without_an_episode_attempt(inputs, tmp_path, monkeypatch):
    bank, sources, tasks, config = inputs
    config['model'].pop('responses')
    config['model'].update(mode='live', base_url='https://example.invalid/v1',
                            api_key_env='EGAB_STUDY_TEST_MISSING_CREDENTIAL', proxy_env=None)
    monkeypatch.delenv('EGAB_STUDY_TEST_MISSING_CREDENTIAL', raising=False)
    seen = fake_runner(monkeypatch)
    report = study.run(study.freeze(bank, sources, tasks, config), tmp_path / 'run')
    assert report['status'] == 'incomplete' and seen == []
    assert report['episodes'][0]['infrastructure_error_type'] == 'MissingCredentialEnvironment'
