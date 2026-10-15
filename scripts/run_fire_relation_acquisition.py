"""Matched follow-up retrieval on 48 frozen BingCheck development claims."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import sys
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener

import run_fire_question_targeting as exp

ROOT = exp.pilot.PROJECT / 'artifacts/fire-relation-acquisition-20261016'
BASE = exp.pilot.PROJECT / 'artifacts/fire-serper-reproduction-20261014'
ARMS = ('cached_only', 'generic_followup', 'relation_followup')
SEARCH_ARMS = ARMS[1:]
REPEATS = ('repeat_1', 'repeat_2')
BLOCKED_HOSTS = ('huggingface.co', 'github.com', 'github.io', 'arxiv.org',
                 'aclanthology.org', 'openreview.net')
SUFFIX = ' ' + ' '.join('-site:' + h for h in BLOCKED_HOSTS)
SUFFIX += ' -"BingCheck" -"FacTool" -"FELM" -"TruthfulQA"'
QUERY_TEMPLATE = '''Propose exactly ONE additional Google search query to help fact-check STATEMENT using the existing KNOWLEDGE. Do not give a verdict. Existing search queries are shown to avoid redundant searches. Apply the RETRIEVAL POLICY below.

Return only a flat JSON object with exactly three nonempty string fields: target_relation (what fact to verify), evidence_gap (your short unverified assessment), and search_query. No nested objects or arrays. Do not treat a claim or your assessment as evidence.

RETRIEVAL POLICY:
[POLICY]

STATEMENT:
[STATEMENT]

EXISTING QUERIES:
[QUERIES]

KNOWLEDGE:
[KNOWLEDGE]'''
POLICIES = {
    'generic_followup': 'Find additional factual information useful for checking the statement. You may verify any assertion or seek relevant information absent from the existing knowledge. Preserve the statement and its qualifiers; do not assume it is true or false.',
    'relation_followup': json.dumps({
        'hypothesis': 'A name, matching number, date or related topic can be present while the specific claimed relationship remains unverified.',
        'next_test': 'Choose one uncertain subject-role-object link or qualified comparison from the statement. Search neutrally for that exact link with its entities and relevant time, quantity or scope. For example, mentioning a president and treaty date does not identify the treaty signatory; mentioning a person and award year does not identify the awarding organization.',
        'boundary': 'Preserve the original entities and qualifiers. Do not invent a rival, a missing premise or a new reference year. A genuinely covered relationship needs no extra support; in that case seek direct counterevidence to the most consequential assertion.',
        'falsification': 'A result must address the same claimed relationship. Topic overlap or absence of a mention alone neither supports nor contradicts the claim.'}, separators=(',', ':'))}


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['policies'] == POLICIES and manifest['query_template'] == QUERY_TEMPLATE
        return manifest
    source = exp.read(BASE / 'manifest.json')
    candidates = [t for t in source['tasks'] if t['dataset'] == 'bingcheck']
    assert len(candidates) == 142
    chosen = sorted(candidates, key=lambda t: hashlib.sha256(
        ('relation-acquisition-v1:' + t['id']).encode()).hexdigest())[:48]
    tasks, labels, reference = [], {}, []
    files = [Path(__file__), Path(exp.__file__), Path(exp.pilot.__file__),
             Path(exp.gate.__file__), Path(exp.context.__file__), Path(exp.relay_base.__file__),
             exp.pilot.PROJECT / 'scripts/fire_egab_adapter.py', BASE / 'manifest.json',
             exp.pilot.UPSTREAM / 'common/utils.py',
             exp.pilot.UPSTREAM / 'eval/fire/verify_atomic_claim.py',
             exp.pilot.UPSTREAM / 'eval/fire/query_serper.py',
             exp.pilot.UPSTREAM / 'datasets/bingcheck/data.jsonl']
    for task in chosen:
        result_path = BASE / 'runs' / task['id'] / 'result.json'
        original = exp.read(result_path)
        assert original['status'] == 'completed'
        assert (original['claim'], original['label']) == (task['claim'], task['label'])
        searches = original['searches']['google_searches']
        tasks.append({k: task[k] for k in ('id', 'dataset', 'row_index', 'claim')} | {
            'knowledge': '\n'.join(s['result'] for s in searches),
            'existing_queries': [s['query'] for s in searches]})
        labels[task['id']] = task['label']
        reference.append({'id': task['id'], 'prediction': original['prediction'],
                          'status': original['status'], 'model_calls': original['model_calls'],
                          'logical_new_searches': original['search_requests'],
                          'input_tokens': original['input_tokens'], 'output_tokens': original['output_tokens']})
        files.append(result_path)
    for name, value in [('labels.json', labels), ('historical-reference.json', reference)]:
        target = ROOT / name
        exp.pilot.write(target, value)
        files.append(target)
    _, final_template = exp.gate.author_templates()
    manifest = {
        'version': 'fire-relation-acquisition-v1', 'tasks': tasks, 'arms': list(ARMS),
        'repeats': list(REPEATS), 'labels_path': str((ROOT / 'labels.json').relative_to(exp.pilot.PROJECT)),
        'input_hashes': {str(p.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(p) for p in files},
        'query_template': QUERY_TEMPLATE, 'policies': POLICIES, 'final_template': final_template,
        'search_parameters': {'gl': 'us', 'hl': 'en', 'num': 3, 'k': 3},
        'blocked_hosts': list(BLOCKED_HOSTS), 'search_suffix': SUFFIX,
        'model': 'deepseek', 'base_url': exp.pilot.BASE, 'temperature': .5, 'max_tokens': 2048,
        'maximum_new_model_calls': 384, 'maximum_new_searches': 96,
        'selection': 'First 48 of all 142 BingCheck IDs ordered by SHA256(relation-acquisition-v1:ID). No label, error, ambiguity or difficulty selection.',
        'primary': 'relation_followup vs generic_followup, same initial evidence, one planner/query and two fresh final verdicts on fixed acquired evidence per arm.',
        'baseline': 'Fresh author forced-final prompts on the identical cached initial evidence; historical original adaptive FIRE scores are separately descriptive.',
        'ordering': 'Three concurrent claim blocks; alternate planner order and rotate six verdict conditions by claim index.',
        'cache': 'Only byte-identical queries within a claim share a fresh search; never regenerate a saved successful model output. No historical follow-up search reuse.',
        'filtering': 'New evidence uses attributed organic results, author Serper parser and the same known benchmark-host/name filter in both arms. Original opaque cached evidence remains unchanged.',
        'screen': {'minimum_net_correct_each_repeat': 2, 'macro_f1_non_decreasing_each_repeat': True,
                   'positive_net_vs_cached_each_repeat': True, 'maximum_token_ratio_vs_generic': 1.25,
                   'interpretation': 'Exploratory continuation screen only; requires subsequent relation-coverage review and full adaptive FIRE comparison.'},
        'limitations': ['Reused development benchmark, not held-out; some claims may share an unavailable source question.',
                       'A fixed-evidence continuation component, not full adaptive FIRE or full EGAB. Historical original FIRE is not a simultaneous causal control.',
                       'Two verdicts share one planner and one retrieval per arm. They do not measure planner/retrieval variability or constitute independent dataset replications.',
                       'Original labels retained, including possible temporal, contextual and annotation conflicts. No relabeling or task deletion.',
                       'The author-designed relation policy has more content than the generic control; this tests its retrieval content, not a unique structured rendering effect.',
                       'Search snippets can omit context or contain undiscovered benchmark leakage. Blocking known hosts also excludes some legitimate sources.',
                       'Final scores alone cannot establish that missing relations were resolved. Inspect the actual acquired material before promoting the method.']}
    exp.pilot.write(path, manifest)
    print(json.dumps({'prepared_claims': len(tasks), 'maximum_calls': 384, 'maximum_searches': 96}), flush=True)
    return manifest


def planner_prompt(task, arm, manifest):
    prompt = manifest['query_template']
    for key, value in {'POLICY': manifest['policies'][arm], 'STATEMENT': task['claim'],
                       'QUERIES': json.dumps(task['existing_queries']), 'KNOWLEDGE': task['knowledge']}.items():
        prompt = prompt.replace('[' + key + ']', value)
    return prompt


def final_prompt(task, knowledge, manifest):
    return manifest['final_template'].replace('[STATEMENT]', task['claim']).replace('[KNOWLEDGE]', knowledge).strip(' \n')


def safe_call(folder, prompt, relay):
    try:
        return exp.call(folder, prompt, relay, exp.author_parser())
    except (ValueError, TypeError, RuntimeError) as exc:
        if not (folder / 'calls/001/response.json').exists():
            raise
        exp.pilot.write(folder / 'output_error.json', {'type': type(exc).__name__})
        return None


def decode(response):
    content = response['choices'][0]['message'].get('content')
    return exp.author_parser()(content) if isinstance(content, str) else None


def valid_plan(plan):
    fields = {'target_relation', 'evidence_gap', 'search_query'}
    return isinstance(plan, dict) and set(plan) == fields and all(
        isinstance(plan[k], str) and bool(plan[k].strip()) for k in fields)


def filter_material(raw):
    kept, removed = [], []
    for item in raw.get('organic', [])[:3]:
        host = (urlparse(item.get('link', '')).hostname or '').lower()
        text = ' '.join(str(item.get(k, '')) for k in ('title', 'link', 'snippet'))
        blocked = any(host == h or host.endswith('.' + h) for h in BLOCKED_HOSTS)
        named = bool(re.search(r'\bbingcheck\b|\bfactool\b|\bfelm\b|truthful\s*qa', text, re.I))
        (removed if blocked or named else kept).append(item)
    parser = exp.importlib.util.spec_from_file_location('relation_search_parser', exp.pilot.UPSTREAM / 'eval/fire/query_serper.py')
    module = exp.importlib.util.module_from_spec(parser)
    parser.loader.exec_module(module)
    return {'sources': kept, 'removed': removed,
            'knowledge': module.SerperAPI('parser-only', k=3)._parse_results({'organic': kept}),
            'dropped_unattributed_sections': [k for k in ('answerBox', 'knowledgeGraph') if raw.get(k)]}


def block(index, task, manifest, relay):
    folder = ROOT / 'runs' / task['id']
    knowledge = {'cached_only': task['knowledge']}
    for arm in SEARCH_ARMS if index % 2 == 0 else SEARCH_ARMS[::-1]:
        stage = folder / arm
        plan = safe_call(stage / 'planner', planner_prompt(task, arm, manifest), relay)
        if not valid_plan(plan):
            continue
        query = plan['search_query'].strip() + manifest['search_suffix']
        cache = folder / 'searches' / hashlib.sha256(query.encode()).hexdigest()
        exp.search(cache, query, relay, manifest)
        material = filter_material(exp.read(cache / 'response.json')['body'])
        exp.pilot.write(stage / 'acquired.json', {**material, 'query': query,
                        'search_path': str(cache.relative_to(ROOT))})
        knowledge[arm] = '\n'.join(v for v in (task['knowledge'], material['knowledge']) if v)
    conditions = [(a, r) for a in ARMS for r in REPEATS]
    offset = index % len(conditions)
    for arm, repeat in conditions[offset:] + conditions[:offset]:
        stage = folder / arm / repeat
        if (stage / 'result.json').exists():
            continue
        prediction, status, usage = None, 'invalid_planner', {}
        if arm in knowledge:
            payload = safe_call(stage / 'verdict', final_prompt(task, knowledge[arm], manifest), relay)
            usage = exp.read(stage / 'verdict/calls/001/response.json')['usage']
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            status = 'completed' if prediction is not None else 'invalid_verdict'
        exp.pilot.write(stage / 'result.json', {'id': task['id'], 'arm': arm, 'repeat': repeat,
                        'prediction': prediction, 'status': status, 'model_calls': int(bool(usage)),
                        'logical_new_searches': 0, 'input_tokens': usage.get('prompt_tokens', 0),
                        'output_tokens': usage.get('completion_tokens', 0)})


def check_call(path, prompt, hashes):
    assert len(list(path.parent.glob('*/response.json'))) == 1
    request, response = exp.read(path / 'request.json'), exp.read(path / 'response.json')
    assert request == {'model': 'deepseek', 'messages': [{'role': 'system', 'content': exp.pilot.SYSTEM},
                       {'role': 'user', 'content': prompt}], 'temperature': .5, 'max_tokens': 2048}
    for p in (path / 'request.json', path / 'response.json'):
        hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
    usage = response['usage']
    assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
    return decode(response), usage


def compare(a, b, labels):
    changes = []
    for left, right in zip(a, b):
        assert left['id'] == right['id']
        ca, cb = left['prediction'] == labels[left['id']], right['prediction'] == labels[right['id']]
        if left['prediction'] != right['prediction']:
            changes.append({'id': left['id'], 'control': left['prediction'], 'treatment': right['prediction'],
                            'label': labels[left['id']], 'helped': cb and not ca, 'harmed': ca and not cb})
    helped, harmed = sum(c['helped'] for c in changes), sum(c['harmed'] for c in changes)
    return {'helped': helped, 'harmed': harmed, 'net': helped - harmed, 'changes': changes}


def finish(manifest):
    labels = exp.read(exp.pilot.PROJECT / manifest['labels_path'])
    rows = {r: {a: [] for a in ARMS} for r in REPEATS}
    hashes, pipeline, query_rows = {}, {}, []
    for arm in ARMS:
        pipeline[arm] = {'model_calls': 0, 'tokens': 0, 'logical_new_searches': 0,
                         'removed_sources': 0, 'empty_additional_evidence': 0}
    for task in manifest['tasks']:
        folder = ROOT / 'runs' / task['id']
        knowledge = {'cached_only': task['knowledge']}
        for arm in SEARCH_ARMS:
            stage = folder / arm
            plan, usage = check_call(stage / 'planner/calls/001', planner_prompt(task, arm, manifest), hashes)
            pipeline[arm]['model_calls'] += 1
            pipeline[arm]['tokens'] += usage['total_tokens']
            if valid_plan(plan):
                material = exp.read(stage / 'acquired.json')
                search_path = ROOT / material['search_path']
                request, raw = exp.read(search_path / 'request.json'), exp.read(search_path / 'response.json')
                query = plan['search_query'].strip() + manifest['search_suffix']
                assert request['params'] == {'q': query, **manifest['search_parameters']}
                assert raw['status'] == 200
                expected = filter_material(raw['body']) | {'query': query, 'search_path': material['search_path']}
                assert material == expected
                for p in (search_path / 'request.json', search_path / 'response.json'):
                    hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
                knowledge[arm] = '\n'.join(v for v in (task['knowledge'], material['knowledge']) if v)
                pipeline[arm]['logical_new_searches'] += 1
                pipeline[arm]['removed_sources'] += len(material['removed'])
                pipeline[arm]['empty_additional_evidence'] += not material['sources']
                query_rows.append({'id': task['id'], 'arm': arm, **plan, 'acquired_path': str((stage / 'acquired.json').relative_to(ROOT))})
        for arm in ARMS:
            for repeat in REPEATS:
                stage = folder / arm / repeat
                row = exp.read(stage / 'result.json')
                assert (row['id'], row['arm'], row['repeat']) == (task['id'], arm, repeat)
                if arm in knowledge:
                    payload, usage = check_call(stage / 'verdict/calls/001', final_prompt(task, knowledge[arm], manifest), hashes)
                    prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
                    assert (row['prediction'], row['status']) == (prediction, 'completed' if prediction is not None else 'invalid_verdict')
                    assert (row['input_tokens'], row['output_tokens']) == (usage['prompt_tokens'], usage['completion_tokens'])
                    assert row['model_calls'] == 1
                    pipeline[arm]['model_calls'] += 1
                    pipeline[arm]['tokens'] += usage['total_tokens']
                else:
                    assert row['status'] == 'invalid_planner' and row['prediction'] is None and row['model_calls'] == 0
                rows[repeat][arm].append(row)
    scores = {r: {a: exp.metrics(rows[r][a], labels) for a in ARMS} for r in REPEATS}
    pairs = {r: {b + '_vs_' + a: compare(rows[r][a], rows[r][b], labels)
                 for a, b in [('cached_only', 'generic_followup'), ('cached_only', 'relation_followup'),
                              ('generic_followup', 'relation_followup')]} for r in REPEATS}
    ratio = pipeline['relation_followup']['tokens'] / pipeline['generic_followup']['tokens']
    passed = all(scores[r][a]['valid'] == len(manifest['tasks']) for r in REPEATS for a in ARMS)
    passed = passed and all(pairs[r]['relation_followup_vs_generic_followup']['net'] >= 2
                           and pairs[r]['relation_followup_vs_cached_only']['net'] > 0
                           and scores[r]['relation_followup']['macro_f1'] >= scores[r]['generic_followup']['macro_f1'] for r in REPEATS)
    passed = passed and ratio <= manifest['screen']['maximum_token_ratio_vs_generic']
    historical = exp.metrics(exp.read(ROOT / 'historical-reference.json'), labels)
    result = {'claims': len(manifest['tasks']), 'repeats': scores, 'paired': pairs, 'pipeline': pipeline,
              'historical_original_adaptive_FIRE_descriptive_only': historical,
              'actual_new_model_calls': sum(v['model_calls'] for v in pipeline.values()),
              'actual_new_tokens': sum(v['tokens'] for v in pipeline.values()),
              'actual_new_searches': len(list((ROOT / 'runs').glob('*/searches/*/response.json'))),
              'relation_vs_generic_token_ratio': ratio, 'quantitative_screen_passed': bool(passed),
              'limitations': manifest['limitations']}
    assert result['actual_new_model_calls'] <= manifest['maximum_new_model_calls']
    assert result['actual_new_searches'] <= manifest['maximum_new_searches']
    exp.pilot.write(ROOT / 'query-targets.json', query_rows)
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'identical_final_request_per_arm_across_repeats': True,
                    'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'),
                    'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'artifact_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k not in ('paired', 'limitations')}, ensure_ascii=False), flush=True)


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
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
                    'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, i, t, manifest, relay) for i, t in enumerate(manifest['tasks'])]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed_claims': n, 'expected_claims': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
