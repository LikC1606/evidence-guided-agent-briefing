"""One native AppWorld episode with bounded transport and separate final grading.

AppWorld and its experiment package remain external, optional dependencies. The
actor uses the upstream ReAct prompt, parser, history trimming and solve_task loop.
This integration is a trusted local adapter, not an operating-system sandbox.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import re
import random
import signal
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

if __package__ in (None, ''):
    archived_code = Path(__file__).resolve().parent / 'code'
    sys.path.insert(0, str(archived_code if archived_code.is_dir()
                           else Path(__file__).resolve().parents[1]))

SCHEMA = 'egab.appworld_episode_config.v1'
ENVIRONMENT_ID = 'appworld-ace-9f3e921-data-0.1.0'
MEMORY_MODULES = ('appworld_memory', 'operation_memory', 'fire_memory_conditions')
NATIVE_FILES = (
    'src/appworld/environment.py', 'src/appworld/requester.py',
    'src/appworld/evaluator.py', 'experiments/code/ace/__init__.py',
    'experiments/code/ace/base_agent.py', 'experiments/code/ace/base_react.py',
    'experiments/code/ace/lite_llm_generator.py', 'experiments/prompts/react.txt',
)


class BudgetExhausted(Exception):
    pass


class ProviderFailure(Exception):
    pass


class UsageUnavailable(Exception):
    pass


class PrefixReady(Exception):
    pass


def helper_modules(config):
    names = list(MEMORY_MODULES) if 'memory' in config else []
    if 'procedure' in config:
        names.append('appworld_procedure')
    if 'prefix' in config:
        names.extend(name for name in ('appworld_prefix', 'operation_memory',
                                        'fire_memory_conditions') if name not in names)
    return names


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.write('\n')


def append(path, value):
    with Path(path).open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_implementation(config, out):
    """Check the executable archive before opening an actor or scorer world."""
    out = Path(out).resolve()
    implementation = read(out / 'implementation.json')
    if implementation['adapter_sha256'] != digest(__file__):
        raise ValueError('episode adapter snapshot changed')
    if set(implementation['native_files']) != set(NATIVE_FILES):
        raise ValueError('native implementation manifest is incomplete')
    for name, expected in implementation['native_files'].items():
        if digest(Path(config['environment']['source']) / name) != expected:
            raise ValueError('native implementation changed: ' + name)
    for name, expected in implementation.get('adapter_dependencies', {}).items():
        path = (out / name).resolve()
        if not path.is_relative_to(out) or digest(path) != expected:
            raise ValueError('adapter dependency snapshot changed')
    if helper_modules(config):
        import importlib
        for name in helper_modules(config):
            relative = 'code/scripts/' + name + '.py'
            module = importlib.import_module('scripts.' + name)
            if (relative not in implementation.get('adapter_dependencies', {})
                    or Path(module.__file__).resolve() != out / relative):
                raise ValueError('helper was not loaded from the episode archive')


def clock():
    # freezegun changes monotonic/perf_counter while a world is open.
    return time.clock_gettime(time.CLOCK_MONOTONIC)


def validate(config):
    required = {'schema', 'task_id', 'experiment_name', 'environment', 'model', 'limits', 'seed'}
    if (not isinstance(config, dict) or not required.issubset(config)
            or set(config) - required - {'memory', 'prefix', 'procedure'}
            or config['schema'] != SCHEMA
            or not re.fullmatch(r'[a-z0-9]+_[123]', config['task_id'])
            or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,110}', config['experiment_name'])
            or type(config['seed']) is not int):
        raise ValueError('invalid episode config or identifiers')
    environment = config['environment']
    if (not isinstance(environment, dict) or set(environment) != {'source', 'root', 'cache', 'python'}
            or any(not isinstance(p, str) or not Path(p).is_absolute() for p in environment.values())):
        raise ValueError('environment needs absolute source/root/cache/python paths')
    limits = config['limits']
    fields = {'max_steps', 'max_model_calls', 'max_api_calls', 'max_api_calls_per_step',
              'max_total_tokens', 'wall_seconds', 'execute_timeout_seconds'}
    if (not isinstance(limits, dict) or set(limits) != fields
            or any(type(v) is not int or v <= 0 for v in limits.values())):
        raise ValueError('all seven episode limits must be explicit positive integers')
    model = config['model']
    common = {'mode', 'name', 'temperature', 'max_output_tokens', 'timeout_seconds'}
    mode = model.get('mode') if isinstance(model, dict) else None
    fields = common | ({'base_url', 'api_key_env', 'proxy_env'} if mode == 'live' else {'responses'})
    optional = {'wire_api', 'reasoning_effort', 'accepted_response_models'} if mode == 'live' else set()
    if (mode not in ('live', 'scripted') or not fields.issubset(model)
            or set(model) - fields - optional
            or not isinstance(model['name'], str) or not model['name'].strip()
            or type(model['max_output_tokens']) is not int or model['max_output_tokens'] <= 0
            or type(model['timeout_seconds']) is not int or model['timeout_seconds'] <= 0
            or type(model['temperature']) not in (int, float)
            or not math.isfinite(model['temperature']) or not 0 <= model['temperature'] <= 2):
        raise ValueError('invalid model config')
    if mode == 'scripted':
        if (not isinstance(model['responses'], list) or not model['responses']
                or any(not isinstance(v, str) for v in model['responses'])):
            raise ValueError('scripted mode needs explicit response strings')
    else:
        if 'accepted_response_models' in model and (
                not isinstance(model['accepted_response_models'], list)
                or not model['accepted_response_models']
                or any(not isinstance(name, str) or not name.strip()
                       for name in model['accepted_response_models'])):
            raise ValueError('accepted_response_models must be a nonempty list of model identities')
        if model.get('wire_api', 'chat_completions') not in ('chat_completions', 'responses'):
            raise ValueError('unsupported model wire_api')
        if (model.get('wire_api') == 'responses'
                and model.get('reasoning_effort') not in ('low', 'medium', 'high')):
            raise ValueError('Responses requires an explicit reasoning_effort')
        url = urlsplit(model['base_url'])
        if (url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password
                or url.query or url.fragment):
            raise ValueError('base_url must contain no credentials, query or fragment')
        if (not re.fullmatch(r'[A-Z][A-Z0-9_]*', model['api_key_env'])
                or (model['proxy_env'] is not None
                    and not re.fullmatch(r'[A-Z][A-Z0-9_]*', model['proxy_env']))):
            raise ValueError('use environment variable names for credentials and proxy')
    if 'memory' in config:
        from scripts.appworld_memory import validate_memory
        validate_memory(config['memory'], config['task_id'], ENVIRONMENT_ID)
    if 'procedure' in config:
        from scripts.appworld_procedure import validate_procedure
        if 'memory' in config or 'prefix' in config:
            raise ValueError('full-task procedure cannot be combined with old memory or prefix replay')
        validate_procedure(config['procedure'], config['task_id'])
    if 'prefix' in config:
        from scripts.appworld_prefix import validate_prefix
        prefix = config['prefix']
        if (not isinstance(prefix, dict) or set(prefix) != {
                'capsule', 'replay_wall_seconds', 'expected_state_sha256', 'probe_only'}
                or type(prefix['replay_wall_seconds']) is not int
                or prefix['replay_wall_seconds'] <= 0 or 'memory' not in config
                or type(prefix['probe_only']) is not bool
                or (prefix['expected_state_sha256'] is None and not prefix['probe_only'])
                or (prefix['expected_state_sha256'] is not None and (not isinstance(
                    prefix['expected_state_sha256'], str) or not re.fullmatch(
                        r'[0-9a-f]{64}', prefix['expected_state_sha256'])))):
            raise ValueError('prefix replay requires a capsule, replay deadline and memory gate')
        capsule = prefix['capsule']
        validate_prefix(capsule)
        consumed = capsule['consumed']
        if (capsule['task_id'] != config['task_id'] or capsule['seed'] != config['seed']
                or capsule['source_model'] != {k: v for k, v in model.items() if k != 'responses'}
                or any(consumed[key] >= limits[limit] for key, limit in (
                    ('steps', 'max_steps'), ('model_calls', 'max_model_calls'),
                    ('native_api_calls', 'max_api_calls')))
                or consumed['usage']['total_tokens'] >= limits['max_total_tokens']):
            raise ValueError('prefix identity, model or remaining budget differs from the episode')


def usage_from_response(response):
    usage = response.get('usage')
    if not isinstance(usage, dict):
        raise UsageUnavailable('provider usage is missing')
    names = (('input_tokens', 'output_tokens', 'total_tokens') if 'input_tokens' in usage
             else ('prompt_tokens', 'completion_tokens', 'total_tokens'))
    values = [usage.get(k) for k in names]
    if any(type(v) is not int or v < 0 for v in values) or values[2] != sum(values[:2]):
        raise UsageUnavailable('provider usage is missing or inconsistent')
    return dict(zip(('input_tokens', 'output_tokens', 'total_tokens'), values))


def input_bound(messages):
    """Conservative UTF-8 byte allowance, not a model tokenizer measurement.

    Reserve 256 additional tokens per message plus 1024 for framing. The
    provider-reported usage is checked against this allowance before execution.
    """
    return 1024 + sum(len(m['content'].encode('utf-8')) + 256 for m in messages)


class RecordedTransport:
    """Exactly one HTTP attempt per generate; raw usage is never inferred as zero."""

    def __init__(self, config, out, started, client=None):
        self.config, self.out, self.started = config, Path(out), started
        self.calls, self.tokens, self.usages = 0, 0, []
        self.token_allowance_exceeded = False
        self.response_models = set()
        self.before_request = None
        self.memory = None
        self.remaining_actions = None
        self.prefix = None
        self.prefix_boundary = None
        self.prefix_verified = False
        self.client = client
        self.responses_client = None
        if (config['model']['mode'] == 'live' and client is None
                and not config.get('prefix', {}).get('probe_only')):
            import httpx
            model = config['model']
            credential = os.environ.get(model['api_key_env'])
            if not credential:
                raise ValueError('configured credential environment variable is empty')
            proxy = os.environ.get(model['proxy_env']) if model['proxy_env'] else None
            if model['proxy_env'] and not proxy:
                raise ValueError('configured proxy environment variable is empty')
            self.client = httpx.Client(
                proxy=proxy, trust_env=False, timeout=model['timeout_seconds'],
                headers={'Authorization': 'Bearer ' + credential})
            if model.get('wire_api') == 'responses':
                from openai import OpenAI
                self.responses_client = OpenAI(api_key=credential, base_url=model['base_url'],
                                                max_retries=0, http_client=self.client)

    def __call__(self, *, messages, **native_arguments):
        limits, model = self.config['limits'], self.config['model']
        if self.before_request is not None:
            self.before_request()
        if self.prefix is not None:
            if self.prefix.needs_replay:
                return self.prefix.replay(messages)
            if not self.prefix_verified:
                self.prefix.check_boundary(messages)
                self.prefix_boundary(messages)
                self.prefix_verified = True
                self.started = clock()
        consumed = self.config.get('prefix', {}).get('capsule', {}).get('consumed', {})
        if (self.calls + consumed.get('model_calls', 0) >= limits['max_model_calls']
                or clock() - self.started >= limits['wall_seconds']):
            raise BudgetExhausted('model call or wall limit reached')
        prepared = None
        if self.memory is not None:
            prepared = self.memory.prepare(messages, remaining_actions=self.remaining_actions())
            messages = prepared['messages']
        allowance = input_bound(messages)
        token_debit = consumed.get('usage', {}).get('total_tokens', 0)
        remaining = limits['max_total_tokens'] - token_debit - self.tokens - allowance
        output_limit = min(model['max_output_tokens'], remaining)
        if output_limit <= 0:
            raise BudgetExhausted('insufficient remaining token allowance')
        request = {'model': model['name'], 'messages': deepcopy(messages),
                   'temperature': model['temperature'], 'max_tokens': output_limit}
        responses_wire = model.get('wire_api') == 'responses'
        if responses_wire:
            request = {'model': model['name'], 'input': deepcopy(messages),
                       'reasoning': {'effort': model['reasoning_effort']},
                       'max_output_tokens': output_limit, 'stream': True, 'store': False}
        # Keep actual requests explicit. The upstream backend ignores model seed;
        # here seed controls the environment only, and no provider seed is claimed.
        self.calls += 1
        folder = self.out / 'calls' / f'{self.calls:03d}'
        folder.mkdir(parents=True)
        write(folder / 'request.json', request)
        began = clock()
        try:
            if self.before_request is not None:
                self.before_request()
            if self.memory is not None:
                self.memory.submit(prepared, model_call_index=self.calls, request=request)
            if model['mode'] == 'scripted':
                index = self.calls - 1
                if index >= len(model['responses']):
                    raise ProviderFailure('scripted responses exhausted')
                content = model['responses'][index]
                response = {'model': model['name'], 'choices': [{
                    'message': {'role': 'assistant', 'content': content}, 'finish_reason': 'stop'}],
                    'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2}}
            else:
                timeout = min(model['timeout_seconds'],
                              limits['wall_seconds'] - (clock() - self.started))
                if responses_wire:
                    response = self.stream_response(request, folder, max(0.001, timeout))
                else:
                    result = self.client.post(model['base_url'].rstrip('/') + '/chat/completions',
                                              json=request, timeout=max(0.001, timeout))
                    if result.status_code != 200:
                        write(folder / 'http-error.json', {'status_code': result.status_code})
                        raise ProviderFailure('HTTP status ' + str(result.status_code))
                    response = result.json()
            write(folder / 'response.json', response)
            if isinstance(response.get('model'), str):
                self.response_models.add(response['model'])
            usage = usage_from_response(response)
            self.usages.append(usage)
            self.tokens += usage['total_tokens']
            if ('accepted_response_models' in model
                    and response.get('model') not in model['accepted_response_models']):
                raise ProviderFailure('returned model identity is outside the configured allowlist')
            if (usage['input_tokens'] > allowance or usage['output_tokens'] > output_limit
                    or self.tokens + token_debit > limits['max_total_tokens']):
                self.token_allowance_exceeded = True
                raise BudgetExhausted('provider usage exceeded the reserved allowance')
            if responses_wire:
                if response.get('status') != 'completed':
                    raise ProviderFailure('Responses stream did not complete')
                content = ''.join(part.get('text', '') for item in response.get('output', [])
                                  if item.get('type') == 'message'
                                  for part in item.get('content', []) if part.get('type') == 'output_text')
                response = {'model': response.get('model'), 'choices': [{'message': {
                    'role': 'assistant', 'content': content}}], 'usage': {
                    'prompt_tokens': usage['input_tokens'], 'completion_tokens': usage['output_tokens'],
                    'total_tokens': usage['total_tokens']}}
            choices = response.get('choices')
            if (not isinstance(choices, list) or not choices
                    or not isinstance(choices[0].get('message', {}).get('content'), str)
                    or not choices[0]['message']['content'].strip()):
                raise ProviderFailure('provider returned no assistant text')
            if clock() - self.started >= limits['wall_seconds']:
                raise BudgetExhausted('wall limit reached after provider response')
            return response
        except (BudgetExhausted, ProviderFailure, UsageUnavailable) as exc:
            write(folder / 'error.json', {'error_type': type(exc).__name__})
            raise
        except Exception as exc:
            write(folder / 'error.json', {'error_type': type(exc).__name__})
            # Do not expose SDK headers, authentication or response bodies in errors.
            raise ProviderFailure(type(exc).__name__) from None
        finally:
            write(folder / 'timing.json', {'seconds': clock() - began,
                                          'clock': 'clock_gettime(CLOCK_MONOTONIC)'})

    def close(self):
        if self.responses_client is not None:
            self.responses_client.close()
        elif self.client is not None:
            self.client.close()

    def stream_response(self, request, folder, timeout):
        terminal = None
        size = 0
        with self.responses_client.responses.create(**request, timeout=timeout) as stream:
            for event in stream:
                value = event.model_dump(mode='json')
                size += len(json.dumps(value).encode('utf-8'))
                if size > 4_000_000:
                    raise ProviderFailure('Responses event log size limit reached')
                append(folder / 'events.jsonl', value)
                if clock() - self.started >= self.config['limits']['wall_seconds']:
                    raise BudgetExhausted('wall limit reached during Responses stream')
                if value['type'] in ('response.completed', 'response.incomplete', 'response.failed'):
                    terminal = value['response']
                    break
        if terminal is None:
            raise ProviderFailure('Responses stream ended without a terminal event')
        return terminal


def actor(config, out):
    """Use the native actor in its own process, without importing the evaluator."""
    validate(config)
    out = Path(out)
    if read(out / 'config.json') != config or (out / 'actor.json').exists():
        raise ValueError('actor requires a fresh parent-reserved output')
    write(out / 'actor-claim.json', {'pid': os.getpid()})
    verify_implementation(config, out)
    environment, limits = config['environment'], config['limits']
    os.environ.update(APPWORLD_ROOT=environment['root'], APPWORLD_CACHE=environment['cache'],
                      LITELLM_LOCAL_MODEL_COST_MAP='True', HF_HUB_OFFLINE='1')
    from appworld import load_task_ids
    import appworld
    from appworld_experiments.code.ace import BaseAgent
    from appworld_experiments.code.ace import base_agent, base_react, lite_llm_generator
    if not Path(appworld.__file__).resolve().is_relative_to(Path(environment['source']).resolve()):
        raise ValueError('installed AppWorld does not match the configured source')
    for module in (base_agent, base_react, lite_llm_generator):
        if not Path(module.__file__).resolve().is_relative_to(
                (Path(environment['source']) / 'experiments').resolve()):
            raise ValueError('installed native agent does not match the configured source')
    if config['task_id'] not in load_task_ids('train'):
        raise ValueError('this development adapter only accepts train tasks')
    if native_task_path(config).exists():
        raise FileExistsError('native task output exists; refusing destructive initialization')
    started = clock()
    transport = RecordedTransport(config, out, started)
    if 'prefix' in config:
        from scripts.appworld_prefix import PrefixReplay
        transport.prefix = PrefixReplay(config['prefix']['capsule'], out)
    # Constructor uses only litellm signature inspection. The network boundary is
    # replaced before generate. This avoids upstream hard-coded SDK credentials.
    agent = BaseAgent.from_dict({
        'type': 'base_react',
        'generator_model_config': {'name': config['model']['name'], 'completion_method': 'litellm',
            'max_retries': 1, 'use_cache': False, 'max_tokens': config['model']['max_output_tokens']},
        'generator_prompt_file_path': str(Path(environment['source']) / 'experiments/prompts/react.txt'),
        'appworld_config': {'load_ground_truth': False, 'random_seed': config['seed'],
            'max_interactions': limits['max_steps'],
            'max_api_calls_per_interaction': limits['max_api_calls_per_step'],
            'timeout_seconds': limits['execute_timeout_seconds']},
        'logger_config': {'verbose': False, 'color': False}, 'log_lm_calls': True,
        'max_steps': limits['max_steps'], 'max_cost_overall': 1e12, 'max_cost_per_task': 1e12})
    agent.language_model.chat_completion = transport
    # Gateway alias prices are unknown. Native-loop bookkeeping must remain
    # numeric, but the external accounting reports dollars as unknown, never $0.
    agent.language_model.completion_cost = lambda *args, **kwargs: 0.0
    agent.logger.initialize(experiment_name=config['experiment_name'], num_tasks=1,
                            num_processes=1, process_index=0)
    original_initialize = agent.initialize
    events, api_calls = [], []
    state = {'world_closed': False, 'supervisor_marked_complete': None,
             'native_interactions': 0, 'native_api_calls': 0, 'parent_deadline_exceeded': False}
    prefix_boundary = None

    def budget_clock():
        if transport.prefix is not None and not transport.prefix_verified:
            return started, config['prefix']['replay_wall_seconds']
        return transport.started, limits['wall_seconds']

    def check_deadline():
        began, seconds = budget_clock()
        if state['parent_deadline_exceeded'] or clock() - began >= seconds:
            raise BudgetExhausted('actor wall deadline reached')

    def initialize(world):
        nonlocal prefix_boundary
        assert world.task.ground_truth is None
        public_task = {'task_id': world.task_id,
              'task_group_id': world.task_id.rsplit('_', 1)[0], 'dataset': 'train',
              'instruction': world.task.instruction, 'supervisor': dict(world.task.supervisor)}
        write(out / 'public-task.json', public_task)
        if transport.prefix is not None and public_task != config['prefix']['capsule']['public_task']:
            raise ValueError('replay public task differs from the frozen prefix')
        original_execute, original_close = world.execute, world.close
        inside_execute = False
        step_api_start = 0
        pending_memory_events = []

        def memory_sink(event):
            # Native SafetyGuard makes file handles read-only inside a cell.
            if inside_execute:
                pending_memory_events.append(event)
            else:
                append(out / 'memory-events.jsonl', event)

        if 'memory' in config:
            from scripts.appworld_memory import AppWorldMemory
            transport.memory = AppWorldMemory(
                config['memory'], task_id=config['task_id'], environment_id=ENVIRONMENT_ID,
                instruction=world.task.instruction,
                sink=memory_sink)
            transport.remaining_actions = lambda: max(0, limits['max_steps'] - len(events))
        elif 'procedure' in config:
            from scripts.appworld_procedure import AppWorldProcedure
            transport.memory = AppWorldProcedure(config['procedure'], task_id=config['task_id'],
                                                 instruction=world.task.instruction, sink=memory_sink)
            transport.remaining_actions = lambda: max(0, limits['max_steps'] - len(events))

        def dispatch_wrapper(method_name, original):
            def dispatch(url, *args, **kwargs):
                if inside_execute:
                    check_deadline()
                    if (len(api_calls) >= limits['max_api_calls']
                            or len(api_calls) - step_api_start >= limits['max_api_calls_per_step']):
                        raise BudgetExhausted('atomic API allowance exhausted')
                    data = kwargs.get('data', args[0] if args else None)
                    api_calls.append({'method': method_name, 'url': url,
                                      'data': deepcopy(data or {})})
                return original(url, *args, **kwargs)
            return dispatch

        # Count at the dispatch boundary, including actor track=False calls and
        # tracker resets. Host completion polling runs outside execute and is free.
        for name in ('get', 'post', 'put', 'patch', 'delete'):
            setattr(world.requester, '_' + name,
                    dispatch_wrapper(name, getattr(world.requester, '_' + name)))
        world.requester.request_tracker.max_num_requests = None
        if 'memory' in config:
            original_request = world.requester.request

            def observed_request(_app_name, _api_name, *args, **kwargs):
                arguments = {key: deepcopy(kwargs[key]) for key in ('app_name', 'api_name')
                             if key in kwargs}
                result = original_request(_app_name, _api_name, *args, **kwargs)
                if inside_execute and _app_name == 'api_docs' and _api_name == 'show_api_doc':
                    transport.memory.observe_api(
                        _app_name, _api_name, arguments, result, len(api_calls))
                return result

            world.requester.request = observed_request

        def check_api_budget():
            check_deadline()
            if len(api_calls) >= limits['max_api_calls']:
                raise BudgetExhausted('API limit reached before model request')

        transport.before_request = check_api_budget

        def verify_prefix_boundary(messages):
            nonlocal prefix_boundary
            from scripts.operation_memory import fingerprint
            capsule = config['prefix']['capsule']
            if (world.num_interactions != capsule['consumed']['steps']
                    or len(api_calls) != capsule['consumed']['native_api_calls']
                    or transport.memory.summary()['observations'] != {
                        'task_requires_current_user_spotify_playlist_library': True,
                        'observed_api_docs_match_spotify_library_contract': True}):
                raise ValueError('prefix counters or actually observed memory gate differ')
            # Native checkpoints identify database changes; replay also restores
            # the namespace, history, counters and Python RNG checked below.
            checkpoint_id = world.save_state('egab-prefix-boundary')
            checkpoint = Path(world.output_checkpoints_directory) / str(checkpoint_id)
            files = {path.relative_to(checkpoint).as_posix(): digest(path)
                     for path in sorted(checkpoint.rglob('*')) if path.is_file()}
            if not files:
                raise ValueError('native prefix checkpoint is empty')
            shutil.copytree(checkpoint, out / 'replay/checkpoint')
            environment_state = {
                'checkpoint_files': files, 'python_rng_sha256': fingerprint(random.getstate()),
                'namespace': {key: deepcopy(world.shell.user_ns[key])
                              for key in capsule['namespace_names']},
                'native_interactions': world.num_interactions,
                'api_calls_sha256': fingerprint(api_calls),
                'api_docs': transport.memory.summary()['api_docs'],
                'observations': transport.memory.summary()['observations']}
            consumed = capsule['consumed']
            prefix_boundary = {
                'schema': 'egab.appworld_prefix_boundary.v1',
                'prefix_sha256': capsule['prefix_sha256'],
                'messages_sha256': fingerprint(messages), 'state': environment_state,
                'state_sha256': fingerprint(environment_state), 'consumed': deepcopy(consumed),
                'remaining_budget': {
                    'max_steps': limits['max_steps'] - consumed['steps'],
                    'max_model_calls': limits['max_model_calls'] - consumed['model_calls'],
                    'max_api_calls': limits['max_api_calls'] - consumed['native_api_calls'],
                    'max_total_tokens': limits['max_total_tokens'] - consumed['usage']['total_tokens'],
                    'wall_seconds': limits['wall_seconds']},
                'reconstruction_seconds': clock() - started,
                'probe_only': config['prefix']['probe_only']}
            write(out / 'prefix-boundary.json', prefix_boundary)
            if (config['prefix']['expected_state_sha256'] is not None
                    and prefix_boundary['state_sha256'] != config['prefix']['expected_state_sha256']):
                raise ValueError('replayed prefix state differs from the probed frozen boundary')
            check_deadline()
            if config['prefix']['probe_only']:
                raise PrefixReady()

        transport.prefix_boundary = verify_prefix_boundary

        def execute(code):
            nonlocal inside_execute, step_api_start
            used = len(api_calls)
            remaining = limits['max_api_calls'] - used
            check_deadline()
            if remaining <= 0:
                raise BudgetExhausted('API limit reached before execute')
            began = clock()
            budget_started, seconds = budget_clock()
            world.timeout_seconds = min(limits['execute_timeout_seconds'],
                                         seconds - (began - budget_started))
            inside_execute, step_api_start = True, used
            observation, error_type = None, None
            try:
                observation = original_execute(code)
                check_deadline()
                return observation
            except Exception as exc:
                error_type = type(exc).__name__
                raise
            finally:
                inside_execute = False
                for memory_event in pending_memory_events:
                    append(out / 'memory-events.jsonl', memory_event)
                pending_memory_events.clear()
                failed = error_type or (isinstance(observation, str)
                    and (observation.startswith('Execution failed.')
                         or observation == 'No code available to execute.'))
                event = {'event_id': f'execute-{len(events) + 1:03d}', 'kind': 'tool_result',
                    'visibility': 'host_visible', 'tool': 'execute', 'arguments': {'code': code},
                    'observation': observation, 'status': 'error' if failed else 'completed',
                    'error_type': error_type, 'native_api_calls': deepcopy(api_calls[used:]),
                    'model_call_index': transport.calls, 'elapsed_seconds': clock() - began}
                events.append(event)
                append(out / 'actions.jsonl', event)
                if transport.prefix is not None and not transport.prefix_verified:
                    transport.prefix.check_action(event)

        def close():
            try:
                world.save_logs()
                state.update(supervisor_marked_complete=world.task_completed(),
                             native_interactions=world.num_interactions,
                             native_api_calls=len(api_calls),
                             native_tracked_api_calls=len(world.requester.requests))
            finally:
                original_close()
                state['world_closed'] = True

        world.execute, world.close = execute, close
        original_initialize(world)

    agent.initialize = initialize
    status, error_type, budget_reason = 'step_limit', None, None

    def terminate_for_deadline(signum, frame):
        state['parent_deadline_exceeded'] = True
        raise BudgetExhausted('parent wall deadline reached')

    previous_term_handler = signal.signal(signal.SIGTERM, terminate_for_deadline)
    try:
        agent.solve_task(config['task_id'], experiment_name=config['experiment_name'])
        if state['supervisor_marked_complete']:
            status = 'supervisor_complete'
    except PrefixReady:
        status = 'prefix_ready'
    except BudgetExhausted as exc:
        status, budget_reason = 'budget_exhausted', str(exc)
    except (ProviderFailure, UsageUnavailable) as exc:
        status, error_type = 'provider_failure', type(exc).__name__
    except Exception as exc:
        status, error_type = 'actor_failure', type(exc).__name__
    finally:
        signal.signal(signal.SIGTERM, previous_term_handler)
        transport.close()
        if agent.logger.file_console:
            agent.logger.file_console.file.close()
    usage_complete = len(transport.usages) == transport.calls
    summary = {'schema': 'egab.appworld_actor.v1', 'status': status, 'error_type': error_type,
        'budget_reason': budget_reason,
        'deadline_exceeded': (state['parent_deadline_exceeded']
                              or clock() - budget_clock()[0] >= budget_clock()[1]),
        'task_id': config['task_id'], 'task_group_id': config['task_id'].rsplit('_', 1)[0],
        'experiment_name': config['experiment_name'], 'environment_id': ENVIRONMENT_ID,
        'model_mode': config['model']['mode'], 'requested_model': config['model']['name'],
        'response_models': sorted(transport.response_models),
        'benchmark_model_calls': transport.calls if config['model']['mode'] == 'live' else 0,
        'generate_attempts': transport.calls, 'execute_attempts': len(events), **state,
        'usage_complete': usage_complete, 'usage_is_synthetic': config['model']['mode'] == 'scripted',
        'token_allowance_exceeded': transport.token_allowance_exceeded,
        'usage': {k: sum(u[k] for u in transport.usages) if usage_complete else None
                  for k in ('input_tokens', 'output_tokens', 'total_tokens')},
        'known_partial_usage': {k: sum(u[k] for u in transport.usages)
                                for k in ('input_tokens', 'output_tokens', 'total_tokens')},
        'dollars': None, 'native_dollar_bookkeeping': 'zero placeholder; gateway price unknown',
        'environment_seed': config['seed'], 'provider_seed_forwarded': False,
        'ground_truth_loaded_in_actor': False, 'elapsed_seconds': clock() - started,
        'memory': transport.memory.summary() if transport.memory is not None else None,
        'clock': 'clock_gettime(CLOCK_MONOTONIC)'}
    if transport.prefix is not None:
        summary['prefix'] = {
            'replayed_calls': transport.prefix.index, 'verified': transport.prefix_verified,
            'boundary': prefix_boundary,
            'continuation_seconds': clock() - transport.started if transport.prefix_verified else None}
    write(out / 'actor.json', summary)
    write(out / 'trace.json', {'schema': 'egab.operation_trace.v1',
        'trace_id': config['experiment_name'] + ':' + config['task_id'],
        'task_id': config['task_id'], 'task_group_id': summary['task_group_id'],
        'environment_id': ENVIRONMENT_ID, 'split': 'development',
        'source_method': 'native_base_react_' + config['model']['mode'],
        'actor_model_calls': summary['benchmark_model_calls'],
        'ground_truth_loaded_in_actor': False, 'events': events})
    return summary


def native_task_path(config):
    return (Path(config['environment']['root']) / 'experiments/outputs'
            / config['experiment_name'] / 'tasks' / config['task_id'])


def score(config, out):
    """Scorer-only imports; private test details never cross to the actor."""
    import contextlib
    import io
    verify_implementation(config, out)
    environment = config['environment']
    os.environ.update(APPWORLD_ROOT=environment['root'], APPWORLD_CACHE=environment['cache'])
    from appworld import load_task_ids
    from appworld.evaluator import evaluate_task
    actor_summary = read(Path(out) / 'actor.json')
    if not actor_summary['world_closed'] or config['task_id'] not in load_task_ids('train'):
        raise ValueError('grading requires a closed train actor')
    started = clock()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        tracker, _ = evaluate_task(task_id=config['task_id'], experiment_name=config['experiment_name'],
                                   suppress_errors=True, save_report=False)
    full_count = tracker.num_tests > 0 and tracker.total_count == tracker.num_tests
    result = {'schema': 'egab.appworld_score.v1', 'task_id': config['task_id'],
        'num_tests': tracker.num_tests, 'total': tracker.total_count, 'pass': tracker.pass_count,
        'fail': tracker.fail_count, 'has_full_count': full_count,
        'success': bool(tracker.success) if full_count else None,
        'elapsed_seconds': clock() - started, 'actor_was_closed': True,
        'scope': 'Independent native final-state tests; no scorer details exposed to actor'}
    write(Path(out) / 'score.json', result)
    return result


def run(config, out, *, deadline=None):
    """Orchestrate separate actor/scorer processes, retaining incomplete attempts."""
    validate(config)
    if deadline is not None:
        if type(deadline) not in (int, float) or not math.isfinite(deadline):
            raise ValueError('campaign deadline must be a finite monotonic timestamp')
        if clock() >= deadline:
            raise BudgetExhausted('campaign deadline reached before episode setup')
    out = Path(out).resolve()
    if out.exists():
        raise FileExistsError('episode output already exists')
    if native_task_path(config).parent.parent.exists():
        raise FileExistsError('experiment name already exists; choose a fresh name')
    if config['model']['mode'] == 'live' and not config.get('prefix', {}).get('probe_only'):
        if not os.environ.get(config['model']['api_key_env']):
            raise ValueError('configured credential environment variable is empty')
    environment = config['environment']
    provenance = {name: digest(Path(environment['source']) / name) for name in NATIVE_FILES}
    if ('prefix' in config
            and config['prefix']['capsule']['source_implementation']['native_files'] != provenance):
        raise ValueError('native implementation differs from the source prefix')
    out.mkdir(parents=True)
    # Reserve a fresh experiment directory; the native constructor may only
    # initialize a still-nonexistent task output below this reservation.
    native_task_path(config).parent.parent.mkdir(parents=True, exist_ok=False)
    adapter_snapshot = out / 'adapter.py'
    shutil.copyfile(__file__, adapter_snapshot)
    dependencies = {}
    if helper_modules(config):
        import importlib
        package = out / 'code/scripts'
        package.mkdir(parents=True)
        (package / '__init__.py').touch(exist_ok=False)
        dependencies['code/scripts/__init__.py'] = digest(package / '__init__.py')
        for name in helper_modules(config):
            module = importlib.import_module('scripts.' + name)
            relative = 'code/scripts/' + name + '.py'
            shutil.copyfile(module.__file__, out / relative)
            dependencies[relative] = digest(out / relative)
    write(out / 'config.json', config)
    write(out / 'implementation.json', {'adapter_sha256': digest(adapter_snapshot),
          'adapter_snapshot': 'adapter.py',
          'adapter_dependencies': dependencies,
          'native_files': provenance, 'environment_id': ENVIRONMENT_ID})
    base = [environment['python'], str(adapter_snapshot)]
    started = clock()
    states = {}
    actor_deadline_exceeded = False
    actor_timeout = config['limits']['wall_seconds'] + config.get('prefix', {}).get('replay_wall_seconds', 0)
    phases = [('actor', actor_timeout)] + ([] if config.get('prefix', {}).get('probe_only')
                                          else [('score', 120)])
    for phase, timeout in phases:
        if deadline is not None and clock() >= deadline:
            states[phase] = 'not_run_campaign_deadline'
            break
        if phase == 'score' and (states.get('actor') != 0 or not (out / 'actor.json').exists()
                                or not read(out / 'actor.json').get('world_closed')):
            states[phase] = 'not_run_actor_incomplete'
            break
        child_environment = dict(os.environ)
        if phase == 'score' and config['model']['mode'] == 'live':
            child_environment.pop(config['model']['api_key_env'], None)
        with (out / (phase + '-process.log')).open('x') as log:
            try:
                process = subprocess.Popen(base + [phase, '--config', str(out / 'config.json'),
                      '--out', str(out)], stdout=log, stderr=log, env=child_environment)
                try:
                    if deadline is not None:
                        timeout = min(timeout, max(0.001, deadline - clock()))
                    states[phase] = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    if phase == 'actor':
                        actor_deadline_exceeded = True
                    process.terminate()
                    states[phase] = process.wait(timeout=45 if phase == 'actor' else 5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                states[phase] = 'process_timeout'
                break
    actor_summary = read(out / 'actor.json') if (out / 'actor.json').exists() else None
    grading = read(out / 'score.json') if (out / 'score.json').exists() else None
    valid_actor = (actor_summary and actor_summary['status'] in
                   ('supervisor_complete', 'step_limit', 'budget_exhausted'))
    complete = bool(valid_actor and actor_summary.get('usage_complete')
                    and grading and grading['has_full_count']
                    and states.get('actor') == states.get('score') == 0
                    and (out / 'trace.json').is_file())
    if 'prefix' in config:
        complete = complete and bool(actor_summary.get('prefix', {}).get('verified'))
    token_debit = config.get('prefix', {}).get('capsule', {}).get('consumed', {}).get(
        'usage', {}).get('total_tokens', 0)
    within_limits = bool(complete and not actor_deadline_exceeded
                         and (deadline is None or clock() < deadline)
                         and not actor_summary.get('deadline_exceeded')
                         and not actor_summary.get('token_allowance_exceeded')
                         and actor_summary['usage']['total_tokens'] + token_debit
                             <= config['limits']['max_total_tokens'])
    result = {'schema': 'egab.appworld_episode.v1', 'status': 'scored' if complete else 'incomplete',
        'task_id': config['task_id'], 'experiment_name': config['experiment_name'],
        'arm': config.get('procedure', config.get('memory', {})).get('arm', 'NO_MEMORY'),
        'actor': actor_summary, 'native_score': grading,
        'task_success': bool(grading['success'] and within_limits) if complete else None,
        'actor_deadline_exceeded': actor_deadline_exceeded,
        'processes': states, 'elapsed_seconds': clock() - started,
        'scope': ('Full-task procedural intervention; compare all planned arms and costs'
                  if 'procedure' in config else
                  'Single native episode with manually pinned optional memory; compare in study'
                  if 'memory' in config else
                  'Single native baseline episode; experience benefit unmeasured')}
    if deadline is not None:
        result['campaign_deadline_exceeded'] = clock() >= deadline
    if (config.get('prefix', {}).get('probe_only') and actor_summary
            and actor_summary.get('status') == 'prefix_ready' and actor_summary['world_closed']
            and states.get('actor') == 0 and not actor_deadline_exceeded):
        result['status'] = 'prefix_ready'
        result['scope'] = 'Offline native prefix reconstruction; no model request or scoring'
    write(out / 'episode.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('run', 'actor', 'score'))
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args(argv)
    config = read(args.config)
    validate(config)
    result = {'run': run, 'actor': actor, 'score': score}[args.command](config, args.out)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result.get('status') == 'incomplete' else 0


if __name__ == '__main__':
    raise SystemExit(main())
