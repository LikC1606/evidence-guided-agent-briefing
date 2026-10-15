#!/usr/bin/env python3
"""Execute one optional search from frozen initial evidence; audit saved trajectories."""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import hashlib
import json
import math
import os
import socket
import threading

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
import run_fire_evidence_targeting as acquisition
import run_fire_pilot as pilot
import run_fire_serper_reproduction as serper

ROOT = pilot.PROJECT / 'artifacts/fire-evidence-gate-20261015'
SOURCE = acquisition.ROOT
ARMS = ('native_policy', 'coverage_prior')
PRIOR = '''EVIDENCE POLICY PRIOR:
Distinguish direct support, direct contradiction, and missing information. Check
that the evidence concerns the same entity and claimed relation, including any
quantity, unit, date, or scope. General background, namesakes, and native origin
do not establish a different relationship or current distribution. Missing
support is not a contradiction. Stop when evidence resolves the claim; otherwise
search for the specific unresolved distinction using a neutral query. Preserve
the original qualifiers; do not invent a year or drop a difficult qualifier.'''


def read(path):
    return json.loads(path.read_text())


class ModelOutputFailure(ValueError):
    pass


def parse(content):
    try:
        return json.JSONDecoder().raw_decode(content[content.index('{'):])[0]
    except (ValueError, TypeError, AttributeError) as exc:
        raise ModelOutputFailure(type(exc).__name__) from None


def author_templates():
    path = pilot.UPSTREAM / 'eval/fire/verify_atomic_claim.py'
    wanted = {'_Factual_LABEL', '_Non_Factual_LABEL', '_STATEMENT_PLACEHOLDER',
              '_KNOWLEDGE_PLACEHOLDER', '_FINAL_ANSWER_OR_NEXT_SEARCH_FORMAT',
              '_MUST_HAVE_FINAL_ANSWER_FORMAT'}
    assignments = [n for n in ast.parse(path.read_text()).body if isinstance(n, ast.Assign)
                   and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
                   and n.targets[0].id in wanted]
    assert len(assignments) == len(wanted)
    namespace = {'__builtins__': {}}
    exec(compile(ast.Module(body=assignments, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['_FINAL_ANSWER_OR_NEXT_SEARCH_FORMAT'], namespace['_MUST_HAVE_FINAL_ANSWER_FORMAT']


def prepare():
    original = read(SOURCE / 'manifest.json')
    assert read(SOURCE / 'audit.json')['all_valid']
    decision, final = author_templates()
    assert final == original['final_template']
    files = dict(original['code_hashes'])
    files['scripts/run_fire_evidence_gate.py'] = pilot.sha(pilot.PROJECT / 'scripts/run_fire_evidence_gate.py')
    manifest = {'version': 'fire-evidence-gate-v1', 'arms': ARMS,
        'tasks': [{k: t[k] for k in ('id', 'claim', 'dataset', 'row_index')} for t in original['tasks']],
        'source_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'),
        'source_audit_sha256': pilot.sha(SOURCE / 'audit.json'),
        'source_summary_sha256': pilot.sha(SOURCE / 'summary.json'),
        'initial_hashes': {t['id']: pilot.sha(SOURCE / 'runs' / t['id'] / 'initial/sources.json')
                           for t in original['tasks']},
        'author_source_sha256': pilot.sha(pilot.UPSTREAM / 'eval/fire/verify_atomic_claim.py'),
        'code_hashes': files, 'decision_template': decision, 'final_template': final,
        'prior': PRIOR, 'model': 'deepseek', 'base_url': pilot.BASE,
        'temperature': .5, 'max_tokens': 2048, 'expected_episodes': 160,
        'policy': 'One decision: return verdict or search; after a search use the unchanged author final template',
        'search_budget': 'One frozen shared initial search plus at most one model-selected new query per arm',
        'selection': 'All 80 previous development claims; no filtering or relabeling',
        'ordering': 'Four concurrent claim blocks; rotate arm order by claim index',
        'query_cache': 'Within each claim, identical extra queries share one recorded Serper response',
        'screen': 'All 160 valid; prior >= native + 3 correct, MacroF1 no lower, total tokens <= 1.25x native; screening only',
        'limitations': ['Reused development set, not independent validation',
            'Same initial literal-claim search and at most one continuation, not full FIRE reproduction',
            'The prior can change both early verdicts and retrieval; not an isolated stopping-only effect',
            'Live search snippets, ambiguous original labels, and one stochastic generation per stage']}
    manifest = json.loads(json.dumps(manifest))
    path = ROOT / 'manifest.json'
    if path.exists():
        assert read(path) == manifest, 'Frozen gate protocol changed'
    else:
        pilot.write(path, manifest)
    return manifest


def prompt(template, task, searches):
    return template.replace('[STATEMENT]', task['claim']).replace('[KNOWLEDGE]', acquisition.render(searches)).strip(' \n')


def call(folder, text, proxy):
    model = EvidenceModel(folder, 'fire', '', [], [], proxy, parse)
    try:
        content, usage = model.generate(text)
        payload = parse(content)
    finally:
        model.client.close()
    return payload, usage


def verdict(payload):
    return isinstance(payload, dict) and payload.get('final_answer') in ('True', 'False') and 'search_query' not in payload


def run_one(task, arm, manifest, proxy):
    folder = ROOT / 'runs' / task['id'] / arm
    saved = folder / 'result.json'
    if saved.exists() and read(saved)['status'] != 'infrastructure_failure':
        return read(saved)
    row = {**task, 'arm': arm, 'status': 'infrastructure_failure', 'prediction': None,
           'action': None, 'input_tokens': 0, 'output_tokens': 0,
           'model_calls': 0, 'search_requests': 1}
    try:
        initial = read(SOURCE / 'runs' / task['id'] / 'initial/sources.json')
        text = prompt(manifest['decision_template'], task, [initial])
        if arm == 'coverage_prior':
            text += '\n\n' + manifest['prior']
        pilot.write(folder / 'decision/material.json', {'searches': [initial], 'prompt': text})
        payload, _ = call(folder / 'decision', text, proxy)
        row['decision'] = payload
        if verdict(payload):
            row.update(action='stop', prediction=payload['final_answer'].lower(), status='completed')
        elif isinstance(payload, dict) and 'final_answer' not in payload and isinstance(payload.get('search_query'), str) and payload['search_query'].strip():
            query = payload['search_query'].strip()
            query_id = hashlib.sha256(query.encode()).hexdigest()
            extra_folder = ROOT / 'runs' / task['id'] / 'extra' / query_id
            extra = acquisition.search(extra_folder, query, proxy)
            row.update(action='search', query=query, extra_path=str(extra_folder.relative_to(ROOT)), search_requests=2)
            text = prompt(manifest['final_template'], task, [initial, extra])
            pilot.write(folder / 'final/material.json', {'searches': [initial, extra], 'prompt': text})
            final, _ = call(folder / 'final', text, proxy)
            row['final'] = final
            if verdict(final):
                row.update(prediction=final['final_answer'].lower(), status='completed')
            else:
                row['status'] = 'model_output_failure'
        else:
            row['status'] = 'model_output_failure'
    except ModelOutputFailure as exc:
        row.update(status='model_output_failure', error_type=type(exc).__name__)
    except (Exception, ProviderUnavailable, serper.SearchUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    responses = [read(p) for p in folder.glob('*/calls/*/response.json')]
    row['model_calls'] = len(responses)
    row['input_tokens'] = sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in responses)
    row['output_tokens'] = sum((r.get('usage') or {}).get('completion_tokens', 0) for r in responses)
    pilot.write(saved, row)
    return row


def metrics(rows, labels):
    c = dict.fromkeys(('tp', 'tn', 'fp', 'fn'), 0)
    valid = [r for r in rows if r['status'] == 'completed']
    for row in valid:
        key = ('tp' if row['prediction'] == 'true' else 'fn') if labels[row['id']] == 'true' else ('fp' if row['prediction'] == 'true' else 'tn')
        c[key] += 1
    tp, tn, fp, fn = (c[k] for k in ('tp', 'tn', 'fp', 'fn'))
    f1 = lambda n, d: n / d if d else 0.
    return {'attempted': len(rows), 'completed': len(valid), 'failures': len(rows)-len(valid),
        'correct': tp+tn, 'accuracy_all_80': (tp+tn)/80,
        'macro_f1': (f1(2*tp, 2*tp+fp+fn)+f1(2*tn, 2*tn+fp+fn))/2,
        'confusion': c, 'stop_count': sum(r['action'] == 'stop' for r in valid),
        'extra_searches': sum(r['action'] == 'search' for r in rows),
        'model_calls': sum(r['model_calls'] for r in rows),
        'tokens': sum(r['input_tokens']+r['output_tokens'] for r in rows)}


def paired(control, candidate, labels):
    ids = [i for i in control.keys() & candidate.keys()
           if all(rows[i]['status'] == 'completed' for rows in (control, candidate))]
    helped = sum(candidate[i]['prediction'] == labels[i] and control[i]['prediction'] != labels[i] for i in ids)
    harmed = sum(control[i]['prediction'] == labels[i] and candidate[i]['prediction'] != labels[i] for i in ids)
    n = helped+harmed
    return {'valid_pairs': len(ids), 'helped': helped, 'harmed': harmed,
        'mcnemar_exact_p': min(1., 2*sum(math.comb(n,k) for k in range(min(helped,harmed)+1))/2**n) if n else 1.}


@lru_cache(maxsize=1)
def source_context():
    tasks = read(SOURCE/'manifest.json')['tasks']
    labels = {t['id']: t['label'] for t in tasks}
    frozen = {a: {} for a in acquisition.ARMS}
    for task in tasks:
        for row in read(SOURCE/'runs'/task['id']/'block.json'):
            frozen[row['arm']][task['id']] = row
    return labels, frozen, read(SOURCE/'summary.json')['arms']


def summarize(manifest, results):
    labels, frozen, cached_metrics = source_context()
    m = {a: metrics(list(results[a].values()), labels) for a in ARMS}
    comparisons = {'coverage_prior_vs_native_policy': paired(results[ARMS[0]], results[ARMS[1]], labels)}
    for arm in ARMS:
        for baseline in ('initial_only', 'targeted_search'):
            comparisons[f'{arm}_vs_cached_{baseline}'] = paired(frozen[baseline], results[arm], labels)
    ratio = m[ARMS[1]]['tokens']/m[ARMS[0]]['tokens'] if m[ARMS[0]]['tokens'] else None
    valid = all(v['completed'] == 80 for v in m.values())
    screen = (m[ARMS[1]]['correct'] >= m[ARMS[0]]['correct']+3 and m[ARMS[1]]['macro_f1'] >= m[ARMS[0]]['macro_f1'] and ratio <= 1.25) if valid else None
    summary = {'all_valid': valid, 'completed_episodes': sum(v['completed'] for v in m.values()),
        'arms': m, 'paired': comparisons, 'prior_token_ratio': ratio, 'screen_passed': screen,
        'new_model_calls': sum(v['model_calls'] for v in m.values()),
        'new_unique_logical_searches': len(list((ROOT/'runs').glob('*/extra/*/http/001/request.json'))),
        'cached_baselines': cached_metrics,
        'limitations': manifest['limitations']}
    pilot.write(ROOT/'summary.json', summary)
    return summary


def audit(manifest):
    assert read(ROOT/'summary.json')['all_valid']
    for path, digest in manifest['code_hashes'].items():
        assert pilot.sha(pilot.PROJECT/path) == digest
    for name in ('manifest', 'audit', 'summary'):
        assert pilot.sha(SOURCE/f'{name}.json') == manifest[f'source_{name}_sha256']
    assert pilot.sha(pilot.UPSTREAM/'eval/fire/verify_atomic_claim.py') == manifest['author_source_sha256']
    assert author_templates() == (manifest['decision_template'], manifest['final_template'])
    results = {a: {} for a in ARMS}
    signatures, discordant = Counter(), []
    labels = {t['id']: t['label'] for t in read(SOURCE/'manifest.json')['tasks']}
    for task in manifest['tasks']:
        path = SOURCE/'runs'/task['id']/'initial/sources.json'
        assert pilot.sha(path) == manifest['initial_hashes'][task['id']]
        initial = read(path)
        for arm in ARMS:
            folder = ROOT/'runs'/task['id']/arm
            row = read(folder/'result.json')
            assert all(row[k] == task[k] for k in task) and row['status'] == 'completed'
            text = prompt(manifest['decision_template'], task, [initial])
            if arm == 'coverage_prior': text += '\n\n'+manifest['prior']
            expected = {'decision': (text, [initial], row['decision'])}
            if row['action'] == 'search':
                assert not verdict(row['decision']) and row['query'] == row['decision']['search_query'].strip()
                extra_folder = ROOT/row['extra_path']
                assert extra_folder == ROOT/'runs'/task['id']/'extra'/hashlib.sha256(row['query'].encode()).hexdigest()
                extra = read(extra_folder/'sources.json')
                assert extra['query'] == row['query']
                request = read(extra_folder/'http/001/request.json')
                assert request['params'] == {'q': row['query'], 'gl': 'us', 'hl': 'en', 'num': 3}
                assert request['headers']['X-API-KEY'] == '<redacted>'
                responses = [read(p) for p in (extra_folder/'http/001').glob('attempts/*/response.json')]
                raw = json.loads(next(r['body'] for r in responses if 200 <= r['status_code'] < 300))
                assert extra['sources'] == [{'rank': i, 'title': r.get('title',''), 'url': r.get('link',''), 'snippet': r.get('snippet',''), 'attributes': r.get('attributes',{})} for i,r in enumerate(raw.get('organic',[])[:3],1)]
                expected['final'] = (prompt(manifest['final_template'], task, [initial, extra]), [initial, extra], row['final'])
            else:
                assert row['action'] == 'stop' and verdict(row['decision'])
            assert row['search_requests'] == len(expected) and row['model_calls'] == len(expected)
            assert len(list(folder.glob('*/calls/*/request.json'))) == len(expected)
            usage = Counter()
            for stage, (text, searches, payload) in expected.items():
                material = read(folder/stage/'material.json')
                assert material == {'searches': searches, 'prompt': text}
                request, response = (read(folder/stage/'calls/001'/f'{name}.json') for name in ('request','response'))
                assert request == {'model': manifest['model'], 'messages': [{'role':'system','content':pilot.SYSTEM},{'role':'user','content':text}], 'temperature':manifest['temperature'], 'max_tokens':manifest['max_tokens']}
                assert parse(response['choices'][0]['message']['content']) == payload
                usage.update({k:response['usage'][k] for k in ('prompt_tokens','completion_tokens')})
                signatures[(response.get('model'), response.get('system_fingerprint'))] += 1
            final = row['decision'] if row['action'] == 'stop' else row['final']
            assert verdict(final) and final['final_answer'].lower() == row['prediction']
            assert row['input_tokens'] == usage['prompt_tokens'] and row['output_tokens'] == usage['completion_tokens']
            results[arm][task['id']] = row
        control, candidate = (results[a][task['id']] for a in ARMS)
        if control['prediction'] != candidate['prediction'] or control['action'] != candidate['action']:
            discordant.append({**task, 'label':labels[task['id']], 'outcomes':{a:{k:results[a][task['id']].get(k) for k in ('prediction','action','query','extra_path')} for a in ARMS}})
    summary = read(ROOT/'summary.json')
    for arm, rows in results.items():
        tp = sum(r['prediction']=='true' and labels[i]=='true' for i,r in rows.items())
        tn = sum(r['prediction']=='false' and labels[i]=='false' for i,r in rows.items())
        fp = sum(r['prediction']=='true' and labels[i]=='false' for i,r in rows.items())
        fn = sum(r['prediction']=='false' and labels[i]=='true' for i,r in rows.items())
        saved = summary['arms'][arm]
        assert saved['confusion'] == dict(tp=tp,tn=tn,fp=fp,fn=fn) and saved['correct'] == tp+tn
        assert abs(saved['macro_f1'] - (2*tp/(2*tp+fp+fn)+2*tn/(2*tn+fp+fn))/2) < 1e-12
        assert saved['tokens'] == sum(r['input_tokens']+r['output_tokens'] for r in rows.values())
    assert summary == summarize(manifest, results)
    report = {'host':socket.gethostname(), 'slurm_job_id':os.environ['SLURM_JOB_ID'],
        'all_valid':True, 'prompts_actions_sources_and_budgets_match':True,
        'source_and_code_hashes_match':True, 'statistics_match':True,
        'new_model_calls':sum(signatures.values()), 'primary_discordant':discordant,
        'provider_signatures':[{'model':k[0], 'fingerprint':k[1], 'count':v} for k,v in signatures.items()],
        'manifest_sha256':pilot.sha(ROOT/'manifest.json'), 'summary_sha256':pilot.sha(ROOT/'summary.json')}
    pilot.write(ROOT/'audit.json', report)
    return report


def main():
    args = argparse.ArgumentParser()
    args.add_argument('--audit', action='store_true')
    opts = args.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    manifest = prepare()
    if opts.audit:
        report = audit(manifest)
        print(json.dumps({k:v for k,v in report.items() if k != 'primary_discordant'}), flush=True)
        return 0
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    proxy = os.getenv('FIRE_PROXY','http://127.0.0.1:18488')
    results, stopped = {a:{} for a in ARMS}, threading.Event()
    def block(index, task):
        output = []
        for arm in ARMS[index%2:]+ARMS[:index%2]:
            if stopped.is_set(): break
            row = run_one(task, arm, manifest, proxy)
            output.append(row)
            if row['status'] == 'infrastructure_failure': stopped.set()
        return output
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(block, i, t) for i,t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result(): results[row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'host':socket.gethostname(), 'completed':report['completed_episodes'], 'expected':160, 'failures':sum(v['failures'] for v in report['arms'].values())}
            pilot.write(ROOT/'progress.json',progress)
            print(json.dumps(progress),flush=True)
    report = summarize(manifest,results)
    if not report['all_valid']: return 3
    audit(manifest)
    print(json.dumps(report),flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
