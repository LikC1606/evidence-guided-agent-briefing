"""Prepare or run the small prospective AppWorld development pilot.

Preflight is offline. Run requires a separate explicit funding file; it never
infers a dollar budget, price, credential, missing cost, or confirmation split.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts import appworld_episode as episode
from scripts import appworld_procedure as procedure
from scripts.appworld_content_analysis import _provider_usage

ROOT = Path(__file__).resolve().parents[2]
CODE = ('paper/analysis/run_pilot.py', 'scripts/appworld_episode.py',
        'scripts/appworld_procedure.py', 'scripts/appworld_content_analysis.py',
        'scripts/appworld_prefix.py', 'scripts/operation_memory.py', 'scripts/fire_memory_conditions.py')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build_plan(settings, order):
    require(set(settings) == {'schema', 'status', 'development_families', 'repeats', 'seed',
                             'order_salt', 'model', 'limits', 'extraction', 'funding'}
            and settings['schema'] == 'egab.paper_pilot_config.v1'
            and settings['status'] == 'unfunded_draft' and settings['funding'] is None,
            'expected the unfunded development settings; supply funding separately')
    require(order['schema'] == 'egab.paper_pilot_task_order.v1'
            and order['universe']['confirmation_eligible'] is False
            and order['universe']['split'] == 'train', 'pilot must use development train order')
    count, repeats = settings['development_families'], settings['repeats']
    require(type(count) is int and 1 <= count <= len(order['development_order'])
            and type(repeats) is int and 2 <= repeats <= 10, 'invalid funded prefix or repeat count')
    require(settings['model'].get('mode') == 'live'
            and settings['model'].get('accepted_response_models') == [settings['model']['name']],
            'pilot requires a single exact requested/accepted live model identity')
    extraction = settings['extraction']
    require(set(extraction) == {'max_output_tokens', 'max_total_tokens', 'wall_seconds'}
            and all(type(value) is int and value > 0 for value in extraction.values()),
            'all extraction limits must be explicit positive integers')
    sources = [row['task_id'] for row in order['source_order']]
    targets = [row['task_id'] for row in order['development_order'][:count]]
    groups = [task.rsplit('_', 1)[0] for task in sources + targets]
    require(len(sources) == 3 and len(set(groups)) == len(groups), 'pilot families must be disjoint')
    blocks = []
    for task in targets:
        for repeat in range(repeats):
            rank = lambda arm: procedure.fingerprint([settings['order_salt'], task, repeat, arm])
            blocks.append({'task_id': task, 'repeat': repeat,
                           'arms': sorted(procedure.ARMS, key=rank)})
    blocks.sort(key=lambda block: procedure.fingerprint(
        [settings['order_salt'], block['task_id'], block['repeat']]))
    plan = {'schema': 'egab.paper_pilot_plan.v1', 'split': 'development',
            'confirmation_eligible': False, 'settings': deepcopy(settings),
            'task_order_sha256': procedure.fingerprint(order),
            'source_tasks': sources, 'target_blocks': blocks,
            'extraction_method': procedure.METHOD,
            'extraction_prompt_sha256': procedure.fingerprint(procedure.EXTRACT_PROMPT),
            'code_sha256': {name: episode.digest(ROOT / name) for name in CODE},
            'normal_task_failures': 'retain; no outcome-based retries, replacement, or model switches',
            'infrastructure_failures': 'stop; preserve partial cost and not-started schedule',
            'funding_required': True, 'new_model_calls': 0}
    # Exercise native config validation without accessing any real environment.
    episode.validate(episode_config(plan, sources[0], 'preflight', {
        'source': '/source', 'root': '/runtime', 'cache': '/cache', 'python': '/python'}))
    plan['plan_sha256'] = procedure.fingerprint(plan)
    return plan


def episode_config(plan, task_id, experiment_name, environment, arm=None, bank=None):
    settings = plan['settings']
    config = {'schema': episode.SCHEMA, 'task_id': task_id, 'experiment_name': experiment_name,
              'seed': settings['seed'], 'environment': deepcopy(environment),
              'model': deepcopy(settings['model']), 'limits': deepcopy(settings['limits'])}
    if arm is not None:
        config['procedure'] = {'schema': procedure.SCHEMA, 'arm': arm, 'bank': deepcopy(bank),
                               'plan_sha256': plan['plan_sha256']}
    episode.validate(config)
    return config


def maximum_reservation(plan, episodes, extractions=0):
    limits, extract = plan['settings']['limits'], plan['settings']['extraction']
    return {'model_calls': episodes * limits['max_model_calls'] + extractions,
            'total_tokens': episodes * limits['max_total_tokens'] + extractions * extract['max_total_tokens'],
            # Native actor cleanup and independent scorer have separate deadlines.
            'wall_seconds': episodes * (limits['wall_seconds'] + 45 + 120 + 5 + 30)
                            + extractions * (extract['wall_seconds'] + 30)}


def preflight(plan):
    episodes = len(plan['source_tasks']) + 4 * len(plan['target_blocks'])
    return {'schema': 'egab.paper_pilot_preflight.v1', 'status': 'offline_preflight_passed',
            'live_ready': False, 'plan_sha256': plan['plan_sha256'],
            'source_episodes': len(plan['source_tasks']), 'extraction_requests': len(plan['source_tasks']),
            'target_episodes': 4 * len(plan['target_blocks']), 'independent_target_families':
                len({block['task_id'].rsplit('_', 1)[0] for block in plan['target_blocks']}),
            'maximum_reservation': maximum_reservation(plan, episodes, len(plan['source_tasks'])),
            'remaining_live_inputs': ['explicit funding ceiling and verified conservative USD rates',
                                      'external native environment binding and credential environment variable'],
            'new_model_calls': 0, 'new_worlds': 0, 'new_scorer_calls': 0}


def money(value):
    try:
        result = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('invalid funding amount') from None
    require(result.is_finite() and result > 0, 'funding amounts and rates must be finite and positive')
    return result


def validate_funding(funding):
    require(set(funding) == {'currency', 'max_dollars', 'max_model_calls', 'max_total_tokens',
                             'wall_seconds', 'input_per_million', 'output_per_million', 'rate_source'}
            and funding['currency'] == 'USD' and isinstance(funding['rate_source'], str)
            and bool(funding['rate_source'].strip()), 'explicit USD funding and rate provenance required')
    for key in ('max_dollars', 'input_per_million', 'output_per_million'):
        money(funding[key])
    require(all(type(funding[key]) is int and funding[key] > 0 for key in (
        'max_model_calls', 'max_total_tokens', 'wall_seconds')), 'invalid campaign resource ceilings')


def raw_costs(out, funding):
    records, usages, invalid_details, invalid_responses = [], [], [], []
    folders = sorted((out / 'calls').iterdir()) if (out / 'calls').is_dir() else []
    for folder in folders:
        try:
            raw = episode.read(folder / 'response.json') if (folder / 'response.json').exists() else None
        except (OSError, ValueError):
            raw = None
            invalid_responses.append(folder.name)
        if raw is not None and not isinstance(raw, dict):
            raw = None
            invalid_responses.append(folder.name)
        try:
            usage = _provider_usage(raw) if raw is not None else None
        except episode.UsageUnavailable:
            # Do not erase a valid billed total when an optional breakdown is invalid.
            try:
                basic = episode.usage_from_response(raw)
            except episode.UsageUnavailable:
                usage = None
            else:
                usage = {**basic, 'cached_input_tokens': None, 'reasoning_output_tokens': None}
                invalid_details.append(folder.name)
        if usage is not None:
            usages.append(usage)
        records.append({'call': folder.name, 'usage': usage})
    known = {key: sum(usage[key] for usage in usages) for key in (
        'input_tokens', 'output_tokens', 'total_tokens')}
    complete = len(usages) == len(records)
    # Conservative rate: cached inputs get no discount; reasoning is inside output.
    dollars = (Decimal(known['input_tokens']) * money(funding['input_per_million'])
               + Decimal(known['output_tokens']) * money(funding['output_per_million'])) / 1_000_000
    return {'model_call_attempts': len(records), 'usage_complete': complete,
            'usage': known if complete else None, 'known_partial_usage': known,
            'conservative_dollars': str(dollars) if complete else None,
            'known_partial_conservative_dollars': str(dollars),
            'invalid_usage_detail_calls': invalid_details, 'invalid_response_calls': invalid_responses,
            'calls': records}


def can_reserve(plan, funding, completed, began, episodes, extractions=0):
    reservation = maximum_reservation(plan, episodes, extractions)
    if any(not row['costs']['usage_complete'] for row in completed):
        return False
    calls = sum(row['costs']['model_call_attempts'] for row in completed)
    tokens = sum(row['costs']['known_partial_usage']['total_tokens'] for row in completed)
    dollars = sum((Decimal(row['costs']['known_partial_conservative_dollars']) for row in completed), Decimal(0))
    dollar_reserve = (Decimal(reservation['total_tokens']) * max(money(funding['input_per_million']),
                       money(funding['output_per_million']))) / 1_000_000
    return (calls + reservation['model_calls'] <= funding['max_model_calls']
            and tokens + reservation['total_tokens'] <= funding['max_total_tokens']
            and dollars + dollar_reserve <= money(funding['max_dollars'])
            and episode.clock() - began + reservation['wall_seconds'] <= funding['wall_seconds'])


def run(plan, environment, funding, out):
    """Run serially, reserving a whole paired block before starting its first arm."""
    validate_funding(funding)
    require(not out.exists(), 'campaign output must be new; no automatic resume or retry')
    for name, expected in plan['code_sha256'].items():
        require(episode.digest(ROOT / name) == expected, 'pilot implementation changed')
    for index, task in enumerate(plan['source_tasks']):
        episode_config(plan, task, 'pilot-check-' + str(index), environment)
    require(Path(environment['root']).is_dir(), 'native runtime binding is unavailable')
    require(bool(os.environ.get(plan['settings']['model']['api_key_env'])),
            'credential environment variable is empty')
    began = episode.clock()
    native_files = {name: episode.digest(Path(environment['source']) / name) for name in episode.NATIVE_FILES}
    require(can_reserve(plan, funding, [], began, 1, 1), 'funding cannot reserve one source/extraction pair')
    out.mkdir(parents=True)
    episode.write(out / 'plan.json', plan)
    episode.write(out / 'funding.json', funding)
    episode.write(out / 'environment.json', environment)
    episode.write(out / 'native-implementation.json', native_files)
    for name in CODE:
        destination = out / 'implementation' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    schedule = []
    for index, task in enumerate(plan['source_tasks']):
        schedule.extend([{'entry_id': f's{index:03d}', 'stage': 'acquisition', 'task_id': task},
                         {'entry_id': f'x{index:03d}', 'stage': 'extraction', 'task_id': task}])
    for index, block in enumerate(plan['target_blocks']):
        schedule.extend({'entry_id': f't{index:03d}-{arm_index}', 'stage': 'target',
                         'task_id': block['task_id'], 'repeat': block['repeat'], 'arm': arm}
                        for arm_index, arm in enumerate(block['arms']))
    episode.write(out / 'schedule.json', {'entries': schedule, 'default_status': 'not_started'})
    completed, sources = [], []
    stop = None
    run_tag = hashlib.sha256(str(out.resolve()).encode()).hexdigest()[:10]

    def verify_code():
        for name, expected in plan['code_sha256'].items():
            require(episode.digest(ROOT / name) == expected, 'pilot implementation changed mid-run')
        for name, expected in native_files.items():
            require(episode.digest(Path(environment['source']) / name) == expected,
                    'native implementation changed mid-campaign')

    def record(entry, directory, result=None, error=None):
        try:
            costs = raw_costs(directory, funding)
        except Exception as exc:
            costs = {'usage_complete': False, 'usage': None, 'known_partial_usage': None,
                     'conservative_dollars': None, 'cost_error_type': type(exc).__name__}
        row = {**entry, 'status': 'incomplete' if error else result['status'], 'costs': costs,
               'task_success': result.get('task_success') if result else None,
               'error_type': error, 'artifact': directory.relative_to(out).as_posix()}
        if result is not None:
            row['elapsed_seconds'] = result.get('elapsed_seconds')
        if result and result.get('actor'):
            row['native_api_calls'] = result['actor']['native_api_calls']
            row['retrieval'] = result['actor']['memory']
            row['evaluation_seconds'] = (result.get('native_score') or {}).get('elapsed_seconds')
        episode.append(out / 'ledger.jsonl', row)
        completed.append(row)
        print(json.dumps({'entry': entry['entry_id'], 'status': row['status'],
                          'task_success': row['task_success']}), flush=True)
        return (not error and row['status'] in ('scored', 'extracted') and costs['usage_complete']
                and not costs['invalid_usage_detail_calls']
                and not (result.get('actor') or {}).get('token_allowance_exceeded')
                and can_reserve(plan, funding, completed, began, 0))

    def run_episode(entry, bank=None):
        directory = out / entry['entry_id']
        try:
            verify_code()
            config = episode_config(plan, entry['task_id'], 'pilot-' + run_tag + '-' + entry['entry_id'],
                                    environment, entry.get('arm'), bank)
            result = episode.run(config, directory, deadline=began + funding['wall_seconds'])
            verify_code()
        except Exception as exc:
            record(entry, directory, error=type(exc).__name__)
            return None
        if not record(entry, directory, result):
            return None
        return directory

    for index, task in enumerate(plan['source_tasks']):
        if not can_reserve(plan, funding, completed, began, 1, 1):
            stop = 'campaign_limit_before_source_pair'
            break
        source_entry, extract_entry = schedule[index * 2:index * 2 + 2]
        source = run_episode(source_entry)
        if source is None:
            stop = 'source_infrastructure_or_accounting_failure'
            break
        target = out / extract_entry['entry_id']
        target.mkdir()
        transport = None
        extraction_began = episode.clock()
        try:
            verify_code()
            export = procedure.export_source(episode.read(source / 'config.json'),
                episode.read(source / 'trace.json'), episode.read(source / 'implementation.json'))
            episode.write(target / 'source-export.json', export)
            config = episode_config(plan, task, 'unused-extraction', environment)
            limits = plan['settings']['extraction']
            config['limits'].update(max_model_calls=1, max_total_tokens=limits['max_total_tokens'],
                                    wall_seconds=min(limits['wall_seconds'],
                                        int(began + funding['wall_seconds'] - episode.clock())))
            require(config['limits']['wall_seconds'] > 0, 'campaign deadline reached before extraction')
            config['model']['max_output_tokens'] = limits['max_output_tokens']
            episode.write(target / 'config.json', config)
            transport = episode.RecordedTransport(config, target, episode.clock())
            response = transport(messages=procedure.extraction_messages(export))
            extraction = json.loads(response['choices'][0]['message']['content'])
            require(isinstance(extraction, dict) and set(extraction) == {'items'}, 'invalid extraction response')
            procedure.validate_items(extraction['items'], export)
            episode.write(target / 'extraction.json', extraction)
            sources.append((export, extraction))
            verify_code()
            good = record(extract_entry, target, {'status': 'extracted',
                                                 'elapsed_seconds': episode.clock() - extraction_began})
        except Exception as exc:
            good = record(extract_entry, target, error=type(exc).__name__)
        finally:
            if transport is not None:
                transport.close()
        if not good:
            stop = 'extraction_infrastructure_or_validation_failure'
            break
    if stop is None:
        bank_began = episode.clock()
        bank = procedure.build_bank(sources)
        episode.write(out / 'bank.json', bank)
        episode.write(out / 'bank-build.json', {'elapsed_seconds': episode.clock() - bank_began,
                                               'provider_calls': 0, 'bank_sha256': bank['bank_sha256']})
        for block_index in range(len(plan['target_blocks'])):
            if not can_reserve(plan, funding, completed, began, 4):
                stop = 'campaign_limit_before_paired_block'
                break
            start = len(plan['source_tasks']) * 2 + block_index * 4
            for entry in schedule[start:start + 4]:
                if run_episode(entry, bank) is None:
                    stop = 'target_infrastructure_or_accounting_failure'
                    break
            if stop is not None:
                break
    done = {row['entry_id'] for row in completed}
    result = {'schema': 'egab.paper_pilot_result.v1', 'status': 'stopped' if stop else 'complete',
              'stop_reason': stop, 'plan_sha256': plan['plan_sha256'], 'entries': completed,
              'not_started': [entry for entry in schedule if entry['entry_id'] not in done],
              'elapsed_seconds': episode.clock() - began, 'split': 'development',
              'judge_stage': 'not_run; extractor receives no correctness label',
              'retrieval_stage': 'local TF-IDF; no provider calls; timings in target receipts',
              'cost_scope': 'conservative USD upper-rate estimate; not a provider billing invoice',
              'human_labor_cost': None, 'human_labor_status': 'unmeasured; not imputed zero'}
    episode.write(out / 'result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=('preflight', 'run'))
    parser.add_argument('--settings', type=Path, default=ROOT / 'paper/pilot-config.json')
    parser.add_argument('--order', type=Path, default=ROOT / 'paper/pilot-task-order.json')
    parser.add_argument('--environment', type=Path)
    parser.add_argument('--funding', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    plan = build_plan(episode.read(args.settings), episode.read(args.order))
    if args.command == 'preflight':
        require(args.environment is None and args.funding is None, 'preflight needs no live binding')
        report = {'plan': plan, 'preflight': preflight(plan)}
        if args.check:
            require(episode.read(args.out) == report, 'recorded preflight differs')
        else:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            episode.write(args.out, report)
        print(json.dumps(report['preflight'], indent=2))
    else:
        require(not args.check and args.environment is not None and args.funding is not None,
                'run requires an environment file, funding file, and fresh output directory')
        result = run(plan, episode.read(args.environment), episode.read(args.funding), args.out)
        print(json.dumps({'status': result['status'], 'stop_reason': result['stop_reason']}))
        return 0 if result['status'] == 'complete' else 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
