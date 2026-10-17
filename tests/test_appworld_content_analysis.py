"""Raw-content accounting regression tests; no native worlds or network access."""
from copy import deepcopy
import json
from pathlib import Path
import sys

import pytest

from scripts import appworld_content_analysis as analysis
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def lines(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows), encoding='utf-8')


def response(model, text, details=True):
    usage = {'input_tokens': 30, 'output_tokens': 5, 'total_tokens': 35}
    if details:
        usage.update(input_tokens_details={'cached_tokens': 10},
                     output_tokens_details={'reasoning_tokens': 2})
    if model.get('wire_api') == 'responses':
        return {'model': model['name'], 'status': 'completed', 'usage': usage,
                'output': [{'type': 'message', 'content': [{'type': 'output_text', 'text': text}]}]}
    usage = {'prompt_tokens': 30, 'completion_tokens': 5, 'total_tokens': 35,
             **({'prompt_tokens_details': {'cached_tokens': 10},
                 'completion_tokens_details': {'reasoning_tokens': 2}} if details else {})}
    return {'model': model['name'], 'usage': usage, 'choices': [{'finish_reason': 'stop',
             'message': {'role': 'assistant', 'content': text}}]}


def request(model, limits, messages, spent):
    output = min(model['max_output_tokens'], limits['max_total_tokens'] - spent - episode.input_bound(messages))
    if model.get('wire_api') == 'responses':
        return {'model': model['name'], 'input': deepcopy(messages), 'max_output_tokens': output,
                'reasoning': {'effort': model['reasoning_effort']}, 'stream': True, 'store': False}
    return {'model': model['name'], 'messages': deepcopy(messages),
            'temperature': model['temperature'], 'max_tokens': output}


def normalized(raw, wire, historical=False):
    if historical or wire == 'responses':
        value = prefix._response(raw, wire == 'responses')
    else:
        value = deepcopy(raw)
    value['cost'] = 0.0
    return value


def fixture(tmp_path, wire='chat_completions', started=True):
    out = tmp_path / 'run'
    model = {'mode': 'live', 'name': 'fixture-model', 'base_url': 'http://offline.invalid/v1',
             'api_key_env': 'FIXTURE_API_KEY', 'proxy_env': None, 'temperature': 0,
             'max_output_tokens': 1024, 'timeout_seconds': 10, 'wire_api': wire}
    if wire == 'responses':
        model['reasoning_effort'] = 'high'
    limits = {'max_steps': 40, 'max_model_calls': 40, 'max_api_calls': 800,
              'max_api_calls_per_step': 100, 'max_total_tokens': 100000,
              'wall_seconds': 1200, 'execute_timeout_seconds': 30}
    environment = {'source': str(tmp_path / 'native'), 'root': str(tmp_path / 'original'),
                   'cache': str(tmp_path / 'original-cache'), 'python': sys.executable}
    targets = []
    for task in ('abc123_1', 'def456_1'):
        messages = [{'role': 'system', 'content': 'Public native instructions.'},
                    {'role': 'user', 'content': 'Task: Inspect my current state.'}]
        steps = []
        for i in range(2):
            code = f'print(apis.api_docs.show_api_doc(app_name="spotify", api_name="doc{i}"))'
            content = '```python\n' + code + '\n```'
            action = {'kind': 'tool_result', 'visibility': 'host_visible', 'tool': 'execute',
                      'arguments': {'code': code}, 'observation': f'doc {i}',
                      'status': 'completed', 'error_type': None,
                      'native_api_calls': [{'method': 'get', 'url': '/api_docs/api_doc',
                                            'data': {'app_name': 'spotify', 'api_name': f'doc{i}'}}]}
            steps.append({'request': request(model, limits, messages, i * 35),
                          'raw_response': response(model, content, details=False), 'action': action})
            messages.extend([{'role': 'assistant', 'content': content + '\n\n'},
                             {'role': 'user', 'content': 'Output:\n```\n' + action['observation'] + '```\n\n'}])
        capsule = {'steps': steps, 'source_model': deepcopy(model), 'next_messages': messages,
                   'source_limits': deepcopy(limits), 'seed': 123, 'task_id': task,
                   'consumed': {'model_calls': 2, 'steps': 2, 'native_api_calls': 2,
                                'usage': {'input_tokens': 60, 'output_tokens': 10, 'total_tokens': 70}}}
        capsule['prefix_sha256'] = fingerprint(capsule)
        targets.append({'task_id': task, 'prefix': capsule})
    rendered = {'NO_MEMORY': '', 'GENERIC_REMINDER': '\n\nOptional generic verification.\n',
                'DOC_STRATEGY': '\n\nOptional docs.\nUse complete current observations.\n',
                'SOURCE_EXPERIENCE': '\n\nOptional source.\nUse complete current observations.\n'}
    schedule = [{'episode_id': f'episode-{i}-{arm}', 'task_index': i, 'arm': arm, 'seed': 123}
                for i in range(2) for arm in analysis.ARMS]
    plan = {'schema': analysis.PLAN_SCHEMA, 'protocol_plan_sha256': 'a' * 64,
            'preflight_sha256': 'b' * 64, 'targets': targets, 'rendered': rendered,
            'schedule': schedule, 'environment': environment, 'limits': limits,
            'expected_requests': {}, 'expected_boundaries': {}}
    for entry in schedule:
        capsule = targets[entry['task_index']]['prefix']
        messages = deepcopy(capsule['next_messages'])
        messages[-1]['content'] += rendered[entry['arm']]
        plan['expected_requests'][entry['episode_id']] = request(model, limits, messages, 70)
        state = {'messages_sha256': fingerprint(capsule['next_messages']), 'public_fixture': True}
        plan['expected_boundaries'][entry['episode_id']] = {
            'state': state, 'state_sha256': fingerprint(state), 'prefix_sha256': capsule['prefix_sha256']}
    plan['plan_sha256'] = fingerprint(plan)
    write(out / 'plan.json', plan)
    write(out / 'run.json', {'schema': 'egab.appworld_content_live_run.v1',
                            'plan_sha256': plan['plan_sha256'], 'run_id': 'c' * 32})
    if started:
        for entry in schedule:
            fill_episode(out, plan, entry)
        rows = [{**entry, 'status': 'completed'} for entry in schedule]
        lines(out / 'progress.jsonl', rows)
        write(out / 'run-records.json', {'plan_sha256': plan['plan_sha256'], 'records': rows})
    return out, plan


def fill_episode(out, plan, entry):
    directory = out / 'episodes' / entry['episode_id']
    capsule = plan['targets'][entry['task_index']]['prefix']
    model, wire = capsule['source_model'], capsule['source_model']['wire_api']
    config = {'schema': episode.SCHEMA, 'task_id': capsule['task_id'], 'seed': 123,
              'experiment_name': entry['episode_id'], 'limits': plan['limits'], 'model': model,
              'environment': {**plan['environment'], 'root': str(directory / 'runtime'),
                              'cache': str(directory / 'cache')}}
    write(directory / 'config.json', config)
    write(directory / 'prefix-boundary.json', plan['expected_boundaries'][entry['episode_id']])
    actions, logs, api, results, events, receipts = [], [], [], [], [], []

    def atomic(action, execute_index, model_index):
        for raw in action['native_api_calls']:
            index = len(api) + 1
            stage = 'continuation' if model_index else 'replay'
            if raw['url'] == '/api_docs/api_doc':
                app, name, value, redacted = 'api_docs', 'show_api_doc', {'documentation': '公开文档'}, False
            elif raw['url'] == '/spotify/auth/token':
                app, name, value, redacted = 'spotify', 'login', None, True
            else:
                app, name, redacted = 'spotify', 'show_liked_songs', False
                value = [{'song_id': 7}, {'song_id': 8}] if raw['data']['page_index'] == 0 else []
            size = len(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                  separators=(',', ':')).encode()) if not redacted else None
            api.append({'schema': 'egab.appworld_content_api_observation.v1', 'api_call_index': index,
                        'stage': stage, 'model_call_index': model_index, 'execute_index': execute_index,
                        **raw, 'app_name': app, 'api_name': name, 'status': 'completed', 'http_status': 200,
                        'response_bytes': 21, 'response_sha256': 'd' * 64,
                        'excluded_authentication': redacted})
            results.append({'schema': 'egab.appworld_content_api_result.v1', 'api_call_index': index,
                'stage': stage, 'model_call_index': model_index, 'execute_index': execute_index,
                'app_name': app, 'api_name': name, 'parameters': raw['data'], 'status': 'completed',
                'result': value, 'result_available': True,
                'result_redacted': redacted, 'result_json_bytes': size})

    for i, step in enumerate(capsule['steps'], 1):
        folder = directory / 'replay/calls' / f'{i:03d}'
        write(folder / 'request.json', step['request'])
        write(folder / 'response.json', step['raw_response'])
        action = {**step['action'], 'event_id': f'execute-{i:03d}', 'model_call_index': 0,
                  'stage': 'replay', 'elapsed_seconds': 0.1,
                  'observation_utf8_bytes': len(step['action']['observation'].encode())}
        actions.append(action)
        atomic(action, i, 0)
        logs.append({'input': {'messages': step['request'].get('messages', step['request'].get('input'))},
                     'output': normalized(step['raw_response'], wire, historical=True)})
    history = deepcopy(capsule['next_messages'])
    for i in (1, 2):
        if i == 2:
            history.append({'role': 'user', 'content': 'Output:\n```\nfirst result```\n\n'})
        base, actual = deepcopy(history), deepcopy(history)
        brief = plan['rendered'][entry['arm']] if i == 1 else ''
        actual[-1]['content'] += brief
        req = request(model, plan['limits'], actual, 70 + (i - 1) * 35)
        code = ('print(apis.spotify.show_liked_songs(access_token="current", page_index=0, page_limit=20))'
                if i == 1 else 'print("complete")')
        content = '```python\n' + code + '\n```'
        raw = response(model, content)
        folder = directory / 'calls' / f'{i:03d}'
        write(folder / 'request.json', req)
        write(folder / 'response.json', raw)
        write(folder / 'timing.json', {'seconds': 0.2})
        write(folder / 'send.json', {'schema': 'egab.appworld_content_provider_send.v1',
            'model_call_index': i, 'request_sha256': fingerprint(req), 'base_url': model['base_url'],
            'wire_api': wire, 'attempt': 1, 'retries': 0, 'attempt_started': True,
            'request_sent': None, 'provider_exposure': 'unknown',
            'provider_credential_present_in_environment': False})
        write(folder / 'validation.json', {'schema': 'egab.appworld_content_response_validation.v1',
            'accepted': True, 'requested_model': model['name'], 'response_model': model['name'],
            'usage': {'input_tokens': 30, 'output_tokens': 5, 'total_tokens': 35},
            'usage_details': {'cached_input_tokens': 10, 'reasoning_output_tokens': 2,
                              'included_in_usage_totals': True},
            'validated_before_native_parser': True})
        logs.append({'input': {'messages': base}, 'output': normalized(raw, wire)})
        event = {'schema': 'egab.appworld_content_delivery.v2', 'arm': entry['arm'],
                 'task_id': capsule['task_id'], 'plan_sha256': plan['plan_sha256'],
                 'prepared_id': f'p{i:06d}', 'model_call_index': i,
                 'original_messages_sha256': fingerprint(base), 'messages_sha256': fingerprint(actual),
                 'request_sha256': fingerprint(req), 'opportunity': i == 1, 'brief': brief,
                 'provider_exposure': 'unknown'}
        events.append(event)
        receipts.extend([{'kind': 'prepare', 'prepared_id': event['prepared_id'],
            'original_messages_sha256': event['original_messages_sha256'],
            'messages_sha256': event['messages_sha256'], 'remaining_actions': 38 - (i - 1),
            'opportunity': i == 1, 'brief_utf8_bytes': len(brief.encode())},
            {'kind': 'submit', 'prepared_id': event['prepared_id'], 'model_call_index': i,
             'messages_sha256': event['messages_sha256'], 'request_sha256': event['request_sha256']}])
        native_calls = ([{'method': 'get', 'url': '/spotify/liked_songs',
                          'data': {'page_index': p, 'page_limit': 20}} for p in (0, 1)]
                        + [{'method': 'post', 'url': '/spotify/auth/token', 'data': {}}]) if i == 1 else []
        action = {'kind': 'tool_result', 'visibility': 'host_visible', 'tool': 'execute',
                  'arguments': {'code': code}, 'observation': 'first result' if i == 1 else 'complete',
                  'status': 'completed', 'error_type': None, 'native_api_calls': native_calls,
                  'event_id': f'execute-{i + 2:03d}', 'model_call_index': i,
                  'stage': 'continuation', 'elapsed_seconds': 0.1,
                  'observation_utf8_bytes': len(('first result' if i == 1 else 'complete').encode())}
        actions.append(action)
        atomic(action, i + 2, i)
        history.append({'role': 'assistant', 'content': content + '\n\n'})
    lines(directory / 'actions.jsonl', actions)
    lines(directory / 'memory-events.jsonl', events)
    lines(directory / 'brief-receipts.jsonl', receipts)
    lines(directory / 'api-observations.jsonl', api)
    lines(directory / 'api-results.jsonl', results)
    lines(episode.native_task_path(config) / 'logs/lm_calls.jsonl', logs)
    write(directory / 'native-messages.json', history)
    write(directory / 'actor.json', {'status': 'supervisor_complete', 'error_type': None,
        'task_id': capsule['task_id'], 'arm': entry['arm'], 'entry_id': entry['episode_id'],
        'plan_sha256': plan['plan_sha256'], 'protocol_plan_sha256': plan['protocol_plan_sha256'],
        'prefix_sha256': capsule['prefix_sha256'], 'world_closed': True,
        'pid': 20000, 'generate_attempts': 2, 'provider_calls': 2,
        'benchmark_model_calls': 2, 'accepted_model_responses': 2,
        'execute_attempts': 4, 'continuation_execute_attempts': 2,
        'native_api_calls': 5, 'continuation_native_api_calls': 3, 'consumed': capsule['consumed'],
        'requested_model': model['name'], 'response_models': [model['name']],
        'usage_complete': True, 'usage': {'input_tokens': 60, 'output_tokens': 10, 'total_tokens': 70},
        'known_partial_usage': {'input_tokens': 60, 'output_tokens': 10, 'total_tokens': 70},
        'ground_truth_loaded_in_actor': False, 'scorer_calls': 0,
        'guard_attempts': {'network': 0, 'private_path': 0, 'ground_truth_loader': 0},
        'continuation_seconds': 0.5, 'reconstruction_seconds': 0.3,
        'memory': {'opportunities': 1, 'submitted_calls': 2, 'delivered_calls': int(bool(events[0]['brief'])),
                   'opportunity_call_index': 1, 'exposure_call_index': 1 if events[0]['brief'] else None},
        'native_history': {'num_instruction_messages': 2, 'max_output_length': 50000,
                           'ignore_multiple_calls': True}})
    write(directory / 'score.json', {'schema': 'egab.appworld_score.v1', 'task_id': capsule['task_id'],
        'status': 'scored', 'pid': 30000, 'provider_credential_present': False, 'network_attempts': 0,
        'plan_sha256': plan['plan_sha256'], 'actor_was_closed': True, 'num_tests': 2,
        'total': 2, 'pass': 2, 'fail': 0, 'has_full_count': True, 'success': True})


@pytest.mark.parametrize('wire', ['chat_completions', 'responses'])
def test_complete_four_arm_results_recompute_raw_costs_and_source_framing(tmp_path, wire):
    out, _ = fixture(tmp_path, wire)
    result = analysis.analyze(out)
    assert result['status'] == 'ok'
    assert len(result['records']) == 8
    assert all(r['raw_verified'] for r in result['records'])
    assert result['total']['model_calls'] == 16
    assert result['total']['input_tokens'] == 480
    assert result['total']['output_tokens'] == 80
    assert result['total']['total_tokens'] == 560
    assert result['total']['cached_input_tokens'] == 160
    assert result['total']['reasoning_output_tokens'] == 32
    assert result['total']['native_api_calls'] == 24
    assert result['total']['reconstruction_native_api_calls'] == 16
    assert result['total']['response_bytes'] == 8 * 42  # authentication response excluded
    assert result['historical']['unique_original_total_tokens'] == 140
    assert result['historical']['logical_reused_total_tokens'] == 560
    assert result['total']['logical_total_tokens'] == 1120
    assert result['total']['dollars'] is None
    assert result['source_vs_doc_framing']['sum_total_tokens_delta'] == 0
    assert 'framing only' in result['source_vs_doc_framing']['scope']
    assert all(r['api']['adoption']['liked_list_complete_page20'] for r in result['records'])
    assert all(r['api']['adoption']['membership_decision'] == 'manual_review_required'
               for r in result['records'])


def test_unstarted_entries_stay_unknown_and_keep_the_full_schedule(tmp_path):
    out, _ = fixture(tmp_path, started=False)
    result = analysis.analyze(out)
    assert result['status'] == 'incomplete'
    assert len(result['unstarted_episodes']) == 8
    assert result['total']['total_tokens'] is None
    assert result['total']['known_partial_total_tokens'] == 0
    assert all(r['task_success'] is None for r in result['records'])


def test_progress_only_partial_run_preserves_other_seven_entries(tmp_path):
    out, plan = fixture(tmp_path, started=False)
    entry = plan['schedule'][0]
    fill_episode(out, plan, entry)
    lines(out / 'progress.jsonl', [{**entry, 'status': 'completed'}])
    result = analysis.analyze(out)
    assert len(result['records']) == 8
    assert result['records'][0]['complete'] is True
    assert len(result['unstarted_episodes']) == 7
    assert result['total']['total_tokens'] is None
    assert result['total']['known_partial_total_tokens'] == 70


@pytest.mark.parametrize('mutation,match', [
    ('model', 'response model'), ('request', 'frozen model settings'),
    ('first', 'offline preflight'), ('receipt', 'OneShotBrief receipt'),
    ('history', 'native history'), ('bytes', 'JSON byte count'),
    ('boundary', 'replay boundary'), ('score', 'score counts')])
def test_mutated_independent_evidence_is_rejected(tmp_path, mutation, match):
    out, plan = fixture(tmp_path)
    entry = plan['schedule'][0]
    directory = out / 'episodes' / entry['episode_id']
    if mutation == 'model':
        path = directory / 'calls/001/response.json'
        value = episode.read(path)
        value['model'] = 'different-model'
    elif mutation == 'request':
        path = directory / 'calls/001/request.json'
        value = episode.read(path)
        value['max_tokens'] -= 1
    elif mutation == 'first':
        path = out / 'plan.json'
        value = episode.read(path)
        value['expected_requests'][entry['episode_id']]['messages'][-1]['content'] += 'changed'
        value['plan_sha256'] = fingerprint({k: v for k, v in value.items() if k != 'plan_sha256'})
        # Only the request helper is under test, avoiding an unrelated actor seal mismatch.
        with pytest.raises(ValueError, match=match):
            analysis._request_costs(directory, episode.read(directory / 'config.json'),
                plan['targets'][0]['prefix'], value['expected_requests'][entry['episode_id']],
                started=True, verify=True)
        return
    elif mutation == 'receipt':
        path = directory / 'memory-events.jsonl'
        value = analysis._lines(path)
        value[1]['brief'] = 'persisted advice'
        lines(path, value)
        with pytest.raises(ValueError, match=match):
            analysis.analyze(out)
        return
    elif mutation == 'history':
        path = directory / 'native-messages.json'
        value = episode.read(path)
        value[0]['content'] += 'persistent hidden advice'
    elif mutation == 'bytes':
        path = directory / 'api-results.jsonl'
        value = analysis._lines(path)
        value[2]['result_json_bytes'] += 1
        lines(path, value)
        with pytest.raises(ValueError, match=match):
            analysis.analyze(out)
        return
    elif mutation == 'boundary':
        path = directory / 'prefix-boundary.json'
        value = episode.read(path)
        value['state']['public_fixture'] = False
    else:
        path = directory / 'score.json'
        value = episode.read(path)
        value['pass'] = 1
    write(path, value)
    with pytest.raises(ValueError, match=match):
        analysis.analyze(out)


def test_unknown_optional_detail_usage_is_not_zero(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    for i in (1, 2):
        path = directory / 'calls' / f'{i:03d}/response.json'
        raw = episode.read(path)
        raw['usage'].pop('prompt_tokens_details')
        raw['usage'].pop('completion_tokens_details')
        write(path, raw)
        validation_path = path.parent / 'validation.json'
        validation = episode.read(validation_path)
        validation['usage_details'].update(cached_input_tokens=None, reasoning_output_tokens=None)
        write(validation_path, validation)
    # Raw totals remain usable even if detail counters are not provided.
    costs, _ = analysis._request_costs(directory, episode.read(directory / 'config.json'),
        plan['targets'][0]['prefix'], plan['expected_requests'][plan['schedule'][0]['episode_id']],
        started=True, verify=True)
    assert costs['total_tokens'] == 70
    assert costs['cached_input_tokens'] is None
    assert costs['reasoning_output_tokens'] is None
    assert costs['known_partial_cached_input_tokens'] == 0


def test_invalid_optional_breakdown_does_not_erase_explicit_basic_paid_usage(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    path = directory / 'calls/002/response.json'
    raw = episode.read(path)
    raw['usage']['prompt_tokens_details']['cached_tokens'] = 999
    write(path, raw)
    result = analysis.analyze(out, verify=False)
    costs = result['records'][0]['costs']
    assert costs['total_tokens'] == 70
    assert costs['known_partial_total_tokens'] == 70
    assert costs['cached_input_tokens'] is None
    assert costs['invalid_usage_detail_calls'] == [2]
    with pytest.raises(ValueError, match='accepted response validation'):
        analysis.analyze(out)


def test_missing_usage_retains_known_partial_instead_of_imputing_zero(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    path = directory / 'calls/002/response.json'
    raw = episode.read(path)
    raw.pop('usage')
    write(path, raw)
    result = analysis.analyze(out, verify=False)
    record = result['records'][0]
    assert record['costs']['total_tokens'] is None
    assert record['costs']['known_partial_total_tokens'] == 35
    assert record['costs']['calls_with_usage'] == 1
    assert record['task_success'] is None
    assert record['raw_verified'] is False
    assert result['total']['total_tokens'] is None


def test_wrong_model_has_an_explicit_unverified_fallback(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    path = directory / 'calls/001/response.json'
    raw = episode.read(path)
    raw['model'] = 'wrong-model'
    write(path, raw)
    with pytest.raises(ValueError, match='response model'):
        analysis.analyze(out)
    fallback = analysis.analyze(out, verify=False)
    assert len(fallback['records']) == 8
    assert all(not r['raw_verified'] and r['task_success'] is None for r in fallback['records'])
    assert fallback['total']['total_tokens'] == 560
    assert 'wrong-model' in fallback['records'][0]['costs']['response_models']


@pytest.mark.parametrize('change', ['no_empty', 'page5', 'error', 'duplicate'])
def test_incomplete_or_different_native_list_use_is_not_adoption(tmp_path, change):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    rows = analysis._lines(directory / 'api-results.jsonl')
    observed = analysis._lines(directory / 'api-observations.jsonl')
    if change == 'no_empty':
        rows[3]['result'] = [{'song_id': 9}]
    elif change == 'page5':
        rows[2]['parameters']['page_limit'] = 5
        rows[3]['parameters']['page_limit'] = 5
        observed[2]['data']['page_limit'] = 5
        observed[3]['data']['page_limit'] = 5
    elif change == 'error':
        rows[3]['status'] = 'error'
    else:
        rows[2]['result'] = [{'song_id': 7}, {'song_id': 7}]
    lines(directory / 'api-results.jsonl', rows)
    lines(directory / 'api-observations.jsonl', observed)
    result = analysis._api_accounting(directory, analysis._lines(directory / 'actions.jsonl'),
                                      started=True, verify=False)
    assert result['adoption']['liked_list_complete_page20'] is False


def test_normal_false_score_is_a_complete_measured_failure(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][1]['episode_id']
    path = directory / 'score.json'
    value = episode.read(path)
    value.update({'pass': 1, 'fail': 1, 'success': False})
    write(path, value)
    result = analysis.analyze(out)
    record = result['records'][1]
    assert record['complete'] is True
    assert record['task_success'] is False
    assert result['total']['complete_episodes'] == 8
    assert result['total']['correct_episodes'] == 7


@pytest.mark.parametrize('terminal', ['unsent', 'paid_rejected', 'sent_unknown_usage'])
def test_terminal_budget_stop_distinguishes_attempts_paid_usage_and_unknown_usage(tmp_path, terminal):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    last = directory / 'calls/002'
    unsent = terminal == 'unsent'
    unknown = terminal == 'sent_unknown_usage'
    if unsent:
        (last / 'send.json').unlink()
    if unsent or unknown:
        (last / 'response.json').unlink()
    write(last / 'validation.json', {
        'schema': 'egab.appworld_content_response_validation.v1', 'accepted': False,
        'requested_model': 'fixture-model', 'error_type': 'ActorBudgetStop' if unsent or unknown else 'BudgetExhausted',
        'validated_before_native_parser': True})
    if not unsent:
        write(last / 'error.json', {'error_type': 'BudgetExhausted'})
    lines(directory / 'actions.jsonl', analysis._lines(directory / 'actions.jsonl')[:-1])
    config = episode.read(directory / 'config.json')
    native = episode.native_task_path(config) / 'logs/lm_calls.jsonl'
    lines(native, analysis._lines(native)[:-1])
    write(directory / 'native-messages.json', episode.read(directory / 'native-messages.json')[:-1])
    if unsent:
        lines(directory / 'memory-events.jsonl', analysis._lines(directory / 'memory-events.jsonl')[:-1])
        lines(directory / 'brief-receipts.jsonl', analysis._lines(directory / 'brief-receipts.jsonl')[:-1])
    actor = episode.read(directory / 'actor.json')
    paid = 1 if unsent or unknown else 2
    usage = {'input_tokens': 30 * paid, 'output_tokens': 5 * paid, 'total_tokens': 35 * paid}
    actor.update(status='budget_exhausted', provider_calls=1 if unsent else 2,
        benchmark_model_calls=1 if unsent else 2, accepted_model_responses=1,
        execute_attempts=3, continuation_execute_attempts=1, usage_complete=not unknown,
        usage={key: None for key in usage} if unknown else usage,
        known_partial_usage=usage, stop_campaign=unknown)
    if unsent:
        actor['memory']['submitted_calls'] = 1
    write(directory / 'actor.json', actor)
    score = episode.read(directory / 'score.json')
    score.update({'pass': 1, 'fail': 1, 'success': False})
    write(directory / 'score.json', score)
    record = analysis.analyze(out)['records'][0]
    assert record['costs']['generate_attempts'] == 2
    assert record['costs']['provider_calls'] == (1 if unsent else 2)
    assert record['costs']['accepted_model_responses'] == 1
    assert record['costs']['known_partial_total_tokens'] == (35 if unsent or unknown else 70)
    assert record['costs']['total_tokens'] == (None if unknown else 35 if unsent else 70)
    assert record['complete'] is (not unknown)
    assert record['raw_verified'] is (not unknown)
    assert record['task_success'] is (None if unknown else False)


@pytest.mark.parametrize('field,value', [
    ('pid', 20000), ('provider_credential_present', True), ('network_attempts', 1)])
def test_scorer_process_isolation_is_verified_from_public_receipts(tmp_path, field, value):
    out, plan = fixture(tmp_path)
    path = out / 'episodes' / plan['schedule'][0]['episode_id'] / 'score.json'
    score = episode.read(path)
    score[field] = value
    write(path, score)
    with pytest.raises(ValueError, match='score process isolation'):
        analysis.analyze(out)


@pytest.mark.parametrize('artifact,field,value,match', [
    ('send.json', 'request_sha256', 'a' * 64, 'provider send receipt'),
    ('validation.json', 'usage', {'input_tokens': 1, 'output_tokens': 1, 'total_tokens': 2},
     'accepted response validation')])
def test_send_and_pre_parser_validation_are_bound_to_actual_provider_evidence(tmp_path, artifact, field, value, match):
    out, plan = fixture(tmp_path)
    path = out / 'episodes' / plan['schedule'][0]['episode_id'] / 'calls/001' / artifact
    record = episode.read(path)
    record[field] = value
    write(path, record)
    with pytest.raises(ValueError, match=match):
        analysis.analyze(out)


def test_pre_dispatch_api_validation_error_is_not_an_atomic_api_call(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    path = directory / 'api-results.jsonl'
    rows = analysis._lines(path)
    rows.append({'schema': 'egab.appworld_content_api_result.v1', 'api_call_index': None,
        'stage': 'continuation', 'model_call_index': 2, 'execute_index': 4,
        'app_name': 'spotify', 'api_name': 'show_liked_songs', 'parameters': {'page_index': 'wrong'},
        'status': 'error', 'error_type': 'ValidationError', 'result': None,
        'result_available': False, 'result_redacted': False, 'result_json_bytes': None})
    lines(path, rows)
    result = analysis.analyze(out)
    assert result['records'][0]['api']['pre_dispatch_validation_errors'] == 1
    assert result['records'][0]['costs']['native_api_calls'] == 3
    assert result['total']['native_api_calls'] == 24


def test_adoption_uses_native_dispatch_arguments_instead_of_wrapper_claims(tmp_path):
    out, plan = fixture(tmp_path)
    directory = out / 'episodes' / plan['schedule'][0]['episode_id']
    observed = analysis._lines(directory / 'api-observations.jsonl')
    observed[2]['data']['page_limit'] = 5
    observed[3]['data']['page_limit'] = 5
    lines(directory / 'api-observations.jsonl', observed)
    # Wrapper kwargs still claim page_limit=20; the native dispatch actually used 5.
    result = analysis._api_accounting(directory, analysis._lines(directory / 'actions.jsonl'),
                                      started=True, verify=False)
    assert result['adoption']['liked_list_complete_page20'] is False


def test_analysis_does_not_import_a_native_world_or_scorer(tmp_path, monkeypatch):
    out, _ = fixture(tmp_path)
    import builtins
    original = builtins.__import__

    def guarded(name, *args, **kwargs):
        assert not name.startswith(('appworld.', 'appworld_experiments.'))
        assert name != 'appworld'
        return original(name, *args, **kwargs)

    monkeypatch.setattr(builtins, '__import__', guarded)
    assert analysis.analyze(out)['status'] == 'ok'
