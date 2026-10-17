"""Run one frozen content continuation through the unmodified native agent.

Historical documentation responses count against the original budgets. The
complete replay boundary and first continuation request must match the accepted
offline preflight before a provider request is allowed.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import importlib
import ipaddress
import json
import os
from pathlib import Path
import random
import shutil
import signal
import socket
import sys
import traceback
from urllib.parse import urlsplit
from uuid import uuid4

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import appworld_content_probe as probe
from scripts import appworld_content_protocol as protocol
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint


SCHEMA = 'egab.appworld_content_actor.v1'
ZERO_USAGE = {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
ZERO_GUARDS = {'network': 0, 'private_path': 0, 'ground_truth_loader': 0}
_SENSITIVE_PARAMETERS = frozenset(('access_token', 'password', 'token', 'api_key'))
_AUTH_APIS = frozenset(('login', 'show_account_passwords', 'reset_password',
                        'change_password', 'send_password_reset_code'))


class ResponseIdentityMismatch(episode.ProviderFailure):
    pass


class FrozenIdentityMismatch(BaseException):
    pass


class ActorSafetyViolation(BaseException):
    """Leave native cell exception handling when an actor boundary is violated."""


class ActorBudgetStop(BaseException):
    pass


class RequestCaptured(BaseException):
    pass


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _study():
    return importlib.import_module('scripts.appworld_content_study')


def _load_checked(path, expected=None):
    study = _study()
    plan = study.load_plan(Path(path))
    study.validate_plan(plan, check_files=True)
    _require(expected is None or plan == expected, 'frozen live plan changed')
    own = Path(__file__).resolve()
    rows = [row for row in plan['identities']['code'] if Path(row['path']).resolve() == own]
    _require(len(rows) == 1 and rows[0]['sha256'] == episode.digest(own),
             'live actor executable is outside the frozen plan')
    _require(set(plan['rendered']) == set(protocol.ARMS)
             and plan['rendered']['NO_MEMORY'] == ''
             and {row['task_id'] for row in plan['targets']} == probe.TARGETS
             and len(plan['schedule']) == 8,
             'live actor requires the frozen two-target four-arm schedule')
    _require(plan['limits']['wall_seconds'] == 1200 and plan['replay_wall_seconds'] == 120,
             'live actor requires the fixed continuation and reconstruction walls')
    for target in plan['targets']:
        capsule = target['prefix']
        protocol.remaining(capsule, plan['limits'])
        _require(capsule['task_id'] == target['task_id'] and capsule['seed'] == target['seed']
                 and len(capsule['steps']) == 2 and capsule['source_model']['mode'] == 'live'
                 and capsule['source_model']['proxy_env'] is None
                 and all(step['raw_response']['model'] == capsule['source_model']['name']
                         for step in capsule['steps']),
                 'live actor prefix, original model or direct provider binding differs')
    return plan


def _entry(plan, entry_id):
    rows = [row for row in plan['schedule'] if row['episode_id'] == entry_id]
    _require(len(rows) == 1, 'entry is outside the frozen live schedule')
    return rows[0]


def child_environment(plan, directory, credentials=None):
    """Use fresh user/cache paths and only the configured provider credential."""
    directory = Path(directory).resolve()
    environment = probe._child_environment(directory)
    names = {row['prefix']['source_model']['api_key_env'] for row in plan['targets']}
    _require(len(names) == 1 and all(row['prefix']['source_model']['proxy_env'] is None
                                   for row in plan['targets']),
             'content actors require a single direct provider credential binding')
    credentials = {} if credentials is None else credentials
    _require(isinstance(credentials, dict) and not set(credentials) - names,
             'unconfigured credential passed to the actor environment')
    for name, value in credentials.items():
        _require(isinstance(value, str) and bool(value), 'configured provider credential is empty')
        environment[name] = value
    return environment


def base_config(plan, entry, directory):
    target = plan['targets'][entry['task_index']]
    directory = Path(directory).resolve()
    config = {'schema': episode.SCHEMA, 'task_id': target['task_id'], 'seed': entry['seed'],
        'experiment_name': 'egab-content-live-' + uuid4().hex,
        'environment': {**deepcopy(plan['environment']), 'root': str(directory / 'runtime'),
                        'cache': str(directory / 'cache')},
        'model': deepcopy(target['prefix']['source_model']), 'limits': deepcopy(plan['limits'])}
    episode.validate(config)
    return config


class LiveGuard:
    """A Python audit boundary; provider sockets are allowed only during sends."""

    def __init__(self, model, directory):
        parsed = urlsplit(model['base_url'])
        _require(parsed.scheme in ('http', 'https') and parsed.hostname is not None
                 and model['proxy_env'] is None, 'provider must use its direct frozen endpoint')
        self.host = parsed.hostname.lower().rstrip('.')
        self.port = parsed.port or (443 if parsed.scheme == 'https' else 80)
        self.counts = deepcopy(ZERO_GUARDS)
        self.inside_execute = self.sending = False
        self.addresses = set()
        try:
            self.addresses.add(str(ipaddress.ip_address(self.host)))
        except ValueError:
            pass
        self.descriptor = os.open(Path(directory) / 'guard.jsonl',
                                  os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        self._write = os.write
        self.record({'event': 'start', 'phase': 'actor', 'pid': os.getpid(),
                     'provider_host': self.host, 'provider_port': self.port,
                     'scope': 'Python audit/private-path guard, native SafetyGuard; not OS isolation'})

    def record(self, value):
        self._write(self.descriptor, (json.dumps(value, ensure_ascii=False) + '\n').encode('utf-8'))

    def block(self, kind, **details):
        self.counts[kind] += 1
        self.record({'event': 'blocked', 'phase': 'actor', 'kind': kind, **details})
        raise ActorSafetyViolation('actor ' + kind + ' boundary rejected an operation')

    def audit(self, event, arguments):
        if event in ('open', 'os.listdir', 'os.scandir') and arguments:
            path = arguments[0]
            if isinstance(path, (str, bytes, os.PathLike)):
                for variant in (os.path.abspath(os.fsdecode(path)), os.path.realpath(path)):
                    parts = set(os.path.normpath(variant).replace('\\', '/').split('/'))
                    if (parts & {'ground_truth', 'compiled_solutions', 'playbooks', 'private'}
                            or any(part.startswith('compiled_solution.') or part == 'solution.py'
                                   for part in parts)):
                        self.block('private_path', operation=event, path=variant)
        if event in ('socket.connect', 'socket.connect_ex'):
            address = arguments[1] if len(arguments) > 1 else None
            allowed = (self.sending and not self.inside_execute and isinstance(address, tuple)
                       and len(address) >= 2 and address[1] == self.port
                       and str(address[0]).split('%', 1)[0] in self.addresses)
            if not allowed:
                self.block('network', operation=event)
        elif event == 'socket.getaddrinfo':
            host, port = arguments[:2]
            if isinstance(host, bytes):
                host = host.decode('ascii')
            if not (self.sending and not self.inside_execute
                    and str(host).lower().rstrip('.') == self.host
                    and str(port) == str(self.port)):
                self.block('network', operation=event)
        elif event in ('socket.sendto', 'socket.sendmsg', 'socket.gethostbyname',
                       'socket.gethostbyaddr', 'socket.getnameinfo'):
            self.block('network', operation=event)

    def install(self):
        original = socket.getaddrinfo

        def lookup(host, port, *args, **kwargs):
            self.audit('socket.getaddrinfo', (host, port))
            result = original(host, port, *args, **kwargs)
            self.addresses.update(str(row[4][0]).split('%', 1)[0] for row in result)
            return result

        socket.getaddrinfo = lookup
        sys.addaudithook(self.audit)

    @contextmanager
    def provider(self):
        _require(not self.sending and not self.inside_execute,
                 'provider sends cannot be nested or originate inside native execution')
        self.sending = True
        try:
            yield
        finally:
            self.sending = False


class _ChatBoundary:
    def __init__(self, transport, client):
        self.transport, self.client = transport, client

    def post(self, url, *, json, timeout):
        transport = self.transport
        _require(url == transport.config['model']['base_url'].rstrip('/') + '/chat/completions',
                 'unexpected provider chat endpoint')
        folder = transport.out / 'calls' / f'{transport.calls:03d}'
        if transport.probe_only:
            transport.capture(json, folder, timeout)
        transport.begin_send()
        with transport.guard.provider():
            return self.client.post(url, json=json, timeout=timeout)

    def close(self):
        if self.client is not None:
            self.client.close()


class ContinuationTransport(episode.RecordedTransport):
    """Keep old construction/allowances; validate responses before native parsing."""

    def __init__(self, config, directory, started, guard, *, probe_only=False, client=None):
        self.probe_only, self.guard = probe_only, guard
        self.provider_calls = self.accepted_calls = self.captured_requests = 0
        self.usage_details = []
        self.send_check = None
        internal = deepcopy(config)
        internal['prefix']['probe_only'] = probe_only
        try:
            super().__init__(internal, directory, started, client=client)
        finally:
            os.environ.pop(config['model']['api_key_env'], None)
        if config['model'].get('wire_api') != 'responses':
            self.client = _ChatBoundary(self, self.client)

    def begin_send(self):
        _require(self.prefix_verified and self.send_check is not None,
                 'provider request preceded the verified native boundary')
        self.send_check()
        folder = self.out / 'calls' / f'{self.calls:03d}'
        request = episode.read(folder / 'request.json')
        _require(not os.environ.get(self.config['model']['api_key_env']),
                 'provider credential remained in the native actor environment')
        self.provider_calls += 1
        episode.write(folder / 'send.json', {'schema': 'egab.appworld_content_provider_send.v1',
            'model_call_index': self.calls, 'request_sha256': fingerprint(request),
            'base_url': self.config['model']['base_url'],
            'wire_api': self.config['model'].get('wire_api', 'chat_completions'),
            'attempt': 1, 'retries': 0, 'attempt_started': True, 'request_sent': None,
            'provider_exposure': 'unknown', 'provider_credential_present_in_environment': False})

    def capture(self, request, folder, timeout):
        _require(self.prefix_verified and self.calls == 1 and self.captured_requests == 0,
                 'offline validation captures only the first verified continuation')
        self.send_check()
        _require(episode.read(folder / 'request.json') == request, 'offline raw request changed')
        self.captured_requests += 1
        episode.write(folder / 'offline.json', {
            'schema': 'egab.appworld_content_offline_request.v1', 'sent': False,
            'request_sha256': fingerprint(request), 'provider_calls': 0,
            'provider_response_supplied': False, 'response_simulated': False,
            'provider_usage': deepcopy(ZERO_USAGE), 'new_execute_attempts': 0, 'scorer_calls': 0,
            'configured_timeout_seconds': timeout})
        raise RequestCaptured()

    def stream_response(self, request, folder, timeout):
        if self.probe_only:
            return self.capture(request, folder, timeout)
        self.begin_send()
        with self.guard.provider():
            return super().stream_response(request, folder, timeout)

    def __call__(self, *, messages, **arguments):
        before, original = self.calls, fingerprint(messages)
        try:
            response = super().__call__(messages=messages, **arguments)
            if self.calls > before:
                if response.get('model') != self.config['model']['name']:
                    raise ResponseIdentityMismatch('response model differs from its frozen identity')
                raw = episode.read(self.out / 'calls' / f'{self.calls:03d}' / 'response.json')
                if self.config['model'].get('wire_api') != 'responses':
                    if raw['choices'][0].get('finish_reason') != 'stop':
                        raise episode.ProviderFailure('chat response did not complete')
                details = _usage_details(raw)
                self.usage_details.append(details)
                self.accepted_calls += 1
                episode.write(self.out / 'calls' / f'{self.calls:03d}' / 'validation.json', {
                    'schema': 'egab.appworld_content_response_validation.v1', 'accepted': True,
                    'requested_model': self.config['model']['name'], 'response_model': response['model'],
                    'usage': episode.usage_from_response(response),
                    'usage_details': details,
                    'validated_before_native_parser': True})
            return response
        except BaseException as exc:
            if self.calls > before and not isinstance(exc, RequestCaptured):
                folder = self.out / 'calls' / f'{self.calls:03d}'
                if not (folder / 'validation.json').exists():
                    episode.write(folder / 'validation.json', {
                        'schema': 'egab.appworld_content_response_validation.v1', 'accepted': False,
                        'requested_model': self.config['model']['name'],
                        'error_type': type(exc).__name__, 'validated_before_native_parser': True})
            raise
        finally:
            _require(fingerprint(messages) == original, 'transport modified persistent native inputs')


class BriefReceipts:
    def __init__(self, inner, directory, validate_submission):
        self.inner, self.directory, self.validate_submission = inner, directory, validate_submission
        self.prepares = self.submits = 0

    def prepare(self, messages, *, remaining_actions):
        prepared = self.inner.prepare(messages, remaining_actions=remaining_actions)
        self.prepares += 1
        episode.append(self.directory / 'brief-receipts.jsonl', {
            'kind': 'prepare', 'prepared_id': prepared['prepared_id'],
            'original_messages_sha256': fingerprint(messages),
            'messages_sha256': fingerprint(prepared['messages']), 'remaining_actions': remaining_actions,
            'opportunity': prepared['opportunity'], 'brief_utf8_bytes': len(prepared['brief'].encode('utf-8'))})
        return prepared

    def submit(self, prepared, *, model_call_index, request):
        self.validate_submission(model_call_index, request)
        self.inner.submit(prepared, model_call_index=model_call_index, request=request)
        self.submits += 1
        episode.append(self.directory / 'brief-receipts.jsonl', {
            'kind': 'submit', 'prepared_id': prepared['prepared_id'], 'model_call_index': model_call_index,
            'messages_sha256': fingerprint(prepared['messages']), 'request_sha256': fingerprint(request)})

    def summary(self):
        return self.inner.summary()


def _response_payload(response):
    try:
        content = response.content
        if isinstance(content, (bytes, bytearray)):
            return bytes(content), 'response.content'
        text = response.text
        if isinstance(text, str):
            return text.encode('utf-8'), 'response.text UTF-8'
    except Exception:
        pass
    return None, None


def _usage_details(response):
    usage, normalized = response['usage'], episode.usage_from_response(response)
    input_name = 'input_tokens' if 'input_tokens' in usage else 'prompt_tokens'
    output_name = 'output_tokens' if 'output_tokens' in usage else 'completion_tokens'
    result = {}
    for key, field, part, cap in (
            ('cached_input_tokens', input_name + '_details', 'cached_tokens', normalized['input_tokens']),
            ('reasoning_output_tokens', output_name + '_details', 'reasoning_tokens', normalized['output_tokens'])):
        details = usage.get(field)
        if details is not None and not isinstance(details, dict):
            raise episode.UsageUnavailable('provider usage details are invalid')
        value = details.get(part) if isinstance(details, dict) else None
        if value is not None and (type(value) is not int or not 0 <= value <= cap):
            raise episode.UsageUnavailable('provider usage detail is outside its inclusive token total')
        result[key] = value
    result['included_in_usage_totals'] = True
    return result


def _is_auth_api(api_name, url=''):
    return (api_name in _AUTH_APIS or (isinstance(api_name, str)
            and ('password' in api_name or 'token' in api_name))
            or any(part in url for part in ('/auth/', '/login', '/password')))


def _public_result(app_name, api_name, value):
    redacted = _is_auth_api(api_name)
    if redacted:
        return None, None, True
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), default=str)
    return json.loads(text), len(text.encode('utf-8')), False


class NativeRuntime:
    def __init__(self, plan, entry, config, directory, guard, transport, started, audit_plan):
        self.plan, self.entry, self.config, self.directory = plan, entry, config, directory
        self.guard, self.transport, self.started, self.audit_plan = guard, transport, started, audit_plan
        self.capsule = plan['targets'][entry['task_index']]['prefix']
        self.limits = config['limits']
        self.actions, self.api_calls, self.api_receipts, self.api_results = [], [], [], []
        self.context = None
        self.step_api_start = 0
        self.boundary = None
        self.agent = self.world = None
        self.state = {'world_closed': False, 'supervisor_marked_complete': None,
                      'native_interactions': 0, 'native_tracked_api_calls': 0,
                      'parent_deadline_exceeded': False}

    def budget_clock(self):
        return ((self.transport.started, self.limits['wall_seconds']) if self.transport.prefix_verified
                else (self.started, self.plan['replay_wall_seconds']))

    def check_deadline(self):
        began, seconds = self.budget_clock()
        if self.state['parent_deadline_exceeded'] or episode.clock() - began >= seconds:
            raise ActorBudgetStop('native actor wall deadline reached')

    def before_request(self):
        self.check_deadline()
        if len(self.api_calls) >= self.limits['max_api_calls']:
            raise ActorBudgetStop('API budget exhausted before model request')

    def validate_submission(self, index, request):
        self.check_deadline()
        try:
            self.audit_plan()
        except BaseException as exc:
            raise FrozenIdentityMismatch('frozen live plan failed the pre-submission audit') from exc
        _require(self.boundary is not None and self.transport.prefix_verified,
                 'brief submission preceded the exact native boundary')
        if index == 1:
            if request != self.plan['expected_requests'][self.entry['episode_id']]:
                raise FrozenIdentityMismatch('first continuation request differs from the accepted preflight')
            if self.agent.messages != self.capsule['next_messages']:
                raise FrozenIdentityMismatch('brief changed native persistent history before its first request')

    def initialize(self, agent, world, original_initialize):
        self.agent, self.world = agent, world
        _require(world.task_id == self.config['task_id'] and world.task.ground_truth is None,
                 'native task or ground-truth state differs from the frozen target')
        public = {'task_id': world.task_id, 'task_group_id': world.task_id.rsplit('_', 1)[0],
                  'dataset': 'train', 'instruction': world.task.instruction,
                  'supervisor': dict(world.task.supervisor)}
        _require(public == self.capsule['public_task'], 'native public task differs from the bare prefix')
        episode.write(self.directory / 'public-task.json', public)
        memory = protocol.OneShotBrief(self.entry['arm'], self.plan['rendered'][self.entry['arm']],
            self.plan['plan_sha256'], world.task_id,
            lambda event: episode.append(self.directory / 'memory-events.jsonl', event))
        self.transport.memory = BriefReceipts(memory, self.directory, self.validate_submission)
        self.transport.remaining_actions = lambda: self.limits['max_steps'] - len(self.actions)
        self.transport.before_request = self.before_request
        self.transport.prefix_boundary = self.verify_boundary
        self.transport.send_check = self.check_deadline
        for name in ('get', 'post', 'put', 'patch', 'delete'):
            setattr(world.requester, '_' + name, self.wrap_dispatch(name, getattr(world.requester, '_' + name)))
        world.requester.request_tracker.max_num_requests = None
        original_request = world.requester.request

        def request(_app_name, _api_name, *args, **kwargs):
            if not self.guard.inside_execute:
                return original_request(_app_name, _api_name, *args, **kwargs)
            previous, self.context = self.context, (_app_name, _api_name)
            began, value, error = len(self.api_calls), None, None
            try:
                value = original_request(_app_name, _api_name, *args, **kwargs)
                return value
            except BaseException as exc:
                error = type(exc).__name__
                raise
            finally:
                self.context = previous
                result, size, redacted = ((None, None, _is_auth_api(_api_name)) if error else
                                          _public_result(_app_name, _api_name, value))
                self.api_results.append({'schema': 'egab.appworld_content_api_result.v1',
                    'api_call_index': began + 1 if len(self.api_calls) > began else None,
                    'stage': self.stage, 'model_call_index': self.transport.calls,
                    'execute_index': len(self.actions) + 1, 'app_name': _app_name, 'api_name': _api_name,
                    'parameters': {key: deepcopy(item) for key, item in kwargs.items()
                                   if key not in _SENSITIVE_PARAMETERS and key not in ('client',)},
                    'status': 'error' if error else 'completed', 'error_type': error,
                    'result': result, 'result_available': error is None,
                    'result_redacted': redacted, 'result_json_bytes': size})

        world.requester.request = request
        original_execute, original_close = world.execute, world.close
        world.execute = lambda code: self.execute(code, original_execute)
        world.close = lambda: self.close(original_close)
        original_initialize(world)

    @property
    def stage(self):
        return 'continuation' if self.transport.prefix_verified else 'replay'

    def wrap_dispatch(self, method, original):
        def dispatch(url, *args, **kwargs):
            if not self.guard.inside_execute:
                return original(url, *args, **kwargs)
            self.check_deadline()
            if (len(self.api_calls) >= self.limits['max_api_calls']
                    or len(self.api_calls) - self.step_api_start >= self.limits['max_api_calls_per_step']):
                raise ActorBudgetStop('atomic API allowance exhausted')
            data = deepcopy(kwargs.get('data', args[0] if args else None) or {})
            call = {'method': method, 'url': url, 'data': data}
            if not self.transport.prefix_verified:
                expected = [item for step in self.capsule['steps'] for item in step['action']['native_api_calls']]
                _require(len(self.api_calls) < len(expected) and call == expected[len(self.api_calls)],
                         'API attempt differs from the docs-only reconstruction')
            self.api_calls.append(call)
            app_name, api_name = self.context or (None, None)
            receipt = {'schema': 'egab.appworld_content_api_observation.v1',
                'api_call_index': len(self.api_calls), 'stage': self.stage,
                'model_call_index': self.transport.calls, 'execute_index': len(self.actions) + 1,
                **deepcopy(call), 'app_name': app_name, 'api_name': api_name,
                'excluded_authentication': _is_auth_api(api_name, url),
                'status': 'error', 'http_status': None, 'response_bytes': None,
                'response_sha256': None, 'response_bytes_source': None, 'error_type': None}
            self.api_receipts.append(receipt)
            try:
                response = original(url, *args, **kwargs)
                payload, source = _response_payload(response)
                receipt.update(status='completed', http_status=getattr(response, 'status_code', None),
                    response_bytes=None if payload is None else len(payload), response_bytes_source=source,
                    response_sha256=None if payload is None else hashlib.sha256(payload).hexdigest())
                return response
            except BaseException as exc:
                receipt['error_type'] = type(exc).__name__
                raise
        return dispatch

    def verify_boundary(self, messages):
        self.check_deadline()
        expected_calls = [call for step in self.capsule['steps'] for call in step['action']['native_api_calls']]
        consumed = self.capsule['consumed']
        _require(self.world.num_interactions == consumed['steps'] == len(self.actions)
                 and self.api_calls == expected_calls
                 and messages == self.agent.messages == self.capsule['next_messages'],
                 'native history/counters/API replay differs at the continuation boundary')
        namespace, expected_namespace = {}, {}
        for step in self.capsule['steps']:
            prefix._docs_code(step['action']['arguments']['code'], expected_namespace)
        for name in self.capsule['namespace_names']:
            namespace[name] = deepcopy(self.world.shell.user_ns[name])
        _require(fingerprint(namespace) == fingerprint(expected_namespace),
                 'native reconstruction namespace differs from the documentation prefix')
        checkpoint_id = self.world.save_state('egab-content-prefix-boundary')
        checkpoint = Path(self.world.output_checkpoints_directory) / str(checkpoint_id)
        files = probe._checkpoint_files(checkpoint)
        shutil.copytree(checkpoint, self.directory / 'replay/checkpoint')
        state = {'checkpoint_files': files, 'python_rng_sha256': fingerprint(random.getstate()),
            'namespace': namespace, 'namespace_names': self.capsule['namespace_names'],
            'native_interactions': self.world.num_interactions,
            'api_calls_sha256': fingerprint(self.api_calls), 'messages_sha256': fingerprint(messages),
            'consumed': deepcopy(consumed), 'remaining_budget': protocol.remaining(self.capsule, self.limits),
            'max_api_calls_per_step': self.limits['max_api_calls_per_step'],
            'execute_timeout_seconds': self.limits['execute_timeout_seconds']}
        expected = self.plan['expected_boundaries'][self.entry['episode_id']]
        _require(expected['prefix_sha256'] == self.capsule['prefix_sha256']
                 and expected['plan_sha256'] == self.plan['protocol_plan_sha256']
                 and expected['task_id'] == self.config['task_id']
                 and expected['state_sha256'] == fingerprint(expected['state'])
                 and state == expected['state'] and fingerprint(state) == expected['state_sha256'],
                 'complete native boundary differs from the accepted offline preflight')
        self.boundary = {'schema': 'egab.appworld_content_boundary.v1',
            'task_id': self.config['task_id'], 'plan_sha256': self.plan['plan_sha256'],
            'protocol_plan_sha256': self.plan['protocol_plan_sha256'],
            'prefix_sha256': self.capsule['prefix_sha256'], 'state': state,
            'state_sha256': fingerprint(state), 'probe_only': self.transport.probe_only,
            'reconstruction_seconds': episode.clock() - self.started,
            'expected_preflight_state_sha256': expected['state_sha256']}
        episode.write(self.directory / 'prefix-boundary.json', self.boundary)
        self.audit_plan()
        self.check_deadline()

    def flush_receipts(self):
        for filename, pending in (('api-observations.jsonl', self.api_receipts),
                                  ('api-results.jsonl', self.api_results)):
            for value in pending:
                episode.append(self.directory / filename, value)
            pending.clear()

    def execute(self, code, original):
        self.before_request()
        if len(self.actions) >= self.limits['max_steps']:
            raise ActorBudgetStop('native execute budget exhausted')
        if self.transport.prefix_verified:
            _require(not self.transport.probe_only and self.transport.accepted_calls == self.transport.calls
                     and self.transport.accepted_calls > 0,
                     'native execute preceded a fully validated provider response')
        began = episode.clock()
        budget_started, seconds = self.budget_clock()
        self.world.timeout_seconds = min(self.limits['execute_timeout_seconds'],
                                         seconds - (began - budget_started))
        self.step_api_start = len(self.api_calls)
        self.guard.inside_execute = True
        observation, error_type = None, None
        try:
            observation = original(code)
            self.check_deadline()
            return observation
        except BaseException as exc:
            error_type = type(exc).__name__
            raise
        finally:
            self.guard.inside_execute = False
            self.flush_receipts()
            failed = error_type or (isinstance(observation, str) and (
                observation.startswith('Execution failed.') or observation == 'No code available to execute.'))
            event = {'event_id': f'execute-{len(self.actions) + 1:03d}', 'kind': 'tool_result',
                'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': code},
                'observation': observation, 'status': 'error' if failed else 'completed',
                'error_type': error_type, 'native_api_calls': deepcopy(self.api_calls[self.step_api_start:]),
                'model_call_index': self.transport.calls, 'elapsed_seconds': episode.clock() - began}
            if not self.transport.prefix_verified:
                self.transport.prefix.check_action(event)
            event.update(stage=self.stage, continuation_model_call_index=self.transport.calls,
                         observation_utf8_bytes=(len(observation.encode('utf-8'))
                                                 if isinstance(observation, str) else None))
            self.actions.append(event)
            episode.append(self.directory / 'actions.jsonl', event)

    def close(self, original):
        try:
            self.flush_receipts()
            self.world.save_logs()
            self.state.update(supervisor_marked_complete=self.world.task_completed(),
                native_interactions=self.world.num_interactions,
                native_tracked_api_calls=len(self.world.requester.requests))
        finally:
            original()
            self.state['world_closed'] = True


def _native_actor(plan, entry, config, directory, guard, *, probe_only, audit_plan):
    os.environ.update(APPWORLD_ROOT=config['environment']['root'], APPWORLD_CACHE=config['environment']['cache'])
    public = probe._helper(plan['guard_helper_path'])
    _, GroundTruth = public.verify_runtime(config['environment'], directory)

    def deny_ground_truth(*args, **kwargs):
        guard.block('ground_truth_loader')

    GroundTruth.load = deny_ground_truth
    from appworld_experiments.code.ace import BaseAgent
    from appworld_experiments.code.ace import base_agent, base_react, lite_llm_generator
    source = Path(config['environment']['source']).resolve()
    for module in (base_agent, base_react, lite_llm_generator):
        _require(Path(module.__file__).resolve().is_relative_to(source / 'experiments'),
                 'native agent module is outside the frozen source')
    _require(not episode.native_task_path(config).exists(), 'native experiment output already exists')
    started = episode.clock()
    capsule = plan['targets'][entry['task_index']]['prefix']
    internal = {**deepcopy(config), 'prefix': {'capsule': deepcopy(capsule), 'probe_only': probe_only,
        'expected_state_sha256': plan['expected_boundaries'][entry['episode_id']]['state_sha256'],
        'replay_wall_seconds': plan['replay_wall_seconds']}}
    transport = ContinuationTransport(internal, directory, started, guard, probe_only=probe_only)
    transport.prefix = prefix.PrefixReplay(capsule, directory)
    runtime = NativeRuntime(plan, entry, config, directory, guard, transport, started, audit_plan)
    agent = None
    status, error_type, budget_reason, failure_traceback = 'step_limit', None, None, None
    stop_campaign = False
    previous = None
    try:
        agent = BaseAgent.from_dict({'type': 'base_react',
            'generator_model_config': {'name': config['model']['name'], 'completion_method': 'litellm',
                'max_retries': 1, 'use_cache': False, 'max_tokens': config['model']['max_output_tokens']},
            'generator_prompt_file_path': str(source / 'experiments/prompts/react.txt'),
            'appworld_config': {'load_ground_truth': False, 'random_seed': config['seed'],
                'max_interactions': config['limits']['max_steps'],
                'max_api_calls_per_interaction': config['limits']['max_api_calls_per_step'],
                'timeout_seconds': config['limits']['execute_timeout_seconds']},
            'logger_config': {'verbose': False, 'color': False}, 'log_lm_calls': True,
            'max_steps': config['limits']['max_steps'], 'max_cost_overall': 1e12, 'max_cost_per_task': 1e12})
        agent.language_model.chat_completion = transport
        agent.language_model.completion_cost = lambda *args, **kwargs: 0.0
        agent.logger.initialize(experiment_name=config['experiment_name'], num_tasks=1,
                                num_processes=1, process_index=0)
        original_initialize = agent.initialize
        agent.initialize = lambda world: runtime.initialize(agent, world, original_initialize)

        def terminate(signum, frame):
            runtime.state['parent_deadline_exceeded'] = True
            raise ActorBudgetStop('parent terminated the native actor at its deadline')

        previous = signal.signal(signal.SIGTERM, terminate)
        agent.solve_task(config['task_id'], experiment_name=config['experiment_name'])
        if runtime.state['supervisor_marked_complete']:
            status = 'supervisor_complete'
    except RequestCaptured:
        _require(probe_only and transport.captured_requests == 1 and transport.provider_calls == 0,
                 'offline actor capture did not establish zero provider activity')
        status = 'prefix_ready'
    except (ResponseIdentityMismatch, FrozenIdentityMismatch) as exc:
        status, error_type, stop_campaign = 'identity_failure', type(exc).__name__, True
    except (episode.ProviderFailure, episode.UsageUnavailable) as exc:
        status, error_type, stop_campaign = 'provider_failure', type(exc).__name__, True
    except (episode.BudgetExhausted, ActorBudgetStop) as exc:
        status, budget_reason = 'budget_exhausted', str(exc)
        stop_campaign = transport.token_allowance_exceeded
    except BaseException as exc:
        status, error_type, stop_campaign = 'actor_failure', type(exc).__name__, True
        failure_traceback = traceback.format_exc()
    finally:
        if previous is not None:
            signal.signal(signal.SIGTERM, previous)
        try:
            transport.close()
            if agent is not None and agent.logger.file_console:
                agent.logger.file_console.file.close()
        except BaseException as exc:
            status, error_type, stop_campaign = 'actor_failure', type(exc).__name__, True
            failure_traceback = traceback.format_exc()
    if not transport.prefix_verified:
        status, stop_campaign = 'reconstruction_failure', True
    if guard.counts != ZERO_GUARDS or not runtime.state['world_closed']:
        stop_campaign = True
    usage_complete = len(transport.usages) == transport.provider_calls
    if not usage_complete:
        stop_campaign = True
    known = {key: sum(value[key] for value in transport.usages) for key in ZERO_USAGE}
    usage = known if usage_complete else {key: None for key in ZERO_USAGE}
    api_receipts = probe._read_lines(directory / 'api-observations.jsonl') if (
        directory / 'api-observations.jsonl').is_file() else []
    continuation_receipts = [row for row in api_receipts if row['stage'] == 'continuation']
    public_receipts = [row for row in continuation_receipts if not row['excluded_authentication']]
    continuations = [row for row in runtime.actions if row['stage'] == 'continuation']
    measured = [row for row in public_receipts if row['response_bytes'] is not None]
    measured_observations = [row for row in continuations if row['observation_utf8_bytes'] is not None]
    summary = {'schema': SCHEMA, 'status': status, 'error_type': error_type,
        'budget_reason': budget_reason, 'stop_campaign': stop_campaign, **runtime.state,
        'task_id': config['task_id'], 'arm': entry['arm'], 'entry_id': entry['episode_id'],
        'seed': config['seed'], 'pid': os.getpid(), 'plan_sha256': plan['plan_sha256'],
        'protocol_plan_sha256': plan['protocol_plan_sha256'], 'prefix_sha256': capsule['prefix_sha256'],
        'experiment_name': config['experiment_name'], 'environment': config['environment'],
        'requested_model': config['model']['name'], 'response_models': sorted(transport.response_models),
        'probe_only': probe_only, 'captured_requests': transport.captured_requests,
        'generate_attempts': transport.calls, 'provider_calls': transport.provider_calls,
        'benchmark_model_calls': transport.provider_calls, 'accepted_model_responses': transport.accepted_calls,
        'execute_attempts': len(runtime.actions), 'continuation_execute_attempts': len(continuations),
        'native_api_calls': len(runtime.api_calls), 'continuation_native_api_calls': len(continuation_receipts),
        'usage_complete': usage_complete, 'usage_is_synthetic': False, 'usage': usage,
        'known_partial_usage': known, 'dollars': None,
        'provider_usage_details': deepcopy(transport.usage_details),
        'native_dollar_bookkeeping': 'zero placeholder; provider price unknown',
        'provider_seed_forwarded': False, 'token_allowance_exceeded': transport.token_allowance_exceeded,
        'ground_truth_loaded_in_actor': False, 'scorer_calls': 0, 'guard_attempts': deepcopy(guard.counts),
        'reconstruction_seconds': (runtime.boundary['reconstruction_seconds'] if runtime.boundary else
                                   episode.clock() - started),
        'continuation_seconds': episode.clock() - transport.started if transport.prefix_verified else None,
        'elapsed_seconds': episode.clock() - started, 'consumed': deepcopy(capsule['consumed']),
        'remaining_budget': protocol.remaining(capsule, config['limits']),
        'prefix': {'verified': transport.prefix_verified, 'replayed_calls': transport.prefix.index,
                   'replayed_executes': transport.prefix.action_index, 'boundary': runtime.boundary},
        'memory': transport.memory.summary() if transport.memory is not None else None,
        'native_history': ({'num_instruction_messages': agent.num_instruction_messages,
            'max_output_length': agent.max_output_length, 'ignore_multiple_calls': agent.ignore_multiple_calls}
            if agent is not None and hasattr(agent, 'num_instruction_messages') else None),
        'api_response_accounting': {'attempts': len(continuation_receipts),
            'non_auth_attempts': len(public_receipts),
            'excluded_auth_count': len(continuation_receipts) - len(public_receipts), 'measured': len(measured),
            'complete': len(measured) == len(public_receipts),
            'known_response_bytes': sum(row['response_bytes'] for row in measured),
            'response_bytes': (sum(row['response_bytes'] for row in measured)
                               if len(measured) == len(public_receipts) else None),
            'documentation_calls': sum(row['app_name'] == 'api_docs' for row in continuation_receipts),
            'documentation_response_bytes': (sum(row['response_bytes'] for row in continuation_receipts
                if row['app_name'] == 'api_docs') if all(row['response_bytes'] is not None
                    for row in continuation_receipts if row['app_name'] == 'api_docs') else None),
            'measurement': 'Actual response.content bytes; authentication excluded; not model tokens'},
        'observation_accounting': {'execute_attempts': len(continuations),
            'measured': len(measured_observations), 'complete': len(measured_observations) == len(continuations),
            'known_utf8_bytes': sum(row['observation_utf8_bytes'] for row in measured_observations),
            'utf8_bytes': (sum(row['observation_utf8_bytes'] for row in measured_observations)
                           if len(measured_observations) == len(continuations) else None)},
        'clock': 'clock_gettime(CLOCK_MONOTONIC)'}
    if agent is not None:
        episode.write(directory / 'native-messages.json', agent.messages)
    if failure_traceback is not None:
        episode.write(directory / 'failure.json', {'error_type': error_type, 'traceback': failure_traceback})
    return summary


def child(plan_path, out, entry_id, *, probe_only=False):
    _require(sys.flags.isolated and sys.flags.dont_write_bytecode,
             'content child requires the configured interpreter with -I -B')
    plan_path, directory = Path(plan_path).resolve(), Path(out).resolve()
    plan = _load_checked(plan_path)
    entry = _entry(plan, entry_id)
    key = plan['targets'][entry['task_index']]['prefix']['source_model']['api_key_env']
    credential = os.environ.get(key)
    credentials = {} if probe_only or not credential else {key: credential}
    os.environ.clear()
    os.environ.update(child_environment(plan, directory, credentials))
    directory.mkdir(parents=True, exist_ok=False)
    began = episode.clock()
    config = None
    guard = None
    summary = None
    try:
        for name in ('home', 'tmp', 'ipython', 'xdg-cache', 'runtime', 'cache'):
            (directory / name).mkdir()
        (directory / 'runtime/data').symlink_to(Path(plan['environment']['root']) / 'data',
                                              target_is_directory=True)
        config = base_config(plan, entry, directory)
        episode.write(directory / 'config.json', config)
        episode.write(directory / 'actor-claim.json', {'pid': os.getpid(), 'entry_id': entry_id,
            'plan_sha256': plan['plan_sha256'], 'probe_only': probe_only,
            'model_credential_present_at_start': bool(credential) and not probe_only})
        guard = LiveGuard(config['model'], directory)
        guard.install()
        summary = _native_actor(plan, entry, config, directory, guard, probe_only=probe_only,
                                audit_plan=lambda: _load_checked(plan_path, expected=plan))
    except BaseException as exc:
        summary = {'schema': SCHEMA, 'status': 'actor_failure', 'stop_campaign': True,
            'error_type': type(exc).__name__, 'task_id': plan['targets'][entry['task_index']]['task_id'],
            'entry_id': entry_id, 'arm': entry['arm'], 'pid': os.getpid(),
            'plan_sha256': plan['plan_sha256'], 'probe_only': probe_only,
            'world_closed': False, 'usage_complete': False,
            'usage': {key: None for key in ZERO_USAGE}, 'known_partial_usage': deepcopy(ZERO_USAGE),
            'dollars': None, 'guard_attempts': None if guard is None else deepcopy(guard.counts),
            'elapsed_seconds': episode.clock() - began}
        if not (directory / 'failure.json').exists():
            episode.write(directory / 'failure.json', {'error_type': type(exc).__name__,
                                                      'traceback': traceback.format_exc()})
    finally:
        os.environ.pop(key, None)
    try:
        _load_checked(plan_path, expected=plan)
        after = {'status': 'ok', 'plan_sha256': plan['plan_sha256']}
    except BaseException as exc:
        after = {'status': 'failed', 'error_type': type(exc).__name__}
        summary.update(stop_campaign=True, plan_audit_failure=True)
    episode.write(directory / 'plan-audits.json', {
        'before': {'status': 'ok', 'plan_sha256': plan['plan_sha256']}, 'after': after})
    episode.write(directory / 'actor.json', summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    command = commands.add_parser('child')
    command.add_argument('--plan', type=Path, required=True)
    command.add_argument('--out', type=Path, required=True)
    command.add_argument('--entry-id', required=True)
    command.add_argument('--probe-only', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = child(args.plan, args.out, args.entry_id, probe_only=args.probe_only)
    except Exception as exc:
        print(json.dumps({'status': 'failed', 'error_type': type(exc).__name__}), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 1 if result.get('stop_campaign', True) else 0


if __name__ == '__main__':
    raise SystemExit(main())
