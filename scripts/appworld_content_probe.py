"""Capture the first native continuation request without sending it to a model.

Only the two frozen content-protocol targets are accepted. Historical public
documentation responses are replayed through the original native agent; no new
assistant response, task action or independent score is produced.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import importlib
import importlib.util
import json
import os
from pathlib import Path
import random
import signal
import shutil
import subprocess
import sys
import traceback
from uuid import uuid4

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint


ARMS = ('NO_MEMORY', 'GENERIC_REMINDER', 'DOC_STRATEGY', 'SOURCE_EXPERIENCE')
TARGETS = frozenset(('692c77d_2', 'aa8502b_2'))
SCHEMA = 'egab.appworld_content_preflight.v1'
ZERO_USAGE = {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
ZERO_GUARDS = {'network': 0, 'private_path': 0, 'ground_truth_loader': 0}
_ACTION_TIMES = {'event_id', 'model_call_index', 'elapsed_seconds'}


class RequestCaptured(BaseException):
    """Leave the native world without entering provider-failure handling."""


class ProbeDeadline(BaseException):
    pass


def _protocol():
    return importlib.import_module('scripts.appworld_content_protocol')


def _read_lines(path):
    with Path(path).open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _remaining(capsule, limits):
    consumed = capsule['consumed']
    return {'model_calls': limits['max_model_calls'] - consumed['model_calls'],
            'steps': limits['max_steps'] - consumed['steps'],
            'api_calls': limits['max_api_calls'] - consumed['native_api_calls'],
            'total_tokens': limits['max_total_tokens'] - consumed['usage']['total_tokens'],
            'wall_seconds': limits['wall_seconds']}


def _load_checked(path, expected=None):
    protocol = _protocol()
    plan = protocol.load_plan(Path(path))
    protocol.validate_plan(plan, check_files=True)
    _require(expected is None or plan == expected, 'frozen plan changed during the preflight')
    targets, schedule = plan['targets'], plan['schedule']
    _require(len(targets) == 2 and {row['task_id'] for row in targets} == TARGETS,
             'the preflight accepts only the two specified frozen targets')
    _require(set(plan['rendered']) == set(ARMS) and plan['rendered']['NO_MEMORY'] == '',
             'the four frozen content arms are required')
    _require(len(schedule) == 8, 'the preflight requires two targets times four arms')
    seen, identifiers = set(), set()
    for entry in schedule:
        index = entry['task_index']
        _require(type(index) is int and 0 <= index < len(targets), 'invalid target index')
        target = targets[index]
        identity = (index, entry['arm'])
        _require(entry['arm'] in ARMS and identity not in seen
                 and entry['episode_id'] not in identifiers
                 and Path(entry['episode_id']).name == entry['episode_id']
                 and entry['episode_id'] not in ('', '.', '..')
                 and entry['replicate_id'] == 0 and entry['seed'] == target['seed'],
                 'invalid, repeated or additional preflight schedule entry')
        seen.add(identity)
        identifiers.add(entry['episode_id'])
    for target in targets:
        capsule = target['prefix']
        prefix.validate_prefix(capsule)
        _require(capsule['task_id'] == target['task_id'] and capsule['seed'] == target['seed']
                 and all(capsule['source_limits'][key] == value
                         for key, value in plan['limits'].items() if key != 'wall_seconds')
                 and capsule['source_model']['mode'] == 'live',
                 'target prefix differs from its task, seed, original model or limits')
        budget = _remaining(capsule, plan['limits'])
        _require(protocol.remaining(capsule, plan['limits']) == budget
                 and all(value > 0 for value in budget.values()),
                 'prefix remaining budget does not recompute')
    own_path = Path(__file__).resolve()
    own_rows = [row for row in plan['identities']['code']
                if Path(row['path']).resolve() == own_path]
    _require(len(own_rows) == 1 and own_rows[0]['sha256'] == episode.digest(own_path),
             'the executable preflight module is not bound by the frozen plan')
    return plan


def _entry(plan, entry_id):
    matches = [row for row in plan['schedule'] if row['episode_id'] == entry_id]
    _require(len(matches) == 1, 'entry is outside the frozen eight-entry schedule')
    return matches[0]


def _child_environment(directory):
    directory = Path(directory).resolve()
    return {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
            'HOME': str(directory / 'home'), 'TMPDIR': str(directory / 'tmp'),
            'IPYTHONDIR': str(directory / 'ipython'),
            'XDG_CACHE_HOME': str(directory / 'xdg-cache'),
            'PYTHONNOUSERSITE': '1', 'PYTHONDONTWRITEBYTECODE': '1',
            'HF_HUB_OFFLINE': '1', 'LITELLM_LOCAL_MODEL_COST_MAP': 'True',
            'TOKENIZERS_PARALLELISM': 'false'}


class _OfflineClient:
    def __init__(self, transport):
        self.transport = transport

    def post(self, url, *, json, timeout):
        expected = self.transport.config['model']['base_url'].rstrip('/') + '/chat/completions'
        _require(url == expected, 'unexpected chat transport endpoint')
        return self.transport.capture_request(json, self.transport.out / 'calls' / '001', timeout)

    def close(self):
        pass


class CaptureTransport(episode.RecordedTransport):
    """Reuse request construction and stop before either live wire sends data."""

    def __init__(self, config, out, started):
        _require(config['model']['mode'] == 'live'
                 and config.get('prefix', {}).get('probe_only') is True,
                 'request capture requires an offline live-model prefix probe')
        super().__init__(config, out, started)
        _require(self.client is None and self.responses_client is None,
                 'offline construction initialized a provider client')
        self.captured_request = None
        if config['model'].get('wire_api') != 'responses':
            self.client = _OfflineClient(self)

    def capture_request(self, request, folder, timeout):
        _require(self.calls == 1 and self.captured_request is None,
                 'only the first continuation request may be captured')
        _require(episode.read(folder / 'request.json') == request,
                 'captured request differs from the old transport raw request')
        self.captured_request = deepcopy(request)
        episode.write(folder / 'offline.json', {
            'schema': 'egab.appworld_content_offline_request.v1',
            'request_sha256': fingerprint(request), 'sent': False,
            'provider_calls': 0, 'provider_response_supplied': False,
            'response_simulated': False, 'provider_usage': deepcopy(ZERO_USAGE),
            'new_execute_attempts': 0, 'scorer_calls': 0,
            'configured_timeout_seconds': timeout})
        raise RequestCaptured()

    def stream_response(self, request, folder, timeout):
        return self.capture_request(request, folder, timeout)


class _BriefReceipts:
    def __init__(self, inner):
        self.inner, self.receipts = inner, []

    def prepare(self, messages, *, remaining_actions):
        _require(not self.receipts, 'brief prepare must occur exactly once')
        prepared = self.inner.prepare(messages, remaining_actions=remaining_actions)
        _require(isinstance(prepared, dict) and isinstance(prepared.get('messages'), list),
                 'OneShotBrief.prepare must support the old transport dictionary interface')
        self.receipts.append({'kind': 'prepare', 'original_messages_sha256': fingerprint(messages),
                              'messages_sha256': fingerprint(prepared['messages']),
                              'remaining_actions': remaining_actions})
        return prepared

    def submit(self, prepared, *, model_call_index, request):
        _require(len(self.receipts) == 1 and self.receipts[0]['kind'] == 'prepare'
                 and model_call_index == 1, 'brief submit must follow its sole preparation')
        self.inner.submit(prepared, model_call_index=model_call_index, request=request)
        self.receipts.append({'kind': 'submit', 'model_call_index': model_call_index,
                              'messages_sha256': fingerprint(prepared['messages']),
                              'request_sha256': fingerprint(request)})

    def summary(self):
        return self.inner.summary()


def _expected_messages(capsule, brief):
    messages = deepcopy(capsule['next_messages'])
    index = max(index for index, message in enumerate(messages) if message['role'] == 'user')
    messages[index]['content'] += brief
    return messages


def _request_budget(capsule, limits, model, messages, brief):
    remaining = _remaining(capsule, limits)
    allowance = episode.input_bound(messages)
    output_cap = min(model['max_output_tokens'], remaining['total_tokens'] - allowance)
    _require(output_cap > 0, 'the actual brief leaves no continuation output allowance')
    return {'remaining_after_prefix': remaining,
            'max_api_calls_per_step': limits['max_api_calls_per_step'],
            'execute_timeout_seconds': limits['execute_timeout_seconds'],
            'actual_input_allowance': allowance, 'output_cap': output_cap,
            'reserved_total_tokens': allowance + output_cap,
            'brief_utf8_bytes': len(brief.encode('utf-8'))}


def _expected_request(model, messages, budget):
    if model.get('wire_api') == 'responses':
        return {'model': model['name'], 'input': messages,
                'reasoning': {'effort': model['reasoning_effort']},
                'max_output_tokens': budget['output_cap'], 'stream': True, 'store': False}
    return {'model': model['name'], 'messages': messages,
            'temperature': model['temperature'], 'max_tokens': budget['output_cap']}


def _checkpoint_files(directory):
    files = {}
    for path in sorted(Path(directory).rglob('*')):
        _require(not path.is_symlink(), 'native checkpoint contains a symbolic link')
        if path.is_file():
            files[path.relative_to(directory).as_posix()] = episode.digest(path)
    _require(files, 'native prefix checkpoint is empty')
    return files


def _helper(path):
    spec = importlib.util.spec_from_file_location('egab_content_public_guard', path)
    _require(spec is not None and spec.loader is not None, 'public guard helper cannot be loaded')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _base_config(plan, entry, directory):
    target = plan['targets'][entry['task_index']]
    capsule = target['prefix']
    config = {'schema': episode.SCHEMA, 'task_id': target['task_id'],
              'experiment_name': 'egab-content-probe-' + uuid4().hex, 'seed': entry['seed'],
              'environment': {**deepcopy(plan['environment']),
                              'root': str(directory / 'runtime'),
                              'cache': str(directory / 'cache')},
              'model': deepcopy(capsule['source_model']), 'limits': deepcopy(plan['limits'])}
    episode.validate(config)
    config['prefix'] = {'capsule': deepcopy(capsule), 'probe_only': True,
                        'expected_state_sha256': None,
                        'replay_wall_seconds': plan['replay_wall_seconds']}
    return config


def _native_actor(plan, entry, config, directory, public, guards, record):
    environment, limits = config['environment'], config['limits']
    capsule = config['prefix']['capsule']
    capture = directory / 'capture'
    capture.mkdir()
    os.environ.update(APPWORLD_ROOT=environment['root'], APPWORLD_CACHE=environment['cache'])
    _, GroundTruth = public.verify_runtime(environment, directory)

    def deny_ground_truth(*args, **kwargs):
        guards['ground_truth_loader'] += 1
        record({'event': 'blocked', 'kind': 'ground_truth_loader'})
        raise RuntimeError('GroundTruth.load is disabled for content preflight')

    GroundTruth.load = deny_ground_truth
    from appworld_experiments.code.ace import BaseAgent
    from appworld_experiments.code.ace import base_agent, base_react, lite_llm_generator

    source = Path(environment['source']).resolve()
    for module in (base_agent, base_react, lite_llm_generator):
        _require(Path(module.__file__).resolve().is_relative_to(source / 'experiments'),
                 'native agent module is outside the frozen source')
    _require(not episode.native_task_path(config).exists(), 'native experiment output already exists')
    started = episode.clock()
    transport = CaptureTransport(config, capture, started)
    transport.prefix = prefix.PrefixReplay(capsule, directory)
    agent = BaseAgent.from_dict({
        'type': 'base_react',
        'generator_model_config': {'name': config['model']['name'], 'completion_method': 'litellm',
            'max_retries': 1, 'use_cache': False, 'max_tokens': config['model']['max_output_tokens']},
        'generator_prompt_file_path': str(source / 'experiments/prompts/react.txt'),
        'appworld_config': {'load_ground_truth': False, 'random_seed': config['seed'],
            'max_interactions': limits['max_steps'],
            'max_api_calls_per_interaction': limits['max_api_calls_per_step'],
            'timeout_seconds': limits['execute_timeout_seconds']},
        'logger_config': {'verbose': False, 'color': False}, 'log_lm_calls': True,
        'max_steps': limits['max_steps'], 'max_cost_overall': 1e12, 'max_cost_per_task': 1e12})
    agent.language_model.chat_completion = transport
    agent.language_model.completion_cost = lambda *args, **kwargs: 0.0
    agent.logger.initialize(experiment_name=config['experiment_name'], num_tasks=1,
                            num_processes=1, process_index=0)
    original_initialize = agent.initialize
    actions, api_calls = [], []
    expected_calls = [call for step in capsule['steps'] for call in step['action']['native_api_calls']]
    state = {'world_closed': False, 'native_interactions': None, 'native_api_calls': None}
    receipt = None

    def check_deadline():
        began = transport.started if transport.prefix_verified else started
        seconds = limits['wall_seconds'] if transport.prefix_verified else plan['replay_wall_seconds']
        if episode.clock() - began >= seconds:
            raise ProbeDeadline('native content preflight wall deadline reached')

    def initialize(world):
        nonlocal receipt
        _require(world.task_id == config['task_id'] and world.task.ground_truth is None,
                 'native world task or ground-truth state differs from the prefix')
        public_task = {'task_id': world.task_id, 'task_group_id': world.task_id.rsplit('_', 1)[0],
                       'dataset': 'train', 'instruction': world.task.instruction,
                       'supervisor': dict(world.task.supervisor)}
        _require(public_task == capsule['public_task'], 'native public task differs from the capsule')
        episode.write(directory / 'public-task.json', public_task)
        receipt = _BriefReceipts(_protocol().OneShotBrief(
            entry['arm'], plan['rendered'][entry['arm']], plan['plan_sha256'],
            config['task_id'], lambda event: episode.append(capture / 'memory-events.jsonl', event)))
        transport.memory = receipt
        transport.remaining_actions = lambda: limits['max_steps'] - len(actions)
        transport.before_request = check_deadline
        original_execute, original_close = world.execute, world.close
        inside_execute = False
        step_api_start = 0

        def dispatch_wrapper(method, original):
            def dispatch(url, *args, **kwargs):
                if inside_execute:
                    check_deadline()
                    data = kwargs.get('data', args[0] if args else None)
                    call = {'method': method, 'url': url, 'data': deepcopy(data or {})}
                    _require(len(api_calls) < len(expected_calls)
                             and call == expected_calls[len(api_calls)]
                             and len(api_calls) - step_api_start < limits['max_api_calls_per_step'],
                             'an actual API attempt differs from the docs-only replay')
                    api_calls.append(call)
                return original(url, *args, **kwargs)
            return dispatch

        for method in ('get', 'post', 'put', 'patch', 'delete'):
            setattr(world.requester, '_' + method,
                    dispatch_wrapper(method, getattr(world.requester, '_' + method)))
        world.requester.request_tracker.max_num_requests = None

        def boundary(messages):
            check_deadline()
            consumed = capsule['consumed']
            _require(world.num_interactions == consumed['steps']
                     and len(actions) == consumed['steps']
                     and api_calls == expected_calls
                     and messages == agent.messages == capsule['next_messages'],
                     'native counters, API attempts or persistent history differ at the boundary')
            expected_namespace = {}
            for step in capsule['steps']:
                prefix._docs_code(step['action']['arguments']['code'], expected_namespace)
            namespace = {name: deepcopy(world.shell.user_ns[name]) for name in capsule['namespace_names']}
            _require(fingerprint(namespace) == fingerprint(expected_namespace),
                     'native namespace differs from the static documentation prefix')
            checkpoint_id = world.save_state('egab-content-prefix-boundary')
            checkpoint = Path(world.output_checkpoints_directory) / str(checkpoint_id)
            files = _checkpoint_files(checkpoint)
            shutil.copytree(checkpoint, directory / 'replay/checkpoint')
            remaining = _remaining(capsule, limits)
            _require(_protocol().remaining(capsule, limits) == remaining,
                     'remaining continuation budget differs from the protocol')
            boundary_state = {
                'checkpoint_files': files, 'python_rng_sha256': fingerprint(random.getstate()),
                'namespace': namespace, 'namespace_names': capsule['namespace_names'],
                'native_interactions': world.num_interactions,
                'api_calls_sha256': fingerprint(api_calls),
                'messages_sha256': fingerprint(messages), 'consumed': deepcopy(consumed),
                'remaining_budget': remaining,
                'max_api_calls_per_step': limits['max_api_calls_per_step'],
                'execute_timeout_seconds': limits['execute_timeout_seconds']}
            check_deadline()
            episode.write(directory / 'prefix-boundary.json', {
                'schema': 'egab.appworld_content_boundary.v1', 'task_id': config['task_id'],
                'plan_sha256': plan['plan_sha256'], 'prefix_sha256': capsule['prefix_sha256'],
                'state': boundary_state, 'state_sha256': fingerprint(boundary_state),
                'probe_only': True, 'reconstruction_seconds': episode.clock() - started})

        transport.prefix_boundary = boundary

        def execute(code):
            nonlocal inside_execute, step_api_start
            _require(not transport.prefix_verified and len(actions) < len(capsule['steps']),
                     'a new continuation execute is forbidden in preflight')
            check_deadline()
            began = episode.clock()
            world.timeout_seconds = min(limits['execute_timeout_seconds'],
                                         plan['replay_wall_seconds'] - (began - started))
            observation, error_type = None, None
            inside_execute, step_api_start = True, len(api_calls)
            try:
                observation = original_execute(code)
                check_deadline()
                return observation
            except BaseException as exc:
                error_type = type(exc).__name__
                raise
            finally:
                inside_execute = False
                failed = error_type or (isinstance(observation, str)
                    and (observation.startswith('Execution failed.')
                         or observation == 'No code available to execute.'))
                event = {'event_id': f'execute-{len(actions) + 1:03d}', 'kind': 'tool_result',
                    'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': code},
                    'observation': observation, 'status': 'error' if failed else 'completed',
                    'error_type': error_type, 'native_api_calls': deepcopy(api_calls[step_api_start:]),
                    'model_call_index': transport.calls, 'elapsed_seconds': episode.clock() - began}
                actions.append(event)
                episode.append(directory / 'actions.jsonl', event)
                transport.prefix.check_action(event)

        def close():
            try:
                world.save_logs()
                state.update(native_interactions=world.num_interactions, native_api_calls=len(api_calls))
            finally:
                original_close()
                state['world_closed'] = True

        world.execute, world.close = execute, close
        original_initialize(world)

    agent.initialize = initialize

    def deadline_signal(signum, frame):
        raise ProbeDeadline('parent terminated the offline native content preflight')

    previous_handler = signal.signal(signal.SIGTERM, deadline_signal)
    captured = False
    try:
        try:
            agent.solve_task(config['task_id'], experiment_name=config['experiment_name'])
        except RequestCaptured:
            captured = True
    finally:
        signal.signal(signal.SIGTERM, previous_handler)
        transport.close()
        if agent.logger.file_console:
            agent.logger.file_console.file.close()
    _require(captured and transport.captured_request is not None and transport.calls == 1
             and transport.tokens == 0 and transport.usages == [] and not transport.response_models
             and not transport.token_allowance_exceeded and transport.prefix_verified
             and transport.prefix.index == transport.prefix.action_index == len(capsule['steps'])
             and state['world_closed'] is True and guards == ZERO_GUARDS,
             'offline capture, closed world, replay state or zero-call guard did not verify')
    _require(agent.messages == capsule['next_messages'], 'brief changed persistent native history')
    _require(receipt is not None and len(receipt.receipts) == 2,
             'one preparation and one submission receipt are required')
    episode.write(directory / 'native-messages.json', agent.messages)
    episode.write(directory / 'brief-receipts.json', receipt.receipts)
    episode.write(directory / 'memory-summary.json', receipt.summary())
    return {'status': 'captured', 'pid': os.getpid(), 'arm': entry['arm'],
            'task_id': config['task_id'], 'seed': config['seed'],
            'plan_sha256': plan['plan_sha256'], 'prefix_sha256': capsule['prefix_sha256'],
            'experiment_name': config['experiment_name'], 'environment': environment,
            'ground_truth_loaded': False, 'guard_attempts': deepcopy(guards), **state,
            'captured_requests': 1, 'prepare_calls': 1, 'submit_calls': 1,
            'provider_calls': 0, 'model_calls': 0, 'provider_usage': deepcopy(ZERO_USAGE),
            'new_execute_attempts': 0, 'scorer_calls': 0,
            'replayed_execute_attempts': len(actions), 'replayed_model_calls': transport.prefix.index,
            'memory': receipt.summary(), 'elapsed_seconds': episode.clock() - started}


def child(plan_path, out, entry_id):
    plan_path, directory = Path(plan_path).resolve(), Path(out).resolve()
    _require(sys.flags.isolated and sys.flags.dont_write_bytecode,
             'child requires its configured interpreter with -I -B')
    os.environ.clear()
    os.environ.update(_child_environment(directory))
    plan = _load_checked(plan_path)
    entry = _entry(plan, entry_id)
    directory.mkdir(parents=True, exist_ok=False)
    started = episode.clock()
    failure, result = None, None
    counts = None
    try:
        for name in ('home', 'tmp', 'ipython', 'xdg-cache', 'runtime', 'cache'):
            (directory / name).mkdir()
        (directory / 'runtime/data').symlink_to(Path(plan['environment']['root']) / 'data',
                                              target_is_directory=True)
        config = _base_config(plan, entry, directory)
        episode.write(directory / 'config.json', config)
        episode.write(directory / 'child-claim.json', {'pid': os.getpid(), 'entry_id': entry_id,
                                                      'plan_sha256': plan['plan_sha256']})
        public = _helper(plan['guard_helper_path'])
        counts, record = public.guards(directory)
        result = _native_actor(plan, entry, config, directory, public, counts, record)
    except BaseException as exc:
        failure = {'error_type': type(exc).__name__, 'error': str(exc),
                   'traceback': traceback.format_exc()}
    try:
        _load_checked(plan_path, expected=plan)
        audit_after = {'status': 'ok', 'plan_sha256': plan['plan_sha256']}
    except BaseException as exc:
        audit_after = {'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)}
        failure = failure or {'error_type': type(exc).__name__, 'error': str(exc),
                              'traceback': traceback.format_exc()}
    episode.write(directory / 'plan-audits.json', {
        'before': {'status': 'ok', 'plan_sha256': plan['plan_sha256']}, 'after': audit_after})
    if failure is not None:
        failure.update(status='failed', entry_id=entry_id, plan_sha256=plan['plan_sha256'],
                       guard_attempts=counts, elapsed_seconds=episode.clock() - started)
        episode.write(directory / 'failure.json', failure)
        return failure
    episode.write(directory / 'summary.json', result)
    return result


def _relative_file(directory, relative):
    path = directory / relative
    _require(not path.is_symlink() and path.resolve().is_relative_to(directory),
             'preflight artifact escapes its fresh output directory')
    _require(path.is_file(), 'missing raw preflight artifact: ' + relative)
    return path


def _verify_case(plan, entry, directory, pid):
    directory = Path(directory).resolve()
    target, arm = plan['targets'][entry['task_index']], entry['arm']
    capsule, limits = target['prefix'], plan['limits']
    config, summary = [episode.read(_relative_file(directory, name))
                       for name in ('config.json', 'summary.json')]
    episode.validate({key: value for key, value in config.items() if key != 'prefix'})
    _require(config['task_id'] == target['task_id'] and config['seed'] == entry['seed']
             and config['model'] == capsule['source_model'] and config['limits'] == limits
             and config['prefix'] == {'capsule': capsule, 'probe_only': True,
                                      'expected_state_sha256': None,
                                      'replay_wall_seconds': plan['replay_wall_seconds']}
             and 'memory' not in config, 'raw preflight config differs from the frozen entry')
    environment = config['environment']
    _require(environment == {**plan['environment'], 'root': str(directory / 'runtime'),
                             'cache': str(directory / 'cache')}
             and (directory / 'runtime/data').is_symlink()
             and (directory / 'runtime/data').resolve() == (Path(plan['environment']['root']) / 'data').resolve(),
             'preflight did not use a fresh runtime/cache and the configured data tree')
    _require(summary['status'] == 'captured' and summary['pid'] == pid
             and summary['task_id'] == target['task_id'] and summary['arm'] == arm
             and summary['seed'] == entry['seed'] and summary['plan_sha256'] == plan['plan_sha256']
             and summary['prefix_sha256'] == capsule['prefix_sha256']
             and summary['experiment_name'] == config['experiment_name']
             and summary['environment'] == environment and summary['ground_truth_loaded'] is False
             and summary['world_closed'] is True and summary['guard_attempts'] == ZERO_GUARDS
             and summary['captured_requests'] == summary['prepare_calls'] == summary['submit_calls'] == 1
             and summary['provider_calls'] == summary['model_calls'] == summary['new_execute_attempts']
             == summary['scorer_calls'] == 0 and summary['provider_usage'] == ZERO_USAGE,
             'raw child summary does not establish one offline capture and zero new activity')
    claim = episode.read(_relative_file(directory, 'child-claim.json'))
    _require(claim == {'pid': pid, 'entry_id': entry['episode_id'], 'plan_sha256': plan['plan_sha256']},
             'child process identity differs from its parent reservation')
    _require(episode.read(_relative_file(directory, 'public-task.json')) == capsule['public_task'],
             'raw public task differs from the frozen prefix')
    guards = _read_lines(_relative_file(directory, 'guard.jsonl'))
    _require(guards == [{'event': 'start', 'pid': pid}], 'raw guard log contains a blocked attempt')
    audits = episode.read(_relative_file(directory, 'plan-audits.json'))
    _require(audits == {phase: {'status': 'ok', 'plan_sha256': plan['plan_sha256']}
                       for phase in ('before', 'after')}, 'child plan audits did not both pass')
    runtime = episode.read(_relative_file(directory, 'runtime-identity.json'))
    interpreter = plan['identities']['interpreter']
    _require(runtime['status'] == 'verified' and runtime['python'] == interpreter['path']
             and runtime['python_sha256'] == interpreter['sha256'],
             'raw runtime interpreter differs from the frozen executable')
    code_hashes = {str(Path(row['path']).resolve()): row['sha256']
                   for row in plan['identities']['code']}
    _require(all(code_hashes.get(str(Path(row['path']).resolve())) == row['sha256']
                 for row in runtime['modules'].values()), 'raw imported native modules changed')
    actions = _read_lines(_relative_file(directory, 'actions.jsonl'))
    _require(len(actions) == summary['replayed_execute_attempts'] == len(capsule['steps']),
             'a replayed action is missing or a new execute occurred')
    for index, (action, step) in enumerate(zip(actions, capsule['steps']), 1):
        _require({key: value for key, value in action.items() if key not in _ACTION_TIMES} == step['action']
                 and action['event_id'] == f'execute-{index:03d}' and action['model_call_index'] == 0,
                 'raw native action/output/API attempts differ from the frozen docs replay')
        folder = directory / 'replay/calls' / f'{index:03d}'
        _require(episode.read(folder / 'request.json') == step['request']
                 and episode.read(folder / 'response.json') == step['raw_response']
                 and episode.read(folder / 'provenance.json') == {
                     'schema': 'egab.appworld_prefix_replay.v1', 'source': 'historical_replay',
                     'prefix_sha256': capsule['prefix_sha256'], 'source_call_index': index,
                     'provider_call': False, 'usage_is_historical': True},
                 'raw historical replay inputs or provenance differ from the capsule')
    all_calls = [call for action in actions for call in action['native_api_calls']]
    native = episode.native_task_path(config) / 'logs'
    _require(_read_lines(native / 'api_calls.jsonl') == all_calls
             and len(all_calls) == summary['native_api_calls'] == capsule['consumed']['native_api_calls']
             and summary['native_interactions'] == capsule['consumed']['steps'],
             'raw native API log or interaction count differs from replayed actions')
    native_calls = _read_lines(native / 'lm_calls.jsonl')
    _require(len(native_calls) == summary['replayed_model_calls'] == len(capsule['steps']),
             'native LM logs contain new or missing historical responses')
    for native_call, step in zip(native_calls, capsule['steps']):
        historical = prefix._response(step['raw_response'], config['model'].get('wire_api') == 'responses')
        historical['cost'] = 0.0
        _require(native_call['input']['messages'] == step['request'].get('messages', step['request'].get('input'))
                 and native_call['output'] == historical,
                 'native history log differs from the normalized historical response')
    messages = episode.read(_relative_file(directory, 'native-messages.json'))
    _require(messages == capsule['next_messages'], 'brief contaminated persistent native messages')
    expected_messages = _expected_messages(capsule, plan['rendered'][arm])
    budget = _request_budget(capsule, limits, config['model'], expected_messages, plan['rendered'][arm])
    request = episode.read(_relative_file(directory, 'capture/calls/001/request.json'))
    _require(request == _expected_request(config['model'], expected_messages, budget),
             'actual first continuation request or brief token reservation differs from the plan')
    folder = directory / 'capture/calls/001'
    _require({path.name for path in folder.iterdir()} == {'request.json', 'timing.json', 'offline.json'}
             and {path.name for path in folder.parent.iterdir()} == {'001'},
             'offline capture contains a provider response/failure or an additional request')
    offline, timing = episode.read(folder / 'offline.json'), episode.read(folder / 'timing.json')
    _require(offline['schema'] == 'egab.appworld_content_offline_request.v1'
             and offline['request_sha256'] == fingerprint(request) and offline['sent'] is False
             and offline['provider_calls'] == offline['new_execute_attempts'] == offline['scorer_calls'] == 0
             and offline['provider_response_supplied'] is offline['response_simulated'] is False
             and offline['provider_usage'] == ZERO_USAGE
             and 0 < offline['configured_timeout_seconds'] <= config['model']['timeout_seconds']
             and timing['clock'] == 'clock_gettime(CLOCK_MONOTONIC)'
             and type(timing['seconds']) in (int, float) and timing['seconds'] >= 0,
             'raw transport timing or no-send metadata is inconsistent')
    receipts = episode.read(_relative_file(directory, 'brief-receipts.json'))
    _require(receipts == [
        {'kind': 'prepare', 'original_messages_sha256': fingerprint(messages),
         'messages_sha256': fingerprint(expected_messages), 'remaining_actions': budget['remaining_after_prefix']['steps']},
        {'kind': 'submit', 'model_call_index': 1, 'messages_sha256': fingerprint(expected_messages),
         'request_sha256': fingerprint(request)}], 'brief preparation/submission does not match the raw request')
    memory = episode.read(_relative_file(directory, 'memory-summary.json'))
    _require(summary['memory'] == memory == {
        'arm': arm, 'plan_sha256': plan['plan_sha256'], 'opportunities': 1,
        'opportunity_used': True, 'submitted_calls': 1, 'delivered_calls': int(arm != 'NO_MEMORY'),
        'opportunity_call_index': 1, 'exposure_call_index': None if arm == 'NO_MEMORY' else 1},
        'memory summary differs from its sole actual preparation/submission')
    memory_events = _read_lines(_relative_file(directory, 'capture/memory-events.jsonl'))
    _require(memory_events == [{
        'schema': 'egab.appworld_content_delivery.v2', 'arm': arm, 'task_id': target['task_id'],
        'plan_sha256': plan['plan_sha256'], 'prepared_id': 'p000001', 'model_call_index': 1,
        'original_messages_sha256': fingerprint(messages), 'messages_sha256': fingerprint(expected_messages),
        'request_sha256': fingerprint(request), 'opportunity': True, 'brief': plan['rendered'][arm],
        'provider_exposure': 'unknown'}], 'raw OneShotBrief receipt differs from the actual request')
    boundary = episode.read(_relative_file(directory, 'prefix-boundary.json'))
    state = boundary['state']
    namespace = {}
    for step in capsule['steps']:
        prefix._docs_code(step['action']['arguments']['code'], namespace)
    _require(boundary['schema'] == 'egab.appworld_content_boundary.v1'
             and boundary['task_id'] == target['task_id'] and boundary['plan_sha256'] == plan['plan_sha256']
             and boundary['prefix_sha256'] == capsule['prefix_sha256'] and boundary['probe_only'] is True
             and boundary['state_sha256'] == fingerprint(state)
             and prefix._hash(state['python_rng_sha256'])
             and type(boundary['reconstruction_seconds']) in (int, float)
             and 0 <= boundary['reconstruction_seconds'] <= plan['replay_wall_seconds']
             and state['checkpoint_files'] == _checkpoint_files(directory / 'replay/checkpoint')
             and fingerprint(state['namespace']) == fingerprint(namespace)
             and state['namespace_names'] == capsule['namespace_names']
             and state['native_interactions'] == capsule['consumed']['steps']
             and state['api_calls_sha256'] == fingerprint(all_calls)
             and state['messages_sha256'] == fingerprint(messages)
             and state['consumed'] == capsule['consumed']
             and state['remaining_budget'] == _remaining(capsule, limits)
             and state['max_api_calls_per_step'] == limits['max_api_calls_per_step']
             and state['execute_timeout_seconds'] == limits['execute_timeout_seconds'],
             'raw native boundary, namespace, checkpoint or remaining budget does not recompute')
    artifacts = {}
    paths = [directory / name for name in ('config.json', 'summary.json', 'child-claim.json',
        'guard.jsonl', 'plan-audits.json', 'runtime-identity.json', 'public-task.json',
        'actions.jsonl', 'native-messages.json', 'brief-receipts.json', 'memory-summary.json',
        'prefix-boundary.json')]
    for tree in ('capture', 'replay'):
        for path in (directory / tree).rglob('*'):
            _require(not path.is_symlink(), 'raw capture/replay artifact contains a symbolic link')
            if path.is_file():
                paths.append(path)
    paths.extend(native / name for name in ('api_calls.jsonl', 'lm_calls.jsonl'))
    for path in paths:
        artifacts[path.relative_to(directory).as_posix()] = episode.digest(path)
    return {'status': 'verified', 'task_id': target['task_id'], 'arm': arm,
            'request_sha256': fingerprint(request), 'native_messages_sha256': fingerprint(messages),
            'boundary': {key: value for key, value in boundary.items() if key != 'reconstruction_seconds'},
            'budget': budget, 'raw_artifacts': artifacts, 'memory': memory,
            'historical_model_calls': len(capsule['steps']), 'native_api_calls': len(all_calls)}


def _stop_group(process):
    for sig, timeout in ((signal.SIGTERM, 10), (signal.SIGKILL, 10)):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            continue
        if sig == signal.SIGKILL:
            return process.returncode
    return process.returncode


def _partial_counts(rows):
    counts = {'captured_requests': 0, 'replayed_execute_attempts': 0,
              'replayed_native_api_calls': 0, 'guard_logs_read': 0,
              'known_guard_attempts': deepcopy(ZERO_GUARDS), 'raw_count_errors': []}
    for row in rows:
        if 'pid' not in row:
            continue
        directory = Path(row['directory'])
        try:
            calls = directory / 'capture/calls'
            if calls.is_dir():
                for folder in calls.iterdir():
                    _require(not folder.is_symlink(), 'raw call directory is a symbolic link')
                    if folder.is_dir() and (folder / 'request.json').is_file():
                        episode.read(folder / 'request.json')
                        counts['captured_requests'] += 1
            if (directory / 'actions.jsonl').is_file():
                actions = _read_lines(directory / 'actions.jsonl')
                counts['replayed_execute_attempts'] += len(actions)
                counts['replayed_native_api_calls'] += sum(len(action['native_api_calls']) for action in actions)
            if (directory / 'guard.jsonl').is_file():
                guards = _read_lines(directory / 'guard.jsonl')
                _require(guards and guards[0] == {'event': 'start', 'pid': row['pid']},
                         'raw guard process identity differs')
                for event in guards[1:]:
                    _require(event.get('event') == 'blocked' and event.get('kind') in ZERO_GUARDS,
                             'unrecognized raw guard event')
                    counts['known_guard_attempts'][event['kind']] += 1
                counts['guard_logs_read'] += 1
        except (ValueError, OSError, KeyError, TypeError) as exc:
            counts['raw_count_errors'].append({'episode_id': row['episode_id'],
                                               'error_type': type(exc).__name__, 'error': str(exc)})
    return counts


def preflight(plan_path, out):
    plan_path, out = Path(plan_path).resolve(), Path(out).resolve()
    plan = _load_checked(plan_path)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'process-logs').mkdir()
    episode.write(out / 'plan.json', plan)
    episode.write(out / 'pending.json', {'plan_sha256': plan['plan_sha256'],
        'entries': [{'episode_id': entry['episode_id'], 'status': 'not_started'}
                    for entry in plan['schedule']]})
    rows, boundaries = [], {}
    timeout = plan['replay_wall_seconds'] + 60
    began = episode.clock()
    for entry in plan['schedule']:
        directory = out / 'episodes' / entry['episode_id']
        row = {**entry, 'status': 'not_started', 'directory': str(directory)}
        process = None
        try:
            _load_checked(plan_path, expected=plan)
            row['audit_before'] = 'ok'
            command = [plan['environment']['python'], '-I', '-B', str(Path(__file__).resolve()),
                       'child', '--plan', str(plan_path), '--out', str(directory),
                       '--entry-id', entry['episode_id']]
            row['command'] = command
            row['environment'] = _child_environment(directory)
            with (out / 'process-logs' / (entry['episode_id'] + '.log')).open('x', encoding='utf-8') as stream:
                process = subprocess.Popen(command, env=row['environment'], stdin=subprocess.DEVNULL,
                    stdout=stream, stderr=subprocess.STDOUT, cwd=Path(__file__).resolve().parents[1],
                    start_new_session=True)
                row.update(status='running', pid=process.pid, timed_out=False)
                try:
                    row['returncode'] = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    row['timed_out'] = True
                    row['returncode'] = _stop_group(process)
            _require(not row['timed_out'] and row['returncode'] == 0,
                     'native preflight child failed or exceeded its process deadline')
            row['verification'] = _verify_case(plan, entry, directory, process.pid)
            identity = row['verification']['boundary']
            target_id = plan['targets'][entry['task_index']]['task_id']
            _require(target_id not in boundaries or boundaries[target_id] == identity,
                     'the four content arms did not reconstruct exactly the same native boundary')
            boundaries[target_id] = identity
            row['status'] = 'verified'
        except BaseException as exc:
            if process is not None and process.poll() is None:
                row['returncode'] = _stop_group(process)
            row.update(status='failed', error_type=type(exc).__name__, error=str(exc),
                       traceback=traceback.format_exc())
        finally:
            try:
                _load_checked(plan_path, expected=plan)
                row['audit_after'] = 'ok'
            except BaseException as exc:
                row.update(status='failed', audit_after='failed', audit_error_type=type(exc).__name__,
                           audit_error=str(exc))
        rows.append(row)
        episode.append(out / 'progress.jsonl', row)
        if row['status'] != 'verified':
            break
    started_ids = {row['episode_id'] for row in rows}
    rows.extend({**entry, 'status': 'not_started', 'directory': str(out / 'episodes' / entry['episode_id'])}
                for entry in plan['schedule'] if entry['episode_id'] not in started_ids)
    verified = [row for row in rows if row['status'] == 'verified']
    pid_counts = Counter(row['pid'] for row in rows if 'pid' in row)
    experiments = [episode.read(Path(row['directory']) / 'config.json')['experiment_name'] for row in verified]
    partial = _partial_counts(rows)
    complete = (len(verified) == 8 and len(pid_counts) == 8 and all(count == 1 for count in pid_counts.values())
                and len(set(experiments)) == 8 and len(boundaries) == 2
                and partial['captured_requests'] == 8 and partial['guard_logs_read'] == 8
                and partial['known_guard_attempts'] == ZERO_GUARDS and not partial['raw_count_errors'])
    report = {'schema': SCHEMA, 'status': 'ok' if complete else 'failed',
              'plan_sha256': plan['plan_sha256'], 'plan_file_sha256': episode.digest(plan_path),
              'expected_entries': 8, 'started_entries': len(pid_counts), 'verified_entries': len(verified),
              'failed_entries': sum(row['status'] == 'failed' for row in rows),
              'not_started_entries': sum(row['status'] == 'not_started' for row in rows),
              'provider_calls': 0, 'model_calls': 0, 'provider_usage': deepcopy(ZERO_USAGE),
              'new_execute_attempts': 0, 'scorer_calls': 0,
              **partial, 'verified_captured_requests': len(verified),
              'guard_attempts': (partial['known_guard_attempts']
                                 if partial['guard_logs_read'] == len(pid_counts) else None),
              'counts_complete': complete,
              'raw_artifacts_verified': complete, 'all_boundaries_equal_within_target': complete,
              'boundaries': {task_id: fingerprint(value) for task_id, value in boundaries.items()},
              'process_timeout_seconds': timeout, 'records': rows,
              'elapsed_seconds': episode.clock() - began}
    report['preflight_sha256'] = fingerprint(report)
    episode.write(out / 'preflight.json', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('preflight', 'child'):
        command = commands.add_parser(name)
        command.add_argument('--plan', type=Path, required=True)
        command.add_argument('--out', type=Path, required=True)
        if name == 'child':
            command.add_argument('--entry-id', required=True)
    args = parser.parse_args(argv)
    try:
        result = (preflight(args.plan, args.out) if args.command == 'preflight'
                  else child(args.plan, args.out, args.entry_id))
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__, 'error': str(exc)}),
              file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result['status'] in ('ok', 'captured') else 1


if __name__ == '__main__':
    raise SystemExit(main())
