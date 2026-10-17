"""Freeze and run the four-arm native AppWorld continuation diagnostic.

The older content protocol and offline preflight remain immutable inputs.
Actors and scorers run separately; aggregate grading never enters an actor.
"""
from __future__ import annotations

import argparse
import contextlib
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import appworld_content_protocol as protocol
from scripts import appworld_content_probe as probe
from scripts import appworld_episode as episode
from scripts.operation_memory import fingerprint

SCHEMA = 'egab.appworld_content_live_plan.v1'
RUN_SCHEMA = 'egab.appworld_content_live_run.v1'
READINESS_SCHEMA = 'egab.appworld_content_live_readiness.v1'
POLICIES = {
    'transport_retries': 0,
    'provider_seed_forwarded': False,
    'response_model': 'Exact original configured model; reject before its action on missing or different model.',
    'first_request': 'Exact equality with the original offline captured request, including full advice and output cap.',
    'boundary': 'Exact checkpoint hashes, Python RNG, namespace, native messages/API sequence, counters and remaining budgets before any new request.',
    'normal_outcomes': ['supervisor_complete', 'step_limit', 'budget_exhausted'],
    'stop': 'Stop all subsequent entries on provider/usage/model/identity/guard/infra/scorer/raw-accounting failure. Preserve every attempt and all eight planned entries. No retry, replacement, model switch or reselection.',
    'ordinary_failure': 'A normally closed actor with a valid budget/task failure is independently scored, kept in the denominator, and does not stop later entries.',
    'accounting': 'Historical logical cost plus new provider usage; reconstruction separately. Missing usage remains unknown with known partial cost. Cached/reasoning tokens are subsets. Dollars unknown.',
    'api_bytes': 'Report actual dispatcher response.content bytes and canonical compact result JSON UTF-8 bytes separately, including errors and documentation. Exclude authentication payloads from exported values and both totals. Neither metric is HTTP traffic or model tokens.',
    'scorer': 'Separate isolated process after a closed actor; no provider credentials or network. Only aggregate native pass/fail/total/full_count/success exported.',
    'readiness': 'Before live execution require all eight new actor probe-only reconstructions and request captures plus one independent scorer smoke; retain failures outside the live attempts.',
    'scope': 'Two known development tasks, one same-scenario exception and one negative regression. Manually pinned advice; SOURCE versus DOC identifies framing only.',
    'reserved_fire_records_used': 0,
}
_FIELDS = {'schema', 'policies', 'protocol_plan_path', 'protocol_plan_sha256', 'preflight_path',
           'preflight_sha256', 'expected_boundaries', 'expected_requests', 'targets', 'rendered',
           'content', 'schedule', 'environment', 'limits', 'replay_wall_seconds',
           'guard_helper_path', 'identities', 'plan_sha256'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _write(path, value):
    protocol.write(path, value)


def _lines(path):
    return probe._read_lines(path) if Path(path).is_file() else []


def _audit_original(preflight, original):
    _require(preflight.get('status') == 'ok' and preflight.get('plan_sha256') == original['plan_sha256']
             and preflight.get('verified_entries') == 8 and preflight.get('provider_calls') == 0,
             'a complete original zero-provider preflight is required')
    _require(preflight.get('preflight_sha256') == fingerprint(
        {k: v for k, v in preflight.items() if k != 'preflight_sha256'}), 'invalid original preflight fingerprint')
    boundaries, requests = {}, {}
    _require(len(preflight['records']) == len(original['schedule']) == 8, 'original schedule is incomplete')
    for entry, row in zip(original['schedule'], preflight['records']):
        _require(all(row[k] == v for k, v in entry.items()) and row['status'] == 'verified',
                 'original preflight differs from its frozen schedule')
        verification = probe._verify_case(original, entry, Path(row['directory']), row['pid'])
        _require(verification == row['verification'], 'original raw verification differs')
        boundaries[entry['episode_id']] = verification['boundary']
        requests[entry['episode_id']] = episode.read(Path(row['directory']) / 'capture/calls/001/request.json')
    for index in range(len(original['targets'])):
        states = [boundaries[entry['episode_id']]['state'] for entry in original['schedule']
                  if entry['task_index'] == index]
        _require(len(states) == 4 and all(state == states[0] for state in states),
                 'the four original arms have different reconstruction states')
    return boundaries, requests


def validate_plan(plan, *, check_files=True):
    protocol._sealed(plan)
    _require(set(plan) == _FIELDS and plan['schema'] == SCHEMA and plan['policies'] == POLICIES,
             'invalid live content study contract')
    original = protocol.load_plan(plan['protocol_plan_path']) if check_files else None
    if original is not None:
        _require(original['plan_sha256'] == plan['protocol_plan_sha256'], 'original protocol changed')
        for name in ('targets', 'rendered', 'content', 'schedule', 'environment', 'limits',
                     'replay_wall_seconds', 'guard_helper_path'):
            _require(original[name] == plan[name], 'live plan changed original ' + name)
        old_preflight = episode.read(plan['preflight_path'])
        _require(old_preflight['preflight_sha256'] == plan['preflight_sha256'], 'original preflight changed')
        boundaries, requests = _audit_original(old_preflight, original)
        _require(boundaries == plan['expected_boundaries'] and requests == plan['expected_requests'],
                 'frozen live boundaries or requests differ from the original captures')
    _require(len(plan['schedule']) == 8 and len(plan['targets']) == 2, 'live study must retain all eight entries')
    _require(plan['schedule'] == protocol._schedule(plan['targets'])
             and [target['task_id'] for target in plan['targets']] == ['692c77d_2', 'aa8502b_2']
             and set(plan['rendered']) == set(protocol.ARMS) and plan['rendered']['NO_MEMORY'] == '',
             'live study changed the frozen tasks, order or arms')
    _require(set(plan['expected_boundaries']) == set(plan['expected_requests'])
             == {e['episode_id'] for e in plan['schedule']}, 'missing frozen boundary/request binding')
    protocol._check_identities(plan['identities'], check_files=check_files)
    protocol._data_binding(plan['environment'], plan['identities'])
    code = {r['path']: r for r in plan['identities']['code']}
    for name in ('appworld_content_study.py', 'appworld_content_actor.py', 'appworld_content_analysis.py'):
        _require(str(Path(__file__).with_name(name).resolve()) in code, 'unbound executable: ' + name)
    for entry in plan['schedule']:
        target = plan['targets'][entry['task_index']]
        capsule = target['prefix']
        protocol.remaining(capsule, plan['limits'])
        boundary = plan['expected_boundaries'][entry['episode_id']]
        messages = probe._expected_messages(capsule, plan['rendered'][entry['arm']])
        budget = probe._request_budget(capsule, plan['limits'], capsule['source_model'], messages,
                                        plan['rendered'][entry['arm']])
        _require(boundary['prefix_sha256'] == capsule['prefix_sha256']
                 and boundary['state_sha256'] == fingerprint(boundary['state'])
                 and plan['expected_requests'][entry['episode_id']] == probe._expected_request(
                     capsule['source_model'], messages, budget), 'invalid frozen first continuation request')


def freeze(protocol_path, preflight_path, out):
    protocol_path, preflight_path, out = [Path(p).resolve() for p in (protocol_path, preflight_path, out)]
    original = protocol.load_plan(protocol_path)
    preflight = episode.read(preflight_path)
    boundaries, requests = _audit_original(preflight, original)
    identities = deepcopy(original['identities'])
    for name in ('appworld_content_study.py', 'appworld_content_actor.py', 'appworld_content_analysis.py'):
        identities['code'].append(protocol._identity(Path(__file__).with_name(name), 'egab/scripts/' + name))
    for name, path in (('live-input-protocol.json', protocol_path), ('live-input-preflight.json', preflight_path)):
        identities['provenance'].append(protocol._identity(path, name))
    plan = {'schema': SCHEMA, 'policies': deepcopy(POLICIES), 'protocol_plan_path': str(protocol_path),
            'protocol_plan_sha256': original['plan_sha256'], 'preflight_path': str(preflight_path),
            'preflight_sha256': preflight['preflight_sha256'], 'expected_boundaries': boundaries,
            'expected_requests': requests, 'identities': identities,
            **{k: deepcopy(original[k]) for k in ('targets', 'rendered', 'content', 'schedule',
                 'environment', 'limits', 'replay_wall_seconds', 'guard_helper_path')}}
    plan['plan_sha256'] = fingerprint(plan)
    validate_plan(plan)
    out.mkdir(parents=True, exist_ok=False)
    for category in ('code', 'provenance'):
        for row in identities[category]:
            destination = out / category / row['name']
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(row['path'], destination)
            _require(episode.digest(destination) == row['sha256'], 'identity drift while archiving')
    _write(out / 'plan.json', plan)
    return plan


def load_plan(path):
    path = Path(path).resolve()
    plan = episode.read(path)
    validate_plan(plan)
    for category in ('code', 'provenance'):
        for row in plan['identities'][category]:
            _require(episode.digest(path.parent / category / row['name']) == row['sha256'],
                     'live executable/provenance archive differs: ' + row['name'])
    return plan


def _entry(plan, entry_id):
    matches = [e for e in plan['schedule'] if e['episode_id'] == entry_id]
    _require(len(matches) == 1, 'entry is outside the frozen schedule')
    return matches[0]


def score(plan_path, out, entry_id):
    """Trusted evaluator process; suppress private test details in both streams."""
    plan = load_plan(plan_path)
    entry = _entry(plan, entry_id)
    out = Path(out).resolve()
    config, actor = episode.read(out / 'config.json'), episode.read(out / 'actor.json')
    target = plan['targets'][entry['task_index']]
    episode.validate(config)
    _require(sys.flags.isolated and sys.flags.dont_write_bytecode, 'scorer requires -I -B')
    _require(actor['world_closed'] is True and actor['task_id'] == target['task_id']
             and actor['plan_sha256'] == plan['plan_sha256'] and config['task_id'] == target['task_id']
             and config['model'] == target['prefix']['source_model']
             and config['limits'] == plan['limits'] and config['seed'] == entry['seed']
             and config['experiment_name'] == actor['experiment_name']
             and actor['pid'] != os.getpid(), 'scoring requires a closed matching actor')
    _require(not os.environ.get(config['model']['api_key_env']), 'scorer inherited a provider credential')
    environment = config['environment']
    _require(Path(environment['root']) == out / 'runtime'
             and Path(environment['cache']) == out / 'cache'
             and all(environment[key] == plan['environment'][key] for key in ('source', 'python'))
             and (Path(environment['root']) / 'data').resolve()
                 == (Path(plan['environment']['root']) / 'data').resolve(), 'scorer runtime differs')
    os.environ.update(APPWORLD_ROOT=environment['root'], APPWORLD_CACHE=environment['cache'])
    helper = probe._helper(plan['guard_helper_path'])
    # Scoring intentionally reads private evaluation code; prohibit network instead.
    import socket
    network_attempts = []

    def deny(*args, **kwargs):
        network_attempts.append(True)
        raise RuntimeError('scorer network is disabled')

    socket.socket.connect = socket.socket.connect_ex = socket.create_connection = socket.getaddrinfo = deny
    runtime_out = out / 'score-runtime'
    runtime_out.mkdir(exist_ok=False)
    helper.verify_runtime(environment, runtime_out)
    from appworld import load_task_ids
    from appworld.evaluator import evaluate_task
    _require(config['task_id'] in load_task_ids('train'), 'only train development tasks may be scored')
    started = episode.clock()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        tracker, _ = evaluate_task(task_id=config['task_id'], experiment_name=config['experiment_name'],
                                   suppress_errors=True, save_report=False)
    full = tracker.num_tests > 0 and tracker.total_count == tracker.num_tests
    result = {'schema': 'egab.appworld_score.v1', 'status': 'scored',
              'task_id': config['task_id'], 'pid': os.getpid(),
              'plan_sha256': plan['plan_sha256'], 'num_tests': tracker.num_tests, 'total': tracker.total_count,
              'pass': tracker.pass_count, 'fail': tracker.fail_count, 'has_full_count': full,
              'success': bool(tracker.success) if full else None, 'actor_was_closed': True,
              'provider_credential_present': False, 'network_attempts': len(network_attempts),
              'elapsed_seconds': episode.clock() - started,
              'scope': 'Independent native final-state aggregates; no test details exported'}
    load_plan(plan_path)
    _write(out / 'score.json', result)
    _require(not network_attempts and full and result['total'] == result['pass'] + result['fail'],
             'native scorer did not complete a full offline aggregate')
    return result


def _process(command, environment, log, timeout):
    with Path(log).open('x', encoding='utf-8') as stream:
        process = subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=stream, stderr=subprocess.STDOUT,
                                   cwd=Path(__file__).resolve().parents[1], start_new_session=True)
        timed_out = False
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            code = probe._stop_group(process)
        except BaseException:
            probe._stop_group(process)
            raise
    return {'pid': process.pid, 'returncode': code, 'timed_out': timed_out}


def _commands(plan, plan_path, directory, entry_id, *, probe_only=False):
    base = [plan['environment']['python'], '-I', '-B']
    actor = base + [str(Path(__file__).with_name('appworld_content_actor.py')), 'child',
        '--plan', str(plan_path), '--out', str(directory), '--entry-id', entry_id]
    if probe_only:
        actor.append('--probe-only')
    scorer = base + [str(Path(__file__).resolve()), 'score', '--plan', str(plan_path),
        '--out', str(directory), '--entry-id', entry_id]
    return actor, scorer


def _fresh_records(plan, out):
    return [{**entry, 'status': 'not_started', 'directory': str(out / 'episodes' / entry['episode_id'])}
            for entry in plan['schedule']]


def _verify_score(plan, entry, directory, actor_pid, scorer_pid):
    result = episode.read(directory / 'score.json')
    _require(result.get('schema') == 'egab.appworld_score.v1'
             and result.get('status') == 'scored'
             and result['plan_sha256'] == plan['plan_sha256']
             and result['task_id'] == plan['targets'][entry['task_index']]['task_id']
             and result['pid'] == scorer_pid and scorer_pid != actor_pid
             and result['actor_was_closed'] is True
             and result['provider_credential_present'] is False and result['network_attempts'] == 0
             and result['has_full_count'] is True
             and all(type(result[key]) is int and result[key] >= 0
                     for key in ('num_tests', 'total', 'pass', 'fail'))
             and result['num_tests'] > 0 and result['num_tests'] == result['total']
             and result['total'] == result['pass'] + result['fail']
             and type(result['success']) is bool and result['success'] == (result['fail'] == 0),
             'independent scorer aggregate, identity or isolation differs')
    return result


def _verify_runtime(plan, path):
    runtime = episode.read(path)
    interpreter = plan['identities']['interpreter']
    hashes = {str(Path(row['path']).resolve()): row['sha256'] for row in plan['identities']['code']}
    _require(runtime['status'] == 'verified' and runtime['python'] == interpreter['path']
             and runtime['python_sha256'] == interpreter['sha256']
             and runtime['source'] == str(Path(plan['environment']['source']).resolve())
             and set(runtime['modules']) == {'appworld', 'AppWorld', 'GroundTruth'}
             and all(hashes.get(str(Path(row['path']).resolve())) == row['sha256']
                     for row in runtime['modules'].values()), 'raw imported runtime differs')


def _case_probe(plan, entry, directory, pid):
    actor = episode.read(directory / 'actor.json')
    capsule = plan['targets'][entry['task_index']]['prefix']
    _require(actor['world_closed'] and actor['status'] == 'prefix_ready'
             and actor['pid'] == pid and actor['entry_id'] == entry['episode_id']
             and actor['plan_sha256'] == plan['plan_sha256'] and actor['probe_only'] is True
             and actor['generate_attempts'] == 1 and actor['benchmark_model_calls'] == 0
             and actor['provider_calls'] == 0 and actor['captured_requests'] == 1
             and actor['continuation_execute_attempts'] == 0
             and actor['prefix']['verified'] and actor['guard_attempts'] == probe.ZERO_GUARDS,
             'new actor probe did not close at the verified first request')
    request = episode.read(directory / 'calls/001/request.json')
    _require(request == plan['expected_requests'][entry['episode_id']], 'new live actor constructs a different request')
    boundary = actor['prefix']['boundary']
    _require(boundary['state'] == plan['expected_boundaries'][entry['episode_id']]['state']
             and boundary['state_sha256'] == fingerprint(boundary['state'])
             and boundary == episode.read(directory / 'prefix-boundary.json')
             and boundary['prefix_sha256'] == capsule['prefix_sha256'], 'new live actor reconstructs a different boundary')
    config = episode.read(directory / 'config.json')
    episode.validate(config)
    _require(config['task_id'] == capsule['task_id'] and config['seed'] == entry['seed']
             and config['model'] == capsule['source_model'] and config['limits'] == plan['limits']
             and config['experiment_name'] == actor['experiment_name']
             and config['environment'] == {**plan['environment'], 'root': str(directory / 'runtime'),
                                           'cache': str(directory / 'cache')}
             and episode.read(directory / 'native-messages.json') == capsule['next_messages'],
             'probe config or persistent native history differs')
    _require(episode.read(directory / 'actor-claim.json') == {
        'pid': pid, 'entry_id': entry['episode_id'], 'plan_sha256': plan['plan_sha256'],
        'probe_only': True, 'model_credential_present_at_start': False}
        and episode.read(directory / 'public-task.json') == capsule['public_task']
        and episode.read(directory / 'plan-audits.json') == {
            phase: {'status': 'ok', 'plan_sha256': plan['plan_sha256']} for phase in ('before', 'after')},
        'probe process claim or plan audits differ')
    _verify_runtime(plan, directory / 'runtime-identity.json')
    offline = episode.read(directory / 'calls/001/offline.json')
    _require(offline['sent'] is False and offline['provider_calls'] == 0
             and offline['provider_response_supplied'] is False and offline['response_simulated'] is False
             and offline['request_sha256'] == fingerprint(request)
             and offline['provider_usage'] == probe.ZERO_USAGE
             and not list((directory / 'calls').glob('*/send.json'))
             and not list((directory / 'calls').glob('*/error.json'))
             and not list((directory / 'calls').glob('*/events.jsonl'))
             and len(list((directory / 'calls').iterdir())) == 1, 'probe sent or simulated a provider call')
    actions = _lines(directory / 'actions.jsonl')
    _require(len(actions) == len(capsule['steps'])
             and all({key: action[key] for key in step['action']} == step['action']
                     and action['stage'] == 'replay' for step, action in zip(capsule['steps'], actions)),
             'probe did not reproduce exactly the historical actions')
    expected_calls = [call for step in capsule['steps'] for call in step['action']['native_api_calls']]
    for index, step in enumerate(capsule['steps'], 1):
        folder = directory / 'replay/calls' / f'{index:03d}'
        _require(episode.read(folder / 'request.json') == step['request']
                 and episode.read(folder / 'response.json') == step['raw_response']
                 and episode.read(folder / 'provenance.json')['provider_call'] is False,
                 'probe historical replay artifacts differ')
    native = episode.native_task_path(config) / 'logs'
    _require(_lines(native / 'api_calls.jsonl') == expected_calls
             and len(_lines(native / 'lm_calls.jsonl')) == len(capsule['steps'])
             and probe._checkpoint_files(directory / 'replay/checkpoint') == boundary['state']['checkpoint_files'],
             'probe native logs or checkpoint differ')
    events = _lines(directory / 'memory-events.jsonl')
    _require(len(events) == 1 and events[0]['opportunity'] is True
             and events[0]['brief'] == plan['rendered'][entry['arm']]
             and events[0]['request_sha256'] == fingerprint(request)
             and events[0]['original_messages_sha256'] == fingerprint(capsule['next_messages'])
             and actor['memory']['opportunities'] == 1
             and actor['memory']['delivered_calls'] == int(entry['arm'] != 'NO_MEMORY')
             and len(_lines(directory / 'guard.jsonl')) == 1
             and _lines(directory / 'guard.jsonl')[0]['event'] == 'start'
             and _lines(directory / 'guard.jsonl')[0]['pid'] == pid,
             'probe brief or guard receipts differ')
    _require(not (directory / 'calls/001/response.json').exists(), 'probe supplied a model response')
    return {'request_sha256': fingerprint(request), 'state_sha256': fingerprint(boundary['state']),
            'replayed_execute_attempts': capsule['consumed']['steps'],
            'replayed_native_api_calls': capsule['consumed']['native_api_calls']}


def _verify_live_evidence(plan, entry, directory, pid):
    """Check host evidence independently of actor summaries and cost receipts."""
    config, actor = episode.read(directory / 'config.json'), episode.read(directory / 'actor.json')
    _require(config['environment'] == {**plan['environment'], 'root': str(directory / 'runtime'),
                                      'cache': str(directory / 'cache')}
             and (directory / 'runtime/data').is_symlink()
             and (directory / 'runtime/data').resolve() == (Path(plan['environment']['root']) / 'data').resolve()
             and actor['pid'] == pid and actor['entry_id'] == entry['episode_id']
             and actor['probe_only'] is False and actor['experiment_name'] == config['experiment_name'],
             'live actor process, experiment or effective data binding differs')
    _require(episode.read(directory / 'actor-claim.json') == {
        'pid': pid, 'entry_id': entry['episode_id'], 'plan_sha256': plan['plan_sha256'],
        'probe_only': False, 'model_credential_present_at_start': True}
        and episode.read(directory / 'plan-audits.json') == {
            phase: {'status': 'ok', 'plan_sha256': plan['plan_sha256']} for phase in ('before', 'after')},
        'live process claim or identity audit differs')
    guards = _lines(directory / 'guard.jsonl')
    _require(len(guards) == 1 and guards[0]['event'] == 'start' and guards[0]['pid'] == pid,
             'live raw guard log contains an unexpected operation')
    _verify_runtime(plan, directory / 'runtime-identity.json')
    _verify_runtime(plan, directory / 'score-runtime/runtime-identity.json')
    boundary = episode.read(directory / 'prefix-boundary.json')
    _require(probe._checkpoint_files(directory / 'replay/checkpoint')
             == boundary['state']['checkpoint_files'], 'live raw reconstruction checkpoint differs')
    actions = _lines(directory / 'actions.jsonl')
    results = {row['api_call_index']: row for row in _lines(directory / 'api-results.jsonl')
               if row.get('api_call_index') is not None}
    atomic = [call for action in actions for call in action['native_api_calls']]
    tracked = [call for index, call in enumerate(atomic, 1)
               if results.get(index, {}).get('parameters', {}).get('track', True) is not False]
    native = episode.native_task_path(config) / 'logs/api_calls.jsonl'
    _require(_lines(native) == tracked, 'live native API log differs from tracked atomic calls')


def preflight(plan_path, out):
    from scripts.appworld_content_actor import child_environment
    plan_path, out = Path(plan_path).resolve(), Path(out).resolve()
    plan = load_plan(plan_path)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'process-logs').mkdir()
    records = _fresh_records(plan, out)
    for index, entry in enumerate(plan['schedule']):
        row = records[index]
        directory = Path(row['directory'])
        actor_cmd, score_cmd = _commands(plan, plan_path, directory, entry['episode_id'], probe_only=True)
        try:
            load_plan(plan_path)
            process = _process(actor_cmd, child_environment(plan, directory),
                               out / 'process-logs' / (entry['episode_id'] + '-actor.log'),
                               plan['replay_wall_seconds'] + 60)
            row.update(actor_pid=process['pid'], actor_returncode=process['returncode'],
                       actor_timed_out=process['timed_out'])
            _require(process['returncode'] == 0 and not process['timed_out'], 'native live-actor preflight failed')
            row['verification'] = _case_probe(plan, entry, directory, process['pid'])
            if index == 0:
                graded = _process(score_cmd, child_environment(plan, directory),
                                  out / 'process-logs' / (entry['episode_id'] + '-score.log'), 120)
                row.update(score_pid=graded['pid'], score_returncode=graded['returncode'],
                           score_timed_out=graded['timed_out'])
                _require(graded['returncode'] == 0 and not graded['timed_out']
                         and episode.read(directory / 'score.json')['has_full_count'], 'independent scorer smoke failed')
                _verify_score(plan, entry, directory, process['pid'], graded['pid'])
                _verify_runtime(plan, directory / 'score-runtime/runtime-identity.json')
            load_plan(plan_path)
            row['status'] = 'verified'
        except BaseException as exc:
            row.update(status='failed', error_type=type(exc).__name__, error=str(exc))
        episode.append(out / 'progress.jsonl', row)
        if row['status'] != 'verified':
            break
    complete = all(r['status'] == 'verified' for r in records)
    raw = {}
    for row in records:
        directory = Path(row['directory'])
        candidates = [directory / name for name in ('actor.json', 'config.json', 'actor-claim.json',
            'actions.jsonl', 'prefix-boundary.json', 'memory-events.jsonl', 'guard.jsonl', 'score.json',
            'api-observations.jsonl', 'api-results.jsonl', 'brief-receipts.jsonl', 'plan-audits.json',
            'runtime-identity.json', 'score-runtime/runtime-identity.json', 'native-messages.json', 'public-task.json')]
        candidates.extend((directory / 'calls').glob('*/*'))
        candidates.extend((directory / 'replay/calls').glob('*/*'))
        candidates.extend((directory / 'replay/checkpoint').rglob('*'))
        if (directory / 'config.json').is_file():
            native_logs = episode.native_task_path(episode.read(directory / 'config.json')) / 'logs'
            candidates.extend(native_logs / name for name in ('api_calls.jsonl', 'lm_calls.jsonl'))
        for path in candidates:
            if path.is_file():
                raw[str(path)] = episode.digest(path)
    result = {'schema': READINESS_SCHEMA, 'status': 'ok' if complete else 'failed',
              'plan_sha256': plan['plan_sha256'], 'plan_path': str(plan_path),
              'records': records, 'raw_artifacts': raw, 'provider_calls': 0,
              'scorer_calls': int((Path(records[0]['directory']) / 'score.json').is_file()),
              'scope': 'Disposable native live-code readiness only; not a formal comparison attempt'}
    result['readiness_sha256'] = fingerprint(result)
    _write(out / 'readiness.json', result)
    return result


def _readiness(path, plan):
    result = episode.read(path)
    protocol._sealed(result, 'readiness_sha256')
    _require(result.get('schema') == READINESS_SCHEMA and result.get('status') == 'ok'
             and result.get('plan_sha256') == plan['plan_sha256'] and result['provider_calls'] == 0
             and result['scorer_calls'] == 1 and len(result['records']) == 8,
             'complete native readiness under this exact live plan is required')
    for entry, row in zip(plan['schedule'], result['records']):
        _require(row['status'] == 'verified' and all(row[k] == v for k, v in entry.items()), 'readiness entry changed')
        _require(_case_probe(plan, entry, Path(row['directory']), row['actor_pid']) == row['verification'], 'readiness raw verification changed')
    first = result['records'][0]
    _verify_score(plan, plan['schedule'][0], Path(first['directory']), first['actor_pid'], first['score_pid'])
    _verify_runtime(plan, Path(first['directory']) / 'score-runtime/runtime-identity.json')
    _require(len({row['actor_pid'] for row in result['records']}) == 8
             and len({episode.read(Path(row['directory']) / 'config.json')['experiment_name']
                      for row in result['records']}) == 8, 'readiness reused an actor process or experiment')
    _require(all(episode.digest(p) == sha for p, sha in result['raw_artifacts'].items()), 'native readiness artifacts changed')
    return result


def _credentials(plan, provider_config=None):
    model = plan['targets'][0]['prefix']['source_model']
    value = os.environ.get(model['api_key_env'])
    if not value and provider_config:
        import tomllib
        try:
            with Path(provider_config).open('rb') as stream:
                config = tomllib.load(stream)
            provider = config['model_providers'][config['model_provider']]
            _require(config['model'] == model['name'] and provider['wire_api'] == model['wire_api']
                     and provider['base_url'] == model['base_url'], 'provider differs from the frozen contract')
            value = provider['experimental_bearer_token']
        except (OSError, KeyError, TypeError, ValueError):
            raise ValueError('configured provider does not match the frozen model/wire/endpoint') from None
    _require(isinstance(value, str) and bool(value.strip()), 'configured provider credential is empty')
    return {model['api_key_env']: value}


def run(plan_path, readiness_path, out, *, provider_config=None):
    from scripts.appworld_content_actor import child_environment
    from scripts.appworld_content_analysis import analyze
    plan_path, out = Path(plan_path).resolve(), Path(out).resolve()
    plan = load_plan(plan_path)
    readiness = _readiness(readiness_path, plan)
    credentials = _credentials(plan, provider_config)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'process-logs').mkdir()
    _write(out / 'plan.json', plan)
    _write(out / 'run.json', {'schema': RUN_SCHEMA, 'plan_sha256': plan['plan_sha256'],
        'run_id': uuid4().hex, 'plan_path': str(plan_path), 'readiness_path': str(Path(readiness_path).resolve()),
        'readiness_sha256': readiness['readiness_sha256'], 'started_utc': datetime.now(timezone.utc).isoformat()})
    records = _fresh_records(plan, out)
    for index, entry in enumerate(plan['schedule']):
        row, directory = records[index], Path(records[index]['directory'])
        actor_cmd, score_cmd = _commands(plan, plan_path, directory, entry['episode_id'])
        try:
            load_plan(plan_path)
            row['audit_before'] = 'ok'
            process = _process(actor_cmd, child_environment(plan, directory, credentials=credentials),
                out / 'process-logs' / (entry['episode_id'] + '-actor.log'),
                plan['limits']['wall_seconds'] + plan['replay_wall_seconds'] + 60)
            row.update(actor_pid=process['pid'], actor_returncode=process['returncode'],
                       actor_timed_out=process['timed_out'])
            actor = episode.read(directory / 'actor.json')
            _require(actor['world_closed'] is True, 'actor world did not close')
            # Preserve independent aggregate grading even for a closed failed actor.
            graded = _process(score_cmd, child_environment(plan, directory),
                out / 'process-logs' / (entry['episode_id'] + '-score.log'), 120)
            row.update(score_pid=graded['pid'], score_returncode=graded['returncode'],
                       score_timed_out=graded['timed_out'])
            _require(graded['returncode'] == 0 and not graded['timed_out'], 'independent scorer failed or timed out')
            _verify_score(plan, entry, directory, process['pid'], graded['pid'])
            _verify_live_evidence(plan, entry, directory, process['pid'])
            _require(process['returncode'] == 0 and not process['timed_out'], 'actor process failed or timed out')
            _require(not actor['stop_campaign'] and actor['status'] in POLICIES['normal_outcomes'],
                     'actor reported provider/identity/infrastructure failure')
            row['status'] = 'completed'
        except BaseException as exc:
            row.update(status='failed', stop_reason=type(exc).__name__ + ': ' + str(exc))
        finally:
            try:
                load_plan(plan_path)
                row['audit_after'] = 'ok'
            except BaseException as exc:
                row.update(status='failed', audit_after='failed', stop_reason='IdentityDrift: ' + type(exc).__name__)
        episode.append(out / 'progress.jsonl', row)
        # Audit each raw episode before any subsequent provider request.
        try:
            partial = analyze(out, verify=True)
            completed = next(r for r in partial['records'] if r['episode_id'] == entry['episode_id'])
            _require(completed.get('status') in ('completed', 'scored', 'verified')
                     and completed.get('raw_verified') is True, 'independent raw accounting rejected the episode')
        except BaseException as exc:
            row['raw_audit_error'] = type(exc).__name__ + ': ' + str(exc)
            row['status'] = 'failed'
            row.setdefault('stop_reason', 'RawAuditFailure: ' + row['raw_audit_error'])
        _write(out / 'entry-records' / (entry['episode_id'] + '.json'), row)
        if row['status'] != 'completed':
            break
    _write(out / 'run-records.json', {'schema': 'egab.appworld_content_live_records.v1',
                                    'plan_sha256': plan['plan_sha256'], 'records': records})
    try:
        result = analyze(out, verify=True)
    except Exception as exc:
        result = analyze(out, verify=False)
        result['analysis_errors'] = [type(exc).__name__ + ': ' + str(exc)]
    _write(out / 'analysis.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('freeze')
    create.add_argument('--protocol', required=True)
    create.add_argument('--preflight', required=True)
    create.add_argument('--out', required=True)
    for command in ('audit', 'preflight', 'run', 'score'):
        child = commands.add_parser(command)
        child.add_argument('--plan', required=True)
        if command != 'audit':
            child.add_argument('--out', required=True)
        if command == 'score':
            child.add_argument('--entry-id', required=True)
        if command == 'run':
            child.add_argument('--readiness', required=True)
            child.add_argument('--provider-config')
    check = commands.add_parser('analyze')
    check.add_argument('--run', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            plan = freeze(args.protocol, args.preflight, args.out)
            result = {'status': 'ok', 'plan_sha256': plan['plan_sha256'], 'planned_entries': len(plan['schedule'])}
        elif args.command == 'audit':
            plan = load_plan(args.plan)
            result = {'status': 'ok', 'plan_sha256': plan['plan_sha256']}
        elif args.command == 'preflight':
            result = preflight(args.plan, args.out)
        elif args.command == 'score':
            result = score(args.plan, args.out, args.entry_id)
        elif args.command == 'run':
            result = run(args.plan, args.readiness, args.out, provider_config=args.provider_config)
        else:
            from scripts.appworld_content_analysis import analyze
            result = analyze(args.run, verify=True)
        print(json.dumps({k: v for k, v in result.items() if k not in ('records', 'raw_artifacts')}, indent=2, allow_nan=False))
        return 0 if result.get('status') in ('ok', 'scored', 'complete') else 1
    except Exception as exc:
        # Never emit provider configuration, credentials or SDK request headers.
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
