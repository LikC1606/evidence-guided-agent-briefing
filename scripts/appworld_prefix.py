"""Freeze and replay a public, documentation-only native AppWorld prefix.

Historical responses are replay inputs, never new provider calls. A capsule
contains no source directory, future response, final database or scoring data.
"""
from __future__ import annotations

import ast
from copy import deepcopy
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

from scripts.operation_memory import fingerprint

SCHEMA = 'egab.appworld_prefix.v1'
ENVIRONMENT_ID = 'appworld-ace-9f3e921-data-0.1.0'
NATIVE_FILES = (
    'src/appworld/environment.py', 'src/appworld/requester.py',
    'src/appworld/evaluator.py', 'experiments/code/ace/__init__.py',
    'experiments/code/ace/base_agent.py', 'experiments/code/ace/base_react.py',
    'experiments/code/ace/lite_llm_generator.py', 'experiments/prompts/react.txt',
)
_IGNORED_ACTION_FIELDS = {'event_id', 'model_call_index', 'elapsed_seconds'}
_ACTION_FIELDS = {'kind', 'visibility', 'tool', 'arguments', 'observation',
                  'status', 'error_type', 'native_api_calls'}
_LIMIT_FIELDS = {'max_steps', 'max_model_calls', 'max_api_calls',
                 'max_api_calls_per_step', 'max_total_tokens', 'wall_seconds',
                 'execute_timeout_seconds'}
_CAPSULE_FIELDS = {'schema', 'task_id', 'seed', 'public_task', 'source_arm',
                   'source_plan_sha256', 'source_implementation', 'source_model',
                   'source_limits', 'steps', 'next_messages', 'consumed',
                   'namespace_names', 'prefix_sha256'}


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _hash(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _usage(response):
    usage = response.get('usage') if isinstance(response, dict) else None
    if not isinstance(usage, dict):
        raise ValueError('prefix response requires complete original provider usage')
    names = (('input_tokens', 'output_tokens', 'total_tokens') if 'input_tokens' in usage
             else ('prompt_tokens', 'completion_tokens', 'total_tokens'))
    values = [usage.get(key) for key in names]
    if (any(type(value) is not int or value < 0 for value in values)
            or values[2] != sum(values[:2]) or values[2] == 0):
        raise ValueError('prefix response usage is incomplete or inconsistent')
    return dict(zip(('input_tokens', 'output_tokens', 'total_tokens'), values))


def _response(response, responses_wire):
    usage = _usage(response)
    if not _text(response.get('model')):
        raise ValueError('prefix response must identify its actual model')
    if responses_wire:
        if response.get('status') != 'completed' or not isinstance(response.get('output'), list):
            raise ValueError('prefix requires a completed original Responses response')
        parts = []
        for item in response['output']:
            if not isinstance(item, dict):
                raise ValueError('invalid prefix Responses output item')
            if item.get('type') != 'message':
                continue
            if not isinstance(item.get('content'), list):
                raise ValueError('invalid prefix Responses message')
            for part in item['content']:
                if not isinstance(part, dict):
                    raise ValueError('invalid prefix Responses content')
                if part.get('type') == 'output_text':
                    if not isinstance(part.get('text'), str):
                        raise ValueError('invalid prefix Responses text')
                    parts.append(part['text'])
        content = ''.join(parts)
    else:
        choices = response.get('choices')
        if (not isinstance(choices, list) or not choices or not isinstance(choices[0], dict)
                or choices[0].get('finish_reason') != 'stop'):
            raise ValueError('prefix requires a complete original chat response')
        message = choices[0].get('message')
        content = message.get('content') if isinstance(message, dict) else None
    if not _text(content):
        raise ValueError('prefix response contains no native assistant text')
    return {'model': response['model'], 'choices': [{'message': {
        'role': 'assistant', 'content': content}}], 'usage': {
        'prompt_tokens': usage['input_tokens'], 'completion_tokens': usage['output_tokens'],
        'total_tokens': usage['total_tokens']}}


def _native_output(response, responses_wire):
    normalized = _response(response, responses_wire)
    content = normalized['choices'][0]['message']['content']
    matches = list(re.finditer(r'```python\n(.*?)```', content, flags=re.DOTALL))
    if len(matches) != 1 or '```python\n' in content[matches[0].end():]:
        raise ValueError('docs-only prefix requires one complete native Python code block')
    match = matches[0]
    return match.group(1).strip(), content[:match.end()]


def _messages(messages):
    if (not isinstance(messages, list) or not messages
            or any(not isinstance(message, dict) or set(message) != {'role', 'content'}
                   or message['role'] not in ('system', 'user', 'assistant')
                   or not isinstance(message['content'], str) for message in messages)
            or messages[-1]['role'] != 'user'):
        raise ValueError('prefix requests require native text messages ending in a user message')
    markers = ('HISTORICAL OPERATION EXPERIENCE (optional advice):',
               'OPERATION VERIFICATION REMINDER:')
    if any(marker in message['content'] for message in messages for marker in markers):
        raise ValueError('prefix cannot contain an earlier memory or reminder exposure')
    return messages


def _model(model):
    common = {'mode', 'name', 'temperature', 'max_output_tokens', 'timeout_seconds'}
    if not isinstance(model, dict) or model.get('mode') not in ('live', 'scripted'):
        raise ValueError('invalid source model identity')
    fields = common | ({'base_url', 'api_key_env', 'proxy_env'} if model['mode'] == 'live' else set())
    optional = {'wire_api', 'reasoning_effort'} if model['mode'] == 'live' else set()
    if (not fields.issubset(model) or set(model) - fields - optional or not _text(model['name'])
            or type(model['temperature']) not in (int, float)
            or not math.isfinite(model['temperature']) or not 0 <= model['temperature'] <= 2
            or any(type(model[key]) is not int or model[key] <= 0
                   for key in ('max_output_tokens', 'timeout_seconds'))):
        raise ValueError('invalid source model configuration')
    if model['mode'] == 'live':
        if model.get('wire_api', 'chat_completions') not in ('chat_completions', 'responses'):
            raise ValueError('invalid source wire API')
        if (model.get('wire_api') == 'responses'
                and model.get('reasoning_effort') not in ('low', 'medium', 'high')):
            raise ValueError('source Responses configuration needs explicit reasoning effort')
        if not isinstance(model['base_url'], str):
            raise ValueError('invalid source base URL')
        url = urlsplit(model['base_url'])
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username
                or url.password or url.query or url.fragment):
            raise ValueError('source base URL must contain no credentials, query or fragment')
        for key in ('api_key_env', 'proxy_env'):
            if key == 'proxy_env' and model[key] is None:
                continue
            if not isinstance(model[key], str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*', model[key]):
                raise ValueError('source credentials must be environment variable names')


def _input_bound(messages):
    return 1024 + sum(len(message['content'].encode('utf-8')) + 256 for message in messages)


def _request(request, model, limits, tokens):
    if not isinstance(request, dict):
        raise ValueError('invalid source request')
    responses_wire = model.get('wire_api') == 'responses'
    messages = _messages(request.get('input' if responses_wire else 'messages'))
    allowance = _input_bound(messages)
    output = min(model['max_output_tokens'], limits['max_total_tokens'] - tokens - allowance)
    expected = {'model': model['name'], 'messages': messages,
                'temperature': model['temperature'], 'max_tokens': output}
    if responses_wire:
        expected = {'model': model['name'], 'input': messages,
                    'reasoning': {'effort': model['reasoning_effort']},
                    'max_output_tokens': output, 'stream': True, 'store': False}
    if output <= 0 or request != expected:
        raise ValueError('prefix request differs from the frozen model or remaining budget')
    return messages, allowance, output


def _safe_name(name):
    return (isinstance(name, str) and name.isidentifier() and not name.startswith('_')
            and name not in {'apis', 'requester', 'print', 'True', 'False', 'None'})


def _docs_code(code, namespace):
    """Statically unroll a tiny read-only grammar; never evaluate source code."""
    if not _text(code):
        raise ValueError('prefix action needs documentation code')
    try:
        tree = ast.parse(code)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError('invalid docs-only prefix code') from exc
    calls, names, expanded = [], set(), 0

    def value(node):
        if isinstance(node, ast.Name):
            if node.id not in namespace:
                raise ValueError('docs-only prefix references an unknown variable')
            return deepcopy(namespace[node.id])
        try:
            result = ast.literal_eval(node)
            json.dumps(result, allow_nan=False)
        except (ValueError, TypeError, SyntaxError, RecursionError) as exc:
            raise ValueError('docs-only prefix values must be static JSON literals') from exc
        return result

    def bind(target, assigned):
        if isinstance(target, ast.Name) and _safe_name(target.id):
            namespace[target.id] = deepcopy(assigned)
            names.add(target.id)
        elif (isinstance(target, (ast.Tuple, ast.List))
              and isinstance(assigned, (tuple, list)) and len(target.elts) == len(assigned)):
            for child, item in zip(target.elts, assigned):
                bind(child, item)
        else:
            raise ValueError('docs-only prefix has an unsafe assignment target')

    def block(statements):
        nonlocal expanded
        for statement in statements:
            expanded += 1
            if expanded > 20000:
                raise ValueError('docs-only prefix static expansion exceeds its limit')
            if isinstance(statement, ast.For) and not statement.orelse:
                items = value(statement.iter)
                if not isinstance(items, (list, tuple)) or not items or len(items) > 200:
                    raise ValueError('docs-only prefix loops need bounded nonempty literal sequences')
                for item in items:
                    bind(statement.target, item)
                    block(statement.body)
                continue
            if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
                bind(statement.targets[0], value(statement.value))
                continue
            if not (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call)):
                raise ValueError('prefix permits only literal bindings, loops and printed API docs')
            printed = statement.value
            if (not isinstance(printed.func, ast.Name) or printed.func.id != 'print'
                    or len(printed.args) != 1 or printed.keywords
                    or not isinstance(printed.args[0], ast.Call)):
                raise ValueError('prefix documentation calls must be directly printed')
            call = printed.args[0]
            function = call.func
            if (not isinstance(function, ast.Attribute)
                    or function.attr not in ('show_api_doc', 'show_api_descriptions')
                    or not isinstance(function.value, ast.Attribute)
                    or function.value.attr != 'api_docs'
                    or not isinstance(function.value.value, ast.Name)
                    or function.value.value.id != 'apis' or call.args):
                raise ValueError('prefix permits only public documentation API calls')
            required = {'app_name', 'api_name'} if function.attr == 'show_api_doc' else {'app_name'}
            if (any(keyword.arg is None for keyword in call.keywords)
                    or len(call.keywords) != len(required)
                    or {keyword.arg for keyword in call.keywords} != required):
                raise ValueError('invalid documentation API arguments in prefix')
            arguments = {keyword.arg: value(keyword.value) for keyword in call.keywords}
            if any(not isinstance(item, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', item)
                   for item in arguments.values()):
                raise ValueError('prefix documentation names must be literal API identifiers')
            route = 'api_doc' if function.attr == 'show_api_doc' else 'api_descriptions'
            calls.append({'method': 'get', 'url': '/api_docs/' + route, 'data': arguments})

    block(tree.body)
    if not calls:
        raise ValueError('each prefix step must actually request public API documentation')
    return calls, names


def _implementation(implementation):
    expected = {'adapter_sha256', 'adapter_snapshot', 'adapter_dependencies',
                'native_files', 'environment_id'}
    if (not isinstance(implementation, dict) or set(implementation) != expected
            or implementation['adapter_snapshot'] != 'adapter.py'
            or not _hash(implementation['adapter_sha256'])
            or implementation['environment_id'] != ENVIRONMENT_ID):
        raise ValueError('invalid source implementation identity')
    native = implementation['native_files']
    if (not isinstance(native, dict) or set(native) != set(NATIVE_FILES)
            or any(not _hash(item) for item in native.values())):
        raise ValueError('source native implementation manifest is incomplete')
    dependencies = implementation['adapter_dependencies']
    if (not isinstance(dependencies, dict) or any(
            not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts
            or not _hash(item) for name, item in dependencies.items())):
        raise ValueError('invalid source adapter dependency identity')


def validate_prefix(capsule):
    """Recompute the self-contained prefix contract without opening an AppWorld."""
    if (not isinstance(capsule, dict) or set(capsule) != _CAPSULE_FIELDS
            or capsule.get('schema') != SCHEMA or not _hash(capsule.get('prefix_sha256'))
            or capsule['prefix_sha256'] != fingerprint(
                {key: item for key, item in capsule.items() if key != 'prefix_sha256'})):
        raise ValueError('invalid prefix schema or fingerprint')
    task_id = capsule['task_id']
    if (not isinstance(task_id, str) or not re.fullmatch(r'[a-z0-9]+_[123]', task_id)
            or type(capsule['seed']) is not int or capsule['source_arm'] != 'NO_MEMORY'
            or not _hash(capsule['source_plan_sha256'])):
        raise ValueError('prefix requires a pinned no-memory train source')
    public = capsule['public_task']
    if (not isinstance(public, dict) or set(public) != {
            'task_id', 'task_group_id', 'dataset', 'instruction', 'supervisor'}
            or public['task_id'] != task_id or public['task_group_id'] != task_id.rsplit('_', 1)[0]
            or public['dataset'] != 'train' or not _text(public['instruction'])
            or not isinstance(public['supervisor'], dict)
            or not public['supervisor'] or any(not _text(value) for value in public['supervisor'].values())):
        raise ValueError('prefix public task identity is incomplete')
    _implementation(capsule['source_implementation'])
    model, limits = capsule['source_model'], capsule['source_limits']
    _model(model)
    if (not isinstance(limits, dict) or set(limits) != _LIMIT_FIELDS
            or any(type(value) is not int or value <= 0 for value in limits.values())):
        raise ValueError('prefix source limits must be explicit positive integers')
    steps = capsule['steps']
    if (not isinstance(steps, list) or not steps
            or len(steps) >= min(limits['max_steps'], limits['max_model_calls'])):
        raise ValueError('prefix needs completed steps and remaining model/action budget')
    usage = {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}
    namespace, names, expected_messages, api_count = {}, set(), None, 0
    for step in steps:
        if not isinstance(step, dict) or set(step) != {
                'request', 'raw_response', 'action', 'timing', 'action_seconds'}:
            raise ValueError('prefix step fields are incomplete or ambiguous')
        messages, allowance, output_limit = _request(step['request'], model, limits, usage['total_tokens'])
        if expected_messages is not None and messages != expected_messages:
            raise ValueError('prefix messages do not follow the original native history')
        raw_usage = _usage(step['raw_response'])
        if raw_usage['input_tokens'] > allowance or raw_usage['output_tokens'] > output_limit:
            raise ValueError('historical prefix response exceeded its reserved allowance')
        code, fixed_content = _native_output(step['raw_response'], model.get('wire_api') == 'responses')
        action = step['action']
        if (not isinstance(action, dict) or set(action) != _ACTION_FIELDS
                or action['kind'] != 'tool_result' or action['visibility'] != 'host_visible'
                or action['tool'] != 'execute' or action['arguments'] != {'code': code}
                or action['status'] != 'completed' or action['error_type'] is not None
                or not isinstance(action['observation'], str)
                or not action['observation'].strip()
                or action['observation'].startswith('Execution failed.')):
            raise ValueError('prefix requires one complete successful native execute per response')
        calls, assigned = _docs_code(code, namespace)
        if action['native_api_calls'] != calls or len(calls) > limits['max_api_calls_per_step']:
            raise ValueError('prefix atomic API dispatches differ from its docs-only code')
        names.update(assigned)
        api_count += len(calls)
        timing = step['timing']
        if (not isinstance(timing, dict) or set(timing) != {'seconds', 'clock'}
                or timing['clock'] != 'clock_gettime(CLOCK_MONOTONIC)'
                or not _number(timing['seconds']) or not _number(step['action_seconds'])):
            raise ValueError('prefix historical timing components are missing')
        for key in usage:
            usage[key] += raw_usage[key]
        expected_messages = deepcopy(messages) + [
            {'role': 'assistant', 'content': fixed_content + '\n\n'},
            {'role': 'user', 'content': 'Output:\n```\n' + action['observation'] + '```\n\n'}]
    if api_count >= limits['max_api_calls'] or usage['total_tokens'] >= limits['max_total_tokens']:
        raise ValueError('prefix must leave API and token budget for continuation')
    if _messages(capsule['next_messages']) != expected_messages:
        raise ValueError('prefix boundary messages differ from its complete native history')
    if limits['max_total_tokens'] - usage['total_tokens'] - _input_bound(capsule['next_messages']) <= 0:
        raise ValueError('prefix boundary must leave enough input and output token allowance')
    consumed = {'model_calls': len(steps), 'steps': len(steps), 'native_api_calls': api_count, 'usage': usage}
    if fingerprint(capsule['consumed']) != fingerprint(consumed) or capsule['namespace_names'] != sorted(names):
        raise ValueError('prefix consumed budgets or namespace names do not recompute')


def create_prefix(directory, before_call):
    """Read only completed public prefix materials and the pending input request."""
    if type(before_call) is not int or before_call < 2:
        raise ValueError('before_call must leave at least one completed prefix call')
    directory, count = Path(directory), before_call - 1
    config = _read(directory / 'config.json')
    public = _read(directory / 'public-task.json')
    memory = config.get('memory') if isinstance(config, dict) else None
    if (config.get('schema') != 'egab.appworld_episode_config.v1'
            or not isinstance(memory, dict) or memory.get('arm') != 'NO_MEMORY'
            or not isinstance(memory.get('task'), dict)
            or any(memory['task'].get(key) != public.get(key)
                   for key in ('task_id', 'task_group_id', 'instruction'))):
        raise ValueError('prefix source must be the original no-memory public task')
    actions = []
    with (directory / 'actions.jsonl').open(encoding='utf-8') as stream:
        for index in range(count):
            line = stream.readline()
            if not line:
                raise ValueError('prefix source is missing a completed execute')
            action = json.loads(line)
            if (not isinstance(action, dict)
                    or set(action) != _ACTION_FIELDS | _IGNORED_ACTION_FIELDS
                    or action.get('model_call_index') != index + 1
                    or action.get('event_id') != f'execute-{index + 1:03d}'):
                raise ValueError('prefix source must have one ordered native execute per call')
            actions.append(action)
    steps, namespace, names = [], {}, set()
    for index, action in enumerate(actions, 1):
        folder = directory / 'calls' / f'{index:03d}'
        steps.append({'request': _read(folder / 'request.json'),
                      'raw_response': _read(folder / 'response.json'),
                      'action': {key: deepcopy(value) for key, value in action.items()
                                 if key not in _IGNORED_ACTION_FIELDS},
                      'timing': _read(folder / 'timing.json'),
                      'action_seconds': action['elapsed_seconds']})
        _, assigned = _docs_code(action['arguments']['code'], namespace)
        names.update(assigned)
    model = {key: deepcopy(value) for key, value in config['model'].items() if key != 'responses'}
    next_request = _read(directory / 'calls' / f'{before_call:03d}' / 'request.json')
    uses = [_usage(step['raw_response']) for step in steps]
    usage = {key: sum(item[key] for item in uses) for key in uses[0]}
    _request(next_request, model, config['limits'], usage['total_tokens'])
    capsule = {'schema': SCHEMA, 'task_id': config['task_id'], 'seed': config['seed'],
               'public_task': public, 'source_arm': 'NO_MEMORY',
               'source_plan_sha256': memory.get('plan_sha256'),
               'source_implementation': _read(directory / 'implementation.json'),
               'source_model': model, 'source_limits': deepcopy(config['limits']), 'steps': steps,
               'next_messages': deepcopy(next_request.get('messages', next_request.get('input'))),
               'consumed': {'model_calls': count, 'steps': count,
                            'native_api_calls': sum(len(action['native_api_calls']) for action in actions),
                            'usage': usage}, 'namespace_names': sorted(names)}
    capsule['prefix_sha256'] = fingerprint(capsule)
    validate_prefix(capsule)
    return capsule


class PrefixReplay:
    """Replay frozen responses through the native actor and verify real executes."""

    def __init__(self, capsule, out):
        validate_prefix(capsule)
        self.capsule, self.out = deepcopy(capsule), Path(out)
        self.index, self.action_index = 0, 0

    @property
    def needs_replay(self):
        return self.index < len(self.capsule['steps'])

    def replay(self, messages):
        if not self.needs_replay or self.action_index != self.index:
            raise ValueError('prefix replay requires one verified action after each response')
        step = self.capsule['steps'][self.index]
        expected = step['request'].get('messages', step['request'].get('input'))
        if messages != expected:
            raise ValueError('replayed native messages differ from the frozen prefix request')
        folder = self.out / 'replay' / 'calls' / f'{self.index + 1:03d}'
        folder.mkdir(parents=True, exist_ok=False)
        _write(folder / 'request.json', step['request'])
        _write(folder / 'response.json', step['raw_response'])
        _write(folder / 'provenance.json', {
            'schema': 'egab.appworld_prefix_replay.v1', 'source': 'historical_replay',
            'prefix_sha256': self.capsule['prefix_sha256'], 'source_call_index': self.index + 1,
            'provider_call': False, 'usage_is_historical': True})
        response = _response(step['raw_response'], self.capsule['source_model'].get('wire_api') == 'responses')
        self.index += 1
        return response

    def check_action(self, event):
        if self.action_index >= self.index:
            raise ValueError('prefix action requires its preceding replayed response')
        if (not isinstance(event, dict)
                or {key: value for key, value in event.items() if key not in _IGNORED_ACTION_FIELDS}
                != self.capsule['steps'][self.action_index]['action']):
            raise ValueError('actual native execute differs from the frozen docs-only prefix')
        self.action_index += 1

    def check_boundary(self, messages):
        count = len(self.capsule['steps'])
        if (self.index != count or self.action_index != count
                or messages != self.capsule['next_messages']):
            raise ValueError('prefix boundary requires every replayed call, action and exact native messages')
