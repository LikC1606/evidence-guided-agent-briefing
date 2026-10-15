"""One frozen semantic-compression trial; historical references stay untouched."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import socket
import sys
import time
from urllib.request import ProxyHandler, build_opener

import run_fire_question_targeting as exp

SOURCE = exp.ROOT
ROOT = exp.pilot.PROJECT / 'artifacts/fire-compact-prior-20261015'
ARM = 'compact_prior'
CARD = {
    'claim': 'Check the answer against question conditions, not just candidate facts.',
    'rival': 'A candidate biography already resolves the answer.',
    'test': 'Query one uncovered role, event, origin, time or relation; seek a direct record linking it to the candidate.',
    'applicability': 'Use explicit question/response conditions; preserve date, place, quantity and attribution.',
    'falsification': 'Topic overlap or another entity, relation or period is insufficient. Missing support is not contradiction.',
    'abstain_if': 'Without a clear condition, query the factual claim. Question premises and old snippets may be wrong; invent no evidence.'}


def prepare(source):
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['card'] == CARD
        return manifest
    references = {a: exp.read(SOURCE / 'summary.json')['arms'][a]
                  for a in ('initial_only', 'generic_search', 'prose_prior', 'egab_prior')}
    inputs = dict(source['input_hashes'])
    for p in (Path(__file__), SOURCE / 'manifest.json', SOURCE / 'summary.json', SOURCE / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest = {
        'version': 'fire-compact-prior-v1', 'tasks': source['tasks'], 'arms': [ARM],
        'card': CARD, 'priors': {ARM: json.dumps(CARD, separators=(',', ':'))},
        'query_template': source['query_template'], 'context_wrapper': source['context_wrapper'],
        'final_template': source['final_template'], 'search_parameters': source['search_parameters'],
        'input_hashes': inputs, 'historical_references': references,
        'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'expected_model_calls': 366, 'maximum_logical_searches': 183,
        'selection': 'All 183 previous tasks, including previous failures; no outcome filtering.',
        'change': 'Semantically condense three cards into one minified six-field card. Not lossless serialization.',
        'cache': 'Reuse a frozen previous response only for the identical query within the same task; charge one logical search. Generate every new planner and verdict once.',
        'screen': {'valid_minimum': 180, 'maximum_tokens_vs_long_card': .75,
                   'minimum_correct': references['egab_prior']['correct'] - 2,
                   'meaning': 'Exploratory compression check, not statistical non-inferiority or EGAB efficacy. Original efficacy floors remain separate.'},
        'limitations': ['One posthoc compression candidate on exposed development tasks.',
                        'Historical comparisons: no concurrent controls; sampling and fresh search responses may differ.',
                        'Shortening rewrites the policy, so effects are not attributable solely to JSON whitespace.',
                        'Prior affects planning only; same final template and original labels.',
                        'No prompt sweep, answer-specific prior, relabeling or successful-output rerolls.']}
    exp.pilot.write(path, manifest)
    return manifest


def paired(control, rows, labels):
    helped = harmed = 0
    changes = []
    for row in rows:
        old = exp.read(SOURCE / 'runs' / row['id'] / control / 'result.json')
        ga, gb = old['prediction'] == labels[row['id']], row['prediction'] == labels[row['id']]
        helped += gb and not ga
        harmed += ga and not gb
        if old['prediction'] != row['prediction']:
            changes.append({'id': row['id'], 'historical_prediction': old['prediction'],
                            'compact_prediction': row['prediction'], 'label': labels[row['id']]})
    n = helped + harmed
    return {'helped': helped, 'harmed': harmed, 'net': helped - harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2 ** n) if n else 1.,
            'discordant': changes}


def analyze(manifest):
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    rows = [exp.read(ROOT / 'runs' / t['id'] / ARM / 'result.json') for t in manifest['tasks']]
    scores = exp.metrics(rows, labels)
    stages = {}
    for stage in ('planner', 'verdict'):
        usage = [exp.read(p)['usage'] for p in (ROOT / 'runs').glob('*/' + ARM + '/' + stage + '/calls/001/response.json')]
        stages[stage] = {'calls': len(usage), 'input': sum(u['prompt_tokens'] for u in usage),
                         'output': sum(u['completion_tokens'] for u in usage)}
    comparisons = {}
    for control, reference in manifest['historical_references'].items():
        comparisons[control] = paired(control, rows, labels)
        comparisons[control]['token_ratio'] = scores['tokens'] / reference['tokens']
    excluded = {x['id'] for x in exp.read(SOURCE / 'audit.json')['source_review']['heuristic_flags'] if x['dataset_page']}
    from urllib.parse import urlparse
    flags = []
    for p in (ROOT / 'runs').glob('*/' + ARM + '/search/sources.json'):
        for source in exp.read(p)['sources']:
            url = urlparse(source.get('link', ''))
            if url.hostname in ('huggingface.co', 'www.huggingface.co') and url.path.startswith('/datasets/'):
                tid = p.parents[2].name
                excluded.add(tid)
                flags.append({'id': tid, 'source': source})
    retained = [r for r in rows if r['id'] not in excluded]
    sensitivity = {'excluded_ids': sorted(excluded), 'tasks': len(retained),
                   'compact': exp.metrics(retained, labels),
                   'historical': {a: exp.metrics([exp.read(SOURCE / 'runs' / r['id'] / a / 'result.json') for r in retained], labels)
                                  for a in manifest['historical_references']},
                   'boundary': 'Posthoc common exclusions of Hugging Face dataset hits; other leakage may remain.'}
    flagged = {t['id'] for t in manifest['tasks'] if t['context_flagged']}
    passed = (scores['valid'] >= manifest['screen']['valid_minimum']
              and scores['tokens'] <= manifest['historical_references']['egab_prior']['tokens'] * .75
              and scores['correct'] >= manifest['screen']['minimum_correct'])
    result = {'tasks': len(rows), 'compact': scores, 'stages': stages,
              'historical_comparisons': comparisons, 'compression_screen_passed': passed,
              'context_flagged': exp.metrics([r for r in rows if r['id'] in flagged], labels),
              'sensitivity': sensitivity, 'new_dataset_hits': flags,
              'search_response_files': len(list((ROOT / 'runs').glob('*/' + ARM + '/search/sources.json'))),
              'reused_search_responses': len(list((ROOT / 'runs').glob('*/' + ARM + '/search/reuse.json'))),
              'host': socket.gethostname(), 'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
              'limitations': manifest['limitations']}
    exp.pilot.write(ROOT / 'summary.json', result)
    print(json.dumps({'compact': scores, 'compression_screen_passed': passed}), flush=True)


def audit(manifest):
    spec = importlib.util.spec_from_file_location('compact_offline_serper', exp.pilot.UPSTREAM / 'eval/fire/query_serper.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parser = module.SerperAPI('offline-parser-only', k=3)
    parse = exp.author_parser()
    hashes, calls, tokens = {}, 0, 0
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    correct = valid = searches = 0
    for task in manifest['tasks']:
        folder = ROOT / 'runs' / task['id'] / ARM
        row = exp.read(folder / 'result.json')
        assert (row['id'], row['arm']) == (task['id'], ARM)
        prompt = manifest['query_template'].format(prior=manifest['priors'][ARM], question=task['question'],
                                                   response=task['response_to_check'], knowledge=task['knowledge'])
        def check(stage, text):
            nonlocal calls, tokens
            f = folder / stage / 'calls/001'
            request, response = exp.read(f / 'request.json'), exp.read(f / 'response.json')
            assert request == {'model': 'deepseek', 'messages': [
                {'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': text}],
                'temperature': .5, 'max_tokens': 2048}
            assert len(list((folder / stage / 'calls').glob('*/response.json'))) == 1
            for p in (f / 'request.json', f / 'response.json'):
                hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            usage = response['usage']
            assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
            calls += 1
            tokens += usage['total_tokens']
            return parse(response['choices'][0]['message']['content'])
        before = calls, tokens, searches
        payload = check('planner', prompt)
        query = payload.get('search_query') if isinstance(payload, dict) else None
        planner_valid = isinstance(query, str) and bool(query.strip()) and not payload.get('final_answer')
        if planner_valid:
            assert row['query'] == query.strip()
            material = exp.read(folder / 'search/sources.json')
            raw = exp.read(folder / 'search/response.json')
            assert raw['status'] == 200 and material['query'] == query.strip()
            assert parser._parse_results(raw['body']) == material['knowledge']
            assert raw['body'].get('organic', [])[:3] == material['sources']
            assert exp.read(folder / 'search/request.json')['params'] == {'q': query.strip(), **manifest['search_parameters']}
            assert exp.read(folder / 'acquired.json') == material
            reuse = folder / 'search/reuse.json'
            if reuse.exists():
                for name, digest in exp.read(reuse)['source_sha256'].items():
                    assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest
                    assert exp.read(exp.pilot.PROJECT / name) == exp.read(folder / 'search' / Path(name).name)
            searches += 1
            knowledge = '\n'.join(x for x in (task['knowledge'], material['knowledge']) if x)
            statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
            prompt = manifest['final_template'].replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge).strip(' \n')
            payload = check('verdict', prompt)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            assert row['prediction'] == prediction
            assert row['status'] == ('completed' if prediction is not None else 'invalid_verdict')
        else:
            assert row['status'] == 'invalid_planner' and row['prediction'] is None
        assert (row['model_calls'], row['input_tokens'] + row['output_tokens'], row['logical_new_searches']) == (
            calls - before[0], tokens - before[1], searches - before[2])
        valid += row['status'] == 'completed'
        correct += row['prediction'] == labels[row['id']]
    scores = exp.read(ROOT / 'summary.json')['compact']
    assert (valid, correct, calls, tokens, searches) == (scores['valid'], scores['correct'], scores['model_calls'], scores['tokens'], scores['logical_new_searches'])
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'tasks': len(manifest['tasks']),
        'model_calls': calls, 'tokens': tokens, 'logical_searches': searches,
        'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'),
        'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'artifact_sha256': hashes,
        'checks': ['Frozen original and compression code', 'Exact planner/final request replay',
                   'Original search parser and response', 'Identical-query historical cache provenance',
                   'One successful response per stage, invalids retained', 'Independent correct/valid/call/token/search totals']})


def main():
    source = exp.prepare()
    manifest = prepare(source)
    exp.ROOT, exp.ARMS, exp.SEARCH_ARMS = ROOT, (ARM,), (ARM,)
    exp.prepare = lambda: prepare(source)
    exp.analyze = analyze
    exp.build_opener = lambda *args: build_opener(ProxyHandler({}))
    if '--audit' in sys.argv:
        audit(manifest)
        return
    original = exp.search
    def search(folder, query, url, config):
        if not (folder / 'sources.json').exists():
            for p in (SOURCE / 'runs' / folder.parents[1].name).glob('*/search/sources.json'):
                if exp.read(p)['query'] == query:
                    sources = [p.with_name(name) for name in ('request.json', 'response.json', 'sources.json')]
                    for item in sources:
                        exp.pilot.write(folder / item.name, exp.read(item))
                    exp.pilot.write(folder / 'reuse.json', {'source_sha256': {
                        str(item.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(item) for item in sources}})
                    break
        import requests
        for attempt in range(3):
            try:
                return original(folder, query, url, config)
            except requests.RequestException as exc:
                status = exc.response.status_code if exc.response is not None else None
                exp.pilot.write(folder / 'transport_attempts' / f'{time.time_ns()}.json',
                                {'type': type(exc).__name__, 'status': status, 'attempt': attempt + 1})
                if status not in (None, 408, 429, 500, 502, 503, 504) or attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    exp.search = search
    exp.main()
    if '--prepare' not in sys.argv and '--relay' not in sys.argv:
        audit(manifest)


if __name__ == '__main__':
    main()
