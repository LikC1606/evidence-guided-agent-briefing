"""Recompute a live content comparison from public actor and provider receipts.

This module never opens an AppWorld, a database, or private scoring details.
Historical provider usage, physical replay work, and new continuation costs are
reported separately. Unknown provider usage is never imputed as zero.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import json
import math
from pathlib import Path
import re

from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts.operation_memory import fingerprint


SCHEMA = 'egab.appworld_content_live_analysis.v1'
PLAN_SCHEMA = 'egab.appworld_content_live_plan.v1'
ARMS = ('NO_MEMORY', 'GENERIC_REMINDER', 'DOC_STRATEGY', 'SOURCE_EXPERIENCE')
TOKEN_KEYS = ('input_tokens', 'output_tokens', 'total_tokens',
              'cached_input_tokens', 'reasoning_output_tokens')
_ACTION_EXTRA = {'event_id', 'model_call_index', 'elapsed_seconds', 'stage',
                 'continuation_model_call_index', 'observation_utf8_bytes'}
_AUTH_NAMES = {'login', 'show_account_passwords', 'reset_password',
               'change_password', 'send_password_reset_code'}
_NORMAL_STOPS = {'supervisor_complete', 'step_limit', 'budget_exhausted'}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _integer(value):
    return type(value) is int and value >= 0


def _read(path):
    path = Path(path)
    _require(not path.is_symlink(), 'raw analysis input is a symbolic link: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8'))


def _lines(path):
    path = Path(path)
    if not path.exists():
        return []
    _require(not path.is_symlink(), 'raw JSONL is a symbolic link: ' + path.name)
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()
            if line.strip()]


def _optional(path):
    return _read(path) if Path(path).is_file() else None


def _sealed(value, key):
    _require(isinstance(value, dict) and prefix._hash(value.get(key))
             and value[key] == fingerprint({k: v for k, v in value.items() if k != key}),
             'invalid archived ' + key)


def _provider_usage(response):
    """Parse explicit raw counters; missing optional details remain unknown."""
    basic = episode.usage_from_response(response)
    raw = response['usage']
    responses = 'input_tokens' in raw
    fields = (('cached_input_tokens', 'input_tokens_details' if responses else 'prompt_tokens_details',
               'cached_tokens', basic['input_tokens']),
              ('reasoning_output_tokens', 'output_tokens_details' if responses else 'completion_tokens_details',
               'reasoning_tokens', basic['output_tokens']))
    for name, container, key, cap in fields:
        details = raw.get(container)
        if details is not None and not isinstance(details, dict):
            raise episode.UsageUnavailable('provider detail usage is not an object')
        value = details.get(key) if isinstance(details, dict) else None
        if value is not None and (not _integer(value) or value > cap):
            raise episode.UsageUnavailable('provider detail usage is inconsistent')
        basic[name] = value
    return basic


def _sum_known(usages, key):
    values = [value[key] for value in usages if value.get(key) is not None]
    return sum(values), len(values)


def _response_complete(response, responses_wire):
    if responses_wire:
        return response.get('status') == 'completed'
    choices = response.get('choices')
    return (isinstance(choices, list) and bool(choices) and isinstance(choices[0], dict)
            and choices[0].get('finish_reason') == 'stop')


def _native_response(response, responses_wire, *, historical=False):
    if historical or responses_wire:
        result = prefix._response(response, responses_wire)
    else:
        result = deepcopy(response)
    result['cost'] = 0.0
    return result


def _request_costs(directory, config, capsule, expected_first, *, started, verify):
    root, model, limits = directory / 'calls', config['model'], config['limits']
    folders = sorted(root.iterdir()) if root.is_dir() else []
    usages, records, timings, response_models = [], [], [], set()
    missing, invalid, invalid_details, incomplete, overflow = [], [], [], [], False
    historical = capsule['consumed']['usage']['total_tokens']
    known_prior, previous_usage_complete = 0, True
    for index, folder in enumerate(folders, 1):
        _require(folder.is_dir() and not folder.is_symlink() and folder.name == f'{index:03d}'
                 and (folder / 'request.json').is_file(), 'model call directories are not contiguous')
        request = _read(folder / 'request.json')
        send = _optional(folder / 'send.json')
        validation = _optional(folder / 'validation.json')
        messages = request.get('input' if model.get('wire_api') == 'responses' else 'messages')
        prefix._messages(messages)
        allowance = episode.input_bound(messages)
        output = min(model['max_output_tokens'], limits['max_total_tokens'] - historical
                     - known_prior - allowance)
        expected = {'model': model['name'], 'messages': messages,
                    'temperature': model['temperature'], 'max_tokens': output}
        if model.get('wire_api') == 'responses':
            expected = {'model': model['name'], 'input': messages,
                        'reasoning': {'effort': model['reasoning_effort']},
                        'max_output_tokens': output, 'stream': True, 'store': False}
        if verify:
            _require(previous_usage_complete and output > 0 and request == expected,
                     'request differs from frozen model settings or UTF-8 token allowance')
            if index == 1:
                _require(request == expected_first, 'first live request differs from offline preflight')
            if send is not None:
                _require(send == {'schema': 'egab.appworld_content_provider_send.v1',
                    'model_call_index': index, 'request_sha256': fingerprint(request),
                    'base_url': model['base_url'], 'wire_api': model.get('wire_api', 'chat_completions'),
                    'attempt': 1, 'retries': 0, 'attempt_started': True, 'request_sent': None,
                    'provider_exposure': 'unknown',
                    'provider_credential_present_in_environment': False},
                    'provider send receipt differs from actual request or frozen endpoint')
            _require(isinstance(validation, dict)
                     and validation.get('schema') == 'egab.appworld_content_response_validation.v1'
                     and validation.get('requested_model') == model['name']
                     and type(validation.get('accepted')) is bool
                     and validation.get('validated_before_native_parser') is True,
                     'missing or invalid provider response validation receipt')
        raw = _optional(folder / 'response.json')
        usage = None
        complete = False
        if raw is None:
            if send is not None:
                missing.append(index)
        else:
            _require(isinstance(raw, dict), 'raw provider response is not an object')
            actual_model = raw.get('model')
            if isinstance(actual_model, str):
                response_models.add(actual_model)
            if verify:
                _require(actual_model == model['name'], 'response model differs from frozen requested model')
                _require(send is not None, 'raw provider response has no send attempt receipt')
            complete = _response_complete(raw, model.get('wire_api') == 'responses')
            if not complete:
                incomplete.append(index)
            try:
                usage = _provider_usage(raw)
            except episode.UsageUnavailable:
                try:
                    basic = episode.usage_from_response(raw)
                except episode.UsageUnavailable:
                    invalid.append(index)
                else:
                    # Invalid optional breakdowns cannot erase an explicit paid
                    # input/output/total count from the same raw response.
                    usage = {**basic, **{key: None for key in TOKEN_KEYS[3:]}}
                    invalid_details.append(index)
        if verify and validation['accepted']:
            _require(send is not None and usage is not None and complete and index not in invalid_details
                     and validation.get('response_model') == model['name']
                     and validation.get('usage') == {key: usage[key] for key in TOKEN_KEYS[:3]}
                     and validation.get('usage_details') == {
                         **{key: usage[key] for key in TOKEN_KEYS[3:]}, 'included_in_usage_totals': True},
                     'accepted response validation differs from raw identity, completion, or usage')
        elif verify:
            _require(isinstance(validation.get('error_type'), str) and bool(validation['error_type']),
                     'rejected response lacks an explicit validation error')
        if usage is not None:
            usages.append(usage)
            known_prior += usage['total_tokens']
            overflow |= (usage['input_tokens'] > allowance or usage['output_tokens'] > output
                         or historical + known_prior > limits['max_total_tokens'])
        elif send is not None:
            previous_usage_complete = False
        timing = _optional(folder / 'timing.json')
        if timing is not None:
            _require(_number(timing.get('seconds')), 'invalid raw provider timing')
            timings.append(timing['seconds'])
        records.append({'index': index, 'request': request, 'response': raw,
                        'usage': usage, 'response_completed': complete,
                        'error': _optional(folder / 'error.json'), 'allowance': allowance,
                        'output_cap': output, 'send': send, 'validation': validation})
    sent = [row for row in records if row['send'] is not None]
    complete_usage = bool(started and len(usages) == len(sent))
    costs = {'model_calls': len(sent), 'provider_calls': len(sent),
             'provider_send_attempts': len(sent), 'generate_attempts': len(folders),
             'accepted_model_responses': sum(bool(row['validation'] and row['validation'].get('accepted'))
                                             for row in records),
             'failed_model_calls': sum(row['error'] is not None for row in records),
             'calls_with_usage': len(usages), 'usage_complete': complete_usage,
             'missing_response_calls': missing, 'missing_or_invalid_usage_calls': invalid + missing,
             'invalid_usage_detail_calls': invalid_details,
             'incomplete_response_calls': incomplete,
             'responses_completed': bool(started and len(sent) == len(usages) and not incomplete
                                         and not missing),
             'response_models': sorted(response_models),
             'raw_token_allowance_exceeded': overflow,
             'model_seconds': sum(timings) if started and len(timings) == len(folders) else None,
             'known_partial_model_seconds': sum(timings), 'dollars': None,
             'usage_is_synthetic': False}
    for key in TOKEN_KEYS:
        known, count = _sum_known(usages, key)
        costs[key] = known if complete_usage and count == len(sent) else None
        costs['known_partial_' + key] = known
        costs['calls_with_' + key] = count
    costs['historical_token_debit'] = historical
    costs['logical_total_tokens'] = (historical + costs['total_tokens']
                                     if costs['total_tokens'] is not None else None)
    return costs, records


def _parsed_assistant(content):
    """Pure copy of the frozen native first-code-block/partial-block parser."""
    full = re.search(r'```python\n(.*?)```', content, flags=re.DOTALL)
    if full:
        return full.group(1).strip(), content[:full.end()]
    partial = re.match(r'.*```python\n(.*)', content, flags=re.DOTALL)
    if partial:
        fixed = content + ('' if content.endswith('\n') else '\n') + '```'
        return partial.group(1).strip(), fixed
    return '', content


def _trimmed(history, instruction_count, max_output_length=50000):
    """Reproduce native observation/history trimming without importing the actor."""
    pre = deepcopy(history[:instruction_count - 1])
    post = deepcopy(history[instruction_count - 1:])

    def text():
        return ''.join(message['role'].upper() + ':\n' + message['content'] for message in post)

    output = text()
    marker = output.find('Task: ')
    # Tiny offline test prompts need no trim; real native prompts contain Task:.
    remove = output[:marker + 6] if marker >= 0 else ''
    output = output.removeprefix(remove)
    observation_index = 0
    while len(output) > max_output_length:
        found = False
        if observation_index < len(post) - 5:
            for index, message in enumerate(post[observation_index:]):
                if message['role'] == 'user' and message['content'].startswith('Output:'):
                    message['content'] = 'Output:\n```\n[NOT SHOWN FOR BREVITY]```\n\n'
                    observation_index += index + 1
                    found = True
                    break
            if not found:
                observation_index = len(post)
        if not found and post:
            first = deepcopy(post[0])
            if not first['content'].endswith('[TRIMMED HISTORY]\n\n'):
                first['content'] += '[TRIMMED HISTORY]\n\n'
            post = [first] + post[2:]
            found = True
        _require(found, 'native trim cannot reduce the archived input')
        replacement = text().removeprefix(remove)
        _require(replacement != output, 'native trim made no progress')
        output = replacement
    return pre + post


def _native_and_receipts(directory, config, capsule, plan, entry, calls, actions, actor, verify):
    events = _lines(directory / 'memory-events.jsonl')
    receipts = _lines(directory / 'brief-receipts.jsonl')
    native_root = episode.native_task_path(config) / 'logs'
    native = _lines(native_root / 'lm_calls.jsonl')
    historical = len(capsule['steps'])
    if not verify:
        return {'opportunities': sum(e.get('opportunity') is True for e in events),
                'delivered_calls': sum(bool(e.get('brief')) for e in events),
                'submitted_calls': len(events), 'verified': False}
    replay_actions = [a for a in actions if a.get('model_call_index') == 0]
    _require(len(replay_actions) <= historical, 'too many historical replay actions')
    for index, (action, step) in enumerate(zip(replay_actions, capsule['steps']), 1):
        _require({k: v for k, v in action.items() if k not in _ACTION_EXTRA} == step['action']
                 and action['event_id'] == f'execute-{index:03d}',
                 'replayed action differs from frozen historical action')
        folder = directory / 'replay/calls' / f'{index:03d}'
        _require(_read(folder / 'request.json') == step['request']
                 and _read(folder / 'response.json') == step['raw_response'],
                 'historical request/response differs from frozen replay capsule')
    _require(len(native) >= len(replay_actions), 'native LM log is missing replayed responses')
    for log, step in zip(native[:historical], capsule['steps']):
        _require(log['input']['messages'] == step['request'].get('messages', step['request'].get('input'))
                 and log['output'] == _native_response(step['raw_response'],
                        config['model'].get('wire_api') == 'responses', historical=True),
                 'native historical LM log differs from original replay')
    if calls:
        _require(len(replay_actions) == historical and len(native) >= historical,
                 'provider continuation began before historical replay completed')
    continuation_native = native[historical:]
    _require(len(continuation_native) <= len(calls), 'native LM log contains an unrecorded continuation')
    _require(len(events) <= len(calls), 'advice receipt has no actual request')
    if actor and actor.get('status') in _NORMAL_STOPS:
        accepted = [row for row in calls if row['validation']['accepted']]
        rejected = [row for row in calls if not row['validation']['accepted']]
        _require(len(continuation_native) == len(accepted),
                 'closed normal actor has missing validated native LM receipts')
        if rejected:
            _require(actor['status'] == 'budget_exhausted' and len(rejected) == 1
                     and rejected[0]['index'] == len(calls)
                     and rejected[0]['validation'].get('error_type') in ('BudgetExhausted', 'ActorBudgetStop'),
                     'normal actor rejected a response without a terminal budget stop')
        _require(len(events) == len(calls) or (rejected and rejected[0]['send'] is None
                 and len(events) == len(calls) - 1),
                 'closed normal actor has missing advice submission receipts')
    brief = plan['rendered'][entry['arm']]
    history = deepcopy(capsule['next_messages'])
    instruction_count = len(history) - 2 * historical
    settings = (actor.get('native_history') or {}) if actor else {}
    instruction_count = settings.get('num_instruction_messages', instruction_count)
    limit = settings.get('max_output_length', 50000)
    _require(type(instruction_count) is int and instruction_count > 0
             and type(limit) is int and limit > 0
             and settings.get('ignore_multiple_calls', True) is True, 'invalid native history settings')
    current_actions = {a['model_call_index']: a for a in actions if a.get('model_call_index', 0) > 0}
    for index, call in enumerate(calls, 1):
        if index > 1:
            previous = current_actions.get(index - 1)
            _require(previous is not None and isinstance(previous.get('observation'), str),
                     'later provider call lacks its preceding native observation')
            history.append({'role': 'user', 'content': 'Output:\n```\n'
                            + previous['observation'] + '```\n\n'})
        base = _trimmed(history, instruction_count, limit)
        request = call['request']
        actual = request.get('messages', request.get('input'))
        expected = deepcopy(base)
        if index == 1:
            expected[-1]['content'] += brief
        _require(actual == expected, 'actual request contains advice in the wrong native history')
        if index <= len(events):
            event = events[index - 1]
            expected_event = {'schema': 'egab.appworld_content_delivery.v2', 'arm': entry['arm'],
                'task_id': config['task_id'], 'plan_sha256': plan['plan_sha256'],
                'prepared_id': f'p{index:06d}', 'model_call_index': index,
                'original_messages_sha256': fingerprint(base), 'messages_sha256': fingerprint(actual),
                'request_sha256': fingerprint(request), 'opportunity': index == 1,
                'brief': brief if index == 1 else '', 'provider_exposure': 'unknown'}
            _require(event == expected_event, 'OneShotBrief receipt differs from actual request or exposure')
        if index <= len(continuation_native):
            log = continuation_native[index - 1]
            _require(log['input']['messages'] == base and call['response'] is not None
                     and call['validation']['accepted'],
                     'native LM input contains advice or differs from reconstructed history')
            normalized = _native_response(call['response'], config['model'].get('wire_api') == 'responses')
            _require(log['output'] == normalized, 'native LM output differs from provider response')
            content = normalized['choices'][0]['message']['content']
            code, fixed = _parsed_assistant(content)
            action = current_actions.get(index)
            if action is not None:
                _require(action['arguments'] == {'code': code}, 'execute code differs from native parsed response')
            history.append({'role': 'assistant', 'content': fixed + '\n\n'})
    if receipts:
        submitted = [row for row in receipts if row.get('kind') == 'submit']
        prepared = [row for row in receipts if row.get('kind') == 'prepare']
        _require(len(submitted) == len(events) and len(prepared) >= len(submitted)
                 and len(prepared) <= len(calls) + 1, 'brief preparation/submission count differs')
        for row, event in zip(submitted, events):
            _require(row.get('model_call_index') == event['model_call_index']
                     and row.get('prepared_id') == event['prepared_id']
                     and row.get('request_sha256') == event['request_sha256']
                     and row.get('messages_sha256') == event['messages_sha256'],
                     'brief submit receipt differs from OneShotBrief event')
        for row, event in zip(prepared, events):
            _require(row.get('original_messages_sha256') == event['original_messages_sha256']
                     and row.get('messages_sha256') == event['messages_sha256']
                     and row.get('prepared_id') == event['prepared_id']
                     and row.get('opportunity') is event['opportunity']
                     and row.get('brief_utf8_bytes') == len(event['brief'].encode('utf-8')),
                     'brief prepare receipt differs from actual native input')
    final = _optional(directory / 'native-messages.json')
    if actor and actor.get('status') in _NORMAL_STOPS:
        _require(final is not None, 'closed normal actor lacks persistent native history')
    if final is not None:
        acceptable = [history]
        last = current_actions.get(len(calls))
        if last and isinstance(last.get('observation'), str):
            acceptable.append(history + [{'role': 'user', 'content': 'Output:\n```\n'
                                          + last['observation'] + '```\n\n'}])
        _require(any(final == value for value in acceptable),
                 'persistent native history differs from replay and actual native outputs')
    result = {'opportunities': sum(e['opportunity'] for e in events),
              'delivered_calls': sum(bool(e['brief']) for e in events),
              'submitted_calls': len(events), 'opportunity_call_index': 1 if events else None,
              'exposure_call_index': 1 if events and brief else None,
              'verified': True, 'provider_exposure': 'unknown'}
    if actor and isinstance(actor.get('memory'), dict):
        for key in ('opportunities', 'delivered_calls', 'submitted_calls',
                    'opportunity_call_index', 'exposure_call_index'):
            _require(actor['memory'].get(key) == result[key], 'actor advice summary differs from raw receipts')
    return result


def _api_name(row):
    if row.get('app_name') and row.get('api_name'):
        return row['app_name'], row['api_name']
    url = str(row.get('url', '')).split('?', 1)[0]
    if url.endswith('/spotify/liked_songs'):
        return 'spotify', 'show_liked_songs'
    if re.search(r'/spotify/songs/\d+/privates$', url):
        return 'spotify', 'show_song_privates'
    return None, None


def _api_accounting(directory, actions, *, started, verify):
    observations = _lines(directory / 'api-observations.jsonl')
    results = _lines(directory / 'api-results.jsonl')
    by_index, unbound_results = {}, []
    for result in results:
        index = result.get('api_call_index')
        if index is None:
            _require(result.get('status') == 'error', 'unbound public result is not a validation error')
            if verify:
                _require(result.get('result_available') is False
                         and result.get('result') is None and result.get('result_json_bytes') is None,
                         'pre-dispatch validation error claims a public result')
            unbound_results.append(result)
            continue
        _require(type(index) is int and index > 0 and index not in by_index,
                 'duplicate or invalid public API result index')
        by_index[index] = result
    atomic = [call for action in actions for call in action['native_api_calls']]
    owning_actions = [action for action in actions for _ in action['native_api_calls']]
    if verify:
        _require(len(observations) == len(atomic), 'atomic API observations differ from execute receipts')
    categories = {}
    stages = {}
    for index, row in enumerate(observations, 1):
        _require(row.get('schema') == 'egab.appworld_content_api_observation.v1'
                 and row.get('api_call_index') == index
                 and row.get('stage') in ('replay', 'continuation')
                 and row.get('status') in ('completed', 'error'), 'invalid atomic API observation')
        if verify:
            _require({key: row[key] for key in ('method', 'url', 'data')} == atomic[index - 1],
                     'atomic API receipt differs from actual execute API call')
            action = owning_actions[index - 1]
            _require(row.get('model_call_index') == action['model_call_index']
                     and row['stage'] == ('replay' if action['model_call_index'] == 0 else 'continuation')
                     and row.get('execute_index') == int(action['event_id'].removeprefix('execute-')),
                     'atomic API receipt belongs to a different execute or model call')
        stage = row['stage']
        app, name = _api_name(row)
        auth = bool(name and (name in _AUTH_NAMES or 'password' in name or 'token' in name)
                    or any(part in row['url'] for part in ('/auth/', '/login', '/password')))
        if verify:
            _require(row.get('excluded_authentication') is auth,
                     'authentication byte exclusion differs from actual API identity')
        category = 'authentication' if auth else 'documentation' if app == 'api_docs' else 'other'
        count = categories.setdefault(stage, {}).setdefault(category, {'calls': 0,
            'response_bytes': 0, 'calls_with_response_bytes': 0,
            'result_json_bytes': 0, 'calls_with_result_json_bytes': 0})
        count['calls'] += 1
        wire_bytes = row.get('response_bytes')
        _require(wire_bytes is None or _integer(wire_bytes), 'invalid atomic response byte count')
        if wire_bytes is not None:
            if verify:
                _require(prefix._hash(row.get('response_sha256')), 'measured response lacks a content hash')
            count['response_bytes'] += wire_bytes
            count['calls_with_response_bytes'] += 1
        public = by_index.get(index)
        if public is not None:
            if verify:
                _require(public.get('stage') == stage
                         and public.get('model_call_index') == row.get('model_call_index')
                         and public.get('execute_index') == row.get('execute_index')
                         and public.get('app_name') == row.get('app_name')
                         and public.get('api_name') == row.get('api_name'),
                         'public API result is bound to a different native attempt')
                _require(public.get('schema') == 'egab.appworld_content_api_result.v1'
                         and public.get('status') in ('completed', 'error')
                         and public.get('result_available') is (public['status'] == 'completed')
                         and type(public.get('result_redacted')) is bool,
                         'public API result availability differs from actual outcome')
            size = public.get('result_json_bytes')
            _require(size is None or _integer(size), 'invalid API JSON byte count')
            available = public.get('result_available', public.get('status') == 'completed')
            if verify and (not available or public['result_redacted']):
                _require(public.get('result') is None and size is None,
                         'unavailable or redacted API payload claims measured JSON content')
            if available and not public.get('result_redacted') and size is not None:
                if verify:
                    actual_size = len(json.dumps(public['result'], ensure_ascii=False, sort_keys=True,
                        separators=(',', ':'), default=str).encode('utf-8'))
                    _require(actual_size == size, 'API compact JSON byte count differs from actual result')
                count['result_json_bytes'] += size
                count['calls_with_result_json_bytes'] += 1
        stages[stage] = stages.get(stage, 0) + 1
    _require(all(index <= len(observations) for index in by_index), 'orphaned public API result')
    continuation = [row for row in observations if row['stage'] == 'continuation']
    scans, pending, liked_calls, scalar = [], None, 0, 0
    for row in continuation:
        app, name = _api_name(row)
        scalar += int((app, name) == ('spotify', 'show_song_privates'))
        if (app, name) != ('spotify', 'show_liked_songs'):
            continue
        liked_calls += 1
        public = by_index.get(row['api_call_index'])
        # Dispatch data records the arguments that reached the native API,
        # including defaults. Wrapper kwargs alone cannot establish page size.
        data = row.get('data', {})
        page, limit = data.get('page_index', 0), data.get('page_limit', 5)
        if page == 0:
            pending = {'start_api_call_index': row['api_call_index'], 'next_page': 0,
                       'page_sizes': [], 'seen': set(), 'parameters': {
                           k: v for k, v in data.items() if k not in ('access_token', 'page_index')},
                       'valid': limit == 20}
        if pending is None:
            continue
        parameters = {k: v for k, v in data.items() if k not in ('access_token', 'page_index')}
        batch = public.get('result') if public else None
        pending['valid'] &= (page == pending['next_page'] and limit == 20
            and parameters == pending['parameters'] and row['status'] == 'completed'
            and public.get('status') == 'completed' and row.get('http_status') == 200
            and isinstance(batch, list) and not public.get('result_redacted', False)) if public else False
        pending['next_page'] = page + 1 if type(page) is int else -1
        if not isinstance(batch, list):
            pending['valid'] = False
            continue
        pending['page_sizes'].append(len(batch))
        ids = [value.get('song_id') if isinstance(value, dict) else None for value in batch]
        if any(type(value) is not int for value in ids) or len(set(ids)) != len(ids):
            pending['valid'] = False
        elif pending['seen'] & set(ids):
            pending['valid'] = False
        else:
            pending['seen'].update(ids)
        if not batch:
            scans.append({'start_api_call_index': pending['start_api_call_index'],
                          'end_api_call_index': row['api_call_index'], 'page_limit': 20,
                          'page_sizes': pending['page_sizes'], 'unique_song_ids': len(pending['seen']),
                          'complete': bool(pending['valid'])})
            pending = None
    byte_totals = {}
    for stage in ('replay', 'continuation'):
        selected = [v for k, v in categories.get(stage, {}).items() if k != 'authentication']
        count = sum(v['calls'] for v in selected)
        measured = sum(v['calls_with_response_bytes'] for v in selected)
        json_measured = sum(v['calls_with_result_json_bytes'] for v in selected)
        byte_totals[stage] = {'calls_excluding_authentication': count,
            'response_bytes': (sum(v['response_bytes'] for v in selected)
                               if started and measured == count else None),
            'known_partial_response_bytes': sum(v['response_bytes'] for v in selected),
            'calls_with_response_bytes': measured,
            'result_json_bytes': (sum(v['result_json_bytes'] for v in selected)
                                  if started and json_measured == count else None),
            'known_partial_result_json_bytes': sum(v['result_json_bytes'] for v in selected),
            'calls_with_result_json_bytes': json_measured}
    return {'native_api_calls': stages.get('continuation', 0),
            'reconstruction_native_api_calls': stages.get('replay', 0),
            'physical_native_api_calls': len(observations), 'categories': categories,
            'pre_dispatch_validation_errors': len(unbound_results),
            'bytes': byte_totals, 'api_count_complete': bool(started),
            'byte_scope': 'Dispatcher response.content bytes, including documentation and errors; '
                'authentication API payloads excluded. Canonical result JSON bytes are separate; '
                'neither byte measure is a model-token count.',
            'adoption': {'show_liked_songs_calls': liked_calls,
                'show_song_privates_calls': scalar, 'complete_page20_liked_scans': scans,
                'liked_list_complete_page20': any(scan['complete'] for scan in scans),
                'membership_decision': 'manual_review_required',
                'scope': 'Observed continuation API use only; not proof that results were correctly '
                         'used by ID, or that task performance improved.'}}


def _score(directory, config, plan, actor, progress, verify):
    score = _optional(directory / 'score.json')
    if score is None:
        return {'available': False, 'task_success': None, 'passed': None, 'total': None}
    _require(isinstance(score, dict) and score.get('schema') == 'egab.appworld_score.v1',
             'invalid independent aggregate score')
    if verify:
        _require(score.get('task_id') == config['task_id']
                 and score.get('actor_was_closed') is True
                 and actor is not None and actor.get('world_closed') is True,
                 'score is not bound to a closed actor')
        _require(score.get('plan_sha256') == plan['plan_sha256'], 'score plan identity differs')
        _require(score.get('status') == 'scored' and _integer(score.get('pid')) and score['pid'] > 0
                 and _integer(actor.get('pid')) and actor['pid'] > 0 and score['pid'] != actor['pid']
                 and score.get('provider_credential_present') is False and score.get('network_attempts') == 0,
                 'score process isolation or offline aggregate boundary failed')
        if 'actor_pid' in progress or 'score_pid' in progress:
            _require(progress.get('actor_pid') == actor['pid'] and progress.get('score_pid') == score['pid'],
                     'score or actor PID differs from actual spawned processes')
    n, total, passed, failed = (score.get(key) for key in ('num_tests', 'total', 'pass', 'fail'))
    _require(all(_integer(v) for v in (n, total, passed, failed)) and passed + failed == total,
             'independent aggregate score counts are inconsistent')
    full = n > 0 and n == total
    _require(score.get('has_full_count') is full
             and (score.get('success') is (passed == total) if full else score.get('success') is None),
             'independent aggregate success differs from complete test counts')
    return {'available': True, 'complete': full, 'task_success': score['success'],
            'passed': passed, 'total': total, 'num_tests': n}


def _execution_records(out, plan):
    progress = _lines(out / 'progress.jsonl')
    record = _optional(out / 'run-records.json')
    rows = record.get('records') if record else progress
    if record:
        _require(record.get('plan_sha256') == plan['plan_sha256'] and isinstance(rows, list),
                 'run records differ from frozen live plan')
    expected = {row['episode_id'] for row in plan['schedule']}
    result = {}
    for row in rows:
        identity = row.get('episode_id', row.get('entry_id'))
        _require(identity in expected and identity not in result, 'invalid or duplicate run entry')
        _require(row.get('status') in ('completed', 'failed', 'not_started'), 'invalid execution status')
        result[identity] = row
    # Entry seals may downgrade a preliminary completed progress row after the
    # per-entry raw audit. They are authoritative, while all attempts remain.
    for identity in expected:
        sealed = _optional(out / 'entry-records' / (identity + '.json'))
        if sealed is not None:
            _require(sealed.get('episode_id', sealed.get('entry_id')) == identity,
                     'entry seal identity differs')
            if record:
                _require(result.get(identity) == sealed, 'final records disagree with sealed entry')
            result[identity] = sealed
    for row in progress:
        identity = row.get('episode_id', row.get('entry_id'))
        final = result.get(identity)
        _require(final is not None and all(final.get(key) == value for key, value in row.items()
                 if key not in ('status', 'stop_reason'))
                 and (row.get('status') == final.get('status')
                      or row.get('status') == 'completed' and final.get('status') == 'failed'),
                 'sealed execution record disagrees with actual incremental attempt')
    return result


def _record(out, plan, entry, progress, verify):
    directory = out / 'episodes' / entry['episode_id']
    target = plan['targets'][entry['task_index']]
    capsule = target['prefix']
    status = progress.get('status', 'not_started')
    config, actor = _optional(directory / 'config.json'), _optional(directory / 'actor.json')
    started = config is not None or actor is not None or status != 'not_started'
    if config is None:
        _require(not directory.exists() or not any(directory.iterdir()),
                 'episode artifacts exist without a frozen config')
        config = {'model': capsule['source_model'], 'limits': plan['limits'],
                  'task_id': target['task_id'], 'seed': entry['seed']}
    elif verify:
        episode.validate(config)
        _require(config['task_id'] == target['task_id'] and config['seed'] == entry['seed']
                 and config['limits'] == plan['limits']
                 and config['model'] == capsule['source_model'], 'episode config differs from frozen plan')
        _require(config['environment']['source'] == plan['environment']['source']
                 and config['environment']['python'] == plan['environment']['python'],
                 'native code or interpreter configuration changed')
    if actor and verify:
        _require(actor.get('task_id') == target['task_id'] and actor.get('arm') == entry['arm']
                 and actor.get('entry_id') == entry['episode_id']
                 and actor.get('plan_sha256') == plan['plan_sha256']
                 and actor.get('protocol_plan_sha256') == plan['protocol_plan_sha256']
                 and actor.get('prefix_sha256') == capsule['prefix_sha256'],
                 'actor identity differs from frozen entry')
    costs, calls = _request_costs(directory, config, capsule,
        plan['expected_requests'][entry['episode_id']], started=started, verify=verify)
    actions = _lines(directory / 'actions.jsonl')
    for index, action in enumerate(actions, 1):
        _require(isinstance(action, dict) and action.get('event_id') == f'execute-{index:03d}'
                 and action.get('tool') == 'execute' and isinstance(action.get('native_api_calls'), list)
                 and _integer(action.get('model_call_index')),
                 'invalid native execute action receipt')
        if verify:
            expected_bytes = (len(action['observation'].encode('utf-8'))
                              if isinstance(action.get('observation'), str) else None)
            _require(action.get('observation_utf8_bytes') == expected_bytes,
                     'native observation byte count differs from actual execute output')
    reconstruction = [a for a in actions if a['model_call_index'] == 0]
    continuation = [a for a in actions if a['model_call_index'] > 0]
    _require(len({a['model_call_index'] for a in continuation}) == len(continuation)
             and all(a['model_call_index'] <= len(calls) for a in continuation),
             'execute actions do not match unique actual model calls')
    api = _api_accounting(directory, actions, started=started, verify=verify)
    boundary = _optional(directory / 'prefix-boundary.json')
    prefix_verified = False
    if boundary and verify:
        expected = plan['expected_boundaries'][entry['episode_id']]
        _require(boundary.get('state') == expected['state']
                 and boundary.get('state_sha256') == fingerprint(boundary['state'])
                 and boundary['state_sha256'] == expected['state_sha256'],
                 'native replay boundary differs from frozen offline preflight')
        prefix_verified = True
    if calls and verify:
        _require(prefix_verified, 'provider request has no verified native replay boundary')
    if started and 'environment' in config:
        memory = _native_and_receipts(directory, config, capsule, plan, entry,
                                      calls, actions, actor, verify)
    else:
        memory = {'opportunities': 0, 'delivered_calls': 0, 'submitted_calls': 0,
                  'verified': False, 'provider_exposure': 'unknown'}
    for key, actual in (('generate_attempts', len(calls)), ('execute_attempts', len(actions)),
                        ('provider_calls', costs['provider_calls']),
                        ('benchmark_model_calls', costs['provider_calls']),
                        ('accepted_model_responses', costs['accepted_model_responses']),
                        ('continuation_execute_attempts', len(continuation)),
                        ('native_api_calls', api['physical_native_api_calls']),
                        ('continuation_native_api_calls', api['native_api_calls'])):
        if actor and verify:
            _require(actor.get(key) == actual, 'actor cost summary differs from raw ' + key)
    if actor and verify:
        _require(actor.get('usage_complete') == costs['usage_complete'], 'actor usage completeness differs')
        for key in TOKEN_KEYS[:3]:
            _require(actor.get('usage', {}).get(key) == costs[key]
                     and actor.get('known_partial_usage', {}).get(key) == costs['known_partial_' + key],
                     'actor provider usage differs from raw receipts')
        _require(actor.get('requested_model') == config['model']['name']
                 and sorted(actor.get('response_models', [])) == costs['response_models'],
                 'actor requested/response model summary differs')
        _require(actor.get('ground_truth_loaded_in_actor') is False and actor.get('scorer_calls') == 0
                 and actor.get('guard_attempts') == {'network': 0, 'private_path': 0,
                                                    'ground_truth_loader': 0},
                 'actor guard or private-data boundary failed')
        _require(actor.get('consumed') == capsule['consumed'], 'actor historical cost debit differs')
        if 'provider_usage_details' in actor:
            _require(actor['provider_usage_details'] == [
                {**{key: row['usage'][key] for key in TOKEN_KEYS[3:]}, 'included_in_usage_totals': True}
                for row in calls if row['validation']['accepted']],
                'actor provider detail usage differs from accepted raw responses')
    costs.update(native_api_calls=api['native_api_calls'],
        known_partial_native_api_calls=api['native_api_calls'],
        api_count_complete=bool(actor and actor.get('world_closed')),
        execute_attempts=len(continuation), reconstruction_execute_attempts=len(reconstruction),
        reconstruction_native_api_calls=api['reconstruction_native_api_calls'],
        physical_native_api_calls=api['physical_native_api_calls'],
        physical_execute_attempts=len(actions), actor_seconds=actor.get('continuation_seconds') if actor else None,
        reconstruction_seconds=actor.get('reconstruction_seconds') if actor else None,
        response_bytes=api['bytes']['continuation']['response_bytes'],
        known_partial_response_bytes=api['bytes']['continuation']['known_partial_response_bytes'],
        result_json_bytes=api['bytes']['continuation']['result_json_bytes'])
    consumed = capsule['consumed']
    within = (not costs['raw_token_allowance_exceeded']
              and len(calls) + consumed['model_calls'] <= plan['limits']['max_model_calls']
              and len(continuation) + consumed['steps'] <= plan['limits']['max_steps']
              and api['native_api_calls'] + consumed['native_api_calls'] <= plan['limits']['max_api_calls']
              and all(len(a['native_api_calls']) <= plan['limits']['max_api_calls_per_step']
                      for a in continuation))
    if actor:
        within &= not actor.get('parent_deadline_exceeded', False)
    score = _score(directory, config, plan, actor, progress, verify)
    complete = bool(actor and actor.get('status') in _NORMAL_STOPS and actor.get('world_closed')
                    and costs['usage_complete'] and costs['responses_completed']
                    and score.get('complete') and prefix_verified and within
                    and not actor.get('stop_campaign', False))
    success = bool(score['task_success'] and within) if complete else None
    historical_usages = [_provider_usage(s['raw_response']) for s in capsule['steps']]
    history_costs = {key: (sum(u[key] for u in historical_usages)
                           if all(u[key] is not None for u in historical_usages) else None)
                     for key in TOKEN_KEYS}
    history_costs.update(model_calls=consumed['model_calls'], execute_attempts=consumed['steps'],
                         native_api_calls=consumed['native_api_calls'],
                         prefix_sha256=capsule['prefix_sha256'], provider_spend_this_run=False)
    return {'episode_id': entry['episode_id'], 'task_id': target['task_id'], 'arm': entry['arm'],
            'task_group_id': target['task_id'].rsplit('_', 1)[0], 'seed': entry['seed'],
            'status': ('completed' if complete and status == 'completed' else status
                       if status in ('failed', 'not_started') else 'incomplete'),
            'raw_verified': bool(verify and complete),
            'execution_status': status, 'actor_status': actor.get('status') if actor else None,
            'error_type': actor.get('error_type') if actor else None,
            'complete': complete, 'task_success': success, 'score': score,
            'within_limits': within, 'prefix_verified': prefix_verified,
            'costs': costs, 'historical': history_costs, 'memory': memory,
            'api': api, 'progress': progress}


def _summary(records):
    result = {'episodes': len(records), 'complete_episodes': sum(r['complete'] for r in records),
              'correct_episodes': sum(r['task_success'] is True for r in records),
              'status_counts': dict(Counter(r['execution_status'] for r in records)),
              'actor_status_counts': dict(Counter(str(r['actor_status']) for r in records)),
              'usage_complete_episodes': sum(r['costs']['usage_complete'] for r in records),
              'dollars': None}
    for key in ('model_calls', 'provider_calls', 'provider_send_attempts', 'generate_attempts',
                'accepted_model_responses', 'execute_attempts', 'native_api_calls', 'reconstruction_execute_attempts',
                'reconstruction_native_api_calls', 'physical_execute_attempts', 'physical_native_api_calls'):
        result[key] = sum(r['costs'][key] for r in records)
    for key in (*TOKEN_KEYS, 'model_seconds', 'actor_seconds', 'reconstruction_seconds',
                'response_bytes', 'result_json_bytes', 'logical_total_tokens'):
        values = [r['costs'][key] for r in records]
        result[key] = sum(values) if records and all(v is not None for v in values) else None
    for key in (*TOKEN_KEYS, 'response_bytes', 'native_api_calls', 'model_seconds'):
        result['known_partial_' + key] = sum(r['costs']['known_partial_' + key] for r in records)
    return result


def _comparison(records, target, reference):
    tasks = sorted({r['task_id'] for r in records})
    metrics = ('model_calls', 'execute_attempts', 'native_api_calls', *TOKEN_KEYS,
               'model_seconds', 'actor_seconds', 'response_bytes', 'result_json_bytes')
    pairs = []
    for task in tasks:
        by_arm = {r['arm']: r for r in records if r['task_id'] == task}
        left, right = by_arm.get(target), by_arm.get(reference)
        _require(left is not None and right is not None, 'paired schedule is missing an arm')
        row = {'task_id': task, 'target_episode_id': left['episode_id'],
               'reference_episode_id': right['episode_id'],
               'both_complete': left['complete'] and right['complete'],
               'success_delta': (int(left['task_success']) - int(right['task_success'])
                    if left['task_success'] is not None and right['task_success'] is not None else None)}
        for key in metrics:
            a, b = left['costs'][key], right['costs'][key]
            row[key + '_delta'] = a - b if a is not None and b is not None else None
        pairs.append(row)
    aggregate = {}
    for key in ('success_delta', *(k + '_delta' for k in metrics)):
        values = [row[key] for row in pairs]
        aggregate['sum_' + key] = sum(values) if values and all(v is not None for v in values) else None
    return {'target_arm': target, 'reference_arm': reference,
            'difference_direction': 'target minus reference', 'tasks': pairs, **aggregate,
            'scope': ('Same body, visible source-label framing only.'
                      if (target, reference) == ('SOURCE_EXPERIENCE', 'DOC_STRATEGY')
                      else 'One continuation per known development task and arm; no sampling-controlled '
                           'causal or generalization estimate.')}


def analyze(out, verify=True):
    """Return all planned episodes, retaining unknown and partial observations."""
    out = Path(out).resolve()
    plan, run = _read(out / 'plan.json'), _read(out / 'run.json')
    _require(plan.get('schema') == PLAN_SCHEMA, 'unsupported live content plan')
    if verify:
        _sealed(plan, 'plan_sha256')
        _require(prefix._hash(plan.get('protocol_plan_sha256'))
                 and prefix._hash(plan.get('preflight_sha256')), 'missing original protocol/preflight identity')
        _require(run.get('schema') == 'egab.appworld_content_live_run.v1'
                 and run.get('plan_sha256') == plan['plan_sha256'], 'live run identity differs from plan')
        if 'plan_path' in run:
            frozen_path = Path(run['plan_path'])
            _require(frozen_path.is_absolute() and _read(frozen_path) == plan,
                     'run plan copy differs from the frozen original')
            for category in ('code', 'provenance'):
                for identity in plan.get('identities', {}).get(category, []):
                    archived = frozen_path.parent / category / identity['name']
                    _require(episode.digest(archived) == identity['sha256'],
                             'frozen executable/provenance archive changed')
    ids = [row['episode_id'] for row in plan['schedule']]
    _require(len(ids) == len(set(ids)) and bool(ids), 'invalid frozen schedule IDs')
    counts = Counter((r['task_index'], r['arm']) for r in plan['schedule'])
    _require(set(counts) == {(i, arm) for i in range(len(plan['targets'])) for arm in ARMS}
             and all(n == 1 for n in counts.values()), 'requires one frozen episode per task and arm')
    if (out / 'episodes').is_dir():
        _require(all(path.name in ids and not path.is_symlink() for path in (out / 'episodes').iterdir()),
                 'unexpected episode outside frozen schedule')
    progress = _execution_records(out, plan)
    records = [_record(out, plan, entry, progress.get(entry['episode_id'], {}), verify)
               for entry in plan['schedule']]
    unique = {r['historical']['prefix_sha256']: r['historical'] for r in records}
    historical = {'unique_prefixes': len(unique),
                  'scope': 'Original historical provider usage is reused as a logical budget debit; '
                           'it is not new provider spend. Physical replay is reported separately.'}
    for key in ('model_calls', 'execute_attempts', 'native_api_calls', *TOKEN_KEYS):
        values = [r[key] for r in unique.values()]
        historical['unique_original_' + key] = (sum(values) if all(v is not None for v in values) else None)
        logical = [r['historical'][key] for r in records]
        historical['logical_reused_' + key] = sum(logical) if all(v is not None for v in logical) else None
    complete = all(r['complete'] for r in records)
    return {'schema': SCHEMA, 'status': 'ok' if complete else 'incomplete',
            'plan_sha256': plan['plan_sha256'], 'protocol_plan_sha256': plan['protocol_plan_sha256'],
            'preflight_sha256': plan['preflight_sha256'], 'verification_performed': verify,
            'expected_episodes': len(ids), 'records': records, 'episodes': records,
            'unstarted_episodes': [r['episode_id'] for r in records if r['execution_status'] == 'not_started'],
            'total': _summary(records), 'historical': historical,
            'arms': {arm: _summary([r for r in records if r['arm'] == arm]) for arm in ARMS},
            'paired_vs_no_memory': {arm: _comparison(records, arm, 'NO_MEMORY') for arm in ARMS[1:]},
            'paired_vs_generic_reminder': {arm: _comparison(records, arm, 'GENERIC_REMINDER')
                                           for arm in ('DOC_STRATEGY', 'SOURCE_EXPERIENCE')},
            'source_vs_doc_framing': _comparison(records, 'SOURCE_EXPERIENCE', 'DOC_STRATEGY'),
            'scope': 'New provider continuation costs and independent aggregate scores from fixed '
                     'known development prefixes. Historical costs/reconstruction are separate; '
                     'API use does not establish correct ID-based decisions or memory benefit.'}
