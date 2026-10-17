"""Native-loop doubles and disposable audit guards, without live model calls."""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
from types import ModuleType, SimpleNamespace

import pytest

from scripts import appworld_content_actor as actor
from scripts import appworld_content_probe as probe
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint
from test_appworld_content_probe import capsule


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def make_plan(tmp_path, wire='responses'):
    targets = [{'task_id': task_id, 'seed': 123, 'prefix': capsule(task_id, wire)}
               for task_id in ('692c77d_2', 'aa8502b_2')]
    schedule = [{'episode_id': f'{index + 1:02d}-{task_id}-{arm_index + 1:02d}',
                 'task_index': index, 'arm': arm, 'seed': 123, 'replicate_id': 0}
                for index, task_id in enumerate(('692c77d_2', 'aa8502b_2'))
                for arm_index, arm in enumerate(probe.ARMS)]
    plan = {'targets': targets, 'schedule': schedule, 'plan_sha256': 'c' * 64,
        'protocol_plan_sha256': 'a' * 64, 'preflight_sha256': 'd' * 64,
        'limits': {**targets[0]['prefix']['source_limits'], 'wall_seconds': 1200},
        'replay_wall_seconds': 120, 'guard_helper_path': str(tmp_path / 'public-guard.py'),
        'rendered': {'NO_MEMORY': '', 'GENERIC_REMINDER': '\n\nOptional reminder.\nVerify results.\n',
            'DOC_STRATEGY': '\n\nOptional advice. Source: docs.\nUse the batch API.\n',
            'SOURCE_EXPERIENCE': '\n\nOptional advice. Source: experience.\nUse the batch API.\n'},
        'environment': {'source': str(tmp_path / 'native-source'),
            'root': str(tmp_path / 'original-runtime'), 'cache': str(tmp_path / 'original-cache'),
            'python': sys.executable},
        'identities': {'code': [{'path': str(Path(actor.__file__).resolve()),
                                 'sha256': episode.digest(actor.__file__)}]},
        'expected_boundaries': {}, 'expected_requests': {}}
    (Path(plan['environment']['root']) / 'data').mkdir(parents=True)
    for entry in schedule:
        frozen = targets[entry['task_index']]['prefix']
        namespace = {}
        for step in frozen['steps']:
            prefix._docs_code(step['action']['arguments']['code'], namespace)
        all_calls = [call for step in frozen['steps'] for call in step['action']['native_api_calls']]
        state = {'checkpoint_files': {'state.jsonl': hashlib.sha256(b'public-db-v1\n').hexdigest()},
            'python_rng_sha256': fingerprint(random.Random(123).getstate()),
            'namespace': namespace, 'namespace_names': frozen['namespace_names'],
            'native_interactions': 2, 'api_calls_sha256': fingerprint(all_calls),
            'messages_sha256': fingerprint(frozen['next_messages']),
            'consumed': deepcopy(frozen['consumed']),
            'remaining_budget': probe._remaining(frozen, plan['limits']),
            'max_api_calls_per_step': plan['limits']['max_api_calls_per_step'],
            'execute_timeout_seconds': plan['limits']['execute_timeout_seconds']}
        plan['expected_boundaries'][entry['episode_id']] = {
            'schema': 'egab.appworld_content_boundary.v1', 'task_id': frozen['task_id'],
            'plan_sha256': plan['protocol_plan_sha256'], 'prefix_sha256': frozen['prefix_sha256'],
            'probe_only': True, 'state': state, 'state_sha256': fingerprint(state)}
        messages = probe._expected_messages(frozen, plan['rendered'][entry['arm']])
        budget = probe._request_budget(frozen, plan['limits'], frozen['source_model'], messages,
                                       plan['rendered'][entry['arm']])
        plan['expected_requests'][entry['episode_id']] = probe._expected_request(
            frozen['source_model'], messages, budget)
    return plan


class GuardDouble:
    def __init__(self):
        self.inside_execute = self.sending = False
        self.counts = deepcopy(actor.ZERO_GUARDS)
        self.windows = 0

    @contextmanager
    def provider(self):
        assert not self.inside_execute and not self.sending
        self.sending = True
        self.windows += 1
        try:
            yield
        finally:
            self.sending = False

    def block(self, kind, **details):
        self.counts[kind] += 1
        raise actor.ActorSafetyViolation(kind)


class ChatDouble:
    def __init__(self, response, guard):
        self.response, self.guard, self.requests, self.closed = response, guard, [], False

    def post(self, url, *, json, timeout):
        assert self.guard.sending and not self.guard.inside_execute
        self.requests.append(deepcopy(json))
        response = self.response[len(self.requests) - 1] if isinstance(self.response, list) else self.response
        return SimpleNamespace(status_code=200, json=lambda: deepcopy(response))

    def close(self):
        self.closed = True


class ResponsesDouble:
    def __init__(self, response, guard):
        self.response, self.guard, self.requests, self.closed = response, guard, [], False
        self.responses = self

    @contextmanager
    def create(self, **kwargs):
        assert self.guard.sending and not self.guard.inside_execute
        self.requests.append({key: deepcopy(value) for key, value in kwargs.items() if key != 'timeout'})
        response = self.response[len(self.requests) - 1] if isinstance(self.response, list) else self.response
        yield iter([SimpleNamespace(model_dump=lambda **_: {
            'type': 'response.completed', 'response': deepcopy(response)})])

    def close(self):
        self.closed = True


class PublicResponse:
    def __init__(self, value):
        self.value, self.status_code = value, 200
        self.content = json.dumps(value, ensure_ascii=False).encode('utf-8')

    def json(self):
        return deepcopy(self.value)


class RequesterDouble:
    def __init__(self):
        self.requests = []
        self.request_tracker = SimpleNamespace(max_num_requests=10)
        self.fail = False
        self.unmeasured = False

    def _get(self, url, data=None, **kwargs):
        self.requests.append({'method': 'get', 'url': url, 'data': deepcopy(data or {})})
        if self.fail:
            raise RuntimeError('fixture dispatch failed before receiving a response')
        if data and 'access_token' in data:
            data.pop('access_token')
        result = PublicResponse({'fixture': 'public', 'url': url, 'rows': []})
        if self.unmeasured:
            result.content = None
        return result

    _post = _put = _patch = _delete = _get

    def request(self, _app_name, _api_name, **kwargs):
        url = '/api_docs/api_doc' if _app_name == 'api_docs' else f'/{_app_name}/{_api_name}'
        return self._get(url, data=deepcopy(kwargs)).json()


class WorldDouble:
    def __init__(self, config, frozen, directory):
        self.config, self.frozen, self.directory = config, frozen, directory
        self.task_id = frozen['task_id']
        self.task = SimpleNamespace(ground_truth=None, instruction=frozen['public_task']['instruction'],
                                    supervisor=frozen['public_task']['supervisor'])
        self.num_interactions = 0
        self.requester = RequesterDouble()
        self.shell = SimpleNamespace(user_ns={})
        self.output_checkpoints_directory = directory / 'native-checkpoints'
        self.completed = self.closed = False
        self.continuation_steps = 1
        self.mark_complete = True
        self.continuation_api = 'show_liked_songs'
        self.executed = []

    def execute(self, code):
        self.executed.append(code)
        self.num_interactions += 1
        if len(self.executed) <= 2:
            step = self.frozen['steps'][len(self.executed) - 1]
            assert code == step['action']['arguments']['code']
            calls, _ = prefix._docs_code(code, self.shell.user_ns)
            for call in calls:
                self.requester.request('api_docs', 'show_api_doc', **call['data'])
            return step['action']['observation']
        assert code == 'print("done")'
        self.requester.request('spotify', self.continuation_api, access_token='fixture-app-token',
                               page_index=0, page_limit=20)
        self.completed = self.mark_complete and len(self.executed) >= 2 + self.continuation_steps
        return 'done: 已完成'

    def save_state(self, name):
        assert name == 'egab-content-prefix-boundary'
        checkpoint = self.output_checkpoints_directory / 'boundary'
        checkpoint.mkdir(parents=True)
        (checkpoint / 'state.jsonl').write_bytes(b'public-db-v1\n')
        return 'boundary'

    def save_logs(self):
        write(episode.native_task_path(self.config) / 'logs/fixture.json', {'closed': True})

    def task_completed(self):
        return self.completed

    def close(self):
        self.closed = True


def provider_response(wire, mutation=None):
    content = '```python\nprint("done")\n```'
    response = {'model': 'fixture', 'choices': [{'message': {'role': 'assistant', 'content': content},
                                                'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}}
    if wire == 'responses':
        response = {'model': 'fixture', 'status': 'completed',
            'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': content}]}],
            'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
    if mutation == 'model':
        response['model'] = 'unfrozen-model'
    elif mutation == 'missing_model':
        response.pop('model')
    elif mutation == 'usage':
        response.pop('usage')
    elif mutation == 'incomplete':
        if wire == 'responses':
            response['status'] = 'incomplete'
        else:
            response['choices'][0]['finish_reason'] = 'length'
    elif mutation == 'usage_details':
        field = 'input_tokens_details' if wire == 'responses' else 'prompt_tokens_details'
        response['usage'][field] = {'cached_tokens': 11}
    elif mutation == 'details':
        input_name = 'input_tokens_details' if wire == 'responses' else 'prompt_tokens_details'
        output_name = 'output_tokens_details' if wire == 'responses' else 'completion_tokens_details'
        response['usage'][input_name] = {'cached_tokens': 7}
        response['usage'][output_name] = {'reasoning_tokens': 3}
    elif mutation == 'inconsistent_usage':
        response['usage']['total_tokens'] += 1
    return response


def run_native_double(tmp_path, monkeypatch, *, arm='SOURCE_EXPERIENCE', wire='responses',
                      probe_only=False, mutation=None, plan_mutation=None, continuation_steps=1,
                      mark_complete=True, continuation_api='show_liked_songs', unmeasured=False):
    plan = make_plan(tmp_path, wire)
    entry = next(row for row in plan['schedule'] if row['task_index'] == 0 and row['arm'] == arm)
    if plan_mutation:
        plan_mutation(plan, entry)
    directory = tmp_path / 'episode'
    directory.mkdir()
    config = actor.base_config(plan, entry, directory)
    write(directory / 'config.json', config)
    frozen = plan['targets'][0]['prefix']
    world = WorldDouble(config, frozen, directory)
    world.continuation_steps, world.mark_complete = continuation_steps, mark_complete
    world.continuation_api, world.requester.unmeasured = continuation_api, unmeasured
    guard = GuardDouble()
    response = ([provider_response(wire, value) for value in mutation] if isinstance(mutation, list)
                else provider_response(wire, mutation))
    chat, responses = ChatDouble(response, guard), ResponsesDouble(response, guard)
    original_transport = actor.ContinuationTransport

    def transport(*args, **kwargs):
        result = original_transport(*args, **kwargs, client=chat)
        if wire == 'responses' and not probe_only:
            result.responses_client = responses
        return result

    class NativeAgentDouble:
        def __init__(self):
            self.language_model = SimpleNamespace()
            self.logger = SimpleNamespace(file_console=None, initialize=lambda **_: None)
            self.messages = []
            self.num_instruction_messages = 2
            self.max_output_length = 50000
            self.ignore_multiple_calls = True

        @classmethod
        def from_dict(cls, settings):
            assert not os.environ.get(config['model']['api_key_env'])
            assert settings['generator_model_config']['max_retries'] == 1
            assert settings['appworld_config']['load_ground_truth'] is False
            assert settings['max_steps'] == config['limits']['max_steps']
            return cls()

        def initialize(self, current):
            assert current is world
            random.seed(123)
            self.messages = deepcopy(frozen['steps'][0]['request'].get(
                'messages', frozen['steps'][0]['request'].get('input')))

        def solve_task(self, task_id, experiment_name):
            assert task_id == config['task_id'] and experiment_name == config['experiment_name']
            try:
                self.initialize(world)
                previous = None
                for _ in range(2 + continuation_steps):
                    if previous is not None:
                        self.messages.append({'role': 'user', 'content': 'Output:\n```\n' + previous + '```\n\n'})
                    generated = self.language_model.chat_completion(messages=deepcopy(self.messages))
                    content = generated['choices'][0]['message']['content']
                    match = re.search(r'```python\n(.*?)```', content, re.DOTALL)
                    assert match is not None
                    self.messages.append({'role': 'assistant', 'content': content[:match.end()] + '\n\n'})
                    previous = world.execute(match.group(1).strip())
                    if world.task_completed():
                        break
            finally:
                world.close()

    parents = ('appworld_experiments', 'appworld_experiments.code', 'appworld_experiments.code.ace')
    modules = {name: ModuleType(name) for name in parents}
    for module in modules.values():
        module.__path__ = []
    ace = modules[parents[-1]]
    ace.BaseAgent = NativeAgentDouble
    for name in ('base_agent', 'base_react', 'lite_llm_generator'):
        module = ModuleType(parents[-1] + '.' + name)
        module.__file__ = str(Path(config['environment']['source']) / 'experiments/code/ace' / (name + '.py'))
        setattr(ace, name, module)
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    ground_truth = SimpleNamespace(load=lambda: pytest.fail('ground truth was loaded'))
    monkeypatch.setattr(probe, '_helper', lambda path: SimpleNamespace(
        verify_runtime=lambda environment, directory: (object, ground_truth)))
    monkeypatch.setattr(actor, 'ContinuationTransport', transport)
    monkeypatch.setenv(config['model']['api_key_env'], 'fixture-provider-credential')
    audits = []
    saved_rng = random.getstate()
    try:
        summary = actor._native_actor(plan, entry, config, directory, guard,
            probe_only=probe_only, audit_plan=lambda: audits.append(True))
    finally:
        random.setstate(saved_rng)
    return SimpleNamespace(plan=plan, entry=entry, directory=directory, config=config,
                           summary=summary, world=world, guard=guard, chat=chat,
                           responses=responses, audits=audits)


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
@pytest.mark.parametrize('arm', probe.ARMS)
@pytest.mark.parametrize('probe_only', [False, True])
def test_native_path_replays_exact_boundary_then_runs_or_captures(
        tmp_path, monkeypatch, arm, wire, probe_only):
    case = run_native_double(tmp_path, monkeypatch, arm=arm, wire=wire, probe_only=probe_only)
    summary, directory = case.summary, case.directory
    assert summary['status'] == ('prefix_ready' if probe_only else 'supervisor_complete')
    assert summary['stop_campaign'] is False and summary['world_closed'] is True
    assert case.world.closed and case.guard.counts == actor.ZERO_GUARDS
    assert summary['prefix']['verified'] is True
    assert summary['prefix']['replayed_calls'] == summary['prefix']['replayed_executes'] == 2
    expected_boundary = case.plan['expected_boundaries'][case.entry['episode_id']]
    assert summary['prefix']['boundary']['state'] == expected_boundary['state']
    assert summary['prefix']['boundary']['plan_sha256'] == case.plan['plan_sha256']
    assert summary['prefix']['boundary']['protocol_plan_sha256'] == case.plan['protocol_plan_sha256']
    assert summary['generate_attempts'] == 1
    assert summary['provider_calls'] == summary['benchmark_model_calls'] == int(not probe_only)
    assert summary['captured_requests'] == int(probe_only)
    assert summary['continuation_execute_attempts'] == int(not probe_only)
    assert summary['execute_attempts'] == 2 + int(not probe_only)
    assert summary['native_api_calls'] == 3 + int(not probe_only)
    assert summary['continuation_native_api_calls'] == int(not probe_only)
    assert summary['usage_complete'] is True and summary['usage_is_synthetic'] is False
    assert summary['usage'] == (actor.ZERO_USAGE if probe_only else {
        'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15})
    assert summary['dollars'] is None and summary['scorer_calls'] == 0
    assert summary['consumed']['usage']['total_tokens'] == 30
    assert summary['remaining_budget']['total_tokens'] == 3970
    assert summary['memory']['opportunities'] == summary['memory']['submitted_calls'] == 1
    assert summary['memory']['delivered_calls'] == int(arm != 'NO_MEMORY')
    assert len(case.audits) == 2
    episode.validate(episode.read(directory / 'config.json'))
    assert 'prefix' not in episode.read(directory / 'config.json')
    actual_request = episode.read(directory / 'calls/001/request.json')
    assert actual_request == case.plan['expected_requests'][case.entry['episode_id']]
    history = episode.read(directory / 'native-messages.json')
    original = case.plan['targets'][0]['prefix']['next_messages']
    assert history[:len(original)] == original
    events = probe._read_lines(directory / 'memory-events.jsonl')
    assert len(events) == 1 and events[0]['request_sha256'] == fingerprint(actual_request)
    receipts = probe._read_lines(directory / 'brief-receipts.jsonl')
    assert [row['kind'] for row in receipts] == ['prepare', 'submit']
    assert receipts[0]['original_messages_sha256'] == fingerprint(original)
    actions = probe._read_lines(directory / 'actions.jsonl')
    assert [row['stage'] for row in actions[:2]] == ['replay', 'replay']
    assert all(row['model_call_index'] == 0 for row in actions[:2])
    if probe_only:
        assert not case.chat.requests and not case.responses.requests and case.guard.windows == 0
        assert {path.name for path in (directory / 'calls/001').iterdir()} == {
            'request.json', 'offline.json', 'timing.json'}
    else:
        client = case.responses if wire == 'responses' else case.chat
        assert client.requests == [actual_request] and client.closed
        assert case.guard.windows == 1
        assert episode.read(directory / 'calls/001/validation.json')['accepted'] is True
        send = episode.read(directory / 'calls/001/send.json')
        assert send['attempt'] == 1 and send['retries'] == 0 and send['attempt_started'] is True
        assert send['request_sent'] is None and send['request_sha256'] == fingerprint(actual_request)
        assert summary['api_response_accounting']['attempts'] == 1
        assert summary['api_response_accounting']['complete'] is True
        api = probe._read_lines(directory / 'api-observations.jsonl')[-1]
        assert api['app_name'] == 'spotify' and api['api_name'] == 'show_liked_songs'
        assert api['stage'] == 'continuation' and api['api_call_index'] == 4
        assert api['data']['access_token'] == 'fixture-app-token'
        assert api['response_bytes'] == len(PublicResponse({
            'fixture': 'public', 'url': '/spotify/show_liked_songs', 'rows': []}).content)
        result = probe._read_lines(directory / 'api-results.jsonl')[-1]
        assert 'access_token' not in result['parameters']
        assert result['result']['rows'] == [] and result['result_redacted'] is False
        assert summary['observation_accounting']['utf8_bytes'] == len('done: 已完成'.encode('utf-8'))


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
@pytest.mark.parametrize('mutation', ['model', 'missing_model', 'usage', 'inconsistent_usage',
                                     'incomplete', 'usage_details'])
def test_unverified_response_stops_before_native_parser_or_new_execute(tmp_path, monkeypatch, wire, mutation):
    case = run_native_double(tmp_path, monkeypatch, wire=wire, mutation=mutation)
    summary = case.summary
    assert summary['status'] == ('identity_failure' if mutation in ('model', 'missing_model') else 'provider_failure')
    assert summary['stop_campaign'] is True and summary['world_closed'] is True
    assert summary['provider_calls'] == 1 and summary['accepted_model_responses'] == 0
    assert summary['execute_attempts'] == 2 and summary['continuation_execute_attempts'] == 0
    assert summary['native_api_calls'] == 3 and summary['continuation_native_api_calls'] == 0
    assert len(case.world.executed) == 2
    assert episode.read(case.directory / 'native-messages.json') == case.plan['targets'][0]['prefix']['next_messages']
    assert episode.read(case.directory / 'calls/001/response.json') == provider_response(wire, mutation)
    validation = episode.read(case.directory / 'calls/001/validation.json')
    assert validation['accepted'] is False and validation['validated_before_native_parser'] is True
    if mutation in ('usage', 'inconsistent_usage'):
        assert summary['usage_complete'] is False
        assert all(value is None for value in summary['usage'].values())
        assert summary['known_partial_usage'] == actor.ZERO_USAGE
    else:
        assert summary['usage_complete'] is True and summary['usage']['total_tokens'] == 15


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
def test_second_continuation_has_no_advice_and_usage_counts_complete_responses(tmp_path, monkeypatch, wire):
    case = run_native_double(tmp_path, monkeypatch, wire=wire, continuation_steps=2)
    summary = case.summary
    assert summary['status'] == 'supervisor_complete' and not summary['stop_campaign']
    assert summary['provider_calls'] == summary['accepted_model_responses'] == 2
    assert summary['continuation_execute_attempts'] == 2 and summary['usage']['total_tokens'] == 30
    events = probe._read_lines(case.directory / 'memory-events.jsonl')
    assert [row['brief'] for row in events] == [case.plan['rendered'][case.entry['arm']], '']
    assert [row['opportunity'] for row in events] == [True, False]
    first = episode.read(case.directory / 'calls/001/request.json')
    second = episode.read(case.directory / 'calls/002/request.json')
    first_messages = first.get('messages', first.get('input'))
    second_messages = second.get('messages', second.get('input'))
    assert first_messages[-1]['content'].endswith(case.plan['rendered'][case.entry['arm']])
    assert second_messages[:len(case.plan['targets'][0]['prefix']['next_messages'])] == (
        case.plan['targets'][0]['prefix']['next_messages'])
    assert case.plan['rendered'][case.entry['arm']] not in second_messages[-3]['content']
    assert summary['memory']['delivered_calls'] == summary['memory']['opportunities'] == 1


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
def test_missing_later_usage_retains_known_cost_and_does_not_execute_its_response(tmp_path, monkeypatch, wire):
    case = run_native_double(tmp_path, monkeypatch, wire=wire, continuation_steps=2,
                             mutation=[None, 'usage'])
    summary = case.summary
    assert summary['status'] == 'provider_failure' and summary['stop_campaign']
    assert summary['world_closed'] and summary['provider_calls'] == 2
    assert summary['accepted_model_responses'] == summary['continuation_execute_attempts'] == 1
    assert summary['usage_complete'] is False and all(value is None for value in summary['usage'].values())
    assert summary['known_partial_usage'] == {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}
    assert (case.directory / 'calls/002/send.json').is_file()
    assert not episode.read(case.directory / 'calls/002/validation.json')['accepted']


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
def test_cached_and_reasoning_usage_are_subsets_of_inclusive_provider_totals(tmp_path, monkeypatch, wire):
    case = run_native_double(tmp_path, monkeypatch, wire=wire, mutation='details')
    assert case.summary['status'] == 'supervisor_complete'
    assert case.summary['usage']['total_tokens'] == 15
    assert case.summary['provider_usage_details'] == [{
        'cached_input_tokens': 7, 'reasoning_output_tokens': 3, 'included_in_usage_totals': True}]


def test_normally_closed_step_limit_remains_scoreable(tmp_path, monkeypatch):
    case = run_native_double(tmp_path, monkeypatch, mark_complete=False)
    assert case.summary['status'] == 'step_limit' and case.summary['world_closed']
    assert case.summary['stop_campaign'] is False and case.summary['usage_complete'] is True


def test_wall_expiry_after_request_construction_but_before_send_has_zero_provider_cost(tmp_path, monkeypatch):
    original = actor.NativeRuntime.before_request

    def before_request(runtime):
        original(runtime)
        if runtime.transport.prefix_verified and runtime.transport.calls == 1:
            raise actor.ActorBudgetStop('fixture continuation deadline expired before send')

    monkeypatch.setattr(actor.NativeRuntime, 'before_request', before_request)
    case = run_native_double(tmp_path, monkeypatch)
    summary = case.summary
    assert summary['status'] == 'budget_exhausted' and summary['world_closed']
    assert summary['stop_campaign'] is False and summary['usage_complete'] is True
    assert summary['generate_attempts'] == 1 and summary['provider_calls'] == 0
    assert summary['usage'] == actor.ZERO_USAGE and summary['continuation_execute_attempts'] == 0
    assert (case.directory / 'calls/001/request.json').is_file()
    assert not (case.directory / 'calls/001/send.json').exists()
    assert not (case.directory / 'memory-events.jsonl').exists()
    assert not episode.read(case.directory / 'calls/001/validation.json')['accepted']


def test_provider_interruption_at_deadline_has_unknown_usage_and_stops_campaign(tmp_path, monkeypatch):
    def interrupted(self, **kwargs):
        raise actor.ActorBudgetStop('fixture deadline expired after provider send began')
        yield

    monkeypatch.setattr(ResponsesDouble, 'create', contextmanager(interrupted))
    case = run_native_double(tmp_path, monkeypatch)
    assert case.summary['status'] == 'budget_exhausted' and case.summary['world_closed']
    assert case.summary['stop_campaign'] is True and case.summary['usage_complete'] is False
    assert case.summary['provider_calls'] == 1 and case.summary['continuation_execute_attempts'] == 0
    assert all(value is None for value in case.summary['usage'].values())


def test_authentication_response_bytes_are_excluded_from_cost_totals(tmp_path, monkeypatch):
    case = run_native_double(tmp_path, monkeypatch, continuation_api='login')
    accounting = case.summary['api_response_accounting']
    assert accounting['attempts'] == accounting['excluded_auth_count'] == 1
    assert accounting['non_auth_attempts'] == accounting['measured'] == accounting['response_bytes'] == 0
    receipt = probe._read_lines(case.directory / 'api-observations.jsonl')[-1]
    assert receipt['excluded_authentication'] is True and receipt['response_bytes'] > 0
    result = probe._read_lines(case.directory / 'api-results.jsonl')[-1]
    assert result['result_redacted'] is True and result['result_available'] is True
    assert result['result'] is result['result_json_bytes'] is None


def test_unmeasurable_response_size_stays_unknown_with_known_partial_sum(tmp_path, monkeypatch):
    case = run_native_double(tmp_path, monkeypatch, unmeasured=True)
    accounting = case.summary['api_response_accounting']
    assert accounting['complete'] is False and accounting['response_bytes'] is None
    assert accounting['known_response_bytes'] == accounting['measured'] == 0
    assert accounting['non_auth_attempts'] == 1
    assert probe._read_lines(case.directory / 'api-observations.jsonl')[-1]['response_bytes'] is None


@pytest.mark.parametrize('field', ['checkpoint_files', 'python_rng_sha256', 'namespace',
    'native_interactions', 'api_calls_sha256', 'messages_sha256', 'consumed', 'remaining_budget'])
def test_complete_preflight_state_is_required_before_any_send(tmp_path, monkeypatch, field):
    def change(plan, entry):
        expected = plan['expected_boundaries'][entry['episode_id']]
        value = expected['state'][field]
        if isinstance(value, dict):
            value['fixture_drift'] = True
        elif isinstance(value, int):
            expected['state'][field] += 1
        else:
            expected['state'][field] = '0' * 64
        expected['state_sha256'] = fingerprint(expected['state'])

    case = run_native_double(tmp_path, monkeypatch, plan_mutation=change)
    assert case.summary['status'] == 'reconstruction_failure' and case.summary['stop_campaign']
    assert case.summary['provider_calls'] == case.summary['generate_attempts'] == 0
    assert not case.responses.requests and not case.chat.requests
    assert len(case.world.executed) == 2 and case.world.closed
    assert not (case.directory / 'calls').exists()


def test_first_request_drift_is_saved_but_never_sent(tmp_path, monkeypatch):
    def change(plan, entry):
        plan['expected_requests'][entry['episode_id']]['max_output_tokens'] += 1

    case = run_native_double(tmp_path, monkeypatch, plan_mutation=change)
    assert case.summary['status'] == 'identity_failure' and case.summary['stop_campaign']
    assert case.summary['prefix']['verified'] and case.world.closed
    assert case.summary['generate_attempts'] == 1 and case.summary['provider_calls'] == 0
    assert not case.responses.requests and case.summary['continuation_execute_attempts'] == 0
    assert (case.directory / 'calls/001/request.json').is_file()
    assert not (case.directory / 'memory-events.jsonl').exists()


def test_one_shot_advice_is_not_repeated_or_written_into_native_history(tmp_path):
    messages = [{'role': 'system', 'content': 'native'}, {'role': 'user', 'content': 'current'}]
    original = deepcopy(messages)
    events = []
    receipt = actor.BriefReceipts(actor.protocol.OneShotBrief(
        'DOC_STRATEGY', '\n advice', 'a' * 64, '692c77d_2', events.append), tmp_path,
        lambda index, request: None)
    for index in (1, 2):
        prepared = receipt.prepare(messages, remaining_actions=4 - index)
        expected = deepcopy(messages)
        if index == 1:
            expected[-1]['content'] += '\n advice'
        assert prepared['messages'] == expected
        receipt.submit(prepared, model_call_index=index, request={'input': expected})
    assert messages == original
    assert [event['brief'] for event in events] == ['\n advice', '']
    assert receipt.summary()['delivered_calls'] == receipt.summary()['opportunities'] == 1
    assert receipt.summary()['submitted_calls'] == 2


def test_child_environment_allows_only_configured_credential_and_base_config_is_bare(tmp_path, monkeypatch):
    plan = make_plan(tmp_path)
    monkeypatch.setenv('UNRELATED_SECRET', 'fixture')
    monkeypatch.setenv('HTTPS_PROXY', 'http://unrelated.invalid')
    monkeypatch.setenv('PYTHONPATH', '/unrelated')
    key = plan['targets'][0]['prefix']['source_model']['api_key_env']
    directory = tmp_path / 'child'
    scorer = actor.child_environment(plan, directory)
    live = actor.child_environment(plan, directory, {key: 'provider-fixture'})
    assert live == {**scorer, key: 'provider-fixture'}
    assert not {key, 'UNRELATED_SECRET', 'HTTPS_PROXY', 'PYTHONPATH'} & scorer.keys()
    assert scorer['HOME'] == str(directory / 'home')
    with pytest.raises(ValueError, match='unconfigured'):
        actor.child_environment(plan, directory, {'UNRELATED_SECRET': 'fixture'})
    first = actor.base_config(plan, plan['schedule'][0], directory)
    second = actor.base_config(plan, plan['schedule'][0], tmp_path / 'other')
    assert first['experiment_name'] != second['experiment_name']
    assert 'memory' not in first and 'prefix' not in first
    episode.validate(first)


@pytest.mark.parametrize('mutation', ['none', 'code', 'wall', 'rebuild', 'nonwall', 'model', 'proxy', 'plan'])
def test_actor_loader_enforces_frozen_executable_model_and_original_nonwall_caps(tmp_path, monkeypatch, mutation):
    plan = make_plan(tmp_path)
    expected = deepcopy(plan) if mutation == 'plan' else None
    if mutation == 'code':
        plan['identities']['code'][0]['sha256'] = '0' * 64
    elif mutation == 'wall':
        plan['limits']['wall_seconds'] = 1199
    elif mutation == 'rebuild':
        plan['replay_wall_seconds'] = 121
    elif mutation == 'nonwall':
        plan['limits']['max_api_calls'] += 1
    elif mutation in ('model', 'proxy'):
        frozen = plan['targets'][0]['prefix']
        if mutation == 'model':
            frozen['source_model']['name'] = 'changed'
        else:
            frozen['source_model']['proxy_env'] = 'UNBOUND_PROXY'
        frozen['prefix_sha256'] = fingerprint({k: v for k, v in frozen.items() if k != 'prefix_sha256'})
    elif mutation == 'plan':
        plan['plan_sha256'] = 'e' * 64
    path = tmp_path / 'plan.json'
    write(path, plan)
    validations = []
    monkeypatch.setattr(actor, '_study', lambda: SimpleNamespace(load_plan=episode.read,
        validate_plan=lambda value, *, check_files: validations.append(check_files)))
    if mutation == 'none':
        assert actor._load_checked(path) == plan
    else:
        with pytest.raises(ValueError):
            actor._load_checked(path, expected=expected)
    assert validations == [True]


@pytest.mark.parametrize('api_name', ['login', 'show_account_passwords', 'reset_password', 'get_access_token'])
def test_authentication_results_are_explicitly_unexported(api_name):
    assert actor._public_result('spotify', api_name, {'secret': 'fixture'}) == (None, None, True)


def test_public_result_and_response_bytes_use_distinct_explicit_measurements():
    value = {'z': '完成', 'a': []}
    exported, size, redacted = actor._public_result('spotify', 'show_profile', value)
    expected = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    assert exported == value and size == len(expected) and redacted is False
    raw, source = actor._response_payload(SimpleNamespace(content=b'raw\x00bytes'))
    assert raw == b'raw\x00bytes' and source == 'response.content'
    assert actor._response_payload(object()) == (None, None)


def test_installed_audit_guard_allows_only_configured_provider_window_and_blocks_private_reads(tmp_path):
    code = '''
import json
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, sys.argv[1])
from scripts.appworld_content_actor import ActorSafetyViolation, LiveGuard

directory = Path(sys.argv[2])
server = socket.socket()
server.bind(('127.0.0.1', 0))
server.listen(1)
port = server.getsockname()[1]
guard = LiveGuard({'base_url': 'http://127.0.0.1:' + str(port) + '/v1', 'proxy_env': None}, directory)
guard.install()
with guard.provider():
    client = socket.create_connection(('127.0.0.1', port), timeout=2)
    accepted, _ = server.accept()
    client.sendall(b'fixture')
    assert accepted.recv(7) == b'fixture'
    client.close()
    accepted.close()
for operation in [lambda: socket.create_connection(('127.0.0.1', port), timeout=1),
                  lambda: socket.getaddrinfo('unconfigured.invalid', port),
                  lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM).sendto(b'fixture', ('127.0.0.1', port)),
                  lambda: (directory / 'ground_truth' / 'solution.py').read_text()]:
    try:
        operation()
        raise AssertionError('guard allowed an unbound operation')
    except ActorSafetyViolation:
        pass
guard.inside_execute = True
try:
    socket.socket().connect(('127.0.0.1', port))
    raise AssertionError('native execute opened a provider socket')
except ActorSafetyViolation:
    pass
server.close()
print(json.dumps(guard.counts))
'''
    result = subprocess.run([sys.executable, '-I', '-B', '-c', code,
        str(Path(actor.__file__).resolve().parents[1]), str(tmp_path)],
        text=True, capture_output=True, timeout=10, check=True)
    assert json.loads(result.stdout) == {'network': 4, 'private_path': 1, 'ground_truth_loader': 0}
    rows = probe._read_lines(tmp_path / 'guard.jsonl')
    assert rows[0]['event'] == 'start' and rows[0]['phase'] == 'actor'
    assert len([row for row in rows if row['event'] == 'blocked']) == 5


def test_cli_probe_flag_is_available_without_native_imports():
    result = subprocess.run([sys.executable, '-I', '-B', actor.__file__, 'child', '--help'],
                            text=True, capture_output=True, timeout=10, check=True)
    assert '--probe-only' in result.stdout
