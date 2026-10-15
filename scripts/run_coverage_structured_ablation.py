#!/usr/bin/env python3
"""Rerun the frozen K/F comparison using real Responses function calls."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import signal
import time
import urllib.error
import urllib.request

import run_financial_coverage_pilot as base

ROOT = base.ROOT
OLD = ROOT / 'artifacts/coverage-check-ablation-20261010'
OUT = ROOT / 'artifacts/coverage-structured-ablation-20261010'
PROTOCOL = ROOT / 'docs/coverage-structured-ablation-protocol-20261010.md'
TOOLS = [
    {'type': 'function', 'name': 'python',
     'description': 'Execute complete Python source in a fresh process in /root. Files persist. Returns actual stdout, stderr and returncode.',
     'parameters': {'type': 'object', 'properties': {'code': {'type': 'string'}},
                    'required': ['code'], 'additionalProperties': False}, 'strict': True},
    {'type': 'function', 'name': 'finish',
     'description': 'End the trajectory when the requested files have been saved. Does not execute code or check correctness.',
     'parameters': {'type': 'object', 'properties': {}, 'required': [],
                    'additionalProperties': False}, 'strict': True},
]
PROBE_SYSTEM = ('You have a real Python execution tool. Use the python function with complete '
                'Python source. Code executes in /root in a fresh process with persistent files. '
                'Use only the probe files specified by the user. Do not read data.xlsx or background.pdf.')
PROBE_FIRST = ('Read /root/probe-input.txt as bytes and print its SHA256 hex digest as a JSON object '
               'with the sole key probe_sha256. Use Python once; do not create other outputs.')
PROBE_SECOND = ('Using the digest in the actual previous tool result, write that digest to '
                '/root/probe-echo.txt using a literal string in Python source. Do not read any '
                'files or compute a digest again. Use Python once.')


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((OLD / 'manifest.json').read_text())
    base.validate(old)
    route, model, _ = base.transport.provider.configured_provider()
    if (route, model) != (old['base_url'], old['model']):
        raise RuntimeError('configured_provider_differs_from_frozen_provider')
    legacy = ('Return exactly one JSON object per response: {"action":"python","code":"complete Python source"}\n'
              'to run Python and receive stdout/stderr, or {"action":"finish"} when the requested files are saved.')
    if old['system'].count(legacy) != 1:
        raise RuntimeError('unexpected_original_system_prompt')
    system = old['system'].replace(legacy,
        'Use the real python function with complete Python source to receive actual stdout/stderr.\n'
        'Call exactly one function per response. Use finish when the requested files are saved.')
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ('inputs/original.xlsx', 'materials/K.txt', 'materials/F.txt', 'prompts/K.txt', 'prompts/F.txt'):
        target = OUT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(OLD / name, target)
        if target.read_bytes() != (OLD / name).read_bytes():
            raise RuntimeError('copied_material_differs')
    preflight = json.loads((OLD / 'preflight.json').read_text())
    if preflight['status'] != 'pass':
        raise RuntimeError('original_environment_preflight_did_not_pass')
    manifest = {k: old[k] for k in ('base_url', 'model', 'wire_api', 'stream', 'reasoning_effort',
        'max_output_tokens', 'max_rounds', 'image_id', 'cpu_quota', 'transport_retry', 'order',
        'extra_material_words', 'planned_trajectories', 'independent_tasks', 'development_case_only')}
    manifest.update(system=system, tools=TOOLS, tool_choice='required', parallel_tool_calls=False,
        store=False, harness='responses_structured_function_calls',
        frozen_at=datetime.now(timezone.utc).isoformat(),
        material_and_input_byte_identical=True, original_results_in_new_denominator=False,
        previous_manifest=str((OLD / 'manifest.json').relative_to(ROOT)),
        environment_preflight_reused=str((OLD / 'preflight.json').relative_to(ROOT)),
        interface_preflight={'system': PROBE_SYSTEM, 'first_user': PROBE_FIRST,
                             'second_user': PROBE_SECOND, 'max_responses': 2, 'max_output_tokens': 1536},
        call_validation='exactly_one_known_call_valid_arguments_unique_call_id_else_stop_batch',
        conversation='append_complete_terminal_output_then_matching_function_call_output',
        response_deadline_s=180, network_timeout_s=90, sse_byte_cap=2_000_000,
        decision_rule='descriptive_replication_only_no_expansion_or_significance_claim')
    files = [Path(__file__), PROTOCOL, OLD / 'manifest.json', OLD / 'preflight.json',
             *(OUT / 'materials').glob('*.txt'), *(OUT / 'prompts').glob('*.txt'),
             OUT / 'inputs/original.xlsx']
    manifest['files_sha256'] = dict(old['files_sha256'])
    manifest['files_sha256'].update({str(p.relative_to(ROOT)): base.digest(p) for p in files})
    base.save(path, manifest)
    return manifest


def request_once(path, conversation, manifest, *, instructions=None, tool_choice=None, max_tokens=None):
    if path.exists():
        return json.loads(path.read_text())
    started_path = path.with_suffix('.started.json')
    if started_path.exists():
        raise RuntimeError('interrupted_started_request_not_reissued')
    route, model, key = base.transport.provider.configured_provider()
    if (route, model) != (manifest['base_url'], manifest['model']):
        raise RuntimeError('configured_provider_changed')
    payload = {'model': model, 'instructions': instructions or manifest['system'],
               'input': conversation, 'tools': manifest['tools'],
               'tool_choice': tool_choice or manifest['tool_choice'],
               'parallel_tool_calls': manifest['parallel_tool_calls'],
               'reasoning': {'effort': manifest['reasoning_effort']},
               'max_output_tokens': max_tokens or manifest['max_output_tokens'],
               'stream': manifest['stream'], 'store': manifest['store']}
    base.save(started_path, {'endpoint': route + '/responses',
                           'credential_source': 'configured_auth_json_value_never_recorded', 'payload': payload})
    result = {'status': 'service_failure', 'text': '', 'output': [], 'usage': {}, 'event_types': []}
    start = time.monotonic()
    def deadline(signum, frame):
        raise TimeoutError('request overall deadline reached')
    previous_handler = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(manifest['response_deadline_s'])
    network_request = urllib.request.Request(route + '/responses', data=json.dumps(payload).encode(),
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    try:
        with path.with_suffix('.sse.ndjson').open('w') as events:
            with urllib.request.urlopen(network_request, timeout=manifest['network_timeout_s']) as response:
                result['http_status'] = response.status
                total, terminal = 0, None
                for raw in response:
                    total += len(raw)
                    if total > manifest['sse_byte_cap']:
                        raise ValueError('SSE byte cap exceeded')
                    line = raw.decode(errors='replace').strip()
                    if not line.startswith('data:'):
                        continue
                    data = line[5:].strip()
                    if data == '[DONE]':
                        break
                    event = json.loads(data)
                    events.write(json.dumps(event, ensure_ascii=False) + '\n')
                    kind = event.get('type')
                    result['event_types'].append(kind)
                    if kind == 'response.output_text.delta':
                        result['text'] += event.get('delta', '')
                    if kind == 'response.function_call_arguments.delta':
                        result['function_arguments_bytes'] = result.get('function_arguments_bytes', 0) + len(event.get('delta', '').encode())
                    if kind == 'error':
                        result['service_error'] = event
                    if kind in ('response.completed', 'response.incomplete', 'response.failed'):
                        terminal = event.get('response', {})
                        result.update(response=terminal, output=terminal.get('output') or [],
                            response_status=terminal.get('status'), usage=terminal.get('usage') or {},
                            response_model=terminal.get('model'), response_id=terminal.get('id'))
                        if terminal.get('error'):
                            result['service_error'] = terminal['error']
                        break
                result['sse_bytes'] = total
                if not terminal or terminal.get('status') != 'completed':
                    raise RuntimeError('response_did_not_complete')
                if result['response_model'] != manifest['model']:
                    raise RuntimeError('response_model_differs_from_frozen_label')
                result['status'] = 'response'
    except urllib.error.HTTPError as error:
        excerpt = error.read(2000).decode(errors='replace').replace(key, '[REDACTED]')
        result.update(error_type=type(error).__name__, http_status=error.code, error_excerpt=excerpt)
        try:
            detail = json.loads(excerpt)
            result['service_error'] = detail.get('error', detail)
        except (ValueError, AttributeError):
            pass
    except Exception as error:
        result.update(error_type=type(error).__name__, error_message=str(error).replace(key, '[REDACTED]')[:500])
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous_handler)
        result['elapsed_s'] = round(time.monotonic() - start, 3)
        base.save(path, result)
    return result


def request(path, conversation, manifest, **kwargs):
    attempts = [path] + [path.with_name(f'response.transport-retry-{i}.json') for i in (1, 2)]
    for index, attempt in enumerate(attempts):
        if index and not attempt.exists():
            print(json.dumps({'transport_retry': index, 'request': str(path.relative_to(OUT))}), flush=True)
            time.sleep(manifest['transport_retry']['delay_s'])
        result = request_once(attempt, conversation, manifest, **kwargs)
        base.save(path.with_name('transport-routing.json'), {
            'attempts': [str(p.relative_to(OUT)) for p in attempts[:index + 1]],
            'successful_response': str(attempt.relative_to(OUT)) if result['status'] == 'response' else None})
        if result['status'] == 'response':
            return result
        error = result.get('service_error') or {}
        code = error.get('code') if isinstance(error, dict) else None
        empty = not result['text'] and not result['output'] and not result.get('function_arguments_bytes')
        if code != manifest['transport_retry']['only_code'] or not empty or index == 2:
            raise RuntimeError('structured_response_failure_batch_stopped: ' + str(attempt.relative_to(OUT)))


def validated_call(response, used_ids):
    output = response['output']
    if not isinstance(output, list) or any(not isinstance(i, dict) or
        i.get('type') not in ('reasoning', 'message', 'function_call') for i in output):
        raise RuntimeError('unsupported_terminal_output_items')
    calls = [i for i in output if i['type'] == 'function_call']
    if len(calls) != 1:
        raise RuntimeError('expected_exactly_one_real_function_call')
    call = calls[0]
    identifier = call.get('call_id')
    if not isinstance(identifier, str) or not identifier or identifier in used_ids:
        raise RuntimeError('missing_or_reused_call_id')
    try:
        args = json.loads(call['arguments'])
    except (KeyError, TypeError, ValueError) as error:
        raise RuntimeError('invalid_function_arguments') from error
    valid = isinstance(args, dict) and (
        (call.get('name') == 'python' and set(args) == {'code'} and isinstance(args['code'], str) and args['code'].strip())
        or (call.get('name') == 'finish' and args == {}))
    if not valid:
        raise RuntimeError('unknown_function_or_invalid_argument_schema')
    used_ids.add(identifier)
    return call, args


def append_tool_result(conversation, response, call, execution, path):
    # Preserve all output items, including reasoning, exactly as returned.
    conversation.extend(response['output'])
    feedback = {'type': 'function_call_output', 'call_id': call['call_id'],
                'output': json.dumps(execution, ensure_ascii=False)}
    base.save(path, feedback)
    conversation.append(feedback)


def interface_preflight(manifest):
    path = OUT / 'interface-preflight.json'
    if path.exists():
        result = json.loads(path.read_text())
        if result.get('status') != 'pass':
            raise RuntimeError('previous_interface_preflight_failure_preserved')
        return result
    folder = OUT / 'interface-preflight'
    work = folder / 'work'
    work.mkdir(parents=True, exist_ok=True)
    marker_path = work / 'probe-input.txt'
    if not marker_path.exists():
        marker_path.write_text(secrets.token_hex(32))
    expected = hashlib.sha256(marker_path.read_bytes()).hexdigest()
    if not (folder / 'input.xlsx').exists():
        shutil.copyfile(OUT / 'inputs/original.xlsx', folder / 'input.xlsx')
    config = manifest['interface_preflight']
    conversation = [{'role': 'user', 'content': config['first_user']}]
    ids, rounds = set(), []
    try:
        for number in (1, 2):
            target = folder / f'round-{number}'
            response = request(target / 'response.json', conversation, manifest,
                instructions=config['system'], tool_choice={'type': 'function', 'name': 'python'},
                max_tokens=config['max_output_tokens'])
            call, args = validated_call(response, ids)
            if call['name'] != 'python':
                raise RuntimeError('preflight_did_not_call_python')
            if number == 2:
                literals = [n.value for n in ast.walk(ast.parse(args['code'])) if isinstance(n, ast.Constant)]
                if expected not in literals or 'probe-input' in args['code']:
                    raise RuntimeError('preflight_did_not_use_returned_digest_as_literal')
            execution = base.sandbox(args['code'], work, target, manifest['image_id'])
            if execution['returncode'] != 0:
                raise RuntimeError('interface_preflight_execution_failed')
            if number == 1 and json.loads(execution['stdout']) != {'probe_sha256': expected}:
                raise RuntimeError('interface_preflight_digest_differs')
            append_tool_result(conversation, response, call, execution, target / 'tool-result.json')
            rounds.append({'round': number, 'call_id': call['call_id'], 'usage': response['usage'],
                           'response_model': response['response_model'], 'execution': execution})
            if number == 1:
                conversation.append({'role': 'user', 'content': config['second_user']})
        if (work / 'probe-echo.txt').read_text().strip() != expected:
            raise RuntimeError('interface_preflight_echo_differs')
        result = {'status': 'pass', 'real_function_calls': 2,
                  'matching_tool_result_received_and_used': True, 'rounds': rounds,
                  'not_an_experiment_trajectory': True}
        base.save(path, result)
        return result
    except Exception as error:
        base.save(path, {'status': 'failure', 'reason': str(error)[:700], 'rounds': rounds})
        raise RuntimeError('interface_preflight_failed: ' + str(error)[:500]) from error


def run_cell(item, manifest):
    folder = OUT / 'runs' / item['cell']
    path = folder / 'result.json'
    if path.exists():
        return json.loads(path.read_text())
    if (folder / 'cell-started.json').exists():
        raise RuntimeError('interrupted_cell_not_reissued: ' + item['cell'])
    work = folder / 'work'
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(OUT / 'inputs/original.xlsx', folder / 'input.xlsx')
    base.save(folder / 'cell-started.json', {**item, 'started_at': datetime.now(timezone.utc).isoformat()})
    conversation = [{'role': 'user', 'content': (OUT / 'prompts' / f'{item["condition"]}.txt').read_text()}]
    rounds, ids, status = [], set(), 'budget_exhausted'
    try:
        for number in range(1, manifest['max_rounds'] + 1):
            target = folder / f'round-{number}'
            response = request(target / 'response.json', conversation, manifest)
            call, args = validated_call(response, ids)
            record = {'round': number, 'usage': response['usage'], 'request_elapsed_s': response['elapsed_s'],
                      'response_model': response['response_model'], 'action': call['name'], 'call_id': call['call_id']}
            rounds.append(record)
            if call['name'] == 'finish':
                append_tool_result(conversation, response, call, {'status': 'agent_finished'}, target / 'tool-result.json')
                status = 'agent_finished'
            else:
                execution = base.sandbox(args['code'], work, target, manifest['image_id'])
                record['execution'] = execution
                append_tool_result(conversation, response, call, execution, target / 'tool-result.json')
            base.save(target / 'round.json', record)
            print(json.dumps({'cell': item['cell'], 'round': number, 'action': call['name'],
                              'returncode': record.get('execution', {}).get('returncode'),
                              'request_elapsed_s': response['elapsed_s']}), flush=True)
            if status == 'agent_finished':
                break
    except RuntimeError as error:
        base.save(folder / 'failure.json', {**item, 'status': 'stopped_service_or_protocol',
                  'reason': str(error), 'completed_rounds': rounds, 'excluded_from_task_failure_denominator': True})
        raise
    result = {**item, 'status': status, 'rounds': rounds, **base.grade(work)}
    base.save(path, result)
    return result


def summarize(manifest):
    rows = [json.loads(p.read_text()) for item in manifest['order']
            if (p := OUT / 'runs' / item['cell'] / 'result.json').exists()]
    groups = {}
    for condition in 'KF':
        selected = [r for r in rows if r['condition'] == condition]
        rounds = [r for row in selected for r in row['rounds']]
        groups[condition] = {'completed': len(selected), **{k: sum(r[k] for r in selected)
            for k in ('coverage_correct', 'scores_correct', 'wins_correct', 'answer_correct', 'full_process_success')},
            'successful_responses': len(rounds), 'invalid_calls': 0,
            'python_executions': sum(r['action'] == 'python' for r in rounds),
            'runtime_errors': sum(r.get('execution', {}).get('returncode', 0) != 0 for r in rounds),
            'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
            'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    complete = len(rows) == manifest['planned_trajectories']
    result = {'status': 'completed' if complete else 'incomplete', 'completed_trajectories': len(rows),
              'planned_trajectories': manifest['planned_trajectories'], 'groups': groups,
              'independent_tasks': 1, 'development_case_only': True,
              'prior_effect_interpretation': 'descriptive_only_requires_process_readout' if complete else 'pending',
              'next_action': 'report_and_stop_expansion' if complete else 'finish_frozen_batch'}
    base.save(OUT / 'batch-status.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    base.validate(manifest)
    print(json.dumps({'prepared': True, 'harness': manifest['harness'], 'order': manifest['order']}), flush=True)
    if not args.run:
        return 0
    try:
        preflight = interface_preflight(manifest)
        print(json.dumps({'interface_preflight': preflight['status'], 'real_function_calls': 2,
                          'matching_tool_result_received_and_used': True}), flush=True)
        for item in manifest['order']:
            row = run_cell(item, manifest)
            summarize(manifest)
            print(json.dumps({k: row[k] for k in ('cell', 'status', 'coverage_correct', 'scores_correct',
                                                'answer_correct', 'full_process_success')}), flush=True)
        base.validate(manifest)
        print(json.dumps(summarize(manifest)), flush=True)
    except RuntimeError as error:
        result = summarize(manifest)
        result.update(status='stopped', reason=str(error))
        base.save(OUT / 'batch-status.json', result)
        print(json.dumps({'status': 'stopped', 'reason': str(error)}), flush=True)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
