"""Freeze a four-arm content diagnostic from untouched bare baseline prefixes.

This v2 wrapper reuses the strict v1 docs-only replay capsule. It does not
change the older memory gate or provide a live comparison runner.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import appworld_episode as episode
from scripts import appworld_prefix as prefix
from scripts import appworld_study as study
from scripts.operation_memory import fingerprint

SCHEMA = 'egab.appworld_content_protocol.v2'
SPEC_SCHEMA = 'egab.appworld_content_spec.v2'
TEXT_SCHEMA = 'egab.appworld_content_text.v2'
ARMS = ('NO_MEMORY', 'GENERIC_REMINDER', 'DOC_STRATEGY', 'SOURCE_EXPERIENCE')
SCOPE = (
    'Known train/development tasks with manually composed, pinned advice. '
    'No automatic extraction, selection, blind confirmation or generalization claim. '
    'DOC_STRATEGY and SOURCE_EXPERIENCE share the exact same body; their contrast '
    'identifies only visible source-label framing, not history-exclusive content. '
    'Offline preflight constructs requests but makes no provider calls or scores.')
POLICIES = {
    'delivery': 'One opportunity at the first continuation request in every arm; advice is '
                'appended to a copied last user message and never to native persistent history.',
    'budget': 'Historical calls, steps, API calls and complete provider tokens count against '
              'the original caps. Rebuilding is separate. Continuation wall is newly fixed.',
    'retries': 0,
    'failure': 'Retain all eight planned entries and every attempt. Normal task failures stay '
               'in the denominator. Stop subsequent entries on infrastructure, provider, '
               'identity or missing-usage failure; no replacement, model switch or reselection.',
    'model': 'Require the original configured response model. Environment seed only; '
             'provider sampling is uncontrolled and no provider seed is claimed.',
    'outcomes': ['native task_success and passed/total', 'continuation model calls',
                 'continuation execute/API calls', 'complete provider usage including advice',
                 'new documentation and response bytes', 'reconstruction cost separately'],
    'scoring': 'A later live runner must close each actor then use an independent native '
               'scorer. Only aggregate scores enter analysis; no private tests inform actors.',
    'estimands': {
        'strategy_vs_controls': 'Each strategy versus NO_MEMORY and GENERIC_REMINDER tests '
                                'this concrete advice package, conditional on the fixed prefix.',
        'source_vs_doc': 'Same body with different source labels tests framing only.',
        'negative_regression': 'Keep aa8502b_2, whose natural baseline already batches.',
    },
    'reserved_fire_records_used': 0,
}
_SPEC_FIELDS = {'schema', 'baseline_plan_path', 'baseline_audit_path', 'source_plan_path', 'source_audit_path',
                'guard_helper_path', 'content_path', 'environment', 'limits',
                'replay_wall_seconds', 'before_call', 'targets'}
_PLAN_FIELDS = {'schema', 'scope', 'policies', 'arms', 'environment', 'limits',
                'replay_wall_seconds', 'source_tasks', 'source_plan_sha256',
                'baseline_plan_sha256', 'prefix_source_kind', 'targets', 'content',
                'rendered', 'schedule', 'guard_helper_path', 'identities', 'inputs', 'plan_sha256'}
_INPUT_FIELDS = {'spec_path', 'baseline_plan_path', 'baseline_audit_path',
                 'source_plan_path', 'source_audit_path', 'content_path'}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write('\n')


def _identity(path, name):
    path = Path(path).absolute()
    return {'name': name, 'path': str(path), 'sha256': episode.digest(path)}


def _sealed(value, key='plan_sha256'):
    if (not isinstance(value, dict) or not prefix._hash(value.get(key))
            or value[key] != fingerprint({k: v for k, v in value.items() if k != key})):
        raise ValueError('invalid ' + key + ' fingerprint')


def _baseline_origin(directory, before_call, baseline, audit):
    """Bind prefix inputs/outputs to the prior audit without opening any suffix."""
    directory = Path(directory)
    task_id = directory.name
    if (audit.get('status') != 'ok' or audit.get('plan_sha256') != baseline['plan_sha256']):
        raise ValueError('baseline artifact audit differs from its original plan')
    hashes = audit['artifact_hashes']['runs']
    names = ['config.json', 'public-task.json', 'implementation.json']
    names.extend(f'calls/{i:03d}/{name}' for i in range(1, before_call)
                 for name in ('request.json', 'response.json', 'timing.json'))
    names.append(f'calls/{before_call:03d}/request.json')
    for name in names:
        if episode.digest(directory / name) != hashes.get(task_id + '/' + name):
            raise ValueError('original baseline artifact differs: ' + name)


def _data_binding(environment, identities):
    """The effective data and code paths must be the paths whose hashes we audit."""
    root = Path(environment['root'])
    source = Path(environment['source']).resolve()
    for row in identities['data']:
        if (not row['name'].startswith('data/')
                or (root / row['name']).resolve() != Path(row['path']).resolve()):
            raise ValueError('effective runtime data differs from the original baseline tree')
    for row in identities['code']:
        if row['name'].startswith('native/') and (source / row['name'][7:]).resolve() != Path(row['path']).resolve():
            raise ValueError('effective native source differs from its frozen code tree')
    if environment['python'] != identities['interpreter']['path']:
        raise ValueError('effective interpreter differs from its frozen identity')


def _source_evidence(source, audit, source_root):
    allowed = {str(Path(r['path']).resolve()): r['sha256'] for r in source['provenance']
               if Path(r['path']).resolve().is_relative_to(source_root)}
    for record in audit['records']:
        if record['policy'] == 'batch-membership':
            for name in ('input.json', 'action.json', 'result.json'):
                allowed[str(source_root / 'runs' / record['run_id'] / name)] = record['artifact_hashes'][name]
    allowed[str(source_root / 'audit.json')] = episode.digest(source_root / 'audit.json')
    return allowed


def create_bare_prefix(directory, before_call, baseline_plan):
    """Read only the completed prefix and pending request, never the suffix/score."""
    _sealed(baseline_plan)
    if (baseline_plan.get('schema') != 'egab.appworld_bulk_target_baselines.v1'
            or baseline_plan.get('arm') != 'NO_MEMORY'
            or type(before_call) is not int or before_call < 2):
        raise ValueError('requires a frozen bare no-memory baseline and completed prefix')
    directory, count = Path(directory), before_call - 1
    config, public = read(directory / 'config.json'), read(directory / 'public-task.json')
    episode.validate(config)
    rows = [row for row in baseline_plan['configs'] if row['task_id'] == config['task_id']]
    if (len(rows) != 1 or rows[0]['config'] != config or 'memory' in config or 'prefix' in config
            or public.get('task_id') != config['task_id']):
        raise ValueError('bare prefix source differs from its original frozen baseline config')
    actions = []
    with (directory / 'actions.jsonl').open(encoding='utf-8') as stream:
        for index in range(count):
            line = stream.readline()
            if not line:
                raise ValueError('missing completed prefix action')
            action = json.loads(line)
            if (not isinstance(action, dict)
                    or set(action) != prefix._ACTION_FIELDS | prefix._IGNORED_ACTION_FIELDS
                    or action['model_call_index'] != index + 1
                    or action['event_id'] != f'execute-{index + 1:03d}'):
                raise ValueError('prefix actions must be ordered original native executes')
            actions.append(action)
    steps, namespace, names = [], {}, set()
    for index, action in enumerate(actions, 1):
        folder = directory / 'calls' / f'{index:03d}'
        steps.append({'request': read(folder / 'request.json'),
                      'raw_response': read(folder / 'response.json'),
                      'action': {k: deepcopy(v) for k, v in action.items()
                                 if k not in prefix._IGNORED_ACTION_FIELDS},
                      'timing': read(folder / 'timing.json'),
                      'action_seconds': action['elapsed_seconds']})
        _, assigned = prefix._docs_code(action['arguments']['code'], namespace)
        names.update(assigned)
    model = {k: deepcopy(v) for k, v in config['model'].items() if k != 'responses'}
    pending = read(directory / 'calls' / f'{before_call:03d}' / 'request.json')
    uses = [prefix._usage(step['raw_response']) for step in steps]
    usage = {k: sum(item[k] for item in uses) for k in uses[0]}
    prefix._request(pending, model, config['limits'], usage['total_tokens'])
    capsule = {'schema': prefix.SCHEMA, 'task_id': config['task_id'], 'seed': config['seed'],
               'public_task': public, 'source_arm': 'NO_MEMORY',
               'source_plan_sha256': baseline_plan['plan_sha256'],
               'source_implementation': read(directory / 'implementation.json'),
               'source_model': model, 'source_limits': deepcopy(config['limits']),
               'steps': steps, 'next_messages': deepcopy(pending.get('messages', pending.get('input'))),
               'consumed': {'model_calls': count, 'steps': count,
                            'native_api_calls': sum(len(a['native_api_calls']) for a in actions),
                            'usage': usage}, 'namespace_names': sorted(names)}
    capsule['prefix_sha256'] = fingerprint(capsule)
    prefix.validate_prefix(capsule)
    native = {row['name'].removeprefix('native/'): row['sha256']
              for row in baseline_plan['code'] if row['name'].startswith('native/')}
    implementation = capsule['source_implementation']
    adapter = [row for row in baseline_plan['code']
               if row['name'] == 'egab/scripts/appworld_episode.py']
    if (len(adapter) != 1 or implementation['adapter_sha256'] != adapter[0]['sha256']
            or any(native.get(k) != v for k, v in implementation['native_files'].items())):
        raise ValueError('original implementation differs from the frozen baseline identity')
    return capsule


def remaining(capsule, limits):
    prefix.validate_prefix(capsule)
    if (not isinstance(limits, dict) or set(limits) != prefix._LIMIT_FIELDS
            or any(type(v) is not int or v <= 0 for v in limits.values())
            or any(limits[k] != capsule['source_limits'][k] for k in limits if k != 'wall_seconds')):
        raise ValueError('continuation must preserve original non-wall budget caps')
    used = capsule['consumed']
    result = {'model_calls': limits['max_model_calls'] - used['model_calls'],
              'steps': limits['max_steps'] - used['steps'],
              'api_calls': limits['max_api_calls'] - used['native_api_calls'],
              'total_tokens': limits['max_total_tokens'] - used['usage']['total_tokens'],
              'wall_seconds': limits['wall_seconds']}
    if any(v <= 0 for v in result.values()):
        raise ValueError('continuation has exhausted a required budget')
    return result


class OneShotBrief:
    """Copy native inputs; consume the one opportunity only on actual submission."""

    def __init__(self, arm, brief, plan_sha256, task_id, sink):
        if (arm not in ARMS or not isinstance(brief, str)
                or (bool(brief) != (arm != 'NO_MEMORY'))
                or not prefix._hash(plan_sha256) or not prefix._text(task_id) or not callable(sink)):
            raise ValueError('invalid frozen one-shot advice identity')
        self.arm, self.brief, self.plan_sha256, self.task_id = arm, brief, plan_sha256, task_id
        self.sink, self._prepared = sink, {}
        self._last_index = self._submitted = self._delivered = 0
        self.opportunity_used = False
        self.opportunity_call_index = self.exposure_call_index = None

    def prepare(self, messages, *, remaining_actions):
        prefix._messages(messages)
        if type(remaining_actions) is not int or remaining_actions <= 0:
            raise ValueError('advice boundary needs a positive remaining action budget')
        rendered = deepcopy(messages)
        opportunity = not self.opportunity_used
        brief = self.brief if opportunity else ''
        rendered[-1]['content'] += brief
        prepared = {'prepared_id': f'p{len(self._prepared) + 1:06d}', 'messages': rendered,
                    'original_messages_sha256': fingerprint(messages),
                    'brief': brief, 'opportunity': opportunity,
                    'remaining_actions': remaining_actions}
        self._prepared[prepared['prepared_id']] = {'sha256': fingerprint(prepared), 'submitted': False}
        return prepared

    def submit(self, prepared, *, model_call_index, request):
        stored = self._prepared.get(prepared.get('prepared_id')) if isinstance(prepared, dict) else None
        if (stored is None or stored['submitted'] or stored['sha256'] != fingerprint(prepared)
                or type(model_call_index) is not int or model_call_index <= self._last_index
                or prepared['opportunity'] != (not self.opportunity_used)):
            raise ValueError('requires an unchanged, fresh, non-stale advice preparation')
        if not isinstance(request, dict) or sum(k in request for k in ('messages', 'input')) != 1:
            raise ValueError('request must identify exactly one message input')
        actual = request.get('messages', request.get('input'))
        if fingerprint(actual) != fingerprint(prepared['messages']):
            raise ValueError('actual request differs from the prepared advice input')
        event = {'schema': 'egab.appworld_content_delivery.v2', 'arm': self.arm,
                 'task_id': self.task_id, 'plan_sha256': self.plan_sha256,
                 'prepared_id': prepared['prepared_id'], 'model_call_index': model_call_index,
                 'original_messages_sha256': prepared['original_messages_sha256'],
                 'messages_sha256': fingerprint(actual), 'request_sha256': fingerprint(request),
                 'opportunity': prepared['opportunity'], 'brief': prepared['brief'],
                 'provider_exposure': 'unknown'}
        self.sink(deepcopy(event))
        stored['submitted'] = True
        self._last_index, self._submitted = model_call_index, self._submitted + 1
        if prepared['opportunity']:
            self.opportunity_used, self.opportunity_call_index = True, model_call_index
        if prepared['brief']:
            self._delivered += 1
            self.exposure_call_index = model_call_index

    def summary(self):
        return {'arm': self.arm, 'plan_sha256': self.plan_sha256,
                'opportunities': int(self.opportunity_used), 'opportunity_used': self.opportunity_used,
                'submitted_calls': self._submitted, 'delivered_calls': self._delivered,
                'opportunity_call_index': self.opportunity_call_index,
                'exposure_call_index': self.exposure_call_index}


def _pointer(document, pointer):
    if not isinstance(pointer, str) or (pointer and not pointer.startswith('/')):
        raise ValueError('evidence needs a JSON pointer')
    value = document
    for token in pointer.split('/')[1:] if pointer else []:
        token = token.replace('~1', '/').replace('~0', '~')
        if isinstance(value, list):
            if not token.isdigit() or str(int(token)) != token:
                raise ValueError('invalid JSON array pointer')
            value = value[int(token)]
        else:
            value = value[token]
    return value


def _content(content):
    if (not isinstance(content, dict) or set(content) != {
            'schema', 'body', 'generic', 'wrappers', 'claims'} or content['schema'] != TEXT_SCHEMA
            or any(not prefix._text(content[k]) for k in ('body', 'generic'))
            or not isinstance(content['wrappers'], dict)
            or set(content['wrappers']) != set(ARMS[1:])
            or any(not prefix._text(v) for v in content['wrappers'].values())
            or len(set(content['wrappers'].values())) != 3):
        raise ValueError('invalid content or distinct visible source labels')
    body_bytes, generic_bytes = [len(content[k].encode('utf-8')) for k in ('body', 'generic')]
    if not 0.75 * body_bytes <= generic_bytes <= 1.25 * body_bytes:
        raise ValueError('generic reminder must have a comparable non-padded length')
    if not isinstance(content['claims'], list) or not content['claims']:
        raise ValueError('every body sentence needs a source mapping')
    if ' '.join(row.get('sentence', '') for row in content['claims']) != content['body']:
        raise ValueError('claim sentences do not exactly cover the shared body')
    seen = set()
    for claim in content['claims']:
        if (set(claim) != {'claim_id', 'sentence', 'basis', 'evidence'}
                or not prefix._text(claim['claim_id']) or claim['claim_id'] in seen
                or claim['basis'] not in ('documented', 'observed_source', 'derived_condition', 'cost_inference')
                or not isinstance(claim['evidence'], list) or not claim['evidence']):
            raise ValueError('invalid content evidence mapping')
        seen.add(claim['claim_id'])
        for evidence in claim['evidence']:
            if (not isinstance(evidence, dict) or set(evidence) != {'path', 'pointer', 'value'}
                    or not isinstance(evidence['path'], str) or not Path(evidence['path']).is_absolute()):
                raise ValueError('invalid content evidence reference')
            if not isinstance(evidence['pointer'], str) or not evidence['pointer'].startswith('/'):
                raise ValueError('content evidence requires an explicit JSON pointer')
    def render(arm, body):
        return '\n\n' + content['wrappers'][arm] + '\n' + body + '\n'
    return {'NO_MEMORY': '', 'GENERIC_REMINDER': render('GENERIC_REMINDER', content['generic']),
            **{arm: render(arm, content['body']) for arm in ARMS[2:]}}


def _schedule(targets):
    # AppWorld rejects database paths containing the literal substring "memory".
    # Keep the treatment label in metadata, outside every native runtime path.
    return [{'episode_id': f'{i + 1:02d}-{target["task_id"]}-{ARMS.index(arm) + 1:02d}',
             'task_index': i, 'arm': arm, 'seed': target['seed'], 'replicate_id': 0}
            for i, target in enumerate(targets) for arm in (ARMS if i % 2 == 0 else ARMS[::-1])]


def _overlap(task_id, source_tasks, role, exception):
    same_task = task_id in source_tasks
    same_scenario = task_id.rsplit('_', 1)[0] in {t.rsplit('_', 1)[0] for t in source_tasks}
    allowed = (task_id == '692c77d_2' and '692c77d_1' in source_tasks
               and role == 'same_scenario_development' and exception is True)
    if (type(exception) is not bool or same_task or (same_scenario and not allowed)
            or (exception and not allowed)):
        raise ValueError('source overlap requires the specific same-scenario development exception')
    return {'same_task': same_task, 'same_scenario': same_scenario, 'exception': exception}


def _check_identities(identities, *, check_files):
    if not isinstance(identities, dict) or set(identities) != {
            'code', 'data', 'provenance', 'dependencies', 'interpreter'}:
        raise ValueError('incomplete protocol identities')
    for category in ('code', 'data', 'provenance'):
        rows = identities[category]
        if not isinstance(rows, list) or not rows or len({r['name'] for r in rows}) != len(rows):
            raise ValueError('missing or duplicate identity names')
        for row in rows:
            if (not isinstance(row, dict) or set(row) != {'name', 'path', 'sha256'}
                    or not prefix._text(row['name']) or Path(row['name']).is_absolute()
                    or '..' in Path(row['name']).parts or not Path(row['path']).is_absolute()
                    or not prefix._hash(row['sha256'])):
                raise ValueError('invalid file identity')
            if check_files and episode.digest(row['path']) != row['sha256']:
                raise ValueError('frozen file identity differs: ' + row['name'])
    interpreter = identities['interpreter']
    if (not isinstance(interpreter, dict) or set(interpreter) != {'path', 'resolved_path', 'sha256'}
            or not prefix._hash(interpreter['sha256'])):
        raise ValueError('invalid interpreter identity')
    if check_files and (str(Path(interpreter['path']).resolve()) != interpreter['resolved_path']
                        or episode.digest(interpreter['resolved_path']) != interpreter['sha256']
                        or study._dependencies(interpreter['path']) != identities['dependencies']):
        raise ValueError('interpreter or installed dependencies differ')


def _check_inputs(plan):
    inputs = plan['inputs']
    if (not isinstance(inputs, dict) or set(inputs) != _INPUT_FIELDS
            or any(not isinstance(p, str) or not Path(p).is_absolute() for p in inputs.values())):
        raise ValueError('protocol requires explicit frozen input paths')
    provenance = {row['path']: row['sha256'] for row in plan['identities']['provenance']}
    if any(p not in provenance for p in inputs.values()):
        raise ValueError('protocol inputs are not archived as provenance')


def _audit_bindings(plan):
    inputs = plan['inputs']
    spec, baseline, baseline_audit, source, source_audit = [read(inputs[k]) for k in (
        'spec_path', 'baseline_plan_path', 'baseline_audit_path', 'source_plan_path', 'source_audit_path')]
    _sealed(baseline)
    _sealed(source)
    if (spec.get('schema') != SPEC_SCHEMA or set(spec) != _SPEC_FIELDS
            or spec['before_call'] != 3
            or any(spec[k] != inputs[k] for k in _INPUT_FIELDS - {'spec_path'})
            or any(spec[k] != plan[k] for k in ('environment', 'limits', 'replay_wall_seconds', 'guard_helper_path'))
            or plan['content'] != read(inputs['content_path'])
            or baseline['plan_sha256'] != plan['baseline_plan_sha256']
            or source['plan_sha256'] != plan['source_plan_sha256']
            or source['contract']['source_tasks'] != plan['source_tasks']
            or baseline['source_tasks'] != plan['source_tasks']
            or source_audit.get('status') != 'ok' or source_audit.get('plan_sha256') != source['plan_sha256']):
        raise ValueError('frozen protocol differs from its original spec or source plans')
    allowed = _source_evidence(source, source_audit, Path(inputs['source_plan_path']).parent.resolve())
    for claim in plan['content']['claims']:
        for evidence in claim['evidence']:
            path = str(Path(evidence['path']).resolve())
            if path not in allowed or episode.digest(path) != allowed[path]:
                raise ValueError('content evidence is outside its original audited source identities')
    source_origins = {r['path']: r['sha256'] for r in source['provenance']}
    if source_origins.get(plan['guard_helper_path']) != episode.digest(plan['guard_helper_path']):
        raise ValueError('guard helper differs from the original audited source helper')
    if len(spec['targets']) != len(plan['targets']):
        raise ValueError('spec target count differs')
    for row, target in zip(spec['targets'], plan['targets']):
        directory = Path(inputs['baseline_plan_path']).parent / 'runs' / target['task_id']
        if (row['task_id'] != target['task_id'] or row['role'] != target['role']
                or row['source_dir'] != target['source_dir'] or Path(row['source_dir']) != directory
                or row['development_same_scenario_exception'] != target['source_overlap']['exception']):
            raise ValueError('target differs from its original source or explicit exception')
        _baseline_origin(directory, 3, baseline, baseline_audit)
        if create_bare_prefix(directory, 3, baseline) != target['prefix']:
            raise ValueError('embedded capsule differs from the sealed original baseline prefix')


def validate_plan(plan, *, check_files=True):
    _sealed(plan)
    if (set(plan) != _PLAN_FIELDS or plan['schema'] != SCHEMA or plan['scope'] != SCOPE
            or plan['policies'] != POLICIES or plan['arms'] != list(ARMS)
            or plan['prefix_source_kind'] != 'bare_baseline_config_without_memory'
            or not prefix._hash(plan['source_plan_sha256'])
            or not prefix._hash(plan['baseline_plan_sha256'])
            or type(plan['replay_wall_seconds']) is not int or plan['replay_wall_seconds'] <= 0
            or not isinstance(plan['source_tasks'], list) or not plan['source_tasks']
            or len(set(plan['source_tasks'])) != len(plan['source_tasks'])
            or not isinstance(plan['targets'], list) or len(plan['targets']) != 2):
        raise ValueError('invalid v2 development protocol')
    rendered = _content(plan['content'])
    if rendered != plan['rendered']:
        raise ValueError('rendered advice differs from the shared body and visible labels')
    if [t['role'] for t in plan['targets']] != ['same_scenario_development', 'negative_transfer_regression']:
        raise ValueError('preserve the same-scenario diagnostic and negative regression roles')
    if [t['task_id'] for t in plan['targets']] != ['692c77d_2', 'aa8502b_2']:
        raise ValueError('this development protocol cannot reselect its prechosen tasks')
    for target in plan['targets']:
        if set(target) != {'task_id', 'seed', 'role', 'source_overlap', 'prefix', 'source_dir'}:
            raise ValueError('invalid target binding')
        capsule = target['prefix']
        prefix.validate_prefix(capsule)
        if (target['task_id'] != capsule['task_id'] or target['seed'] != capsule['seed']
                or capsule['source_plan_sha256'] != plan['baseline_plan_sha256']
                or capsule['consumed']['steps'] != 2
                or not Path(target['source_dir']).is_absolute()
                or target['source_overlap'] != _overlap(target['task_id'], plan['source_tasks'],
                    target['role'], target['source_overlap'].get('exception'))):
            raise ValueError('prefix identity or source overlap differs')
        rest = remaining(capsule, plan['limits'])
        for arm in ARMS:
            messages = deepcopy(capsule['next_messages'])
            messages[-1]['content'] += rendered[arm]
            if rest['total_tokens'] - episode.input_bound(messages) <= 0:
                raise ValueError('insufficient token allowance for a complete advice request')
        episode.validate({'schema': episode.SCHEMA, 'task_id': target['task_id'],
            'experiment_name': 'content-protocol-validation', 'seed': target['seed'],
            'environment': plan['environment'], 'model': capsule['source_model'], 'limits': plan['limits']})
    if (plan['targets'][0]['prefix']['source_model'] != plan['targets'][1]['prefix']['source_model']
            or plan['schedule'] != _schedule(plan['targets'])):
        raise ValueError('schedule or shared model differs')
    _check_identities(plan['identities'], check_files=check_files)
    _data_binding(plan['environment'], plan['identities'])
    _check_inputs(plan)
    if check_files:
        _audit_bindings(plan)
    by_path = {row['path']: row for rows in (plan['identities']['code'], plan['identities']['provenance']) for row in rows}
    if plan['guard_helper_path'] not in by_path:
        raise ValueError('guard helper is not bound to a frozen identity')
    for name in ('appworld_content_protocol.py', 'appworld_content_probe.py', 'appworld_prefix.py'):
        path = str(Path(__file__).with_name(name).absolute())
        if path not in by_path:
            raise ValueError('protocol module is not bound to a frozen identity: ' + name)
    for claim in plan['content']['claims']:
        for evidence in claim['evidence']:
            if evidence['path'] not in by_path:
                raise ValueError('content evidence is not frozen as provenance')
            if check_files and fingerprint(_pointer(read(evidence['path']), evidence['pointer'])) != fingerprint(evidence['value']):
                raise ValueError('content evidence differs at ' + evidence['pointer'])


def freeze(spec_path, out):
    """Bind all public evidence and code, with no provider initialization."""
    spec_path, out = Path(spec_path).absolute(), Path(out).absolute()
    spec = read(spec_path)
    if (not isinstance(spec, dict) or set(spec) != _SPEC_FIELDS or spec['schema'] != SPEC_SCHEMA
            or spec['before_call'] != 3):
        raise ValueError('invalid content diagnostic spec or docs-only boundary')
    baseline, baseline_audit, source, source_audit = [read(spec[k]) for k in (
        'baseline_plan_path', 'baseline_audit_path', 'source_plan_path', 'source_audit_path')]
    _sealed(baseline)
    _sealed(source)
    if (source_audit.get('status') != 'ok' or source_audit.get('plan_sha256') != source['plan_sha256']
            or source['contract']['source_tasks'] != baseline['source_tasks']):
        raise ValueError('source diagnostics are not audited under the matching source plan')
    content = read(spec['content_path'])
    rendered = _content(content)
    source_root = Path(spec['source_plan_path']).parent.resolve()
    allowed_evidence = _source_evidence(source, source_audit, source_root)
    evidence_paths = {e['path'] for c in content['claims'] for e in c['evidence']}
    for path in evidence_paths:
        if str(Path(path).resolve()) not in allowed_evidence:
            raise ValueError('content evidence is outside the audited public source artifact whitelist')
        if episode.digest(path) != allowed_evidence[str(Path(path).resolve())]:
            raise ValueError('content evidence differs from its original source identity')
    _data_binding(spec['environment'], baseline)
    targets = []
    for row in spec['targets']:
        if set(row) != {'task_id', 'source_dir', 'role', 'development_same_scenario_exception'}:
            raise ValueError('invalid explicit target role or exception')
        _baseline_origin(row['source_dir'], spec['before_call'], baseline, baseline_audit)
        capsule = create_bare_prefix(row['source_dir'], spec['before_call'], baseline)
        if row['task_id'] != capsule['task_id']:
            raise ValueError('target differs from its baseline prefix')
        public = read(Path(spec['environment']['root']) / 'data/tasks' / row['task_id'] / 'specs.json')
        if public['instruction'] != capsule['public_task']['instruction']:
            raise ValueError('current public instruction differs from the baseline')
        targets.append({'task_id': row['task_id'], 'seed': capsule['seed'], 'role': row['role'],
            'source_overlap': _overlap(row['task_id'], source['contract']['source_tasks'], row['role'],
                                      row['development_same_scenario_exception']),
            'prefix': capsule, 'source_dir': str(Path(row['source_dir']).absolute())})
    identities = {k: deepcopy(baseline[k]) for k in ('code', 'data', 'dependencies', 'interpreter')}
    for name in ('appworld_prefix.py', 'appworld_content_protocol.py', 'appworld_content_probe.py'):
        identities['code'].append(_identity(Path(__file__).with_name(name), 'egab/scripts/' + name))
    provenance = {str(spec_path), *[str(Path(spec[k]).absolute()) for k in (
        'baseline_plan_path', 'baseline_audit_path', 'source_plan_path', 'source_audit_path', 'guard_helper_path', 'content_path')],
        *evidence_paths}
    for target in targets:
        directory = Path(target['source_dir'])
        provenance.update(str(directory / name) for name in ('config.json', 'public-task.json', 'implementation.json'))
        for index in range(1, spec['before_call']):
            provenance.update(str(directory / 'calls' / f'{index:03d}' / name)
                              for name in ('request.json', 'response.json', 'timing.json'))
        provenance.add(str(directory / 'calls' / f'{spec["before_call"]:03d}' / 'request.json'))
    identities['provenance'] = [_identity(path, f'{index:03d}-' + Path(path).name)
                                for index, path in enumerate(sorted(provenance))]
    plan = {'schema': SCHEMA, 'scope': SCOPE, 'policies': deepcopy(POLICIES), 'arms': list(ARMS),
            'environment': deepcopy(spec['environment']), 'limits': deepcopy(spec['limits']),
            'replay_wall_seconds': spec['replay_wall_seconds'], 'source_tasks': source['contract']['source_tasks'],
            'source_plan_sha256': source['plan_sha256'], 'baseline_plan_sha256': baseline['plan_sha256'],
            'prefix_source_kind': 'bare_baseline_config_without_memory', 'targets': targets,
            'content': content, 'rendered': rendered, 'schedule': _schedule(targets),
            'guard_helper_path': str(Path(spec['guard_helper_path']).absolute()), 'identities': identities,
            'inputs': {'spec_path': str(spec_path), **{k: spec[k] for k in _INPUT_FIELDS - {'spec_path'}}}}
    plan['plan_sha256'] = fingerprint(plan)
    validate_plan(plan)
    out.mkdir(parents=True, exist_ok=False)
    for category in ('code', 'provenance'):
        for row in identities[category]:
            destination = out / category / row['name']
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(row['path'], destination)
            if episode.digest(destination) != row['sha256']:
                raise ValueError('archive changed while freezing')
    write(out / 'plan.json', plan)
    return plan


def load_plan(path):
    path = Path(path)
    plan = read(path)
    validate_plan(plan)
    for category in ('code', 'provenance'):
        for row in plan['identities'][category]:
            if episode.digest(path.parent / category / row['name']) != row['sha256']:
                raise ValueError('frozen archive differs: ' + row['name'])
    return plan


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('freeze')
    create.add_argument('--spec', required=True)
    create.add_argument('--out', required=True)
    audit = commands.add_parser('audit')
    audit.add_argument('--plan', required=True)
    probe = commands.add_parser('preflight')
    probe.add_argument('--plan', required=True)
    probe.add_argument('--out', required=True)
    args = parser.parse_args(argv)
    if args.command == 'freeze':
        plan = freeze(args.spec, args.out)
        result = {'status': 'ok', 'plan_sha256': plan['plan_sha256'], 'planned_entries': len(plan['schedule'])}
    elif args.command == 'audit':
        plan = load_plan(args.plan)
        result = {'status': 'ok', 'plan_sha256': plan['plan_sha256'], 'planned_entries': len(plan['schedule'])}
    else:
        from scripts.appworld_content_probe import preflight
        result = preflight(args.plan, args.out)
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if result['status'] == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
