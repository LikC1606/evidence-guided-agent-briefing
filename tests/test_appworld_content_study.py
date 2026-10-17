"""Campaign stopping, immutable inputs and scorer isolation without AppWorld."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from scripts import appworld_content_actor as actor
from scripts import appworld_content_analysis as analysis
from scripts import appworld_content_probe as probe
from scripts import appworld_content_protocol as protocol
from scripts import appworld_content_study as study
from scripts import appworld_episode as episode
from scripts.operation_memory import fingerprint
from test_appworld_content_protocol import bare, plan_fixture as protocol_fixture
from test_appworld_prefix import source_episode


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def seal(plan):
    plan['plan_sha256'] = fingerprint({key: value for key, value in plan.items() if key != 'plan_sha256'})
    return plan


@pytest.fixture
def live_plan(protocol_fixture):
    original = protocol_fixture
    plan = {key: deepcopy(original[key]) for key in ('targets', 'rendered', 'content', 'schedule',
        'environment', 'limits', 'replay_wall_seconds', 'guard_helper_path', 'identities')}
    plan.update(schema=study.SCHEMA, policies=deepcopy(study.POLICIES),
        protocol_plan_path='/original/plan.json', protocol_plan_sha256=original['plan_sha256'],
        preflight_path='/original/preflight.json', preflight_sha256='b' * 64,
        expected_boundaries={}, expected_requests={})
    for name in ('appworld_content_study.py', 'appworld_content_actor.py', 'appworld_content_analysis.py'):
        plan['identities']['code'].append(protocol._identity(Path(study.__file__).with_name(name), name))
    for entry in plan['schedule']:
        capsule = plan['targets'][entry['task_index']]['prefix']
        messages = probe._expected_messages(capsule, plan['rendered'][entry['arm']])
        budget = probe._request_budget(capsule, plan['limits'], capsule['source_model'], messages,
                                       plan['rendered'][entry['arm']])
        plan['expected_requests'][entry['episode_id']] = probe._expected_request(capsule['source_model'], messages, budget)
        state = {'public_fixture': entry['task_index']}
        plan['expected_boundaries'][entry['episode_id']] = {'state': state, 'state_sha256': fingerprint(state),
                                                         'prefix_sha256': capsule['prefix_sha256']}
    return seal(plan)


@pytest.mark.parametrize('mutation', ['none', 'reorder', 'duplicate_arm', 'missing_negative',
                                     'request', 'state', 'unbound_actor', 'fingerprint'])
def test_contract_rejects_request_state_schedule_and_executable_drift(live_plan, mutation):
    plan = deepcopy(live_plan)
    first = plan['schedule'][0]['episode_id']
    if mutation == 'none':
        study.validate_plan(plan, check_files=False)
        return
    if mutation == 'reorder':
        plan['schedule'][0], plan['schedule'][1] = plan['schedule'][1], plan['schedule'][0]
    elif mutation == 'duplicate_arm':
        plan['schedule'][1] = deepcopy(plan['schedule'][0])
    elif mutation == 'missing_negative':
        plan['schedule'] = plan['schedule'][:4]
    elif mutation == 'request':
        plan['expected_requests'][first]['max_tokens'] += 1
    elif mutation == 'state':
        plan['expected_boundaries'][first]['state']['public_fixture'] = 'changed'
    elif mutation == 'unbound_actor':
        plan['identities']['code'] = [row for row in plan['identities']['code']
                                      if Path(row['path']).name != 'appworld_content_actor.py']
    if mutation != 'fingerprint':
        seal(plan)
    else:
        plan['plan_sha256'] = 'f' * 64
    with pytest.raises(ValueError):
        study.validate_plan(plan, check_files=False)


def score_fixture(plan, entry, actor_pid=100, scorer_pid=200, success=False):
    return {'schema': 'egab.appworld_score.v1', 'status': 'scored', 'plan_sha256': plan['plan_sha256'],
        'task_id': plan['targets'][entry['task_index']]['task_id'], 'pid': scorer_pid,
        'actor_was_closed': True, 'provider_credential_present': False, 'network_attempts': 0,
        'num_tests': 4, 'total': 4, 'pass': 4 if success else 2, 'fail': 0 if success else 2,
        'has_full_count': True, 'success': success}


@pytest.mark.parametrize('mutation', ['none', 'same_pid', 'credential', 'network', 'partial', 'success'])
def test_independent_score_requires_full_counts_and_isolation(tmp_path, live_plan, mutation):
    entry = live_plan['schedule'][0]
    result = score_fixture(live_plan, entry)
    if mutation == 'same_pid':
        result['pid'] = 100
    elif mutation == 'credential':
        result['provider_credential_present'] = True
    elif mutation == 'network':
        result['network_attempts'] = 1
    elif mutation == 'partial':
        result['total'] = 3
    elif mutation == 'success':
        result['success'] = True
    write(tmp_path / 'score.json', result)
    if mutation == 'none':
        assert study._verify_score(live_plan, entry, tmp_path, 100, 200)['success'] is False
    else:
        with pytest.raises(ValueError):
            study._verify_score(live_plan, entry, tmp_path, 100, result['pid'])


@pytest.mark.parametrize('outcome', ['step_limit', 'budget_exhausted', 'provider_failure', 'raw_failure'])
def test_task_failure_continues_but_provider_or_raw_failure_stops(tmp_path, live_plan, monkeypatch, outcome):
    plan = live_plan
    monkeypatch.setattr(study, 'load_plan', lambda path: deepcopy(plan))
    monkeypatch.setattr(study, '_readiness', lambda path, value: {'readiness_sha256': 'd' * 64})
    key = plan['targets'][0]['prefix']['source_model']['api_key_env']
    monkeypatch.setattr(study, '_credentials', lambda *args: {key: 'disposable-fixture-credential'})
    monkeypatch.setattr(study, '_verify_live_evidence', lambda *args: None)
    invocations = []

    def commands(value, path, directory, entry_id, **kwargs):
        return ('actor', directory, entry_id), ('score', directory, entry_id)

    def process(command, environment, log, timeout):
        kind, directory, entry_id = command
        invocations.append(kind)
        entry = study._entry(plan, entry_id)
        if kind == 'actor':
            assert environment[key] == 'disposable-fixture-credential'
            write(directory / 'actor.json', {'world_closed': True, 'status': outcome,
                  'stop_campaign': outcome == 'provider_failure'})
            return {'pid': 100, 'returncode': int(outcome == 'provider_failure'), 'timed_out': False}
        assert key not in environment
        write(directory / 'score.json', score_fixture(plan, entry))
        return {'pid': 200, 'returncode': 0, 'timed_out': False}

    def analyze(directory, verify=True):
        rows = study._lines(directory / 'progress.jsonl')
        if outcome == 'raw_failure' and verify:
            raise ValueError('fixture raw receipt differs')
        return {'status': 'ok' if len(rows) == 8 else 'partial' if verify else 'unverified',
                'records': [{**row, 'raw_verified': verify} for row in rows]}

    monkeypatch.setattr(study, '_commands', commands)
    monkeypatch.setattr(study, '_process', process)
    monkeypatch.setattr(analysis, 'analyze', analyze)
    directory = tmp_path / 'campaign'
    result = study.run(tmp_path / 'plan.json', tmp_path / 'readiness.json', directory)
    records = episode.read(directory / 'run-records.json')['records']
    if outcome in ('provider_failure', 'raw_failure'):
        assert invocations == ['actor', 'score']
        assert records[0]['status'] == 'failed'
        assert [row['status'] for row in records[1:]] == ['not_started'] * 7
        if outcome == 'raw_failure':
            assert result['status'] == 'unverified' and result['analysis_errors']
    else:
        assert invocations == ['actor', 'score'] * 8
        assert all(row['status'] == 'completed' for row in records)
        assert result['status'] == 'ok'


def test_interrupted_process_is_terminated_and_reaped(tmp_path, monkeypatch):
    original = subprocess.Popen
    created = []

    def launch(*args, **kwargs):
        process = original(*args, **kwargs)
        created.append(process)
        wait = process.wait
        calls = 0

        def interrupted(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 1:
                raise KeyboardInterrupt()
            return wait(*args, **kwargs)

        process.wait = interrupted
        return process

    monkeypatch.setattr(subprocess, 'Popen', launch)
    with pytest.raises(KeyboardInterrupt):
        study._process([sys.executable, '-I', '-c', 'import time; time.sleep(30)'],
                       {'PATH': '/usr/bin:/bin'}, tmp_path / 'child.log', 30)
    assert len(created) == 1 and created[0].poll() is not None
    with pytest.raises(ProcessLookupError):
        os.kill(created[0].pid, 0)


def test_configured_key_is_the_only_credential_in_child_environment(tmp_path, live_plan, monkeypatch):
    monkeypatch.setenv('OPENAI_API_KEY', 'unrelated-do-not-inherit')
    monkeypatch.setenv('HTTP_PROXY', 'http://unrelated.invalid')
    key = live_plan['targets'][0]['prefix']['source_model']['api_key_env']
    live = actor.child_environment(live_plan, tmp_path, {key: 'fixture'})
    score = actor.child_environment(live_plan, tmp_path)
    assert live[key] == 'fixture' and key not in score
    assert not {'OPENAI_API_KEY', 'HTTP_PROXY'} & (set(live) | set(score))


@pytest.mark.parametrize('mutation', ['none', 'native_api', 'checkpoint', 'guard', 'claim', 'data'])
def test_host_evidence_rejects_changed_native_log_checkpoint_guard_or_identity(tmp_path, live_plan, monkeypatch, mutation):
    entry = live_plan['schedule'][0]
    directory = tmp_path / 'episode-evidence'
    config = actor.base_config(live_plan, entry, directory)
    data = Path(live_plan['environment']['root']) / 'data'
    data.mkdir(parents=True, exist_ok=True)
    (directory / 'runtime').mkdir(parents=True)
    (directory / 'runtime/data').symlink_to(data, target_is_directory=True)
    write(directory / 'config.json', config)
    write(directory / 'actor.json', {'pid': 1234, 'entry_id': entry['episode_id'], 'probe_only': False,
                                     'experiment_name': config['experiment_name']})
    claim = {'pid': 1234, 'entry_id': entry['episode_id'], 'plan_sha256': live_plan['plan_sha256'],
             'probe_only': False, 'model_credential_present_at_start': True}
    write(directory / 'actor-claim.json', claim)
    write(directory / 'plan-audits.json', {phase: {'status': 'ok', 'plan_sha256': live_plan['plan_sha256']}
                                          for phase in ('before', 'after')})
    episode.append(directory / 'guard.jsonl', {'event': 'start', 'pid': 1234})
    checkpoint = directory / 'replay/checkpoint/state.json'
    write(checkpoint, {'public': 'fixture'})
    write(directory / 'prefix-boundary.json', {'state': {'checkpoint_files': {'state.json': episode.digest(checkpoint)}}})
    call = {'method': 'get', 'url': '/api_docs/api_doc', 'data': {'app_name': 'spotify', 'api_name': 'login'}}
    episode.append(directory / 'actions.jsonl', {'native_api_calls': [call]})
    log = episode.native_task_path(config) / 'logs/api_calls.jsonl'
    log.parent.mkdir(parents=True)
    episode.append(log, call)
    monkeypatch.setattr(study, '_verify_runtime', lambda *args: None)
    if mutation == 'native_api':
        episode.append(log, call)
    elif mutation == 'checkpoint':
        write(checkpoint, {'public': 'changed'})
    elif mutation == 'guard':
        episode.append(directory / 'guard.jsonl', {'event': 'blocked', 'kind': 'network'})
    elif mutation == 'claim':
        write(directory / 'actor-claim.json', {**claim, 'pid': 999})
    elif mutation == 'data':
        (directory / 'runtime/data').unlink()
        (directory / 'runtime/data').mkdir()
    if mutation == 'none':
        study._verify_live_evidence(live_plan, entry, directory, 1234)
    else:
        with pytest.raises(ValueError):
            study._verify_live_evidence(live_plan, entry, directory, 1234)
