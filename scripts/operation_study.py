"""Frozen, paired FIRE operation-memory comparisons with host-owned grading.

Factories are trusted Python integrations, not a sandbox. Only public task fields
are passed to them; labels stay on the runner's scoring side of that interface.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, is_dataclass
import hashlib
import importlib
import json
import math
from pathlib import Path
import random
import re
import sys
import time
from collections.abc import Mapping

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fire_operation_adapter import ObservedOperationModel, bind_core, _verdict
from scripts.operation_memory import (
    ADVISORY, BANK_SCHEMA, OperationRuntime, audit_bank, build_bank, fingerprint,
    render_item, select_operation, validate_bank,
)

CONFIG_SCHEMA = 'egab.operation_study_config.v1'
TASKS_SCHEMA = 'egab.operation_study_tasks.v1'
PLAN_SCHEMA = 'egab.operation_study_plan.v1'
EPISODE_SCHEMA = 'egab.operation_study_episode.v1'
ARMS = ('NO_MEMORY', 'STRONG_REMINDER', 'RAW_BOUND_EVENTS', 'WORKFLOW', 'RULE')
FORMATS = {'RAW_BOUND_EVENTS': 'raw', 'WORKFLOW': 'workflow', 'RULE': 'rule'}
REMINDER = ('\n\nVERIFICATION REMINDER:\nUse current observations to evaluate the claim. '
            'Search for missing evidence when useful, inspect results for relevance and '
            'coverage, and base the final answer on that evidence. All original actions '
            'and stopping rules remain available.\n')
PUBLIC_FIELDS = {'task_id', 'task_group_id', 'environment_id', 'split', 'claim'}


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


def _positive(value, *, zero=False):
    return type(value) is int and value >= (0 if zero else 1)


def _jsonable(value):
    """Retain native dataclass results; fail visibly on unsupported payloads."""
    if is_dataclass(value) and not isinstance(value, type):
        return _jsonable(asdict(value))
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError('recorded mapping keys must be strings')
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float and math.isfinite(value):
        return value
    raise TypeError('unsupported recorded payload: ' + type(value).__name__)


def _factory_file(reference):
    if (not isinstance(reference, str) or not re.fullmatch(
            r'[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*', reference)):
        raise ValueError('host_factory must be module:function')
    module, _ = reference.split(':')
    # Locate without importing: freeze/audit must not initialize a model provider.
    relative = Path(*module.split('.'))
    for entry in sys.path:
        base = Path(entry or '.')
        for candidate in (base / relative.with_suffix('.py'), base / relative / '__init__.py'):
            if candidate.is_file():
                return candidate.resolve()
    raise ValueError('factory Python source is not importable: ' + module)


def _validate_config(config):
    fields = {'schema', 'host_factory', 'factory_config', 'identity', 'native_kwargs',
              'seeds', 'max_memory_chars', 'limits', 'code_paths'}
    if (not isinstance(config, dict) or set(config) != fields
            or config['schema'] != CONFIG_SCHEMA
            or not isinstance(config['factory_config'], dict)):
        raise ValueError('invalid study config fields')
    fingerprint(config)
    identity = config['identity']
    if (not isinstance(identity, dict)
            or set(identity) != {'host', 'model', 'search', 'environment_id', 'synthetic'}
            or any(not _text(identity[k]) for k in ('host', 'model', 'search', 'environment_id'))
            or type(identity['synthetic']) is not bool):
        raise ValueError('identify the host, model, search, environment and synthetic status')
    native = config['native_kwargs']
    if (not isinstance(native, dict)
            or set(native) != {'max_steps', 'max_retries', 'diverse_prompt', 'tolerance'}
            or not _positive(native['max_steps']) or not _positive(native['max_retries'], zero=True)
            or not _positive(native['tolerance']) or type(native['diverse_prompt']) is not bool):
        raise ValueError('freeze all four native FIRE settings explicitly')
    seeds, limits = config['seeds'], config['limits']
    if (not isinstance(seeds, list) or not seeds or any(type(seed) is not int for seed in seeds)
            or len(set(seeds)) != len(seeds)
            or not _positive(config['max_memory_chars'])
            or not isinstance(limits, dict) or set(limits) != {'max_model_calls', 'max_search_calls'}
            or not _positive(limits['max_model_calls'])
            or not _positive(limits['max_search_calls'], zero=True)):
        raise ValueError('invalid seeds, memory allowance or common call limits')
    paths = config['code_paths']
    if not isinstance(paths, list) or any(not _text(path) for path in paths):
        raise ValueError('code_paths must list additional host/provider/parser source files')


def _validate_tasks(tasks, bank, config):
    if (not isinstance(tasks, dict) or set(tasks) != {'schema', 'tasks'}
            or tasks['schema'] != TASKS_SCHEMA or not isinstance(tasks['tasks'], list)
            or not tasks['tasks']):
        raise ValueError('invalid study tasks')
    items, seen = {item['item_id']: item for item in bank['items']}, set()
    source_tasks = {task for item in bank['items'] for task in item['source_task_ids']}
    source_groups = {group for item in bank['items'] for group in item['source_group_ids']}
    for task in tasks['tasks']:
        if (not isinstance(task, dict) or set(task) != {'public', 'private_label', 'item_id'}
                or not isinstance(task['public'], dict) or set(task['public']) != PUBLIC_FIELDS
                or any(not _text(value) for value in task['public'].values())
                or type(task['private_label']) is not bool):
            raise ValueError('tasks need exact public fields, a private boolean label and pinned item_id')
        public = task['public']
        if (public['task_id'] in seen or public['split'] not in
                ('development', 'evaluation', 'confirmation')
                or public['environment_id'] != config['identity']['environment_id']):
            raise ValueError('duplicate task or inconsistent split/environment')
        seen.add(public['task_id'])
        item = items.get(task['item_id'])
        if item is None or item['kind'] != 'observed_workflow' or 'decision' not in item['phases']:
            raise ValueError('pin an observed workflow available in the decision phase')
        if (public['task_id'] in source_tasks or public['task_group_id'] in source_groups
                or public['environment_id'] != item['environment_id']):
            raise ValueError('source/target overlap or environment mismatch')
        for format in FORMATS.values():
            if len(ADVISORY + render_item(item, format)) > config['max_memory_chars']:
                raise ValueError('all three complete formats must fit the same memory budget')
    if len(REMINDER) > config['max_memory_chars']:
        raise ValueError('reminder exceeds memory budget')
    # Splits cannot contain alternate instances of one task group.
    groups = {}
    for task in tasks['tasks']:
        public = task['public']
        if groups.setdefault(public['task_group_id'], public['split']) != public['split']:
            raise ValueError('task group spans multiple target splits')


def freeze(bank, sources, tasks, config):
    """Create a JSON plan without importing the factory or invoking any models."""
    bank, tasks, config = deepcopy(bank), deepcopy(tasks), deepcopy(config)
    validate_bank(bank)
    audited = audit_bank(bank, sources)
    if audited['status'] != 'ok':
        raise ValueError('source audit failed: ' + '; '.join(audited['errors']))
    _validate_config(config)
    _validate_tasks(tasks, bank, config)
    factory_path = _factory_file(config['host_factory'])
    config['code_paths'] = [str(Path(path).resolve()) for path in config['code_paths']]
    code_paths = {factory_path, Path(__file__).resolve(),
                  Path(sys.modules[OperationRuntime.__module__].__file__).resolve(),
                  Path(sys.modules[bind_core.__module__].__file__).resolve(),
                  Path(__file__).with_name('fire_memory_conditions.py').resolve(),
                  *map(Path, config['code_paths'])}
    schedule = []
    for index, task in enumerate(tasks['tasks']):
        for repeat, seed in enumerate(config['seeds']):
            order = list(ARMS)
            random.Random(f'{index}:{seed}').shuffle(order)
            for arm in order:
                schedule.append({'episode_id': f'episode-{len(schedule) + 1:06d}',
                                 'task_index': index, 'repeat': repeat, 'seed': seed, 'arm': arm})
    plan = {'schema': PLAN_SCHEMA, 'arms': list(ARMS), 'bank': bank, 'tasks': tasks,
            'config': config, 'source_root': str(Path(sources).resolve()),
            'factory_source': str(factory_path),
            'code': [{'path': str(path), 'sha256': _digest(path)} for path in sorted(code_paths)],
            'schedule': schedule,
            'selection_mode': 'manual_pinned_content', 'exposure_phase': 'decision',
            'score': 'exact_boolean_accepted_final', 'source_audit': audited}
    plan['plan_sha256'] = fingerprint(plan)
    return plan


def audit(plan):
    """Recompute the entire freeze contract, including source and executable hashes."""
    errors = []
    try:
        if (not isinstance(plan, dict) or plan.get('schema') != PLAN_SCHEMA
                or plan.get('plan_sha256') != fingerprint(
                    {key: value for key, value in plan.items() if key != 'plan_sha256'})):
            raise ValueError('plan hash mismatch')
        expected = freeze(plan['bank'], plan['source_root'], plan['tasks'], plan['config'])
        if expected != plan:
            raise ValueError('frozen source, code, config or schedule changed')
    except (ValueError, OSError, KeyError, TypeError, RecursionError) as exc:
        errors.append(str(exc))
    return {'status': 'failed' if errors else 'ok', 'errors': errors,
            'plan_sha256': plan.get('plan_sha256') if isinstance(plan, dict) else None}


class StudyRuntime(OperationRuntime):
    """Use one manually pinned candidate; retain all normal eligibility gates."""

    def __init__(self, bank, task, arm, max_chars):
        public = task['public']
        super().__init__(bank, **{key: public[key] for key in
                         ('task_id', 'task_group_id', 'environment_id')},
                         query='', max_chars=max_chars, format=FORMATS.get(arm, 'rule'),
                         split=public['split'])
        self.arm = arm
        item = next(item for item in bank['items'] if item['item_id'] == task['item_id'])
        self.pinned = {'schema': BANK_SCHEMA, 'items': [deepcopy(item)]}
        self.pinned['bank_sha256'] = fingerprint(self.pinned)
        self.query = render_item(item, 'rule')

    def _emit(self, kind, **data):
        if kind == 'executed' and data.get('error_type') == 'BudgetStop':
            kind = 'blocked'
            data.update(executed=False, blockage='study_call_budget')
        return super()._emit(kind, **data)

    def _select(self, state):
        if state['phase'] == 'decision' and self.arm in FORMATS:
            selection = select_operation(self.pinned, state, self.query,
                                         max_chars=self.max_chars, format=self.format)
        else:
            brief = REMINDER if self.arm == 'STRONG_REMINDER' and state['phase'] == 'decision' else ''
            selection = {'status': 'reminder' if brief else 'fallback', 'selected': None,
                         'brief': brief, 'decisions': [], 'format': None, 'condition_gate': True,
                         'bank_sha256': self.pinned['bank_sha256']}
        selection.update(study_bank_sha256=self.bank['bank_sha256'],
                         selection_mode='manual_pinned_content', arm=self.arm)
        return selection


class BudgetStop(BaseException):
    """Cross native retry handlers without another paid call after the ceiling."""


class _MeteredModel:
    def __init__(self, delegate, calls, limit):
        self.delegate, self.calls, self.limit = delegate, calls, limit

    def __getattr__(self, name):
        return getattr(self.delegate, name)

    def generate(self, prompt):
        if len(self.calls) >= self.limit:
            raise BudgetStop('max_model_calls')
        record = {'call_id': f'c{len(self.calls) + 1:06d}', 'prompt': prompt,
                  'status': 'started', 'response': None, 'usage': None}
        self.calls.append(record)
        started = time.monotonic()
        try:
            result = self.delegate.generate(prompt)
            response, usage = result
            record.update(status='returned', response=_jsonable(response), usage=_jsonable(usage))
            return result
        except BaseException as exc:
            record.update(status='error', error_type=type(exc).__name__, error=str(exc))
            raise
        finally:
            record['elapsed_seconds'] = time.monotonic() - started


def _usage(calls):
    measured = [record['usage'] for record in calls if isinstance(record['usage'], dict)
                and all(type(record['usage'].get(key)) is int and record['usage'][key] >= 0
                        for key in ('input_tokens', 'output_tokens'))]
    return {'model_calls': len(calls), 'usage_complete': len(measured) == len(calls),
            'calls_with_usage': len(measured),
            'input_tokens': sum(value['input_tokens'] for value in measured) if len(measured) == len(calls) else None,
            'output_tokens': sum(value['output_tokens'] for value in measured) if len(measured) == len(calls) else None,
            'known_input_tokens': sum(value['input_tokens'] for value in measured),
            'known_output_tokens': sum(value['output_tokens'] for value in measured)}


def _episode(plan, entry, out, factory):
    config, task = plan['config'], plan['tasks']['tasks'][entry['task_index']]
    public = task['public']
    runtime = StudyRuntime(plan['bank'], task, entry['arm'], config['max_memory_chars'])
    calls, searches, host, native_result = [], [], None, None
    record = {'schema': EPISODE_SCHEMA, 'plan_sha256': plan['plan_sha256'], **entry,
              'task_id': public['task_id'], 'task_group_id': public['task_group_id'],
              'split': public['split'], 'status': 'infrastructure_error', 'score': None,
              'task_success': None,
              'accepted_answer': None, 'error': None}
    started = time.monotonic()
    try:
        host = factory(task=deepcopy(public), seed=entry['seed'], out=out,
                       config=deepcopy(config['factory_config']))
        if (not isinstance(host, Mapping) or host.get('identity') != config['identity']
                or not all(key in host for key in ('core', 'model', 'search', 'parse'))
                or not callable(host['search']) or not callable(host['parse'])):
            raise ValueError('factory contract or identity mismatch')
        delegate = _MeteredModel(host['model'], calls, config['limits']['max_model_calls'])

        def search(*args, **kwargs):
            if len(searches) >= config['limits']['max_search_calls']:
                raise BudgetStop('max_search_calls')
            event = {'search_id': f's{len(searches) + 1:06d}', 'args': _jsonable(args),
                     'kwargs': _jsonable(kwargs), 'status': 'started', 'observation': None}
            searches.append(event)
            search_started = time.monotonic()
            try:
                result = host['search'](*args, **kwargs)
                event.update(status='returned', observation=_jsonable(result))
                return result
            except BaseException as exc:
                event.update(status='error', error_type=type(exc).__name__, error=str(exc))
                raise
            finally:
                event['elapsed_seconds'] = time.monotonic() - search_started

        model = ObservedOperationModel(delegate, runtime, host['parse'], host_state=host.get('host_state'))
        core = bind_core(host['core'], model, search)
        result = core.verify_atomic_claim(public['claim'], model, **deepcopy(config['native_kwargs']))
        native_result = _jsonable(result)
        if not isinstance(result, (tuple, list)) or not result:
            raise ValueError('native verify must return its final-answer tuple')
        answer = result[0]
        value = answer.get('answer') if isinstance(answer, Mapping) else getattr(answer, 'answer', None)
        verdict = _verdict(value)
        record['accepted_answer'] = verdict
        record['status'] = 'completed' if verdict is not None else 'no_accepted_answer'
        if verdict is not None:
            record['score'] = verdict == str(task['private_label']).lower()
            record['task_success'] = record['score']
        elif any(row['status'] == 'error' for row in calls + searches):
            record.update(status='infrastructure_error',
                          error={'type': 'HostCallFailure', 'message': 'native loop returned no answer after a call failure'})
        else:
            record['task_success'] = False
    except BudgetStop as exc:
        record.update(status='budget_exhausted', task_success=False,
                      error={'type': 'BudgetStop', 'message': str(exc)})
    except (KeyboardInterrupt, SystemExit) as exc:
        record.update(status='interrupted', error={'type': type(exc).__name__, 'message': str(exc)})
        raise
    except BaseException as exc:
        record['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        close_interrupt = None
        if isinstance(host, Mapping) and callable(host.get('close')):
            try:
                host['close']()
            except (KeyboardInterrupt, SystemExit) as exc:
                record.update(status='interrupted', score=None, task_success=None,
                              error={'type': type(exc).__name__, 'message': 'close: ' + str(exc)})
                close_interrupt = exc
            except BaseException as exc:
                record.update(status='infrastructure_error', score=None, task_success=None,
                              error={'type': type(exc).__name__, 'message': 'close: ' + str(exc)})
        record.update(elapsed_seconds=time.monotonic() - started, costs=_usage(calls),
                      search_calls=len(searches), sink_errors=deepcopy(runtime.sink_errors),
                      failed_model_calls=sum(row['status'] == 'error' for row in calls),
                      failed_search_calls=sum(row['status'] == 'error' for row in searches))
        _write(out / 'model-calls.json', calls)
        _write(out / 'search-calls.json', searches)
        _write(out / 'memory-events.json', runtime.events)
        _write(out / 'native-result.json', native_result)
        record['artifacts'] = {name: _digest(out / name) for name in
                               ('model-calls.json', 'search-calls.json', 'memory-events.json', 'native-result.json')}
        record['episode_sha256'] = fingerprint(record)
        _write(out / 'episode.json', record)
        if close_interrupt is not None:
            raise close_interrupt
    return record


def run(plan, out):
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError('output path already exists: ' + str(out))
    checked = audit(plan)
    if checked['status'] != 'ok':
        raise ValueError('plan audit failed: ' + '; '.join(checked['errors']))
    module, name = plan['config']['host_factory'].split(':')
    factory = getattr(importlib.import_module(module), name)
    if not callable(factory):
        raise ValueError('host_factory is not callable')
    # Import resolution must agree with the source frozen without imports.
    loaded = Path(sys.modules[module].__file__).resolve()
    if str(loaded) != plan['factory_source'] or _digest(loaded) != _digest(_factory_file(plan['config']['host_factory'])):
        raise ValueError('imported factory source differs from frozen source')
    checked = audit(plan)
    if checked['status'] != 'ok':
        raise ValueError('code changed while importing factory')
    out.mkdir()
    _write(out / 'plan.json', plan)
    episodes = out / 'episodes'
    episodes.mkdir()
    for entry in plan['schedule']:
        episode_out = episodes / entry['episode_id']
        episode_out.mkdir()
        _episode(plan, entry, episode_out, factory)
    report = analyze(out)
    _write(out / 'report.json', report)
    return report


def _mean(values):
    return sum(values) / len(values) if values else None


def _comparison(records, arm, seeds, reference='NO_MEMORY'):
    rows = []
    for task_id in sorted({record['task_id'] for record in records}):
        task_rows = [record for record in records if record['task_id'] == task_id]
        lookup = {(row['arm'], row['seed']): row for row in task_rows}
        pairs = [(lookup.get((reference, seed)), lookup.get((arm, seed))) for seed in seeds]
        if not all(base is not None and target is not None and base['task_success'] is not None
                   and target['task_success'] is not None for base, target in pairs):
            continue
        deltas = [int(target['task_success']) - int(base['task_success']) for base, target in pairs]
        costs = {}
        for key in ('input_tokens', 'output_tokens', 'model_calls'):
            values = [(base['costs'][key], target['costs'][key]) for base, target in pairs]
            costs[key + '_delta'] = (_mean([target - base for base, target in values])
                                     if all(base is not None and target is not None for base, target in values) else None)
        for key in ('search_calls', 'elapsed_seconds'):
            costs[key + '_delta'] = _mean([target[key] - base[key] for base, target in pairs])
        rows.append({'task_id': task_id, 'task_group_id': task_rows[0]['task_group_id'],
                     'success_delta': _mean(deltas),
                     'helped_repeats': sum(delta > 0 for delta in deltas),
                     'harmed_repeats': sum(delta < 0 for delta in deltas), **costs})
    groups = sorted({row['task_group_id'] for row in rows})
    group_deltas = [_mean([row['success_delta'] for row in rows if row['task_group_id'] == group])
                    for group in groups]
    result = {'reference_arm': reference, 'target_arm': arm,
            'paired_tasks': len(rows), 'paired_groups': len(groups), 'tasks': rows,
            'helped_tasks': sum(row['success_delta'] > 0 for row in rows),
            'harmed_tasks': sum(row['success_delta'] < 0 for row in rows),
            'mean_task_success_delta': _mean([row['success_delta'] for row in rows]),
            'mean_group_success_delta': _mean(group_deltas)}
    for key in ('input_tokens_delta', 'output_tokens_delta', 'model_calls_delta',
                'search_calls_delta', 'elapsed_seconds_delta'):
        values = [row[key] for row in rows]
        result['mean_task_' + key] = _mean(values) if all(value is not None for value in values) else None
    return result


def analyze(out):
    """Read only complete, plan-matching episode records; missing is never a loss."""
    out = Path(out)
    plan = _read(out / 'plan.json')
    # Analysis remains possible after external source/code paths move. Integrity
    # here is of the archived plan and records, not a new executable-code audit.
    if (plan.get('schema') != PLAN_SCHEMA or plan.get('plan_sha256') != fingerprint(
            {key: value for key, value in plan.items() if key != 'plan_sha256'})):
        raise ValueError('archived plan hash mismatch')
    records, missing = [], []
    for entry in plan['schedule']:
        path = out / 'episodes' / entry['episode_id'] / 'episode.json'
        if not path.is_file():
            missing.append(entry['episode_id'])
            continue
        record = _read(path)
        public = plan['tasks']['tasks'][entry['task_index']]['public']
        if (record.get('schema') != EPISODE_SCHEMA
                or record.get('plan_sha256') != plan['plan_sha256']
                or any(record.get(key) != value for key, value in entry.items())
                or any(record.get(key) != public[key] for key in ('task_id', 'task_group_id', 'split'))
                or record.get('episode_sha256') != fingerprint(
                    {key: value for key, value in record.items() if key != 'episode_sha256'})
                or (record.get('score') is not None and type(record['score']) is not bool)
                or ((record['score'] is not None) != (record['status'] == 'completed'))
                or (record.get('task_success') is not None and type(record['task_success']) is not bool)):
            raise ValueError('episode does not match its frozen plan: ' + entry['episode_id'])
        expected_score = (record['accepted_answer'] == str(plan['tasks']['tasks'][entry['task_index']]['private_label']).lower()
                          if record['status'] == 'completed' else None)
        if (record['score'] != expected_score or (record['status'] == 'completed'
                and (record['accepted_answer'] not in ('true', 'false') or record['task_success'] != expected_score))):
            raise ValueError('recorded score does not match private grading')
        for name in ('model-calls.json', 'search-calls.json', 'memory-events.json', 'native-result.json'):
            if _digest(path.parent / name) != record.get('artifacts', {}).get(name):
                raise ValueError('episode artifact changed: ' + entry['episode_id'] + '/' + name)
        calls, searches = [_read(path.parent / name) for name in ('model-calls.json', 'search-calls.json')]
        expected_success = (expected_score if record['status'] == 'completed' else
                            False if record['status'] in ('no_accepted_answer', 'budget_exhausted') else None)
        if record['task_success'] is not expected_success:
            raise ValueError('task success does not match episode completion status')
        if (record['costs'] != _usage(calls) or record['search_calls'] != len(searches)
                or record['failed_model_calls'] != sum(call['status'] == 'error' for call in calls)
                or record['failed_search_calls'] != sum(search['status'] == 'error' for search in searches)):
            raise ValueError('cost record does not match actual calls')
        records.append(record)
    arms = {}
    for arm in ARMS:
        selected = [row for row in records if row['arm'] == arm]
        scored = [row for row in selected if row['score'] is not None]
        measured = [row for row in selected if row['task_success'] is not None]
        arms[arm] = {'episodes': len(selected), 'scored_episodes': len(scored),
                     'correct_episodes': sum(row['score'] for row in scored),
                     'measured_episodes': len(measured),
                     'episode_task_success_rate': _mean([row['task_success'] for row in measured]),
                     'status_counts': dict(Counter(row['status'] for row in selected)),
                     'usage_complete_episodes': sum(row['costs']['usage_complete'] for row in selected),
                     'model_calls': sum(row['costs']['model_calls'] for row in selected),
                     'search_calls': sum(row['search_calls'] for row in selected),
                     'failed_model_calls': sum(row['failed_model_calls'] for row in selected),
                     'failed_search_calls': sum(row['failed_search_calls'] for row in selected),
                     'elapsed_seconds': sum(row['elapsed_seconds'] for row in selected)}
        for key in ('input_tokens', 'output_tokens'):
            values = [row['costs'][key] for row in selected]
            arms[arm][key] = sum(values) if len(selected) and all(value is not None for value in values) else None
    incomplete = missing or any(row['status'] != 'completed' for row in records)
    return {'status': 'incomplete' if incomplete else 'ok', 'plan_sha256': plan['plan_sha256'],
            'synthetic': plan['config']['identity']['synthetic'],
            'selection_mode': plan['selection_mode'], 'expected_episodes': len(plan['schedule']),
            'recorded_episodes': len(records), 'missing_episodes': missing,
            'independent_tasks': len(plan['tasks']['tasks']),
            'independent_groups': len({task['public']['task_group_id'] for task in plan['tasks']['tasks']}),
            'repetitions_per_task': len(plan['config']['seeds']), 'arms': arms,
            'paired_vs_no_memory': {arm: _comparison(records, arm, plan['config']['seeds'])
                                    for arm in ARMS if arm != 'NO_MEMORY'},
            'paired_vs_strong_reminder': {arm: _comparison(records, arm, plan['config']['seeds'], 'STRONG_REMINDER')
                                          for arm in FORMATS},
            'paired_vs_raw': {arm: _comparison(records, arm, plan['config']['seeds'], 'RAW_BOUND_EVENTS')
                              for arm in ('WORKFLOW', 'RULE')},
            'performance_improvement': 'unmeasured' if plan['config']['identity']['synthetic'] else 'see_paired_results',
            'scope': ('Pinned-content diagnostic. Repeats are not independent tasks. Missing/infrastructure '
                      'pairs excluded; no-answer and budget-exhausted episodes count as failed completion.')}


def demo(out):
    root = Path(__file__).resolve().parents[1] / 'examples' / 'operation-memory'
    if not root.is_dir():
        root = Path(sys.prefix) / 'examples' / 'operation-memory'
    bank = build_bank(_read(root / 'drafts.json'), root)
    plan = freeze(bank, root, _read(root / 'study-tasks.json'), _read(root / 'study-config.json'))
    return run(plan, out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('freeze', help='Freeze source-bound items, targets, host identity and budgets')
    for name in ('bank', 'sources', 'tasks', 'config', 'out'):
        create.add_argument('--' + name, type=Path, required=True)
    check = commands.add_parser('audit', help='Recheck frozen content and code without model setup')
    check.add_argument('--plan', type=Path, required=True)
    execute = commands.add_parser('run', help='Run each frozen arm with a fresh external host factory')
    execute.add_argument('--plan', type=Path, required=True)
    execute.add_argument('--out', type=Path, required=True)
    report = commands.add_parser('analyze', help='Report paired task/group outcomes and actual call costs')
    report.add_argument('--run', type=Path, required=True)
    sample = commands.add_parser('demo', help='Run five synthetic arms locally; no provider calls')
    sample.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'freeze':
            plan = freeze(_read(args.bank), args.sources, _read(args.tasks), _read(args.config))
            _write(args.out, plan)
            result = {'status': 'ok', 'plan_sha256': plan['plan_sha256'], 'episodes': len(plan['schedule'])}
        elif args.command == 'audit':
            result = audit(_read(args.plan))
        elif args.command == 'run':
            result = run(_read(args.plan), args.out)
        elif args.command == 'analyze':
            result = analyze(args.run)
        else:
            result = demo(args.out)
    except (ValueError, OSError, TypeError, KeyError, ImportError, AttributeError, RecursionError) as exc:
        print(json.dumps({'status': 'failed', 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result.get('status') == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
