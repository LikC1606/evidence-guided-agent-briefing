"""Freeze, run and audit native AppWorld whole-episode memory diagnostics.

Only public train instructions, databases and API documentation enter the freeze
contract. Native scoring stays in the episode adapter's separate scorer process.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
from uuid import uuid4

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import appworld_episode
from scripts.appworld_memory import ARMS, CONTRACT, DOCS, FORMATS, INTENT, REMINDER, validate_memory
from scripts.operation_memory import (
    ADVISORY, BANK_SCHEMA, audit_bank, fingerprint, render_item, select_operation, validate_bank,
)

CONFIG_SCHEMA = 'egab.appworld_study_config.v1'
TASKS_SCHEMA = 'egab.appworld_study_tasks.v1'
PLAN_SCHEMA = 'egab.appworld_study_plan.v1'
RUN_SCHEMA = 'egab.appworld_study_run.v1'
RECORD_SCHEMA = 'egab.appworld_study_record.v1'
TASK_FIELDS = {'task_id', 'task_group_id', 'instruction', 'split', 'item_id', 'intent'}
MEASURED_STATUSES = {'supervisor_complete', 'step_limit', 'budget_exhausted'}
SCOPE = ('Whole-episode development diagnostic with manually pinned content. '
         'This is not a causal experiment from an identical frozen intermediate prefix. '
         'Seeds and alternate instances are not independent task groups. '
         'No automatic selector or generalization claim is established.')
PREFIX_SCOPE = ('Development diagnostic conditional on identical replayed documentation prefixes. '
                'Messages, observed docs, database changes, namespace, RNG and remaining budgets '
                'are checked before a single memory opportunity. Continuation wall allowances '
                'are newly fixed, not reconstructed historical residuals. Provider sampling is '
                'uncontrolled; these known development groups do not establish generalization.')


def _read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _write(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def _int(value, minimum=0):
    return type(value) is int and value >= minimum


def _check_config(config):
    required = {
            'schema', 'environment', 'model', 'limits', 'seeds', 'max_memory_chars',
            'provenance_paths'}
    if (not isinstance(config, dict) or not required.issubset(config)
            or set(config) - required not in (set(), {'prefixes', 'replay_wall_seconds'})
            or config['schema'] != CONFIG_SCHEMA):
        raise ValueError('invalid AppWorld study config fields')
    appworld_episode.validate({'schema': appworld_episode.SCHEMA, 'task_id': 'fixture_1',
        'experiment_name': 'study-validation', 'seed': 0,
        **{key: config[key] for key in ('environment', 'model', 'limits')}})
    if (not isinstance(config['seeds'], list) or not config['seeds']
            or any(type(seed) is not int for seed in config['seeds'])
            or len(set(config['seeds'])) != len(config['seeds'])
            or not _int(config['max_memory_chars'], 1)
            or not isinstance(config['provenance_paths'], list)
            or not config['provenance_paths']
            or any(not _text(path) for path in config['provenance_paths'])):
        raise ValueError('explicit unique seeds, memory budget and provenance files are required')
    if 'prefixes' in config:
        if (not isinstance(config['prefixes'], list) or not config['prefixes']
                or not _int(config['replay_wall_seconds'], 1)
                or any(not isinstance(row, dict) or set(row) != {
                    'task_id', 'seed', 'path', 'boundary_path'}
                    or not _text(row['task_id']) or type(row['seed']) is not int
                    or any(not _text(row[key]) or not Path(row[key]).is_absolute()
                           for key in ('path', 'boundary_path')) for row in config['prefixes'])):
            raise ValueError('prefix mode needs explicit task/seed capsules and probed boundaries')
    fingerprint(config)


def _normalized_config(config):
    config = deepcopy(config)
    _check_config(config)
    config['environment'] = {key: str(Path(value).expanduser().absolute())
                             for key, value in config['environment'].items()}
    config['provenance_paths'] = sorted(str(Path(path).expanduser().resolve())
                                        for path in config['provenance_paths'])
    if len(set(config['provenance_paths'])) != len(config['provenance_paths']):
        raise ValueError('duplicate provenance file')
    if 'prefixes' in config:
        for row in config['prefixes']:
            for key in ('path', 'boundary_path'):
                row[key] = str(Path(row[key]).resolve())
    return config


def _scope(config):
    return PREFIX_SCOPE if 'prefixes' in config else SCOPE


def _check_prefixes(prefixes, tasks, config):
    from scripts.appworld_prefix import validate_prefix
    expected = {(task['task_id'], seed) for task in tasks['tasks'] for seed in config['seeds']}
    seen = set()
    for row in prefixes:
        if not isinstance(row, dict) or set(row) != {'capsule', 'boundary'}:
            raise ValueError('invalid frozen prefix binding')
        capsule, boundary = row['capsule'], row['boundary']
        validate_prefix(capsule)
        key = capsule['task_id'], capsule['seed']
        if key not in expected or key in seen:
            raise ValueError('prefixes must cover each task and seed exactly once')
        seen.add(key)
        task = next(task for task in tasks['tasks'] if task['task_id'] == key[0])
        consumed, limits = capsule['consumed'], config['limits']
        remaining = {'max_steps': limits['max_steps'] - consumed['steps'],
                     'max_model_calls': limits['max_model_calls'] - consumed['model_calls'],
                     'max_api_calls': limits['max_api_calls'] - consumed['native_api_calls'],
                     'max_total_tokens': limits['max_total_tokens'] - consumed['usage']['total_tokens'],
                     'wall_seconds': limits['wall_seconds']}
        if (capsule['public_task']['instruction'] != task['instruction']
                or capsule['source_model'] != {k: v for k, v in config['model'].items() if k != 'responses'}
                or min(remaining.values()) <= 0
                or not isinstance(boundary, dict)
                or boundary.get('schema') != 'egab.appworld_prefix_boundary.v1'
                or boundary.get('prefix_sha256') != capsule['prefix_sha256']
                or boundary.get('messages_sha256') != fingerprint(capsule['next_messages'])
                or boundary.get('consumed') != consumed or boundary.get('probe_only') is not True
                or boundary.get('remaining_budget') != remaining
                or not isinstance(boundary.get('state'), dict)
                or boundary.get('state_sha256') != fingerprint(boundary['state'])):
            raise ValueError('prefix task, model, budget or offline boundary probe differs')
    if seen != expected:
        raise ValueError('missing task/seed prefix')


def _prefixes(tasks, config):
    rows = []
    for identity in config.get('prefixes', []):
        capsule = _read(identity['path'])
        if (capsule['task_id'], capsule['seed']) != (identity['task_id'], identity['seed']):
            raise ValueError('prefix reference task/seed differs from its capsule')
        rows.append({'capsule': capsule, 'boundary': _read(identity['boundary_path'])})
    rows.sort(key=lambda row: (row['capsule']['task_id'], row['capsule']['seed']))
    _check_prefixes(rows, tasks, config)
    return rows


def _check_tasks(tasks, bank, config, *, public_root=None):
    if (not isinstance(tasks, dict) or set(tasks) != {'schema', 'tasks'}
            or tasks['schema'] != TASKS_SCHEMA or not isinstance(tasks['tasks'], list)
            or not tasks['tasks']):
        raise ValueError('invalid AppWorld study tasks')
    items = {item['item_id']: item for item in bank['items']}
    source_tasks = {value for item in bank['items'] for value in item['source_task_ids']}
    source_groups = {value for item in bank['items'] for value in item['source_group_ids']}
    source_groups.update(value.rsplit('_', 1)[0] for value in source_tasks)
    train_ids = (set((public_root / 'datasets/train.txt').read_text(encoding='utf-8').split())
                 if public_root is not None else None)
    seen = set()
    for task in tasks['tasks']:
        if (not isinstance(task, dict) or set(task) != TASK_FIELDS
                or not _text(task.get('task_id'))
                or re.fullmatch(r'[a-z0-9]+_[123]', task['task_id']) is None
                or task.get('task_group_id') != task['task_id'].rsplit('_', 1)[0]
                or task['task_id'] in seen or task.get('split') != 'development'
                or not _text(task.get('instruction'))):
            raise ValueError('tasks need unique native task IDs, derived groups and public development fields')
        seen.add(task['task_id'])
        intent = task['intent']
        if (not isinstance(intent, dict) or set(intent) != {'value', 'quote'}
                or (intent['value'] is not None and type(intent['value']) is not bool)
                or not isinstance(intent['quote'], str)
                or (intent['value'] is not None and (not intent['quote'].strip()
                    or intent['quote'] not in task['instruction']))):
            raise ValueError('intent must be boolean or unknown with a verbatim public instruction quote')
        if train_ids is not None:
            if task['task_id'] not in train_ids:
                raise ValueError('only public train tasks are allowed')
            spec = _read(public_root / 'tasks' / task['task_id'] / 'specs.json')
            if task['instruction'] != spec.get('instruction'):
                raise ValueError('instruction differs from the public task specification')
        item = items.get(task['item_id'])
        if (item is None or item['kind'] != 'observed_workflow'
                or item['environment_id'] != appworld_episode.ENVIRONMENT_ID):
            raise ValueError('pin a source-bound observed workflow from this AppWorld environment')
        if task['task_id'] in source_tasks or task['task_group_id'] in source_groups:
            raise ValueError('target overlaps a source task or group anywhere in the bank')
        validate_memory({'arm': 'NO_MEMORY', 'bank': bank, 'item_id': task['item_id'],
                         'max_chars': config['max_memory_chars'], 'plan_sha256': '0' * 64,
                         'task': {key: value for key, value in task.items() if key != 'item_id'}},
                        task['task_id'], appworld_episode.ENVIRONMENT_ID)
        if any(len(ADVISORY + render_item(item, form)) > config['max_memory_chars']
               for form in FORMATS.values()):
            raise ValueError('all three complete formats must fit the memory budget without truncation')
    if len(REMINDER) > config['max_memory_chars']:
        raise ValueError('the complete reminder must fit the memory budget')


def _schedule(tasks, seeds):
    entries = []
    for index, _ in enumerate(tasks['tasks']):
        for repeat, seed in enumerate(seeds):
            order = list(ARMS)
            random.Random(f'{index}:{seed}').shuffle(order)
            for arm in order:
                entries.append({'episode_id': f'episode-{len(entries) + 1:06d}',
                                'task_index': index, 'repeat': repeat, 'seed': seed, 'arm': arm})
    return entries


def _rendered(tasks, bank):
    items = {item['item_id']: item for item in bank['items']}
    return [{'task_id': task['task_id'], 'item_id': task['item_id'],
             'arms': {arm: (ADVISORY + render_item(items[task['item_id']], FORMATS[arm])
                            if arm in FORMATS else REMINDER if arm == 'STRONG_REMINDER' else '')
                      for arm in ARMS}} for task in tasks['tasks']]


def _file_identity(path, name):
    path = Path(path).absolute()
    if not path.is_file():
        raise ValueError('required identity file is missing: ' + str(path))
    return {'path': str(path), 'name': name, 'sha256': _digest(path)}


def _public_files(root, relative):
    directory = root / relative
    if not directory.is_dir():
        raise ValueError('required public data directory is missing: ' + str(directory))
    files = sorted(path for path in directory.rglob('*') if path.is_file())
    if not files:
        raise ValueError('required public data directory is empty: ' + str(directory))
    # Walking only these named public trees never traverses a task's ground_truth.
    for path in files:
        if not path.resolve().is_relative_to(directory.resolve()):
            raise ValueError('public data file escapes its declared tree')
    return files


def _dependencies(python):
    script = ('import importlib.metadata as m,json,sys; '
              'print(json.dumps({"python_version":sys.version,"distributions":'
              'sorted([[d.metadata.get("Name", ""),d.version] for d in m.distributions()])}))')
    process = subprocess.run([python, '-I', '-c', script], text=True, capture_output=True,
                             timeout=60, check=True)
    identity = json.loads(process.stdout)
    if (not isinstance(identity, dict) or set(identity) != {'python_version', 'distributions'}
            or not _text(identity['python_version'])
            or not isinstance(identity['distributions'], list)
            or any(not isinstance(row, list) or len(row) != 2
                   or any(not isinstance(value, str) for value in row)
                   for row in identity['distributions'])):
        raise ValueError('external interpreter returned an invalid dependency identity')
    return identity


def _identities(tasks, config):
    source, root = [Path(config['environment'][key]) for key in ('source', 'root')]
    names = [
        'appworld_study.py', 'appworld_episode.py', 'appworld_memory.py',
        'operation_memory.py', 'fire_memory_conditions.py']
    if 'prefixes' in config:
        names.append('appworld_prefix.py')
    code = [_file_identity(Path(__file__).with_name(name), 'egab/scripts/' + name) for name in names]
    package = sorted((source / 'src/appworld').rglob('*.py'))
    agent = sorted((source / 'experiments/code/ace').glob('*.py'))
    if not package or not agent:
        raise ValueError('native public AppWorld source files are missing')
    native = sorted(set(package + agent + [source / name for name in appworld_episode.NATIVE_FILES]))
    for path in native:
        if not path.resolve().is_relative_to(source.resolve()):
            raise ValueError('native code file escapes the configured source')
        code.append(_file_identity(path, 'native/' + path.relative_to(source).as_posix()))
    data = root / 'data'
    paths = [data / 'version.txt', data / 'datasets/train.txt']
    for relative in ('base_dbs', 'api_docs'):
        paths.extend(_public_files(data, relative))
    for task in tasks['tasks']:
        paths.append(data / 'tasks' / task['task_id'] / 'specs.json')
        paths.extend(_public_files(data, 'tasks/' + task['task_id'] + '/dbs'))
    provenance = [_file_identity(path, f'{index:03d}-' + Path(path).name)
                  for index, path in enumerate(config['provenance_paths'])]
    for index, row in enumerate(config.get('prefixes', [])):
        for key in ('path', 'boundary_path'):
            provenance.append(_file_identity(row[key], f'prefixes/{index:03d}-{key}.json'))
    return {'code': sorted(code, key=lambda row: row['name']),
            'data': [_file_identity(path, path.relative_to(root).as_posix())
                     for path in sorted(set(paths))],
            'provenance': provenance,
            'dependencies': _dependencies(config['environment']['python'])}


def freeze(bank, sources, tasks, config):
    """Bind public task/data/code identities without initializing a provider."""
    bank, tasks, config = deepcopy(bank), deepcopy(tasks), _normalized_config(config)
    validate_bank(bank)
    source_audit = audit_bank(bank, sources)
    if source_audit['status'] != 'ok':
        raise ValueError('source audit failed: ' + '; '.join(source_audit['errors']))
    _check_tasks(tasks, bank, config, public_root=Path(config['environment']['root']) / 'data')
    plan = {'schema': PLAN_SCHEMA, 'arms': list(ARMS), 'bank': bank, 'tasks': tasks,
            'config': config, 'source_root': str(Path(sources).resolve()),
            'source_audit': source_audit, 'rendered': _rendered(tasks, bank),
            'schedule': _schedule(tasks, config['seeds']),
            'selection_mode': 'manual_pinned_content', 'scope': _scope(config),
            **_identities(tasks, config)}
    if 'prefixes' in config:
        plan['prefixes'] = _prefixes(tasks, config)
    plan['plan_sha256'] = fingerprint(plan)
    return plan


def _check_plan(plan):
    fields = {'schema', 'arms', 'bank', 'tasks', 'config', 'source_root', 'source_audit',
              'rendered', 'schedule', 'selection_mode', 'scope', 'code', 'data', 'provenance',
              'dependencies', 'plan_sha256'}
    if isinstance(plan, dict) and 'prefixes' in plan.get('config', {}):
        fields.add('prefixes')
    if (not isinstance(plan, dict) or set(plan) != fields or plan.get('schema') != PLAN_SCHEMA
            or plan.get('plan_sha256') != fingerprint(
                {key: value for key, value in plan.items() if key != 'plan_sha256'})):
        raise ValueError('archived plan fingerprint mismatch')
    _check_config(plan['config'])
    validate_bank(plan['bank'])
    _check_tasks(plan['tasks'], plan['bank'], plan['config'])
    if (plan['arms'] != list(ARMS)
            or plan['schedule'] != _schedule(plan['tasks'], plan['config']['seeds'])
            or plan['rendered'] != _rendered(plan['tasks'], plan['bank'])
            or plan['selection_mode'] != 'manual_pinned_content' or plan['scope'] != _scope(plan['config'])):
        raise ValueError('frozen arm order, rendered content or study scope changed')
    if 'prefixes' in plan:
        _check_prefixes(plan['prefixes'], plan['tasks'], plan['config'])
    for category in ('code', 'data', 'provenance'):
        rows = plan[category]
        if not isinstance(rows, list) or not rows:
            raise ValueError('missing frozen file identity category')
        names = set()
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'path', 'name', 'sha256'}
                    or not _text(row['path']) or not Path(row['path']).is_absolute()
                    or not _text(row['name']) or Path(row['name']).is_absolute()
                    or '..' in Path(row['name']).parts or row['name'] in names
                    or not isinstance(row['sha256'], str)
                    or re.fullmatch(r'[0-9a-f]{64}', row['sha256']) is None):
                raise ValueError('invalid or ambiguous frozen file identity')
            names.add(row['name'])
    native = {row['name'].removeprefix('native/'): row['sha256']
              for row in plan['code'] if row['name'].startswith('native/')}
    for row in plan.get('prefixes', []):
        if row['capsule']['source_implementation']['native_files'] != {
                name: native.get(name) for name in appworld_episode.NATIVE_FILES}:
            raise ValueError('prefix native implementation differs from the frozen study')


def audit(plan):
    """Recompute the freeze contract, including public data and dependencies."""
    errors = []
    try:
        _check_plan(plan)
        if freeze(plan['bank'], plan['source_root'], plan['tasks'], plan['config']) != plan:
            raise ValueError('frozen sources, public data, code or dependencies changed')
    except (ValueError, OSError, KeyError, TypeError, RecursionError,
            subprocess.SubprocessError) as exc:
        errors.append(str(exc))
    return {'status': 'failed' if errors else 'ok', 'errors': errors,
            'plan_sha256': plan.get('plan_sha256') if isinstance(plan, dict) else None}


def _episode_config(plan, entry, run_id):
    task = plan['tasks']['tasks'][entry['task_index']]
    config = {'schema': appworld_episode.SCHEMA, 'task_id': task['task_id'],
              'experiment_name': 'egab-' + plan['plan_sha256'][:16] + '-' + run_id[:12]
                                 + '-' + entry['episode_id'], 'seed': entry['seed'],
              **{key: deepcopy(plan['config'][key]) for key in ('environment', 'model', 'limits')}}
    config['environment']['cache'] = str(Path(config['environment']['cache']) /
                                         ('egab-study-' + run_id) / entry['episode_id'])
    config['memory'] = {'arm': entry['arm'], 'bank': deepcopy(plan['bank']),
                        'item_id': task['item_id'], 'max_chars': plan['config']['max_memory_chars'],
                        'plan_sha256': plan['plan_sha256'],
                        'task': {key: deepcopy(value) for key, value in task.items() if key != 'item_id'}}
    if 'prefixes' in plan:
        row = next(row for row in plan['prefixes'] if (
            row['capsule']['task_id'], row['capsule']['seed']) == (task['task_id'], entry['seed']))
        config['prefix'] = {'capsule': deepcopy(row['capsule']), 'probe_only': False,
                            'expected_state_sha256': row['boundary']['state_sha256'],
                            'replay_wall_seconds': plan['config']['replay_wall_seconds']}
    return config


def prepare_prefix(directory, before_call, out, replay_wall_seconds=120):
    """Extract only past public interactions and probe them without a provider."""
    from scripts.appworld_prefix import create_prefix
    capsule = create_prefix(directory, before_call)
    config = deepcopy(_read(Path(directory) / 'config.json'))
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    _write(out / 'capsule.json', capsule)
    config['experiment_name'] = 'egab-prefix-probe-' + uuid4().hex
    config['environment']['cache'] = str(out / 'cache')
    config['prefix'] = {'capsule': capsule, 'replay_wall_seconds': replay_wall_seconds,
                        'probe_only': True, 'expected_state_sha256': None}
    result = appworld_episode.run(config, out / 'probe')
    if (result.get('status') != 'prefix_ready' or result['actor']['generate_attempts'] != 0
            or result['actor']['benchmark_model_calls'] != 0):
        raise ValueError('offline native prefix probe failed; retained artifacts at ' + str(out))
    return {'status': 'ok', 'prefix_sha256': capsule['prefix_sha256'],
            'capsule_path': str(out / 'capsule.json'),
            'boundary_path': str(out / 'probe/prefix-boundary.json'),
            'model_requests': 0, 'scorer_started': False}


def _artifacts(directory):
    files = {}
    for path in sorted(directory.rglob('*')):
        if path.is_symlink():
            raise ValueError('episode artifacts must not contain symbolic links')
        if path.is_file() and path != directory / 'study-record.json':
            files[path.relative_to(directory).as_posix()] = _digest(path)
    return files


def _seal(directory, plan, entry, config, error_type, environment_audits):
    record = {'schema': RECORD_SCHEMA, 'plan_sha256': plan['plan_sha256'],
              'entry': deepcopy(entry), 'config_sha256': fingerprint(config),
              'run_error_type': error_type, 'environment_audits': environment_audits,
              'artifacts': _artifacts(directory)}
    record['record_sha256'] = fingerprint(record)
    _write(directory / 'study-record.json', record)


def _archive_code(plan, out):
    for row in plan['code']:
        target = out / 'implementation' / row['name']
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(row['path'], target)
        if _digest(target) != row['sha256']:
            raise ValueError('code changed while archiving the frozen implementation')


def run(plan, out):
    """Run fresh native actors/scorers; stop after the first incomplete attempt."""
    checked = audit(plan)
    if checked['status'] != 'ok':
        raise ValueError('plan audit failed: ' + '; '.join(checked['errors']))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    _write(out / 'plan.json', plan)
    metadata = {'schema': RUN_SCHEMA, 'plan_sha256': plan['plan_sha256'], 'run_id': uuid4().hex}
    metadata['run_sha256'] = fingerprint(metadata)
    _write(out / 'run.json', metadata)
    _archive_code(plan, out)
    (out / 'episodes').mkdir()
    for entry in plan['schedule']:
        directory = out / 'episodes' / entry['episode_id']
        config = _episode_config(plan, entry, metadata['run_id'])
        error_type, result = None, None
        checks = {'before': audit(plan), 'after': {'status': 'not_run', 'errors': []}}
        try:
            if checks['before']['status'] != 'ok':
                error_type = 'FrozenEnvironmentDrift'
            elif config['model']['mode'] == 'live' and not os.environ.get(config['model']['api_key_env']):
                error_type = 'MissingCredentialEnvironment'
            elif (config['model']['mode'] == 'live' and config['model']['proxy_env']
                  and not os.environ.get(config['model']['proxy_env'])):
                error_type = 'MissingProxyEnvironment'
            else:
                result = appworld_episode.run(deepcopy(config), directory)
        except (Exception, KeyboardInterrupt) as exc:
            error_type = type(exc).__name__
        finally:
            if checks['before']['status'] == 'ok':
                checks['after'] = audit(plan)
                if checks['after']['status'] != 'ok':
                    error_type = 'FrozenEnvironmentDrift'
            directory.mkdir(parents=True, exist_ok=True)
            if not (directory / 'config.json').exists():
                _write(directory / 'config.json', config)
            _seal(directory, plan, entry, config, error_type, checks)
        verified = _record(directory, plan, entry, metadata['run_id'])
        if (verified['task_success'] is None or error_type is not None
                or not isinstance(result, dict) or result.get('status') != 'scored'):
            break
    return analyze(out)


def _json_lines(path):
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def _usage(directory, config):
    model, limits = config['model'], config['limits']
    mode = model['mode']
    debit = config.get('prefix', {}).get('capsule', {}).get('consumed', {}).get(
        'usage', {}).get('total_tokens', 0)
    root = directory / 'calls'
    folders = sorted(root.iterdir()) if root.is_dir() else []
    usages, timings, failures, overflow = [], [], 0, False
    for index, folder in enumerate(folders, 1):
        if not folder.is_dir() or folder.name != f'{index:03d}' or not (folder / 'request.json').is_file():
            raise ValueError('model call directories are incomplete or out of order')
        request = _read(folder / 'request.json')
        messages = request.get('messages', request.get('input'))
        if (not isinstance(messages, list) or not messages
                or any(not isinstance(message, dict) or not isinstance(message.get('content'), str)
                       for message in messages)):
            raise ValueError('actual model request has no native text message input')
        allowance = appworld_episode.input_bound(messages)
        output_limit = min(model['max_output_tokens'], limits['max_total_tokens'] - debit
                           - sum(usage['total_tokens'] for usage in usages) - allowance)
        expected = {'model': model['name'], 'messages': messages,
                    'temperature': model['temperature'], 'max_tokens': output_limit}
        if model.get('wire_api') == 'responses':
            expected = {'model': model['name'], 'input': messages,
                        'reasoning': {'effort': model['reasoning_effort']},
                        'max_output_tokens': output_limit, 'stream': True, 'store': False}
        if request != expected or output_limit <= 0 or len(usages) != index - 1:
            raise ValueError('actual request differs from the frozen model, wire settings or token allowance')
        if (folder / 'response.json').is_file():
            try:
                usage = appworld_episode.usage_from_response(_read(folder / 'response.json'))
                usages.append(usage)
                overflow |= (usage['input_tokens'] > allowance or usage['output_tokens'] > output_limit
                             or sum(value['total_tokens'] for value in usages) + debit
                                 > limits['max_total_tokens'])
            except appworld_episode.UsageUnavailable:
                pass
        if (folder / 'timing.json').is_file():
            timing = _read(folder / 'timing.json')
            if not _number(timing.get('seconds')):
                raise ValueError('invalid raw model call timing')
            timings.append(timing['seconds'])
        failures += (folder / 'error.json').is_file()
    complete = len(usages) == len(folders)
    costs = {'model_calls': len(folders) if mode == 'live' else 0,
             'generate_attempts': len(folders), 'failed_model_calls': failures,
             'calls_with_usage': len(usages), 'usage_complete': complete,
             'model_seconds': sum(timings) if len(timings) == len(folders) else None,
             'dollars': None, 'usage_is_synthetic': mode == 'scripted'}
    costs['raw_token_allowance_exceeded'] = overflow
    for key in ('input_tokens', 'output_tokens', 'total_tokens'):
        known = sum(usage[key] for usage in usages)
        costs[key] = known if complete else None
        costs['known_partial_' + key] = known
    return costs


def _memory(directory, actor, plan, entry, config, actions, costs):
    summary = actor.get('memory') if isinstance(actor, dict) else None
    if not isinstance(summary, dict):
        opportunities, delivered, calls = [], [], []
        for event in _json_lines(directory / 'memory-events.jsonl'):
            if event.get('kind') != 'delegate_input':
                continue
            call_index = event.get('model_call_index')
            if (event.get('arm') != entry['arm'] or event.get('plan_sha256') != plan['plan_sha256']
                    or event.get('task_id') != config['task_id'] or not _int(call_index, 1)
                    or call_index in calls):
                raise ValueError('partial memory delivery has an invalid frozen identity')
            path = directory / 'calls' / f'{call_index:03d}' / 'request.json'
            if not path.is_file() or event.get('request_sha256') != fingerprint(_read(path)):
                raise ValueError('partial memory delivery has no matching actual request')
            calls.append(call_index)
            if event.get('opportunity_available') is True:
                opportunities.append(call_index)
            if event.get('brief'):
                if event['brief'] != plan['rendered'][entry['task_index']]['arms'][entry['arm']]:
                    raise ValueError('partial memory text differs from the frozen rendering')
                delivered.append(call_index)
        if len(opportunities) > 1 or len(delivered) > 1:
            raise ValueError('partial memory records contain multiple exposures or opportunities')
        return {'opportunities': len(opportunities), 'delivered_calls': len(delivered),
                'measured': False, 'counts_are_known_partial': True}
    item = next(item for item in plan['bank']['items'] if item['item_id'] == config['memory']['item_id'])
    pinned = {'schema': BANK_SCHEMA, 'items': [deepcopy(item)]}
    pinned['bank_sha256'] = fingerprint(pinned)
    documents, prepared, submitted = {}, {}, []
    opportunity_call = exposure_call = None
    api_calls = [call for action in actions for call in action['native_api_calls']]
    doc_indices = []

    def observations():
        values = [documents.get('.'.join(key), {}).get('compatible') for key in DOCS]
        return {INTENT: config['memory']['task']['intent']['value'],
                CONTRACT: None if any(value is None for value in values) else all(values)}

    for index, event in enumerate(_json_lines(directory / 'memory-events.jsonl'), 1):
        if (not isinstance(event, dict) or event.get('schema') != 'egab.appworld_memory_event.v1'
                or event.get('event_id') != f'm{index:06d}' or event.get('arm') != entry['arm']
                or event.get('plan_sha256') != plan['plan_sha256']
                or event.get('task_id') != config['task_id']):
            raise ValueError('memory event identity differs from the frozen episode')
        kind = event.get('kind')
        if kind == 'api_doc_observed':
            key = (event.get('app_name'), event.get('api_name'))
            document = event.get('document')
            if (key not in DOCS or not isinstance(document, dict)
                    or set(document) != {'api_call_index', 'response_sha256', 'compatible'}
                    or not _int(document['api_call_index'], 1)
                    or document['api_call_index'] > len(api_calls)
                    or (document['compatible'] is not None and type(document['compatible']) is not bool)
                    or re.fullmatch(r'[0-9a-f]{64}', document['response_sha256']) is None
                    or (doc_indices and document['api_call_index'] <= doc_indices[-1])):
                raise ValueError('memory document observation has no unique native API attempt')
            call = api_calls[document['api_call_index'] - 1]
            if (not str(call.get('url', '')).endswith('/api_docs/api_doc')
                    or call.get('data', {}).get('app_name') != key[0]
                    or call.get('data', {}).get('api_name') != key[1]):
                raise ValueError('memory document receipt does not match the atomic API arguments')
            documents['.'.join(key)] = document
            doc_indices.append(document['api_call_index'])
            if event.get('observations') != observations():
                raise ValueError('memory observations differ from the actual document receipts')
        elif kind in ('selected', 'fallback'):
            identity, state = event.get('prepared_id'), event.get('state')
            if (identity != f'p{len(prepared) + 1:06d}' or not isinstance(state, dict)
                    or set(state) != {'task_id', 'task_group_id', 'environment_id', 'phase',
                                      'available_tools', 'remaining_actions', 'observations'}
                    or state['task_id'] != config['task_id']
                    or state['task_group_id'] != config['memory']['task']['task_group_id']
                    or state['environment_id'] != appworld_episode.ENVIRONMENT_ID
                    or state['phase'] != 'decision' or state['available_tools'] != ['execute']
                    or state['observations'] != observations()
                    or (state['remaining_actions'] is not None and not _int(state['remaining_actions']))):
                raise ValueError('memory preparation differs from its public task and observed gate')
            candidate = select_operation(pinned, state, render_item(item, 'rule'),
                max_chars=config['memory']['max_chars'], format=FORMATS.get(entry['arm'], 'rule'))
            eligible = (candidate['selected'] is not None and observations()[INTENT] is True
                        and observations()[CONTRACT] is True and state['remaining_actions'] != 0)
            opportunity = eligible and opportunity_call is None
            expected = deepcopy(candidate)
            expected.update(arm=entry['arm'], gate_eligible=eligible,
                            opportunity_available=opportunity,
                            study_bank_sha256=plan['bank']['bank_sha256'])
            if not opportunity or entry['arm'] not in FORMATS:
                brief = REMINDER if opportunity and entry['arm'] == 'STRONG_REMINDER' else ''
                expected.update(selected=None, brief=brief, format=None,
                                status='reminder' if brief else 'fallback')
            if (event.get('selection') != expected
                    or kind != ('selected' if expected['selected'] else 'fallback')
                    or event.get('intent_source') != 'manual_public_instruction_annotation'):
                raise ValueError('memory selection does not match the frozen candidate and real gate')
            prepared[identity] = event
        elif kind == 'delegate_input':
            identity = event.get('prepared_id')
            preparation = prepared.get(identity)
            call_index = event.get('model_call_index')
            if (preparation is None or call_index != len(submitted) + 1
                    or call_index > costs['generate_attempts'] or identity in submitted
                    or event.get('provider_exposure') != 'unknown'):
                raise ValueError('memory delivery is not bound to a unique actual model call')
            request = _read(directory / 'calls' / f'{call_index:03d}' / 'request.json')
            messages = request.get('messages', request.get('input'))
            selection = preparation['selection']
            brief = selection['brief']
            if (event.get('request_sha256') != fingerprint(request)
                    or event.get('messages_sha256') != fingerprint(messages)
                    or preparation.get('messages_sha256') != fingerprint(messages)
                    or any(event.get(key) != selection[key] for key in
                           ('selected', 'gate_eligible', 'opportunity_available', 'brief'))
                    or event.get('observations') != observations()
                    or preparation['state']['observations'] != observations()
                    or (selection['opportunity_available'] and opportunity_call is not None)):
                raise ValueError('memory delivery receipt differs from the actual request or gate')
            original = deepcopy(messages)
            users = [i for i, message in enumerate(original) if message.get('role') == 'user']
            if not users or (brief and not original[users[-1]]['content'].endswith(brief)):
                raise ValueError('recorded memory text is absent from the actual model input')
            if brief:
                original[users[-1]]['content'] = original[users[-1]]['content'][:-len(brief)]
                if brief != plan['rendered'][entry['task_index']]['arms'][entry['arm']]:
                    raise ValueError('actual memory text differs from the complete frozen rendering')
            if fingerprint(original) != preparation.get('original_messages_sha256'):
                raise ValueError('memory preparation changed the original native prompt')
            submitted.append(identity)
            if selection['opportunity_available']:
                opportunity_call = call_index
            if brief:
                if exposure_call is not None:
                    raise ValueError('memory was delivered more than once')
                exposure_call = call_index
        else:
            raise ValueError('unknown memory event kind')
    expected_summary = {'schema': 'egab.appworld_memory.v1', 'arm': entry['arm'],
        'plan_sha256': plan['plan_sha256'], 'selection_mode': 'manual_pinned_content',
        'intent_source': 'manual_public_instruction_annotation', 'observations': observations(),
        'api_docs': documents, 'opportunity_used': opportunity_call is not None,
        'submitted_calls': len(submitted), 'delivered_calls': int(exposure_call is not None),
        'exposure_call_index': exposure_call, 'opportunity_call_index': opportunity_call,
        'item_id': item['item_id'], 'content_sha256': item['content_sha256'],
        'bank_sha256': plan['bank']['bank_sha256']}
    if (summary != expected_summary or len(submitted) > costs['generate_attempts']
            or (costs['usage_complete'] and len(submitted) != costs['generate_attempts'])):
        raise ValueError('memory summary differs from actual submitted opportunity and exposure receipts')
    return {'opportunities': int(opportunity_call is not None),
            'delivered_calls': int(exposure_call is not None), 'measured': True}


def _implementation(directory, plan):
    path = directory / 'implementation.json'
    if not path.is_file():
        return False
    identity = _read(path)
    frozen = {row['name']: row['sha256'] for row in plan['code']}
    if (identity.get('environment_id') != appworld_episode.ENVIRONMENT_ID
            or identity.get('adapter_snapshot') != 'adapter.py'
            or identity.get('adapter_sha256') != frozen['egab/scripts/appworld_episode.py']
            or _digest(directory / 'adapter.py') != identity['adapter_sha256']):
        raise ValueError('episode adapter snapshot differs from the frozen implementation')
    modules = list(appworld_episode.MEMORY_MODULES)
    if 'prefixes' in plan:
        modules.append('appworld_prefix')
    expected = {'code/scripts/__init__.py': hashlib.sha256(b'').hexdigest(),
                **{'code/scripts/' + name + '.py': frozen['egab/scripts/' + name + '.py']
                   for name in modules}}
    if identity.get('adapter_dependencies') != expected:
        raise ValueError('episode memory dependency snapshots differ from the frozen implementation')
    if any(_digest(directory / name) != expected_sha for name, expected_sha in expected.items()):
        raise ValueError('episode dependency snapshot content changed')
    native = identity.get('native_files')
    if (not isinstance(native, dict) or set(native) != set(appworld_episode.NATIVE_FILES)
            or any(value != frozen.get('native/' + name) for name, value in native.items())):
        raise ValueError('episode native implementation differs from the frozen source')
    return True


def _score(grading, task_id):
    if grading is None:
        return None
    if (not isinstance(grading, dict) or grading.get('schema') != 'egab.appworld_score.v1'
            or grading.get('task_id') != task_id
            or any(not _int(grading.get(key)) for key in ('num_tests', 'total', 'pass', 'fail'))
            or grading['pass'] + grading['fail'] != grading['total']):
        raise ValueError('native score counts are inconsistent')
    full = grading['num_tests'] > 0 and grading['total'] == grading['num_tests']
    expected = grading['pass'] == grading['num_tests'] if full else None
    if grading.get('has_full_count') is not full or grading.get('success') is not expected:
        raise ValueError('native success does not match independent test counts')
    return expected


def _prefix_record(directory, config, actions, actor):
    if 'prefix' not in config:
        return None
    capsule = config['prefix']['capsule']
    count = capsule['consumed']['steps']
    replayed = actions[:count]
    ignored = {'event_id', 'model_call_index', 'elapsed_seconds'}
    for index, action in enumerate(replayed):
        expected = capsule['steps'][index]
        if {k: v for k, v in action.items() if k not in ignored} != expected['action']:
            if actor and actor.get('prefix', {}).get('verified'):
                raise ValueError('verified prefix action differs from the frozen public replay')
    receipt_path = directory / 'prefix-boundary.json'
    boundary = _read(receipt_path) if receipt_path.is_file() else None
    summary = actor.get('prefix') if actor else None
    verified = bool(summary and summary.get('verified'))
    if summary and summary.get('boundary') != boundary:
        raise ValueError('actor prefix summary differs from the archived boundary receipt')
    if verified:
        checkpoint = directory / 'replay/checkpoint'
        files = {path.relative_to(checkpoint).as_posix(): _digest(path)
                 for path in sorted(checkpoint.rglob('*')) if path.is_file()}
        remaining = {'max_steps': config['limits']['max_steps'] - count,
            'max_model_calls': config['limits']['max_model_calls'] - capsule['consumed']['model_calls'],
            'max_api_calls': config['limits']['max_api_calls'] - capsule['consumed']['native_api_calls'],
            'max_total_tokens': config['limits']['max_total_tokens'] - capsule['consumed']['usage']['total_tokens'],
            'wall_seconds': config['limits']['wall_seconds']}
        if (not isinstance(boundary, dict) or boundary.get('schema') != 'egab.appworld_prefix_boundary.v1'
                or boundary.get('prefix_sha256') != capsule['prefix_sha256']
                or boundary.get('messages_sha256') != fingerprint(capsule['next_messages'])
                or boundary.get('state_sha256') != fingerprint(boundary.get('state'))
                or boundary.get('state_sha256') != config['prefix']['expected_state_sha256']
                or boundary.get('consumed') != capsule['consumed']
                or boundary.get('remaining_budget') != remaining or boundary.get('probe_only') is not False
                or boundary['state'].get('checkpoint_files') != files
                or summary.get('replayed_calls') != capsule['consumed']['model_calls']
                or len(replayed) != count
                or not _number(boundary.get('reconstruction_seconds'))
                or not _number(summary.get('continuation_seconds'))):
            raise ValueError('verified replay boundary differs from the frozen offline probe')
        for index, step in enumerate(capsule['steps'], 1):
            folder = directory / 'replay/calls' / f'{index:03d}'
            if (_read(folder / 'request.json') != step['request']
                    or _read(folder / 'response.json') != step['raw_response']
                    or _read(folder / 'provenance.json') != {
                        'schema': 'egab.appworld_prefix_replay.v1', 'source': 'historical_replay',
                        'prefix_sha256': capsule['prefix_sha256'], 'source_call_index': index,
                        'provider_call': False, 'usage_is_historical': True}):
                raise ValueError('historical replay archives differ from the frozen prefix')
        request_path = directory / 'calls/001/request.json'
        if request_path.is_file():
            request = _read(request_path)
            messages = request.get('messages', request.get('input'))
            expected = deepcopy(capsule['next_messages'])
            item = next(item for item in config['memory']['bank']['items']
                        if item['item_id'] == config['memory']['item_id'])
            arm = config['memory']['arm']
            brief = (ADVISORY + render_item(item, FORMATS[arm]) if arm in FORMATS
                     else REMINDER if arm == 'STRONG_REMINDER' else '')
            last_user = max(i for i, message in enumerate(expected) if message['role'] == 'user')
            expected[last_user]['content'] += brief
            if messages != expected:
                raise ValueError('first continuation request differs from the common prefix and frozen brief')
    return {'verified': verified, 'prefix_sha256': capsule['prefix_sha256'],
            'state_sha256': boundary.get('state_sha256') if boundary else None,
            'historical_consumed': deepcopy(capsule['consumed']),
            'reconstruction_native_api_calls': sum(len(action['native_api_calls']) for action in replayed),
            'reconstruction_execute_attempts': len(replayed),
            'reconstruction_seconds': boundary.get('reconstruction_seconds') if boundary else None,
            'continuation_seconds': summary.get('continuation_seconds') if summary else None}


def _record(directory, plan, entry, run_id):
    config = _episode_config(plan, entry, run_id)
    record = _read(directory / 'study-record.json')
    if (record.get('schema') != RECORD_SCHEMA or record.get('plan_sha256') != plan['plan_sha256']
            or record.get('entry') != entry or record.get('config_sha256') != fingerprint(config)
            or record.get('record_sha256') != fingerprint(
                {key: value for key, value in record.items() if key != 'record_sha256'})
            or record.get('artifacts') != _artifacts(directory)
            or _read(directory / 'config.json') != config):
        raise ValueError('episode identity, config or artifact hash mismatch: ' + entry['episode_id'])
    checks = record.get('environment_audits')
    if (not isinstance(checks, dict) or set(checks) != {'before', 'after'}
            or any(not isinstance(check, dict) or check.get('status') not in ('ok', 'failed', 'not_run')
                   for check in checks.values())):
        raise ValueError('episode lacks frozen environment audits before and after execution')
    environment_ok = all(check['status'] == 'ok' and check.get('plan_sha256') == plan['plan_sha256']
                         for check in checks.values())
    try:
        implementation_present = _implementation(directory, plan)
    except ValueError:
        if environment_ok:
            raise
        implementation_present = False
    costs = _usage(directory, config)
    actor = _read(directory / 'actor.json') if (directory / 'actor.json').is_file() else None
    grading = _read(directory / 'score.json') if (directory / 'score.json').is_file() else None
    episode = _read(directory / 'episode.json') if (directory / 'episode.json').is_file() else None
    actions = _json_lines(directory / 'actions.jsonl')
    if any(not isinstance(action, dict) or not isinstance(action.get('native_api_calls'), list)
           for action in actions):
        raise ValueError('native execute records lack atomic API attempts')
    native_api_calls = sum(len(action['native_api_calls']) for action in actions)
    api_complete = bool(actor and actor.get('world_closed') is True
                        and actor.get('native_api_calls') == native_api_calls
                        and actor.get('execute_attempts') == len(actions))
    costs.update(native_api_calls=native_api_calls if api_complete else None,
                 api_count_complete=api_complete, known_partial_native_api_calls=native_api_calls,
                 actor_seconds=actor.get('elapsed_seconds') if actor else None)
    if costs['actor_seconds'] is not None and not _number(costs['actor_seconds']):
        raise ValueError('invalid actor elapsed seconds')
    native_success = _score(grading, config['task_id'])
    prefix = _prefix_record(directory, config, actions, actor)
    status, success = 'infrastructure_failure', None
    task = plan['tasks']['tasks'][entry['task_index']]
    if actor is not None:
        if (actor.get('schema') != 'egab.appworld_actor.v1' or actor.get('task_id') != config['task_id']
                or actor.get('task_group_id') != task['task_group_id']
                or actor.get('experiment_name') != config['experiment_name']
                or actor.get('environment_id') != appworld_episode.ENVIRONMENT_ID
                or actor.get('environment_seed') != entry['seed']
                or actor.get('ground_truth_loaded_in_actor') is not False
                or actor.get('model_mode') != config['model']['mode']
                or actor.get('requested_model') != config['model']['name']
                or actor.get('generate_attempts') != costs['generate_attempts']
                or actor.get('benchmark_model_calls') != costs['model_calls']
                or (actor.get('status') in MEASURED_STATUSES and not api_complete)
                or actor.get('usage_complete') is not costs['usage_complete']
                or actor.get('token_allowance_exceeded') is not costs['raw_token_allowance_exceeded']
                or actor.get('usage') != {key: costs[key] for key in
                                           ('input_tokens', 'output_tokens', 'total_tokens')}):
            raise ValueError('actor summary does not match raw calls, API attempts or task identity')
        if (directory / 'trace.json').is_file() and _read(directory / 'trace.json').get('events') != actions:
            raise ValueError('native trace differs from recorded execute attempts')
        if (directory / 'public-task.json').is_file():
            public = _read(directory / 'public-task.json')
            if any(public.get(key) != task[key] for key in ('task_id', 'task_group_id', 'instruction')):
                raise ValueError('actor task does not match frozen public instruction')
    exposure = _memory(directory, actor, plan, entry, config, actions, costs)
    if episode is not None:
        if (episode.get('schema') != 'egab.appworld_episode.v1'
                or episode.get('task_id') != config['task_id']
                or episode.get('experiment_name') != config['experiment_name']
                or episode.get('arm') != entry['arm']
                or episode.get('actor') != actor or episode.get('native_score') != grading):
            raise ValueError('episode wrapper differs from archived native evidence')
        processes = episode.get('processes', {})
        complete = (actor is not None and actor.get('status') in MEASURED_STATUSES
                    and actor.get('world_closed') is True and costs['usage_complete']
                    and native_success is not None and grading.get('actor_was_closed') is True
                    and type(processes.get('actor')) is int and type(processes.get('score')) is int
                    and processes.get('actor') == processes.get('score') == 0
                    and implementation_present and exposure['measured']
                    and (directory / 'trace.json').is_file())
        native_complete = (actor is not None and actor.get('status') in MEASURED_STATUSES
                           and actor.get('world_closed') is True and costs['usage_complete']
                           and native_success is not None and grading.get('actor_was_closed') is True
                           and type(processes.get('actor')) is int and type(processes.get('score')) is int
                           and processes.get('actor') == processes.get('score') == 0
                           and (directory / 'trace.json').is_file())
        if prefix is not None and not prefix['verified']:
            complete = native_complete = False
        expected_native_success = None
        if native_complete:
            limits = config['limits']
            consumed = config.get('prefix', {}).get('capsule', {}).get('consumed', {})
            budget_seconds = prefix['continuation_seconds'] if prefix else costs['actor_seconds']
            within = (not episode.get('actor_deadline_exceeded') and not actor.get('deadline_exceeded')
                      and not actor.get('token_allowance_exceeded')
                      and costs['total_tokens'] + consumed.get('usage', {}).get('total_tokens', 0)
                          <= limits['max_total_tokens']
                      and costs['generate_attempts'] + consumed.get('model_calls', 0) <= limits['max_model_calls']
                      and native_api_calls <= limits['max_api_calls']
                      and budget_seconds is not None
                      and budget_seconds <= limits['wall_seconds']
                      and len(actions) <= limits['max_steps']
                      and all(len(action['native_api_calls']) <= limits['max_api_calls_per_step']
                              for action in actions))
            expected_native_success = bool(native_success and within)
            if complete and environment_ok and record.get('run_error_type') is None:
                status, success = actor['status'], expected_native_success
        if (episode.get('status') != ('scored' if native_complete else 'incomplete')
                or episode.get('task_success') is not expected_native_success):
            raise ValueError('episode completion or task success differs from native evidence')
    if prefix is not None:
        costs['logical_native_api_calls'] = costs['native_api_calls']
        costs['reconstruction_native_api_calls'] = prefix['reconstruction_native_api_calls']
        costs['reconstruction_seconds'] = prefix['reconstruction_seconds']
        if costs['native_api_calls'] is not None:
            costs['native_api_calls'] -= prefix['reconstruction_native_api_calls']
        costs['known_partial_native_api_calls'] -= prefix['reconstruction_native_api_calls']
        costs['total_actor_seconds_including_reconstruction'] = costs['actor_seconds']
        costs['actor_seconds'] = prefix['continuation_seconds']
        costs['historical_prefix_usage'] = deepcopy(prefix['historical_consumed']['usage'])
        costs['logical_total_tokens'] = (costs['total_tokens'] + costs['historical_prefix_usage']['total_tokens']
                                        if costs['total_tokens'] is not None else None)
    return {**entry, 'task_id': task['task_id'], 'task_group_id': task['task_group_id'],
            'status': status, 'task_success': success, 'native_success': native_success,
            'costs': costs, 'memory': exposure, 'environment_identity_verified': environment_ok,
            **({'prefix': prefix} if prefix is not None else {}),
            'infrastructure_error_type': (record.get('run_error_type') or
                                           (actor.get('error_type') if actor else None))}


def _mean(values):
    return sum(values) / len(values) if values else None


def _comparison(records, arm, reference):
    index = {(row['task_id'], row['seed'], row['arm']): row for row in records
             if row['task_success'] is not None and row['costs']['usage_complete']}
    pairs = []
    for (task_id, seed, current), row in index.items():
        other = index.get((task_id, seed, reference))
        if current != arm or other is None:
            continue
        pair = {'task_id': task_id, 'task_group_id': row['task_group_id'], 'seed': seed,
                'success_delta': int(row['task_success']) - int(other['task_success']),
                'experience_delivered': bool(row['memory']['delivered_calls'])}
        for key in ('model_calls', 'native_api_calls', 'input_tokens', 'output_tokens',
                    'total_tokens', 'actor_seconds', 'model_seconds'):
            left, right = row['costs'][key], other['costs'][key]
            pair[key + '_delta'] = left - right if left is not None and right is not None else None
        pairs.append(pair)
    rows = []
    for task_id in sorted({pair['task_id'] for pair in pairs}):
        selected = [pair for pair in pairs if pair['task_id'] == task_id]
        row = {'task_id': task_id, 'task_group_id': selected[0]['task_group_id'],
               'paired_seeds': len(selected), 'exposed_pairs': sum(pair['experience_delivered'] for pair in selected)}
        for key in ('success_delta', 'model_calls_delta', 'native_api_calls_delta',
                    'input_tokens_delta', 'output_tokens_delta', 'total_tokens_delta',
                    'actor_seconds_delta', 'model_seconds_delta'):
            values = [pair[key] for pair in selected]
            row[key] = _mean(values) if all(value is not None for value in values) else None
        rows.append(row)
    groups = sorted({row['task_group_id'] for row in rows})
    result = {'reference_arm': reference, 'target_arm': arm, 'paired_episodes': len(pairs),
              'paired_tasks': len(rows), 'paired_groups': len(groups), 'tasks': rows,
              'exposed_pairs': sum(pair['experience_delivered'] for pair in pairs),
              'mean_task_success_delta': _mean([row['success_delta'] for row in rows]),
              'mean_group_success_delta': _mean([_mean([row['success_delta'] for row in rows
                   if row['task_group_id'] == group]) for group in groups])}
    for key in ('model_calls_delta', 'native_api_calls_delta', 'input_tokens_delta',
                'output_tokens_delta', 'total_tokens_delta', 'actor_seconds_delta', 'model_seconds_delta'):
        values = [row[key] for row in rows]
        result['mean_task_' + key] = (_mean(values) if all(value is not None for value in values) else None)
    return result


def analyze(out):
    """Verify archived identities and recompute costs and native final scores."""
    out = Path(out)
    plan, metadata = _read(out / 'plan.json'), _read(out / 'run.json')
    _check_plan(plan)
    if (metadata.get('schema') != RUN_SCHEMA or metadata.get('plan_sha256') != plan['plan_sha256']
            or re.fullmatch(r'[0-9a-f]{32}', metadata.get('run_id', '')) is None
            or metadata.get('run_sha256') != fingerprint(
                {key: value for key, value in metadata.items() if key != 'run_sha256'})):
        raise ValueError('archived run identity mismatch')
    for row in plan['code']:
        if _digest(out / 'implementation' / row['name']) != row['sha256']:
            raise ValueError('archived implementation snapshot changed')
    expected_ids = {entry['episode_id'] for entry in plan['schedule']}
    if (out / 'episodes').exists() and any(path.name not in expected_ids
                                         for path in (out / 'episodes').iterdir()):
        raise ValueError('unexpected episode outside the frozen schedule')
    records, missing, unsealed = [], [], []
    for entry in plan['schedule']:
        directory = out / 'episodes' / entry['episode_id']
        if not (directory / 'study-record.json').is_file():
            missing.append(entry['episode_id'])
            if directory.exists():
                unsealed.append(entry['episode_id'])
            continue
        records.append(_record(directory, plan, entry, metadata['run_id']))
    arms = {}
    for arm in ARMS:
        selected = [row for row in records if row['arm'] == arm]
        measured = [row for row in selected if row['task_success'] is not None]
        summary = {'episodes': len(selected), 'measured_episodes': len(measured),
                   'correct_episodes': sum(row['task_success'] for row in measured),
                   'episode_task_success_rate': _mean([row['task_success'] for row in measured]),
                   'status_counts': dict(Counter(row['status'] for row in selected)),
                   'usage_complete_episodes': sum(row['costs']['usage_complete'] for row in selected),
                   'opportunities': sum(row['memory']['opportunities'] for row in selected),
                   'delivered_calls': sum(row['memory']['delivered_calls'] for row in selected),
                   'dollars': None}
        for key in ('model_calls', 'generate_attempts', 'failed_model_calls'):
            summary[key] = sum(row['costs'][key] for row in selected)
        summary['known_partial_native_api_calls'] = sum(row['costs']['known_partial_native_api_calls']
                                                         for row in selected)
        summary['api_count_complete_episodes'] = sum(row['costs']['api_count_complete'] for row in selected)
        for key in ('input_tokens', 'output_tokens', 'total_tokens', 'actor_seconds', 'model_seconds',
                    'native_api_calls'):
            values = [row['costs'][key] for row in selected]
            summary[key] = sum(values) if selected and all(value is not None for value in values) else None
        for key in ('input_tokens', 'output_tokens', 'total_tokens'):
            summary['known_partial_' + key] = sum(row['costs']['known_partial_' + key] for row in selected)
        if 'prefixes' in plan:
            for key in ('reconstruction_native_api_calls', 'logical_native_api_calls',
                        'logical_total_tokens', 'reconstruction_seconds'):
                values = [row['costs'][key] for row in selected]
                summary[key] = sum(values) if selected and all(value is not None for value in values) else None
            summary['prefix_verified_episodes'] = sum(row['prefix']['verified'] for row in selected)
        arms[arm] = summary
    incomplete = bool(missing or any(row['task_success'] is None for row in records))
    exposed = sum(row['memory']['delivered_calls'] for row in records if row['arm'] in FORMATS)
    return {'status': 'incomplete' if incomplete else 'ok', 'plan_sha256': plan['plan_sha256'],
            'model_mode': plan['config']['model']['mode'], 'expected_episodes': len(plan['schedule']),
            'recorded_episodes': len(records), 'missing_episodes': missing,
            'unsealed_incomplete_episodes': unsealed, 'target_tasks': len(plan['tasks']['tasks']),
            'independent_groups': len({task['task_group_id'] for task in plan['tasks']['tasks']}),
            'repetitions_per_task': len(plan['config']['seeds']), 'arms': arms,
            'episodes': records,
            'paired_vs_no_memory': {arm: _comparison(records, arm, 'NO_MEMORY')
                                     for arm in ARMS if arm != 'NO_MEMORY'},
            'paired_vs_strong_reminder': {arm: _comparison(records, arm, 'STRONG_REMINDER')
                                           for arm in FORMATS},
            'paired_vs_raw': {arm: _comparison(records, arm, 'RAW_BOUND_EVENTS')
                              for arm in ('WORKFLOW', 'RULE')},
            'experience_effect': ('unmeasured_scripted' if plan['config']['model']['mode'] == 'scripted'
                                  else 'no_exposure' if not exposed else 'see_development_paired_diagnostics'),
            'selection_mode': 'manual_pinned_content', 'scope': _scope(plan['config']),
            **({'cost_scope': 'Continuation provider usage/API/time; historical prefix and reconstruction '
                              'overhead are separate. Complete logical paths debit historical prefix usage.'}
               if 'prefixes' in plan else {})}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('freeze')
    for name in ('bank', 'sources', 'tasks', 'config', 'out'):
        create.add_argument('--' + name, type=Path, required=True)
    prefix = commands.add_parser('prepare-prefix')
    prefix.add_argument('--episode', type=Path, required=True)
    prefix.add_argument('--before-call', type=int, required=True)
    prefix.add_argument('--out', type=Path, required=True)
    prefix.add_argument('--replay-wall-seconds', type=int, default=120)
    check = commands.add_parser('audit')
    check.add_argument('--plan', type=Path, required=True)
    execute = commands.add_parser('run')
    execute.add_argument('--plan', type=Path, required=True)
    execute.add_argument('--out', type=Path, required=True)
    report = commands.add_parser('analyze')
    report.add_argument('--run', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'prepare-prefix':
            result = prepare_prefix(args.episode, args.before_call, args.out, args.replay_wall_seconds)
        elif args.command == 'freeze':
            plan = freeze(_read(args.bank), args.sources, _read(args.tasks), _read(args.config))
            _write(args.out, plan)
            result = {'status': 'ok', 'plan_sha256': plan['plan_sha256'], 'episodes': len(plan['schedule'])}
        elif args.command == 'audit':
            result = audit(_read(args.plan))
        elif args.command == 'run':
            result = run(_read(args.plan), args.out)
        else:
            result = analyze(args.run)
    except (ValueError, OSError, KeyError, TypeError, RecursionError, subprocess.SubprocessError) as exc:
        print(json.dumps({'status': 'failed', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result.get('status') == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
