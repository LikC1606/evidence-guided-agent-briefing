"""Equal-search-budget test of a clue-first EGAB retrieval prior."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import sys
import time
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener

import run_fire_routed_verdict as previous

exp = previous.exp
SOURCE = previous.SOURCE
ROOT = exp.pilot.PROJECT / 'artifacts/fire-clue-retrieval-20261015'
ARMS = ('routed_control', 'egab_clue_search')
CARD = {
    'claim': 'Test whether the proposed answer fits the question conditions.',
    'rival': 'The proposed candidate anchors search to an irrelevant biography.',
    'test': 'Pick the most distinguishing unresolved role, relationship, origin or event in QUESTION. Query those clues without the proposed candidate full name or surname; retain names explicitly supplied by QUESTION. Seek a direct record, allowing a different candidate to emerge.',
    'applicability': 'Use only explicit question conditions. Preserve time, place, amounts and attribution. Do not invent an alternative candidate.',
    'falsification': 'A rival entity matters only if it fits the distinguishing condition; topic overlap and missing support are not disproof.',
    'abstain_if': 'If QUESTION has no interpretable identifying condition, query the response claim normally. Premises and snippets may be wrong.'}


def prepare():
    exp.prepare()
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['card'] == CARD
        return manifest
    source = exp.read(SOURCE / 'manifest.json')
    inputs = dict(source['input_hashes'])
    for p in (Path(__file__), Path(previous.__file__),
              Path(previous.intervention.__file__), SOURCE / 'manifest.json',
              SOURCE / 'summary.json', SOURCE / 'audit.json',
              previous.ROOT / 'manifest.json', previous.ROOT / 'summary.json',
              previous.ROOT / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    for t in source['tasks']:
        if not previous.use_constraint_audit(t['response_to_check']):
            old = SOURCE / 'runs' / t['id'] / 'compact_json'
            for p in (old / 'result.json', old / 'planner/calls/001/response.json',
                      old / 'verdict/calls/001/response.json'):
                inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest = {
        'version': 'fire-clue-retrieval-v1', 'tasks': source['tasks'],
        'arms': list(ARMS), 'card': CARD, 'query_template': source['query_template'],
        'priors': {ARMS[0]: source['priors']['compact_json'],
                   ARMS[1]: json.dumps(CARD, separators=(',', ':'))},
        'context_wrapper': source['context_wrapper'],
        'final_template': previous.intervention.FINAL_TEMPLATE,
        'search_parameters': source['search_parameters'], 'input_hashes': inputs,
        'routed_ids': [t['id'] for t in source['tasks'] if previous.use_constraint_audit(t['response_to_check'])],
        'expected_new_model_calls': 80, 'maximum_new_searches': 40,
        'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'change': 'Replace only the retrieval prior on the existing 20-task text router. Generate both planners and verdicts freshly, one search per policy; same initial knowledge and final policy. Other 163 tasks share frozen source predictions.',
        'screen': {'minimum_net_correct': 3, 'valid_per_arm': 183,
                   'require_positive_common_exclusion_net': True,
                   'meaning': 'Exploratory engineering screen, not statistical significance or independent validation.'},
        'cache': 'Only identical queries within the same task share a fresh response; no historical search cache. Charge one logical search per valid planner in each arm.',
        'limitations': [
            'An exposed development set; the retrieval intervention was motivated by its observed errors.',
            'Only the 20 routed tasks are rerun; remaining 163 predictions are shared replay.',
            'This tests a static EGAB prior component, not the full evidence-state method or the original adaptive FIRE loop.',
            'Same model and retrieval budget, but prior wording and token length differ.',
            'Search snippets can be incomplete or contaminated; report common source exclusions.',
            'No task-specific rules, alternative names in prompts, label revision, parse repair or selective repetition.']}
    assert len(manifest['routed_ids']) == 20
    exp.pilot.write(path, manifest)
    return manifest


def planner_prompt(task, arm, manifest):
    return manifest['query_template'].format(prior=manifest['priors'][arm],
        question=task['question'], response=task['response_to_check'], knowledge=task['knowledge'])


def final_prompt(task, material, manifest):
    knowledge = '\n'.join(x for x in (task['knowledge'], material['knowledge']) if x)
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    return manifest['final_template'].replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge).strip(' \n')


def search(folder, query, relay, manifest):
    import requests
    for attempt in range(3):
        try:
            return exp.search(folder, query, relay, manifest)
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else None
            exp.pilot.write(folder / 'transport_attempts' / f'{time.time_ns()}.json',
                            {'type': type(exc).__name__, 'status': status, 'attempt': attempt + 1})
            if status not in (None, 408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
            time.sleep(2 ** attempt)


def block(index, task, manifest, relay):
    routed = previous.use_constraint_audit(task['response_to_check'])
    order = ARMS if index % 2 == 0 else ARMS[::-1]
    for arm in order:
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        if not routed:
            old = SOURCE / 'runs' / task['id'] / 'compact_json/result.json'
            row = dict(exp.read(old))
            row.update({'arm': arm, 'routed': False, 'new_model_calls': 0,
                        'new_searches': 0, 'new_tokens': 0,
                        'replayed_result': str(old.relative_to(exp.pilot.PROJECT))})
        else:
            payload = exp.call(folder / 'planner', planner_prompt(task, arm, manifest), relay, exp.author_parser())
            query = payload.get('search_query') if isinstance(payload, dict) else None
            valid = isinstance(query, str) and bool(query.strip()) and not payload.get('final_answer')
            prediction, searches, status = None, 0, 'invalid_planner'
            if valid:
                query = query.strip()
                target = folder / 'search'
                if not (target / 'sources.json').exists():
                    for other in ARMS:
                        other_folder = ROOT / 'runs' / task['id'] / other / 'search'
                        if other != arm and (other_folder / 'sources.json').exists() and exp.read(other_folder / 'sources.json')['query'] == query:
                            hashes = {}
                            for name in ('request.json', 'response.json', 'sources.json'):
                                source = other_folder / name
                                exp.pilot.write(target / name, exp.read(source))
                                hashes[str(source.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(source)
                            exp.pilot.write(target / 'reuse.json', {'source_sha256': hashes})
                            break
                material = search(target, query, relay, manifest)
                exp.pilot.write(folder / 'acquired.json', material)
                searches = 1
                payload = exp.call(folder / 'verdict', final_prompt(task, material, manifest), relay, exp.author_parser())
                prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
                status = 'completed' if prediction is not None else 'invalid_verdict'
            usage = [exp.read(p)['usage'] for p in folder.glob('*/calls/001/response.json')]
            row = {'id': task['id'], 'arm': arm, 'routed': True, 'query': query,
                'prediction': prediction, 'status': status, 'model_calls': len(usage),
                'logical_new_searches': searches, 'new_model_calls': len(usage),
                'new_searches': int(searches and not (folder / 'search/reuse.json').exists()),
                'input_tokens': sum(u['prompt_tokens'] for u in usage),
                'output_tokens': sum(u['completion_tokens'] for u in usage),
                'new_tokens': sum(u['total_tokens'] for u in usage)}
        exp.pilot.write(folder / 'result.json', row)


def finish(manifest):
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    spec = importlib.util.spec_from_file_location('clue_offline_search', exp.pilot.UPSTREAM / 'eval/fire/query_serper.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parser = module.SerperAPI('offline-parser-only', k=3)
    rows, hashes, flags = {}, {}, []
    excluded = set(exp.read(SOURCE / 'summary.json')['sensitivity']['excluded_ids'])
    parse = exp.author_parser()
    for arm in ARMS:
        rows[arm] = []
        for task in manifest['tasks']:
            folder = ROOT / 'runs' / task['id'] / arm
            row = exp.read(folder / 'result.json')
            assert (row['id'], row['arm'], row['routed']) == (task['id'], arm, previous.use_constraint_audit(task['response_to_check']))
            rows[arm].append(row)
            if not row['routed']:
                old = SOURCE / 'runs' / task['id'] / 'compact_json/result.json'
                assert row['replayed_result'] == str(old.relative_to(exp.pilot.PROJECT))
                original = exp.read(old)
                assert all(row[k] == original[k] for k in ('prediction', 'status', 'model_calls', 'logical_new_searches', 'input_tokens', 'output_tokens'))
                assert (row['new_model_calls'], row['new_searches'], row['new_tokens']) == (0, 0, 0)
                continue
            def check(stage, prompt):
                location = folder / stage / 'calls/001'
                request, response = exp.read(location / 'request.json'), exp.read(location / 'response.json')
                assert request == {'model': 'deepseek', 'messages': [
                    {'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt}],
                    'temperature': .5, 'max_tokens': 2048}
                assert len(list(location.parent.glob('*/response.json'))) == 1
                for p in (location / 'request.json', location / 'response.json'):
                    hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
                usage = response['usage']
                assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
                return parse(response['choices'][0]['message']['content']), usage
            payload, before = check('planner', planner_prompt(task, arm, manifest))
            query = payload.get('search_query') if isinstance(payload, dict) else None
            valid = isinstance(query, str) and bool(query.strip()) and not payload.get('final_answer')
            usages = [before]
            if valid:
                assert row['query'] == query.strip()
                raw, material = exp.read(folder / 'search/response.json'), exp.read(folder / 'search/sources.json')
                assert raw['status'] == 200 and material['query'] == query.strip()
                assert parser._parse_results(raw['body']) == material['knowledge']
                assert raw['body'].get('organic', [])[:3] == material['sources']
                assert exp.read(folder / 'acquired.json') == material
                assert exp.read(folder / 'search/request.json')['params'] == {'q': query.strip(), **manifest['search_parameters']}
                reuse = folder / 'search/reuse.json'
                if reuse.exists():
                    for name, digest in exp.read(reuse)['source_sha256'].items():
                        source = exp.pilot.PROJECT / name
                        assert exp.pilot.sha(source) == digest
                        assert exp.read(source) == exp.read(folder / 'search' / source.name)
                payload, after = check('verdict', final_prompt(task, material, manifest))
                usages.append(after)
                prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
                assert (row['prediction'], row['status']) == (prediction, 'completed' if prediction is not None else 'invalid_verdict')
                assert row['logical_new_searches'] == 1 and row['new_searches'] == int(not reuse.exists())
                for source in material['sources']:
                    url = urlparse(source.get('link', ''))
                    if url.hostname in ('huggingface.co', 'www.huggingface.co') and url.path.startswith('/datasets/'):
                        excluded.add(task['id'])
                        flags.append({'id': task['id'], 'arm': arm, 'source': source})
            else:
                assert row['status'] == 'invalid_planner' and row['prediction'] is None
                assert row['logical_new_searches'] == row['new_searches'] == 0
            assert row['input_tokens'] == sum(u['prompt_tokens'] for u in usages)
            assert row['output_tokens'] == sum(u['completion_tokens'] for u in usages)
            assert row['new_tokens'] == row['input_tokens'] + row['output_tokens']
            assert row['model_calls'] == row['new_model_calls'] == len(usages)
    pairs = previous.compare(rows[ARMS[0]], rows[ARMS[1]], labels)
    retained = {a: [r for r in rows[a] if r['id'] not in excluded] for a in ARMS}
    sensitivity_pairs = previous.compare(retained[ARMS[0]], retained[ARMS[1]], labels)
    metrics = {a: exp.metrics(rows[a], labels) for a in ARMS}
    totals = {a: {k: sum(r[k] for r in rows[a]) for k in ('new_model_calls', 'new_searches', 'new_tokens')} for a in ARMS}
    assert sum(t['new_model_calls'] for t in totals.values()) <= manifest['expected_new_model_calls']
    assert sum(t['new_searches'] for t in totals.values()) <= manifest['maximum_new_searches']
    result = {'arms': metrics, 'routed_subset': {a: exp.metrics([r for r in rows[a] if r['routed']], labels) for a in ARMS},
        'paired': pairs, 'actual_new': totals, 'new_dataset_hits': flags,
        'sensitivity': {'excluded_ids': sorted(excluded), 'tasks': len(retained[ARMS[0]]),
            'arms': {a: exp.metrics(retained[a], labels) for a in ARMS}, 'paired': sensitivity_pairs},
        'accuracy_screen_passed': pairs['net'] >= manifest['screen']['minimum_net_correct'] and sensitivity_pairs['net'] > 0 and all(v['valid'] == manifest['screen']['valid_per_arm'] for v in metrics.values()),
        'limitations': manifest['limitations']}
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'tasks_per_arm': len(manifest['tasks']),
        'router_recomputed_from_text': True, 'new_totals': totals,
        'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'),
        'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'artifact_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k not in ('limitations', 'new_dataset_hits')}), flush=True)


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
        signal.alarm(3600)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    relay = exp.read(ROOT / 'relay.json')['url']
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, i, t, manifest, relay) for i, t in enumerate(manifest['tasks'])]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed_blocks': n, 'expected_blocks': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
