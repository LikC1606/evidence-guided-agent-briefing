"""Matched second-search budgets, shared observed ledger, identical final policy."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import signal
import socket
import sys
from urllib.request import ProxyHandler, build_opener

import run_fire_condition_coverage as coverage

previous = coverage.previous
transfer = previous.transfer
exp = coverage.exp
ROOT = exp.pilot.PROJECT / 'artifacts/fire-gap-search-20261016'
ARMS = ('generic_followup', 'egab_gap_followup')
GAP_CARD = {
    'claim': 'An unresolved identifying relation can change the answer verdict.',
    'rival': 'More general facts about the candidate are sufficient.',
    'test': 'Select one unresolved explicit identifying condition from the audit that could distinguish this candidate from a plausible rival. Query the proposed candidate together with that condition, preserving names supplied by the question. Seek a direct record rather than a general biography. Do not omit the candidate to discover a familiar namesake.',
    'applicability': 'The audit is fallible: check its wording against QUESTION. Preserve dates, places, roles and qualifications. Do not invent a condition or an alternative answer.',
    'falsification': 'A result resolves the gap only if it addresses the same candidate and condition. Topic overlap and lack of a mention are not counterevidence.',
    'abstain_if': 'If there is no interpretable unresolved condition, verify a distinguishing explicit condition of the question using the proposed candidate.'}
QUERY_TEMPLATE = '''Given an original QUESTION, a RESPONSE to verify, initial search records, the initial query, and a prior model's CONDITION AUDIT, propose exactly ONE additional Google search query. The audit is unverified model assessment, not evidence or an external verdict. Recheck its claims against QUESTION and the records. Do not give a factual verdict. Avoid simply repeating the initial query.

RETRIEVAL POLICY:
[POLICY]

Return only one flat JSON object with two string fields: target_condition (the factual link the query will test) and search_query. Escape quotation marks inside strings. Do not include nested objects or arrays.

QUESTION:
[QUESTION]

RESPONSE:
[RESPONSE]

INITIAL QUERY:
[INITIAL_QUERY]

INITIAL SEARCH RECORDS:
[RECORDS]

CONDITION AUDIT:
[AUDIT]'''


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['gap_card'] == GAP_CARD and manifest['query_template'] == QUERY_TEMPLATE
        return manifest
    source = coverage.prepare()
    assert exp.read(coverage.ROOT / 'audit.json')['records_valid']
    inputs = dict(source['input_hashes'])
    paths = [Path(__file__), coverage.ROOT / 'manifest.json', coverage.ROOT / 'audit.json',
             coverage.ROOT / 'supplemental-ledger-audit.json']
    for task in source['tasks']:
        paths.append(coverage.ROOT / 'runs' / task['id'] / coverage.ARMS[1] / 'verdict/calls/001/response.json')
        paths.append(previous.source_folder(task) / 'result.json')
    for path in paths:
        inputs[str(path.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(path)
    manifest = {
        'version': 'fire-gap-search-v1', 'tasks': source['tasks'], 'arms': list(ARMS),
        'labels_path': source['labels_path'], 'input_hashes': inputs,
        'query_template': QUERY_TEMPLATE, 'gap_card': GAP_CARD,
        'policies': {ARMS[0]: 'Find additional factual information useful for verifying the response in the context of the question. You may check any response assertion or question condition not adequately established by the existing records.',
                     ARMS[1]: json.dumps(GAP_CARD, separators=(',', ':'))},
        'final_template': source['control_template'], 'context_wrapper': source['context_wrapper'],
        'search_parameters': exp.read(transfer.ROOT / 'manifest.json')['search_parameters'],
        'search_suffix': transfer.SUFFIX, 'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'maximum_new_model_calls': 4 * len(source['tasks']), 'maximum_new_searches': 2 * len(source['tasks']),
        'primary': 'egab_gap_followup vs generic_followup: same observed audit, initial evidence, one additional query budget and final policy. The retrieval prior alone changes.',
        'selection': 'All 38 original responses with unchanged labels, including the malformed audit. Pass its original string unchanged to both planners; do not repair it.',
        'ordering': 'Three concurrent task blocks; alternate arm order by task index. Fresh planner and final verdict in each arm.',
        'cache': 'Share a new search response only for exactly identical queries within the same task. Each arm still incurs one logical additional search. No reuse of historical second searches.',
        'screen': {'minimum_net_correct': 2, 'no_class_recall_loss': True, 'positive_question_pair_gain': True,
                   'maximum_pipeline_token_ratio': 1.5, 'meaning': 'Exploratory engineering screen, not held-out or significance evidence.'},
        'limitations': ['All 38 responses and labels are exposed development data; the retrieval prior is motivated by previous failures.',
                       'Both planners receive the same frozen model audit. The final verdict receives neither audit nor planner rationale. Tests a retrieval prior conditional on this shared state, not the entire ledger-construction method.',
                       'A single stochastic run, 19 correlated question pairs and ambiguous original labels. No relabeling or task filtering.',
                       'One historical initial search and one fresh additional search per arm; fixed budget, not original adaptive FIRE or full EGAB.',
                       'Known benchmark hosts and copied questions are filtered symmetrically; unknown retrieval contamination and pretraining exposure may remain.',
                       'The policies have different wording and length; an engineering component comparison, not proof of a uniquely structural effect.']}
    exp.pilot.write(ROOT / 'manifest.json', manifest)
    print(json.dumps({'tasks': len(source['tasks']), 'maximum_new_calls': manifest['maximum_new_model_calls'], 'maximum_new_searches': manifest['maximum_new_searches']}), flush=True)
    return manifest


def observed_audit(task):
    response = exp.read(coverage.ROOT / 'runs' / task['id'] / coverage.ARMS[1] / 'verdict/calls/001/response.json')
    payload = previous.decode(response)
    return payload.get('condition_audit', '') if isinstance(payload, dict) else ''


def planner_prompt(task, arm, manifest):
    values = {'POLICY': manifest['policies'][arm], 'QUESTION': task['question'],
              'RESPONSE': task['response_to_check'], 'INITIAL_QUERY': exp.read(previous.source_folder(task) / 'result.json')['query'],
              'RECORDS': json.dumps(previous.records(task), ensure_ascii=False, separators=(',', ':')),
              'AUDIT': observed_audit(task)}
    prompt = manifest['query_template']
    for key, value in values.items():
        prompt = prompt.replace('[' + key + ']', value)
    return prompt


def final_prompt(task, material, manifest):
    new = [dict(source_id=f'N{i}', title=s.get('title', ''), url=s.get('link', ''),
                snippet=s.get('snippet', ''), attributes=s.get('attributes', {}))
           for i, s in enumerate(material['sources'], 1)]
    records = previous.records(task) + new
    knowledge = json.dumps(records, ensure_ascii=False, separators=(',', ':'))
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    return manifest['final_template'].replace('[KNOWLEDGE]', knowledge).replace('[STATEMENT]', statement).strip(' \n')


def valid_query(payload):
    return isinstance(payload, dict) and isinstance(payload.get('search_query'), str) and bool(payload['search_query'].strip()) and 'final_answer' not in payload


def block(index, task, manifest, relay):
    for arm in ARMS if index % 2 == 0 else ARMS[::-1]:
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        payload = transfer.safe_call(folder / 'planner', planner_prompt(task, arm, manifest), relay)
        valid = valid_query(payload)
        query = payload['search_query'].strip() if valid else None
        target = payload.get('target_condition') if isinstance(payload, dict) else None
        prediction, status = None, 'invalid_planner'
        if valid:
            wire_query = query + manifest['search_suffix']
            search_folder = folder / 'search'
            if not (search_folder / 'sources.json').exists():
                for other in ARMS:
                    other_folder = ROOT / 'runs' / task['id'] / other / 'search'
                    if other != arm and (other_folder / 'sources.json').exists() and exp.read(other_folder / 'sources.json')['query'] == wire_query:
                        hashes = {}
                        for name in ('request.json', 'response.json', 'sources.json'):
                            source = other_folder / name
                            exp.pilot.write(search_folder / name, exp.read(source))
                            hashes[str(source.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(source)
                        exp.pilot.write(search_folder / 'reuse.json', {'source_sha256': hashes})
                        break
            transfer.clue.search(search_folder, wire_query, relay, manifest)
            material = transfer.filter_material(task, exp.read(search_folder / 'response.json')['body'])
            exp.pilot.write(folder / 'acquired.json', material)
            payload = transfer.safe_call(folder / 'verdict', final_prompt(task, material, manifest), relay)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            status = 'completed' if prediction is not None else 'invalid_verdict'
        usage = [exp.read(p)['usage'] for p in folder.glob('*/calls/001/response.json')]
        exp.pilot.write(folder / 'result.json', {'id': task['id'], 'arm': arm, 'status': status,
            'prediction': prediction, 'query': query, 'target_condition': target,
            'model_calls': len(usage), 'logical_new_searches': int(valid),
            'actual_new_searches': int(valid and not (folder / 'search/reuse.json').exists()),
            'input_tokens': sum(u['prompt_tokens'] for u in usage),
            'output_tokens': sum(u['completion_tokens'] for u in usage)})


def check_call(path, prompt, hashes):
    assert len(list(path.parent.glob('*/response.json'))) == 1
    request, response = exp.read(path / 'request.json'), exp.read(path / 'response.json')
    assert request == {'model': 'deepseek', 'messages': [{'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt}], 'temperature': .5, 'max_tokens': 2048}
    for p in (path / 'request.json', path / 'response.json'):
        hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
    usage = response['usage']
    assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
    return previous.decode(response), usage


def finish(manifest):
    labels = exp.read(exp.pilot.PROJECT / manifest['labels_path'])
    rows, hashes, filtering = {}, {}, {}
    for arm in ARMS:
        rows[arm] = []
        filtering[arm] = {'removed_sources': 0, 'empty_additional_evidence': 0}
        for task in manifest['tasks']:
            folder = ROOT / 'runs' / task['id'] / arm
            row = exp.read(folder / 'result.json')
            assert (row['id'], row['arm']) == (task['id'], arm)
            plan, before = check_call(folder / 'planner/calls/001', planner_prompt(task, arm, manifest), hashes)
            valid = valid_query(plan)
            assert row['logical_new_searches'] == int(valid)
            usages = [before]
            if valid:
                assert row['query'] == plan['search_query'].strip() and row['target_condition'] == plan.get('target_condition')
                wire_query = row['query'] + manifest['search_suffix']
                request, raw = exp.read(folder / 'search/request.json'), exp.read(folder / 'search/response.json')
                assert request['params'] == {'q': wire_query, **manifest['search_parameters']} and raw['status'] == 200
                material = transfer.filter_material(task, raw['body'])
                assert material == exp.read(folder / 'acquired.json')
                reuse = folder / 'search/reuse.json'
                if reuse.exists():
                    for name, digest in exp.read(reuse)['source_sha256'].items():
                        source = exp.pilot.PROJECT / name
                        assert exp.pilot.sha(source) == digest and exp.read(source) == exp.read(folder / 'search' / source.name)
                assert row['actual_new_searches'] == int(not reuse.exists())
                payload, after = check_call(folder / 'verdict/calls/001', final_prompt(task, material, manifest), hashes)
                usages.append(after)
                prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
                assert (row['prediction'], row['status']) == (prediction, 'completed' if prediction is not None else 'invalid_verdict')
                filtering[arm]['removed_sources'] += len(material['removed'])
                filtering[arm]['empty_additional_evidence'] += not material['sources']
                for name in ('request.json', 'response.json'):
                    p = folder / 'search' / name
                    hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            else:
                assert row['prediction'] is None and row['status'] == 'invalid_planner' and row['actual_new_searches'] == 0
            assert row['model_calls'] == len(usages)
            assert row['input_tokens'] == sum(u['prompt_tokens'] for u in usages)
            assert row['output_tokens'] == sum(u['completion_tokens'] for u in usages)
            rows[arm].append(row)
    scores = {a: exp.metrics(v, labels) for a, v in rows.items()}
    pairs = transfer.clue.previous.compare(rows[ARMS[0]], rows[ARMS[1]], labels)
    questions = previous.question_comparison(rows[ARMS[0]], rows[ARMS[1]], manifest['tasks'], labels)
    shared_tokens = sum(exp.read(previous.source_folder(t) / 'planner/calls/001/response.json')['usage']['total_tokens'] + exp.read(coverage.ROOT / 'runs' / t['id'] / coverage.ARMS[1] / 'verdict/calls/001/response.json')['usage']['total_tokens'] for t in manifest['tasks'])
    pipeline = {a: v['tokens'] + shared_tokens for a, v in scores.items()}
    ratio = pipeline[ARMS[1]] / pipeline[ARMS[0]]
    passed = pairs['net'] >= manifest['screen']['minimum_net_correct'] and all(v['valid'] == len(manifest['tasks']) for v in scores.values())
    passed = passed and all(scores[ARMS[1]]['confusion'][k] >= scores[ARMS[0]]['confusion'][k] for k in ('tp', 'tn'))
    passed = passed and questions['candidate_both_correct'] > questions['control_both_correct'] and ratio <= manifest['screen']['maximum_pipeline_token_ratio']
    result = {'tasks': len(manifest['tasks']), 'questions': len(manifest['tasks']) // 2, 'arms': scores,
              'paired': pairs, 'question_level': questions, 'search_filter': filtering,
              'actual_new_searches': {a: sum(r['actual_new_searches'] for r in rows[a]) for a in ARMS},
              'shared_replayed_tokens': shared_tokens, 'logical_pipeline_tokens': pipeline, 'pipeline_token_ratio': ratio,
              'engineering_screen_passed': bool(passed), 'limitations': manifest['limitations']}
    assert sum(v['model_calls'] for v in scores.values()) <= manifest['maximum_new_model_calls']
    assert sum(result['actual_new_searches'].values()) <= manifest['maximum_new_searches']
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'), 'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'artifact_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k != 'limitations'}), flush=True)


def main():
    manifest = prepare()
    if '--prepare' in sys.argv:
        return
    if '--audit' in sys.argv:
        finish(manifest)
        return
    if '--relay' in sys.argv:
        assert socket.gethostname().split('.')[0] == 'login01' and os.environ.get('SERPER_API_KEY')
        exp.build_opener = lambda *args: build_opener(ProxyHandler({}))
        server = exp.relay_base.ThreadingHTTPServer((socket.gethostbyname('login01'), 0), exp.RelayHandler)
        exp.pilot.write(ROOT / 'relay.json', {'url': f'http://{server.server_address[0]}:{server.server_address[1]}', 'pid': os.getpid()})
        print(json.dumps({'relay_ready': True}), flush=True)
        signal.alarm(1800)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    relay = exp.read(ROOT / 'relay.json')['url']
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, i, t, manifest, relay) for i, t in enumerate(manifest['tasks'])]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed': n, 'total': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
