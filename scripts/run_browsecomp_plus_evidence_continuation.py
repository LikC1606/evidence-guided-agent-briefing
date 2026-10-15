#!/usr/bin/env python3
"""Bounded development continuation of five cached native action prefixes."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import sys
import tomllib

import run_browsecomp_plus_native as native

ROOT = native.ROOT
SOURCE = ROOT / 'artifacts/browsecomp-plus-evidence-checkpoint-20261011'
OUTPUT = ROOT / 'artifacts/browsecomp-plus-evidence-continuation-20261011'
read, write, require, sha, now = native.read, native.write_new, native.require, native.sha, native.now
USAGE_KEYS = ('prompt_tokens', 'completion_tokens', 'total_tokens')


def save(path, value):
    if path.exists():
        require(read(path) == value, 'Cached continuation artifact differs: ' + str(path))
    else:
        write(path, value)


def prepare():
    require(not (OUTPUT / 'manifest.json').exists(), 'Continuation already frozen')
    parent_manifest = read(SOURCE / 'manifest.json')
    for name, expected in parent_manifest['sha256'].items():
        require(sha(SOURCE / name) == expected, 'Checkpoint input changed')
    for path, expected in parent_manifest['code_sha256'].items():
        require(sha(Path(path)) == expected, 'Checkpoint code changed')
    tasks = read(SOURCE / 'tasks.json')
    protocol = dict(read(SOURCE / 'protocol.json'))
    protocol.update(frozen_at_utc=now(), phase='bounded development trajectory completion',
        parent_protocol=str((SOURCE / 'protocol.json').relative_to(ROOT)),
        prior_stage_limit='The original six-call checkpoint remains complete and unchanged. This separately frozen phase is authorized by the next-step request; it is not the fresh confirmation proposed in the prior report.',
        development_only=True, selection='Reuse all six post-hoc enriched development paths; continue only the five valid native prefixes. Carry the original truncation into the six-path aggregate without a retry.',
        estimand='Supported terminal completion and evidence acquisition under a short follow-up budget on the same development cases; no independent samples or efficacy estimate.',
        followup_tool_actions=4, model_api_attempt_cap=25, max_followup_calls_per_valid_prefix=5,
        concurrent_paths=3, decisions_per_case_per_arm=None,
        stop_rule='At most four further search/read actions and one terminal-only request per valid prefix. Stop earlier on answer or any delivery failure. No retries, rescue, extra output tokens, new cases, or prompt ablations.',
        continuation_gate=None,
        primary='Review terminal semantic correctness and support in text actually exposed before the answer; distinguish exact quotes from sufficient entity/relation/target support.',
        history_policy='Preserve the exact original request messages, original assistant message including reasoning and native call ID, and its saved tool observation. Add only the common follow-up budget to tool responses.',
        prohibited_model_inputs=['private-reference.json', 'private-target-obligations.json', 'private-source-review.json', 'supplementary-read-audit', 'gold IDs or operator-suggested next read IDs'],
        cost_accounting='Report new unique requests separately; count each of the six original prefix requests once in cumulative trajectory cost. Operator source-selection cost remains excluded and disclosed.')
    paths = [SOURCE / n for n in ('protocol.json', 'manifest.json', 'tasks.json', 'private-reference.json', 'private-target-obligations.json', 'results.json')]
    prefixes = []
    for task in tasks:
        paths.append(ROOT / task['initial_observation_path'])
        for arm in protocol['arms']:
            directory = SOURCE / 'decisions' / task['query_id'] / arm
            result = read(directory / 'result.json')
            record = read(directory / 'step-00/record.json')
            require(result['status'] == record['status'], 'Prefix status mismatch')
            paths.extend(directory / n for n in ('result.json', 'step-00/request.json', 'step-00/record.json', 'step-00/response.raw.json'))
            if record['status'] == 'response':
                require(record['action']['action'] == 'search', 'Expected saved search prefix')
                require(record['assistant_message']['tool_calls'][0]['function']['name'] == 'search', 'Prefix native action mismatch')
                paths.append(directory / 'tool-observation.json')
            prefixes.append({'query_id': task['query_id'], 'arm': arm, 'status': record['status'],
                'directory': str(directory.relative_to(ROOT))})
    require(len(prefixes) == 6 and sum(p['status'] == 'response' for p in prefixes) == 5, 'Unexpected prefix cohort')
    write(OUTPUT / 'tasks.json', tasks)
    write(OUTPUT / 'prefixes.json', prefixes)
    write(OUTPUT / 'protocol.json', protocol)
    paths.extend(OUTPUT / n for n in ('tasks.json', 'prefixes.json', 'protocol.json'))
    write(OUTPUT / 'manifest.json', {'frozen_at_utc': now(),
        'input_sha256': {str(p.relative_to(ROOT)): sha(p) for p in paths},
        'code_sha256': {str(p): sha(p) for p in (Path(__file__).resolve(), Path(native.__file__).resolve(), Path(native.legacy.__file__).resolve())}})
    print(json.dumps({'frozen': True, 'paths': 6, 'continuable_paths': 5, 'new_request_cap': 25}), flush=True)


def tool_message(record, observation, remaining):
    return {'role': 'tool', 'tool_call_id': record['assistant_message']['tool_calls'][0]['id'],
        'content': json.dumps({'tool_observation': observation, 'remaining_tool_actions': remaining,
            'next_action_rule': 'answer only; submit null if the observed evidence is insufficient' if remaining == 0
                else 'choose search, read or answer; submit null if undetermined at the end of the budget',
            'phase': 'bounded continuation; at most four additional search/read actions, then answer'}, ensure_ascii=False)}


def episode(task, prefix, protocol, key):
    directory = OUTPUT / 'episodes' / task['query_id'] / prefix['arm']
    if (directory / 'result.json').exists():
        return read(directory / 'result.json')
    original = ROOT / prefix['directory']
    first = read(original / 'step-00/record.json')
    payload = read(original / 'step-00/request.json')
    messages = payload['messages'][:]
    exposures, observations, records, trace = {}, [], [], []
    initial = [read(ROOT / task['initial_observation_path'])] if prefix['arm'] == 'observed_source' else []

    def expose(observation):
        if observation['tool'] == 'search':
            for hit in observation['hits']:
                exposures.setdefault(hit['docid'], []).append(hit['snippet'])
        elif 'text' in observation:
            exposures.setdefault(observation['docid'], []).append(observation['text'])

    for observation in initial:
        expose(observation)
    result = {'query_id': task['query_id'], 'arm': prefix['arm'], 'prefix_status': first['status'],
        'status': first['status'], 'new_tool_actions': 0, 'initial_observation_paths':
        [task['initial_observation_path']] if initial else [], 'prefix_directory': prefix['directory']}
    if first['status'] == 'response':
        observation = read(original / 'tool-observation.json')
        expose(observation)
        observations.append({'step': 0, 'action': first['action'], 'observation': observation, 'reused_prefix': True})
        trace.append({'step': 0, 'action': first['action'], 'reused_prefix': True})
        messages += [first['assistant_message'], tool_message(first, observation, protocol['followup_tool_actions'])]
        result['status'] = 'running'
    corpus = native.legacy.Corpus(Path(protocol['index_path']), protocol['limits'])
    try:
        for number in range(1, protocol['max_followup_calls_per_valid_prefix'] + 1) if first['status'] == 'response' else []:
            terminal = result['new_tool_actions'] == protocol['followup_tool_actions']
            available = [t for t in protocol['tools'] if t['function']['name'] == 'answer'] if terminal else protocol['tools']
            request = {**payload, 'messages': messages[:], 'tools': available}
            record = native.generation(directory, number, request, protocol, key)
            records.append(record)
            if record['status'] != 'response':
                result.update(status=record['status'], abort_batch=record.get('http_status') in {401, 403, 404})
                print(json.dumps({'query_id': task['query_id'], 'arm': prefix['arm'], 'step': number, 'status': record['status']}), flush=True)
                break
            action = record['action']
            trace.append({'step': number, 'action': action, 'reused_prefix': False})
            print(json.dumps({'query_id': task['query_id'], 'arm': prefix['arm'], 'step': number, 'action': action['action']}), flush=True)
            if action['action'] == 'answer':
                result.update(status='answered', answer=action['answer'], evidence=action['evidence'])
                result['citation_checks'] = [{'docid': e['docid'],
                    'exact_observed_quote': any(e['quote'] in text for text in exposures.get(e['docid'], [])),
                    'exact_source_quote': corpus.source_contains(e['docid'], e['quote'])} for e in action['evidence']]
                result['valid_observed_quotes'] = bool(result['citation_checks']) and all(
                    c['exact_observed_quote'] and c['exact_source_quote'] for c in result['citation_checks'])
                break
            if terminal:
                result['status'] = 'tool_budget_violation'
                break
            observation = corpus.search(action['query']) if action['action'] == 'search' else corpus.read_document(action['docid'], action['offset'])
            save(directory / f'step-{number:02}' / 'tool-observation.json', observation)
            expose(observation)
            observations.append({'step': number, 'action': action, 'observation': observation, 'reused_prefix': False})
            result['new_tool_actions'] += 1
            remaining = protocol['followup_tool_actions'] - result['new_tool_actions']
            messages += [record['assistant_message'], tool_message(record, observation, remaining)]
    finally:
        corpus.connection.close()
    require(result['status'] != 'running', 'Continuation exhausted without terminal status')
    result.update(new_generation_attempts=len(records), cumulative_generation_attempts=len(records) + 1,
        new_usage={k: sum(int(r.get('usage', {}).get(k) or 0) for r in records) for k in USAGE_KEYS},
        cumulative_usage={k: sum(int(r.get('usage', {}).get(k) or 0) for r in [first] + records) for k in USAGE_KEYS},
        observations=observations, action_trace=trace, exposed_docids=sorted(exposures),
        new_reported_reasoning_tokens=sum(int(r.get('usage', {}).get('completion_tokens_details', {}).get('reasoning_tokens') or 0) for r in records))
    write(directory / 'result.json', result)
    print(json.dumps({'query_id': task['query_id'], 'arm': prefix['arm'], 'status': result['status'],
        'new_calls': len(records), 'valid_observed_quotes': result.get('valid_observed_quotes')}), flush=True)
    return result


def run():
    manifest = read(OUTPUT / 'manifest.json')
    for name, expected in manifest['input_sha256'].items():
        require(sha(ROOT / name) == expected, 'Frozen continuation input changed: ' + name)
    for path, expected in manifest['code_sha256'].items():
        require(sha(Path(path)) == expected, 'Frozen continuation code changed')
    protocol = read(OUTPUT / 'protocol.json')
    index = Path(protocol['index_path'])
    require(index.stat().st_size == protocol['index_bytes'] and index.stat().st_mtime_ns == protocol['index_mtime_ns'], 'Corpus changed')
    provider = tomllib.loads(native.legacy.CONFIG.read_text())['model_providers'][protocol['provider']]
    require(provider['base_url'].rstrip('/') == protocol['base_url'] and provider['env_key'] == protocol['credential_env'], 'Provider changed')
    key = os.environ.get(protocol['credential_env'])
    require(bool(key), 'Configured Westlake credential missing')
    tasks = {t['query_id']: t for t in read(OUTPUT / 'tasks.json')}
    prefixes = read(OUTPUT / 'prefixes.json')
    existing = list((OUTPUT / 'episodes').glob('*/*/step-*/started.json'))
    require(len(existing) <= protocol['model_api_attempt_cap'], 'Request cap already exceeded')
    results = []
    for start in range(0, len(prefixes), protocol['concurrent_paths']):
        batch = prefixes[start:start + protocol['concurrent_paths']]
        with ThreadPoolExecutor(max_workers=protocol['concurrent_paths']) as pool:
            results.extend(pool.map(lambda p: episode(tasks[p['query_id']], p, protocol, key), batch))
        progress = {'updated_at_utc': now(), 'completed_paths': len(results), 'planned_paths': len(prefixes),
            'new_calls': sum(r['new_generation_attempts'] for r in results), 'statuses': dict(Counter(r['status'] for r in results))}
        (OUTPUT / 'progress.json').write_text(json.dumps(progress, indent=2) + '\n')
        print(json.dumps(progress), flush=True)
        if any(r.get('abort_batch') for r in results):
            break
    if len(results) == len(prefixes):
        require(sum(r['new_generation_attempts'] for r in results) <= protocol['model_api_attempt_cap'], 'New request cap exceeded')
        save(OUTPUT / 'results.json', results)
        summary = {'paths': len(results), 'statuses': dict(Counter(r['status'] for r in results)),
            'new_unique_calls': sum(r['new_generation_attempts'] for r in results), 'reused_prefix_calls': len(prefixes),
            'cumulative_unique_calls': sum(r['cumulative_generation_attempts'] for r in results),
            'non_null_answers': sum(r['status'] == 'answered' and r['answer'] is not None for r in results),
            'answers_with_exact_observed_quotes': sum(r.get('valid_observed_quotes', False) for r in results),
            'new_reported_usage': {k: sum(r['new_usage'][k] for r in results) for k in USAGE_KEYS},
            'cumulative_reported_usage': {k: sum(r['cumulative_usage'][k] for r in results) for k in USAGE_KEYS}}
        save(OUTPUT / 'summary.json', summary)
        print(json.dumps(summary), flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 2 and sys.argv[1] in ('prepare', 'run'), 'Choose prepare or run')
    prepare() if sys.argv[1] == 'prepare' else run()
