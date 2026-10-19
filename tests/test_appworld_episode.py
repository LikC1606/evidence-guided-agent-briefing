from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import appworld_episode as episode


def config():
    return {'schema': episode.SCHEMA, 'task_id': '82e2fac_1', 'experiment_name': 'test-native',
            'seed': 123, 'environment': {'source': '/source', 'root': '/runtime',
                                       'cache': '/cache', 'python': '/python'},
            'model': {'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
                      'max_output_tokens': 100, 'timeout_seconds': 10, 'responses': ['hello']},
            'limits': {'max_steps': 4, 'max_model_calls': 2, 'max_api_calls': 3,
                       'max_api_calls_per_step': 2, 'max_total_tokens': 10000,
                       'wall_seconds': 60, 'execute_timeout_seconds': 10}}


def response(usage=None, content='```python\nprint(1)\n```'):
    return {'model': 'returned-alias', 'choices': [{'message': {'content': content}}],
            'usage': usage or {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}}


class Client:
    def __init__(self, value):
        self.value, self.requests = value, []

    def post(self, url, **kwargs):
        self.requests.append({'url': url, **kwargs})
        if isinstance(self.value, BaseException):
            raise self.value
        return SimpleNamespace(status_code=200, json=lambda: deepcopy(self.value))

    def close(self):
        pass


def live_config():
    value = config()
    value['model'].pop('responses')
    value['model'].update(mode='live', name='requested-alias', base_url='https://gateway.test/v1',
                          api_key_env='TEST_EPISODE_KEY', proxy_env=None)
    return value


def test_actual_request_and_raw_usage_recorded_once_without_hidden_retries(tmp_path):
    value, client = live_config(), Client(response())
    value['limits']['max_model_calls'] = 1
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), client)
    messages = [{'role': 'user', 'content': 'public instruction'}]
    result = transport(messages=messages, api_key='do not log', max_tokens=999999, seed=999)
    assert result['model'] == 'returned-alias'
    assert client.requests == [{'url': 'https://gateway.test/v1/chat/completions',
                              'json': {'model': 'requested-alias', 'messages': messages,
                                       'temperature': 0, 'max_tokens': 100}, 'timeout': 10}]
    assert transport.calls == 1 and transport.tokens == 15
    assert json.loads((tmp_path / 'calls/001/response.json').read_text()) == result
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=messages)
    assert len(client.requests) == 1
    assert 'do not log' not in (tmp_path / 'calls/001/request.json').read_text()


def test_conservative_input_allowance_prevents_unaffordable_request(tmp_path):
    value, client = live_config(), Client(response())
    value['limits']['max_total_tokens'] = 100
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), client)
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=[{'role': 'user', 'content': 'x' * 1000}])
    assert client.requests == [] and transport.calls == 0


def test_unexpected_model_is_rejected_before_native_execution_but_keeps_paid_usage(tmp_path):
    value, client = live_config(), Client(response())
    value['model']['accepted_response_models'] = ['requested-alias']
    episode.validate(value)
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), client)
    with pytest.raises(episode.ProviderFailure, match='model identity'):
        transport(messages=[{'role': 'user', 'content': 'public instruction'}])
    assert transport.calls == 1 and transport.tokens == 15
    assert transport.usages == [{'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}]
    assert (tmp_path / 'calls/001/response.json').exists()
    assert (tmp_path / 'calls/001/error.json').exists()


def test_memory_is_transient_and_submitted_with_the_actual_request(tmp_path):
    client = Client(response())
    transport = episode.RecordedTransport(live_config(), tmp_path, episode.clock(), client)
    prepared, submitted = [], []

    class Memory:
        def prepare(self, messages, *, remaining_actions):
            updated = deepcopy(messages)
            updated[-1]['content'] += '\nHistorical operation'
            value = {'messages': updated, 'remaining_actions': remaining_actions}
            prepared.append(value)
            return value

        def submit(self, value, **kwargs):
            submitted.append((value, kwargs))

    transport.memory = Memory()
    transport.remaining_actions = lambda: 4
    original = [{'role': 'user', 'content': 'Public task'}]
    transport(messages=original)
    assert original == [{'role': 'user', 'content': 'Public task'}]
    assert client.requests[0]['json']['messages'] == prepared[0]['messages']
    assert submitted == [(prepared[0], {
        'model_call_index': 1, 'request': client.requests[0]['json']})]


def test_memory_input_cost_can_block_a_call_without_consuming_exposure(tmp_path):
    value, client = live_config(), Client(response())
    messages = [{'role': 'user', 'content': 'Public task'}]
    value['limits']['max_total_tokens'] = episode.input_bound(messages) + 100
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), client)
    submitted = []
    transport.memory = SimpleNamespace(
        prepare=lambda original, **kwargs: {'messages': [
            {'role': 'user', 'content': original[0]['content'] + 'm' * 1000}]},
        submit=lambda *args, **kwargs: submitted.append(args))
    transport.remaining_actions = lambda: 4
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=messages)
    assert transport.calls == 0 and client.requests == [] and submitted == []


@pytest.mark.parametrize('usage', [None, {}, {'prompt_tokens': True},
    {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 16}])
def test_missing_or_inconsistent_usage_is_unknown_and_stops(tmp_path, usage):
    value = response()
    value['usage'] = usage
    client = Client(value)
    transport = episode.RecordedTransport(live_config(), tmp_path, episode.clock(), client)
    with pytest.raises(episode.UsageUnavailable):
        transport(messages=[{'role': 'user', 'content': 'task'}])
    assert transport.calls == 1 and transport.usages == []
    assert (tmp_path / 'calls/001/response.json').exists()


def test_http_failure_is_one_attempt_and_logs_no_exception_credentials(tmp_path):
    client = Client(RuntimeError('secret credential must not appear'))
    transport = episode.RecordedTransport(live_config(), tmp_path, episode.clock(), client)
    with pytest.raises(episode.ProviderFailure, match='RuntimeError'):
        transport(messages=[{'role': 'user', 'content': 'task'}])
    assert len(client.requests) == 1 and transport.usages == []
    assert 'secret credential' not in (tmp_path / 'calls/001/error.json').read_text()


def test_provider_output_budget_violation_keeps_actual_usage(tmp_path):
    client = Client(response({'prompt_tokens': 10, 'completion_tokens': 101, 'total_tokens': 111}))
    transport = episode.RecordedTransport(live_config(), tmp_path, episode.clock(), client)
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=[{'role': 'user', 'content': 'task'}])
    assert transport.tokens == 111
    assert transport.usages[0]['output_tokens'] == 101
    assert transport.token_allowance_exceeded is True


def test_responses_stream_protocol_and_usage_are_preserved(tmp_path):
    value = live_config()
    value['model'].update(wire_api='responses', reasoning_effort='low')
    episode.validate(value)
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), Client(None))
    terminal = {'status': 'completed', 'model': 'actual-returned-model',
                'output': [{'type': 'reasoning', 'summary': []},
                           {'type': 'message', 'content': [{'type': 'output_text', 'text': 'print(1)'}]}],
                'usage': {'input_tokens': 40, 'output_tokens': 10, 'total_tokens': 50}}
    received = []

    def stream(request, folder, timeout):
        received.append(request)
        return terminal

    transport.stream_response = stream
    messages = [{'role': 'user', 'content': 'task'}]
    result = transport(messages=messages)
    assert received == [{'model': 'requested-alias', 'input': messages,
                         'reasoning': {'effort': 'low'}, 'max_output_tokens': 100,
                         'stream': True, 'store': False}]
    assert result['choices'][0]['message']['content'] == 'print(1)'
    assert transport.tokens == 50 and transport.response_models == {'actual-returned-model'}
    assert json.loads((tmp_path / 'calls/001/response.json').read_text()) == terminal


def test_incomplete_responses_preserve_usage_and_do_not_execute(tmp_path):
    value = live_config()
    value['model'].update(wire_api='responses', reasoning_effort='low')
    transport = episode.RecordedTransport(value, tmp_path, episode.clock(), Client(None))
    transport.stream_response = lambda *args: {'status': 'incomplete', 'output': [],
        'usage': {'input_tokens': 10, 'output_tokens': 100, 'total_tokens': 110}}
    with pytest.raises(episode.ProviderFailure, match='did not complete'):
        transport(messages=[{'role': 'user', 'content': 'task'}])
    assert transport.tokens == 110 and len(transport.usages) == 1


def test_dispatch_quota_preflight_blocks_additional_model_call(tmp_path):
    client = Client(response())
    transport = episode.RecordedTransport(live_config(), tmp_path, episode.clock(), client)

    def stop():
        raise episode.BudgetExhausted('API limit reached')

    transport.before_request = stop
    with pytest.raises(episode.BudgetExhausted, match='API limit reached'):
        transport(messages=[{'role': 'user', 'content': 'task'}])
    assert client.requests == [] and transport.calls == 0


def test_nonzero_actor_exit_cannot_be_scored_as_task_failure(tmp_path, monkeypatch):
    value = config()
    source = tmp_path / 'source'
    value['environment'].update(root=str(tmp_path / 'runtime'), source=str(source))
    for name in episode.NATIVE_FILES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('fixture')
    out = tmp_path / 'out'

    class Process:
        def __init__(self, *args, **kwargs):
            episode.write(out / 'actor.json', {'status': 'step_limit', 'world_closed': True})

        def wait(self, timeout):
            return 1

    monkeypatch.setattr(episode.subprocess, 'Popen', Process)
    result = episode.run(value, out)
    assert result['status'] == 'incomplete' and result['task_success'] is None
    assert result['processes']['score'] == 'not_run_actor_incomplete'


def test_fresh_experiment_and_external_outputs_cannot_be_overwritten(tmp_path):
    value = config()
    value['environment']['root'] = str(tmp_path / 'runtime')
    existing = episode.native_task_path(value).parent.parent
    existing.mkdir(parents=True)
    sentinel = existing / 'sentinel'
    sentinel.write_text('preserve')
    with pytest.raises(FileExistsError):
        episode.run(value, tmp_path / 'external')
    assert sentinel.read_text() == 'preserve'
    assert not (tmp_path / 'external').exists()
    with pytest.raises(FileExistsError):
        episode.run(value, existing)


def test_expired_campaign_deadline_cannot_create_or_start_an_episode(tmp_path):
    with pytest.raises(episode.BudgetExhausted, match='campaign deadline'):
        episode.run(config(), tmp_path / 'out', deadline=episode.clock() - 1)
    assert not (tmp_path / 'out').exists()


def test_campaign_deadline_limits_actor_wait_and_prevents_subsequent_scoring(tmp_path, monkeypatch):
    value = config()
    source = tmp_path / 'source'
    value['environment'].update(root=str(tmp_path / 'runtime'), source=str(source))
    for name in episode.NATIVE_FILES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('fixture')
    out = tmp_path / 'out'
    current, waits = [100.0], []
    monkeypatch.setattr(episode, 'clock', lambda: current[0])

    class Process:
        def __init__(self, command, **kwargs):
            assert command[2] == 'actor'
            episode.write(out / 'actor.json', {'status': 'budget_exhausted', 'world_closed': True})

        def wait(self, timeout):
            waits.append(timeout)
            if len(waits) == 1:
                assert timeout == 5.0
                current[0] = 105.0
                raise episode.subprocess.TimeoutExpired('actor', timeout)
            return 0

        def terminate(self):
            pass

    monkeypatch.setattr(episode.subprocess, 'Popen', Process)
    result = episode.run(value, out, deadline=105.0)
    assert result['campaign_deadline_exceeded'] is True
    assert result['actor_deadline_exceeded'] is True
    assert result['processes']['score'] == 'not_run_campaign_deadline'
    assert result['status'] == 'incomplete' and result['task_success'] is None
    assert waits == [5.0, 45]


@pytest.mark.parametrize('parent_deadline,usage_complete,actual_tokens,allowance_exceeded', [
    (True, True, 10, False),
    (False, False, None, False),
    (False, True, 101, False),
    (False, True, 10, True),
    (False, True, 10, False),
])
def test_parent_deadline_usage_and_token_budget_govern_success(
        tmp_path, monkeypatch, parent_deadline, usage_complete, actual_tokens, allowance_exceeded):
    value = config()
    value['limits']['max_total_tokens'] = 100
    source = tmp_path / 'source'
    value['environment'].update(root=str(tmp_path / 'runtime'), source=str(source))
    for name in episode.NATIVE_FILES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('fixture')
    out = tmp_path / 'out'
    waits = []

    class Process:
        def __init__(self, command, **kwargs):
            self.phase = command[2]
            if self.phase == 'actor':
                episode.write(out / 'actor.json', {
                    'status': 'budget_exhausted', 'world_closed': True,
                    'deadline_exceeded': False, 'usage_complete': usage_complete,
                    'token_allowance_exceeded': allowance_exceeded,
                    'usage': {'total_tokens': actual_tokens}})
                episode.write(out / 'trace.json', {})
            else:
                episode.write(out / 'score.json', {'has_full_count': True, 'success': True})

        def wait(self, timeout):
            waits.append((self.phase, timeout))
            if parent_deadline and len(waits) == 1:
                raise episode.subprocess.TimeoutExpired('actor', timeout)
            return 0

        def terminate(self):
            pass

    monkeypatch.setattr(episode.subprocess, 'Popen', Process)
    result = episode.run(value, out)
    assert result['actor_deadline_exceeded'] is parent_deadline
    expected = (not parent_deadline and actual_tokens <= 100 and not allowance_exceeded
                if usage_complete else None)
    assert result['task_success'] is expected
    assert result['status'] == ('scored' if usage_complete else 'incomplete')
    assert (out / 'adapter.py').is_file()
    assert episode.digest(out / 'adapter.py') == episode.read(
        out / 'implementation.json')['adapter_sha256']


@pytest.mark.parametrize('mutate', [
    lambda v: v.update(experiment_name='../escape'),
    lambda v: v['limits'].update(max_model_calls=0),
    lambda v: v['limits'].update(max_api_calls=True),
    lambda v: v['model'].update(base_url='https://user:secret@gateway.test/v1'),
    lambda v: v['model'].update(base_url='https://gateway.test/v1?key=secret'),
])
def test_invalid_limits_and_secret_bearing_urls_rejected(mutate):
    value = live_config()
    mutate(value)
    with pytest.raises(ValueError):
        episode.validate(value)
