"""Public-only prefix extraction and exact replay contracts, without AppWorld."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.appworld_memory import CONTRACT, INTENT
from scripts.operation_memory import build_bank, fingerprint


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def response(content, *, wire='chat_completions'):
    if wire == 'responses':
        return {'status': 'completed', 'model': 'fixture', 'output': [
            {'type': 'reasoning', 'summary': []},
            {'type': 'message', 'content': [{'type': 'output_text', 'text': content}]}],
            'usage': {'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}}
    return {'model': 'fixture', 'choices': [{'message': {
        'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}],
        'usage': {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 15}}


@pytest.fixture
def source_episode(tmp_path):
    source, traces, out = [tmp_path / name for name in ('source', 'traces', 'episode')]
    for name in episode.NATIVE_FILES:
        path = source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('PUBLIC_NATIVE = 1\n', encoding='utf-8')
    write(traces / 'trace.json', {'schema': 'egab.operation_trace.v1', 'trace_id': 'source',
        'task_id': 'bbbb_1', 'task_group_id': 'bbbb', 'environment_id': episode.ENVIRONMENT_ID,
        'split': 'development', 'events': [{'event_id': 'execute-1', 'kind': 'tool_result',
            'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': 'public()'},
            'observation': 'public result', 'status': 'completed'}]})
    drafts = {'schema': 'egab.operation_drafts.v1', 'items': [{
        'item_id': 'playlist', 'title': 'Inspect current playlists',
        'environment_id': episode.ENVIRONMENT_ID, 'kind': 'observed_workflow',
        'review_status': 'unreviewed', 'phases': ['decision'], 'required_tools': ['execute'],
        'condition': {'all': [INTENT, CONTRACT]}, 'min_remaining_actions': 1,
        'steps': [{'tool': 'execute', 'instruction': 'Inspect all current-user pages.',
            'parameter_sources': {'access_token': 'Use the current account token.'},
            'source_spans': [{'path': 'trace.json', 'event_id': 'execute-1'}]}],
        'expected_observation': 'Read current playlist records.',
        'abstain_if': 'Skip when the current task does not require playlists.'}]}
    task = {'task_id': 'aaaa_1', 'task_group_id': 'aaaa',
            'instruction': 'Inspect my Spotify playlist library.', 'split': 'development',
            'intent': {'value': True, 'quote': 'my Spotify playlist library'}}
    config = {'schema': episode.SCHEMA, 'task_id': task['task_id'],
        'experiment_name': 'prefix-fixture', 'seed': 123,
        'environment': {'source': str(source), 'root': str(tmp_path / 'runtime'),
            'cache': str(tmp_path / 'cache'), 'python': '/python'},
        'model': {'mode': 'scripted', 'name': 'fixture', 'temperature': 0,
            'max_output_tokens': 100, 'timeout_seconds': 10, 'responses': ['unused suffix']},
        'limits': {'max_steps': 10, 'max_model_calls': 10, 'max_api_calls': 20,
            'max_api_calls_per_step': 10, 'max_total_tokens': 100000,
            'wall_seconds': 60, 'execute_timeout_seconds': 10},
        'memory': {'arm': 'NO_MEMORY', 'bank': build_bank(drafts, traces),
            'item_id': 'playlist', 'max_chars': 6000, 'plan_sha256': 'a' * 64, 'task': task}}
    write(out / 'config.json', config)
    write(out / 'public-task.json', {'task_id': task['task_id'], 'task_group_id': 'aaaa',
        'dataset': 'train', 'instruction': task['instruction'],
        'supervisor': {'first_name': 'Alex', 'last_name': 'Fixture',
            'email': 'alex@example.com', 'phone_number': '0000000000'}})
    write(out / 'implementation.json', {'adapter_sha256': episode.digest(episode.__file__),
        'adapter_snapshot': 'adapter.py', 'native_files': {
            name: episode.digest(source / name) for name in episode.NATIVE_FILES},
        'adapter_dependencies': {}, 'environment_id': episode.ENVIRONMENT_ID})
    codes = [
        'print(apis.api_docs.show_api_doc(app_name="spotify", api_name="login"))',
        'for app_name, api_name in [("spotify", "show_playlist_library"), '
        '("supervisor", "show_account_passwords")]:\n'
        '    print(apis.api_docs.show_api_doc(app_name=app_name, api_name=api_name))',
    ]
    messages = [{'role': 'system', 'content': 'Public native prompt.'},
                {'role': 'user', 'content': task['instruction']}]
    actions = []
    for index, code in enumerate(codes, 1):
        folder = out / 'calls' / f'{index:03d}'
        content = '```python\n' + code + '\n```'
        write(folder / 'request.json', {'model': 'fixture', 'messages': deepcopy(messages),
            'temperature': 0, 'max_tokens': 100})
        write(folder / 'response.json', response(content))
        write(folder / 'timing.json', {'seconds': index / 10,
            'clock': 'clock_gettime(CLOCK_MONOTONIC)'})
        arguments = ([{'app_name': 'spotify', 'api_name': 'login'}] if index == 1 else [
            {'app_name': 'spotify', 'api_name': 'show_playlist_library'},
            {'app_name': 'supervisor', 'api_name': 'show_account_passwords'}])
        action = {'event_id': f'execute-{index:03d}', 'kind': 'tool_result',
            'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': code},
            'observation': f'Public API documentation {index}.', 'status': 'completed',
            'error_type': None, 'native_api_calls': [{'method': 'get',
                'url': '/api_docs/api_doc', 'data': data} for data in arguments],
            'model_call_index': index, 'elapsed_seconds': index / 10}
        actions.append(action)
        messages.extend([{'role': 'assistant', 'content': content + '\n\n'},
                         {'role': 'user', 'content': 'Output:\n```\n' + action['observation']
                          + '```\n\n'}])
    write(out / 'calls/003/request.json', {'model': 'fixture', 'messages': messages,
        'temperature': 0, 'max_tokens': 100})
    (out / 'actions.jsonl').write_text(''.join(json.dumps(value) + '\n' for value in actions)
        + 'FUTURE ACTION MUST NOT BE READ\n', encoding='utf-8')
    for name in ('score.json', 'actor.json', 'episode.json', 'trace.json', 'study-record.json',
                 'calls/003/response.json', 'calls/003/timing.json', 'calls/004/request.json'):
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('FUTURE OR PRIVATE OUTPUT MUST NOT BE READ', encoding='utf-8')
    return out, actions


def seal(value):
    value['prefix_sha256'] = fingerprint({key: item for key, item in value.items()
                                        if key != 'prefix_sha256'})
    return value


def test_extracts_exact_public_prefix_and_recomputes_consumed_budget(source_episode):
    directory, _ = source_episode
    capsule = prefix.create_prefix(directory, 3)
    assert capsule['schema'] == 'egab.appworld_prefix.v1'
    assert capsule['task_id'] == 'aaaa_1' and capsule['seed'] == 123
    assert capsule['public_task'] == read(directory / 'public-task.json')
    assert capsule['source_plan_sha256'] == 'a' * 64
    assert capsule['source_implementation']['native_files'] == read(
        directory / 'implementation.json')['native_files']
    assert 'responses' not in capsule['source_model']
    assert capsule['consumed'] == {'model_calls': 2, 'steps': 2, 'native_api_calls': 3,
        'usage': {'input_tokens': 20, 'output_tokens': 10, 'total_tokens': 30}}
    assert set(capsule['namespace_names']) == {'app_name', 'api_name'}
    assert capsule['next_messages'] == read(directory / 'calls/003/request.json')['messages']
    for index, step in enumerate(capsule['steps'], 1):
        assert step['request'] == read(directory / f'calls/{index:03d}/request.json')
        assert step['raw_response'] == read(directory / f'calls/{index:03d}/response.json')
        assert not {'event_id', 'model_call_index', 'elapsed_seconds'} & step['action'].keys()
    prefix.validate_prefix(capsule)


def test_literal_documentation_bindings_are_preserved_without_future_loop_names(source_episode):
    directory, actions = source_episode
    code = 'app_name = "spotify"\nprint(apis.api_docs.show_api_descriptions(app_name=app_name))'
    content = '```python\n' + code + '\n```'
    actions[0]['arguments']['code'] = code
    actions[0]['native_api_calls'] = [{'method': 'get', 'url': '/api_docs/api_descriptions',
        'data': {'app_name': 'spotify'}}]
    (directory / 'actions.jsonl').write_text(''.join(json.dumps(value) + '\n' for value in actions),
        encoding='utf-8')
    write(directory / 'calls/001/response.json', response(content))
    for index in (2, 3):
        path = directory / f'calls/{index:03d}/request.json'
        request = read(path)
        request['messages'][2]['content'] = content + '\n\n'
        write(path, request)
    capsule = prefix.create_prefix(directory, 2)
    assert capsule['namespace_names'] == ['app_name']
    assert capsule['consumed']['steps'] == 1 and capsule['consumed']['native_api_calls'] == 1


def test_extraction_does_not_open_suffix_or_grading_and_reads_only_past_action_lines(
        source_episode, monkeypatch):
    directory, _ = source_episode
    original_open = Path.open
    forbidden = {'score.json', 'actor.json', 'episode.json', 'trace.json', 'study-record.json',
        'calls/003/response.json', 'calls/003/timing.json', 'calls/004/request.json'}

    class PastActionsOnly:
        def __init__(self, stream):
            self.stream, self.lines = stream, 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.stream.close()

        def __iter__(self):
            return self

        def __next__(self):
            return self.readline()

        def readline(self, *args):
            assert self.lines < 2, 'read a future action line'
            self.lines += 1
            return self.stream.readline(*args)

        def read(self, *args):
            pytest.fail('whole-file reads would inspect future actions')

        readlines = read

    def guarded_open(path, *args, **kwargs):
        if path.is_relative_to(directory):
            relative = path.relative_to(directory).as_posix()
            assert relative not in forbidden, 'opened future or grading output: ' + relative
            if relative == 'actions.jsonl':
                return PastActionsOnly(original_open(path, *args, **kwargs))
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, 'open', guarded_open)
    assert prefix.create_prefix(directory, 3)['consumed']['steps'] == 2


@pytest.mark.parametrize('usage', [None, {}, {'prompt_tokens': None},
    {'prompt_tokens': 10, 'completion_tokens': 5, 'total_tokens': 16}])
def test_extraction_rejects_unknown_or_inconsistent_past_usage(source_episode, usage):
    directory, _ = source_episode
    path = directory / 'calls/001/response.json'
    value = read(path)
    value['usage'] = usage
    write(path, value)
    with pytest.raises((ValueError, episode.UsageUnavailable)):
        prefix.create_prefix(directory, 3)


@pytest.mark.parametrize('finish_reason', [None, 'length', 'tool_calls', 'missing'])
def test_extraction_requires_explicit_completed_chat_response(source_episode, finish_reason):
    directory, _ = source_episode
    path = directory / 'calls/001/response.json'
    value = read(path)
    if finish_reason == 'missing':
        value['choices'][0].pop('finish_reason')
    else:
        value['choices'][0]['finish_reason'] = finish_reason
    write(path, value)
    with pytest.raises(ValueError, match='complete original chat response'):
        prefix.create_prefix(directory, 3)


@pytest.mark.parametrize('arm', ['STRONG_REMINDER', 'RAW_BOUND_EVENTS', 'WORKFLOW', 'RULE'])
def test_extraction_requires_no_memory_source_episode(source_episode, arm):
    directory, _ = source_episode
    path = directory / 'config.json'
    value = read(path)
    value['memory']['arm'] = arm
    write(path, value)
    with pytest.raises(ValueError):
        prefix.create_prefix(directory, 3)


@pytest.mark.parametrize('code', [
    'open("private.db").read()',
    'exec("print(1)")',
    '__import__("os").system("true")',
    'print(getattr(apis.api_docs, "show_api_doc")(app_name="spotify", api_name="login"))',
    'print(apis.spotify.create_playlist(title="bad"))',
    'print(apis.api_docs.show_api_doc("spotify", "login"))',
    'if True:\n    print(apis.api_docs.show_api_doc(app_name="spotify", api_name="login"))',
    'apis.spotify = "bad"',
    'for app_name in ["spotify"]:\n    print(apis.api_docs.show_api_descriptions(app_name=app_name))\nelse:\n    print(1)',
])
def test_extraction_rejects_code_outside_read_only_documentation_subset(source_episode, code):
    directory, actions = source_episode
    actions[0]['arguments']['code'] = code
    (directory / 'actions.jsonl').write_text(''.join(json.dumps(value) + '\n' for value in actions),
        encoding='utf-8')
    content = '```python\n' + code + '\n```'
    write(directory / 'calls/001/response.json', response(content))
    for index in (2, 3):
        path = directory / f'calls/{index:03d}/request.json'
        request = read(path)
        request['messages'][2]['content'] = content + '\n\n'
        write(path, request)
    with pytest.raises(ValueError):
        prefix.create_prefix(directory, 3)


def test_static_expansion_limit_counts_nested_bindings_without_api_dispatches(source_episode):
    directory, actions = source_episode
    items = repr([0] * 200)
    code = (f'for outer in {items}:\n    for inner in {items}:\n'
            '        value = "literal"\n'
            'print(apis.api_docs.show_api_doc(app_name="spotify", api_name="login"))')
    content = '```python\n' + code + '\n```'
    actions[0]['arguments']['code'] = code
    (directory / 'actions.jsonl').write_text(''.join(json.dumps(value) + '\n' for value in actions),
        encoding='utf-8')
    write(directory / 'calls/001/response.json', response(content))
    for index in (2, 3):
        path = directory / f'calls/{index:03d}/request.json'
        request = read(path)
        request['messages'][2]['content'] = content + '\n\n'
        write(path, request)
    with pytest.raises(ValueError, match='static expansion exceeds its limit'):
        prefix.create_prefix(directory, 3)


@pytest.mark.parametrize('change', ['usage', 'model_calls', 'steps', 'api_calls', 'namespace'])
def test_validate_recomputes_derived_fields_even_after_hash_is_resealed(source_episode, change):
    directory, _ = source_episode
    capsule = prefix.create_prefix(directory, 3)
    if change == 'usage':
        capsule['consumed']['usage'] = {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
    elif change == 'namespace':
        capsule['namespace_names'].append('__builtins__')
    else:
        capsule['consumed'][{'api_calls': 'native_api_calls'}.get(change, change)] = 0
    seal(capsule)
    with pytest.raises(ValueError):
        prefix.validate_prefix(capsule)


@pytest.mark.parametrize('before_call,field,value', [
    (2, 'model_calls', True), (3, 'model_calls', 2.0),
    (2, 'steps', True), (3, 'steps', 2.0), (2, 'native_api_calls', True),
])
def test_resealed_consumed_counts_reject_equal_boolean_or_float_values(
        source_episode, before_call, field, value):
    directory, _ = source_episode
    capsule = prefix.create_prefix(directory, before_call)
    assert capsule['consumed'][field] == value
    capsule['consumed'][field] = value
    seal(capsule)
    with pytest.raises(ValueError, match='consumed budgets'):
        prefix.validate_prefix(capsule)


def test_validate_rejects_hash_corruption(source_episode):
    directory, _ = source_episode
    capsule = prefix.create_prefix(directory, 3)
    capsule['next_messages'][-1]['content'] += ' changed'
    with pytest.raises(ValueError):
        prefix.validate_prefix(capsule)


def test_replay_checks_every_prompt_action_and_boundary_without_mutating_originals(
        source_episode, tmp_path):
    directory, actions = source_episode
    capsule = prefix.create_prefix(directory, 3)
    original = deepcopy(capsule)
    source_bytes = {path: path.read_bytes() for path in directory.rglob('*') if path.is_file()}
    out = tmp_path / 'replay'
    out.mkdir()
    replay = prefix.PrefixReplay(capsule, out)
    assert replay.needs_replay and replay.index == 0
    for index, step in enumerate(capsule['steps']):
        messages = deepcopy(step['request']['messages'])
        result = replay.replay(messages)
        assert result['choices'][0]['message']['content'] == (
            step['raw_response']['choices'][0]['message']['content'])
        result['choices'][0]['message']['content'] = 'caller mutation'
        replay.check_action(deepcopy(actions[index]))
        assert messages == step['request']['messages']
        folder = out / 'replay/calls' / f'{index + 1:03d}'
        assert read(folder / 'request.json') == step['request']
        assert read(folder / 'response.json') == step['raw_response']
        assert read(folder / 'provenance.json') == {
            'schema': 'egab.appworld_prefix_replay.v1', 'source': 'historical_replay',
            'prefix_sha256': capsule['prefix_sha256'], 'source_call_index': index + 1,
            'provider_call': False, 'usage_is_historical': True}
    assert not replay.needs_replay and replay.index == 2
    replay.check_boundary(deepcopy(capsule['next_messages']))
    assert capsule == original
    assert all(path.read_bytes() == value for path, value in source_bytes.items())


@pytest.mark.parametrize('change', ['prompt', 'observation', 'api_dispatch', 'boundary', 'missing_action'])
def test_replay_fails_closed_on_public_state_or_order_divergence(source_episode, tmp_path, change):
    directory, actions = source_episode
    capsule = prefix.create_prefix(directory, 3)
    out = tmp_path / 'replay'
    out.mkdir()
    replay = prefix.PrefixReplay(capsule, out)
    messages = deepcopy(capsule['steps'][0]['request']['messages'])
    if change == 'prompt':
        messages[-1]['content'] += ' corrupted'
        with pytest.raises(ValueError):
            replay.replay(messages)
        return
    replay.replay(messages)
    if change == 'missing_action':
        with pytest.raises(ValueError):
            replay.replay(capsule['steps'][1]['request']['messages'])
        return
    action = deepcopy(actions[0])
    if change == 'observation':
        action['observation'] += ' corrupted'
    elif change == 'api_dispatch':
        action['native_api_calls'][0]['data']['api_name'] = 'different_doc'
    if change in ('observation', 'api_dispatch'):
        with pytest.raises(ValueError):
            replay.check_action(action)
        return
    replay.check_action(action)
    replay.replay(capsule['steps'][1]['request']['messages'])
    replay.check_action(actions[1])
    messages = deepcopy(capsule['next_messages'])
    messages[-1]['content'] += ' corrupted'
    with pytest.raises(ValueError):
        replay.check_boundary(messages)


def test_responses_output_is_converted_to_native_chat_shape_without_provider(source_episode, tmp_path):
    directory, actions = source_episode
    value = read(directory / 'config.json')
    value['model'].pop('responses')
    value['model'].update(mode='live', wire_api='responses', reasoning_effort='low',
        base_url='https://provider.example.test/v1', api_key_env='UNSET_PREFIX_KEY', proxy_env=None)
    write(directory / 'config.json', value)
    for index in (1, 2, 3):
        path = directory / f'calls/{index:03d}/request.json'
        request = read(path)
        write(path, {'model': request['model'], 'input': request['messages'],
            'reasoning': {'effort': 'low'}, 'max_output_tokens': 100, 'stream': True, 'store': False})
        if index < 3:
            raw = read(path.with_name('response.json'))
            write(path.with_name('response.json'), response(
                raw['choices'][0]['message']['content'], wire='responses'))
    capsule = prefix.create_prefix(directory, 3)
    out = tmp_path / 'responses-replay'
    out.mkdir()
    replay = prefix.PrefixReplay(capsule, out)
    for index, step in enumerate(capsule['steps']):
        result = replay.replay(step['request']['input'])
        assert result['model'] == 'fixture'
        assert result['choices'][0]['message']['role'] == 'assistant'
        assert result['choices'][0]['message']['content'].startswith('```python\n')
        assert episode.usage_from_response(result) == {
            'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}
        replay.check_action(actions[index])
    replay.check_boundary(capsule['next_messages'])


class Client:
    def __init__(self):
        self.requests = []

    def post(self, url, **kwargs):
        self.requests.append({'url': url, **kwargs})
        return SimpleNamespace(status_code=200, json=lambda: response('current suffix result'))


def continuation_transport(source_episode, out):
    directory, _ = source_episode
    config = read(directory / 'config.json')
    config['model'].pop('responses')
    config['model'].update(mode='live', base_url='https://provider.example.test/v1',
        api_key_env='UNSET_PREFIX_KEY', proxy_env=None)
    config['prefix'] = {'capsule': prefix.create_prefix(directory, 3), 'probe_only': False,
        'expected_state_sha256': 'b' * 64, 'replay_wall_seconds': 60}
    client = Client()
    transport = episode.RecordedTransport(config, out, episode.clock(), client)
    transport.prefix = SimpleNamespace(needs_replay=False)
    transport.prefix_verified = True
    transport.remaining_actions = lambda: 8
    return config, transport, client


def test_continuation_model_call_limit_debits_past_calls_without_relabeling_suffix(
        source_episode, tmp_path):
    config, transport, client = continuation_transport(source_episode, tmp_path / 'continuation')
    config['limits']['max_model_calls'] = 3
    messages = [{'role': 'user', 'content': 'Current public observation.'}]
    assert transport.calls == 0 and transport.tokens == 0 and transport.usages == []
    transport(messages=messages)
    assert transport.calls == 1 and transport.tokens == 15
    assert transport.usages == [{'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}]
    assert (tmp_path / 'continuation/calls/001/request.json').exists()
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=messages)
    assert len(client.requests) == 1


def test_continuation_token_allowance_debits_past_usage_before_submitting_memory(
        source_episode, tmp_path):
    config, transport, client = continuation_transport(source_episode, tmp_path / 'continuation')
    messages = [{'role': 'user', 'content': 'Current public observation.'}]
    config['limits']['max_total_tokens'] = episode.input_bound(messages) + 10
    submitted = []
    transport.memory = SimpleNamespace(
        prepare=lambda messages, **kwargs: {'messages': deepcopy(messages)},
        submit=lambda *args, **kwargs: submitted.append((args, kwargs)))
    with pytest.raises(episode.BudgetExhausted):
        transport(messages=messages)
    assert transport.calls == 0 and transport.tokens == 0 and transport.usages == []
    assert client.requests == [] and submitted == []


def test_continuation_clock_starts_after_verified_boundary_and_usage_remains_new_only(
        source_episode, tmp_path, monkeypatch):
    config, transport, client = continuation_transport(source_episode, tmp_path / 'continuation')
    messages = [{'role': 'user', 'content': 'Verified public boundary.'}]
    historical_tokens = config['prefix']['capsule']['consumed']['usage']['total_tokens']
    config['limits']['max_total_tokens'] = historical_tokens + episode.input_bound(messages) + 50
    monkeypatch.setattr(episode, 'clock', lambda: 100000.0)
    transport.started, transport.prefix_verified = -100000.0, False
    boundaries = []
    transport.prefix.check_boundary = lambda actual: boundaries.append(
        ('check', deepcopy(actual), episode.clock(), transport.started))
    transport.prefix_boundary = lambda actual: boundaries.append(
        ('probe', deepcopy(actual), episode.clock(), transport.started))
    transport(messages=messages)
    assert boundaries == [('check', messages, 100000.0, -100000.0),
                          ('probe', messages, 100000.0, -100000.0)]
    assert transport.prefix_verified and transport.started == 100000.0
    assert len(client.requests) == 1 and client.requests[0]['json']['max_tokens'] == 50
    assert transport.calls == 1 and transport.tokens == 15
    assert transport.usages == [{'input_tokens': 10, 'output_tokens': 5, 'total_tokens': 15}]
