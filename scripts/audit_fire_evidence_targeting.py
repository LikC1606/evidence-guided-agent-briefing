#!/usr/bin/env python3
"""Check exact provenance, matched budgets, and independent paired statistics."""
from collections import Counter
import json
import math
import os
import random
import socket

import run_fire_evidence_targeting as run


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    root = run.ROOT
    manifest, summary = run.read(root / 'manifest.json'), run.read(root / 'summary.json')
    assert summary['all_valid'] and (root / 'exitcode').read_text().strip() == '0'
    for name, digest in manifest['code_hashes'].items():
        assert run.pilot.sha(run.pilot.PROJECT / name) == digest
    assert run.pilot.sha(run.SOURCE / 'manifest.json') == manifest['previous_manifest_sha256']
    data = run.pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'
    assert run.pilot.sha(data) == manifest['dataset_sha256']
    data_rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    tasks = manifest['tasks']
    excluded = set(manifest['excluded_indices'])
    selected = sorted(random.Random(manifest['seed']).sample(
        [i for i in range(len(data_rows)) if i not in excluded], 80))
    assert [t['row_index'] for t in tasks] == selected
    assert len(tasks) == len({t['id'] for t in tasks}) == 80
    results = {a: {} for a in run.ARMS}
    signatures = {a: Counter() for a in run.ARMS}
    provenance_hashes, discordant = {}, []
    novelty = {a: {'returned_sources': 0, 'new_urls': 0, 'empty_searches': 0,
                   'repeated_initial_queries': 0} for a in run.PLANNERS}

    def check_search(folder, query):
        saved = run.read(folder / 'sources.json')
        assert saved['query'] == query
        request = run.read(folder / 'http/001/request.json')
        assert request['params'] == {'q': query, 'gl': 'us', 'hl': 'en', 'num': 3}
        assert request['headers']['X-API-KEY'] == '<redacted>'
        paths = [folder / 'http/001/response.json'] + sorted((folder / 'http/001').glob('attempts/*/response.json'))
        response = next(run.read(p) for p in paths if p.exists() and 200 <= run.read(p)['status_code'] < 300)
        raw = json.loads(response['body'])
        expected = [{'rank': i, 'title': r.get('title', ''), 'url': r.get('link', ''),
                     'snippet': r.get('snippet', ''), 'attributes': r.get('attributes', {})}
                    for i, r in enumerate(raw.get('organic', [])[:3], 1)]
        assert expected == saved['sources']
        provenance_hashes[str(folder.relative_to(root))] = run.pilot.sha(folder / 'sources.json')
        return saved

    def check_call(folder, prompt):
        assert len(list(folder.glob('calls/*/request.json'))) == 1
        request, response = run.read(folder / 'calls/001/request.json'), run.read(folder / 'calls/001/response.json')
        assert request['messages'] == [{'role': 'system', 'content': run.pilot.SYSTEM},
                                       {'role': 'user', 'content': prompt}]
        assert all(request[k] == manifest[k] for k in ('model', 'temperature', 'max_tokens'))
        content = response['choices'][0]['message']['content']
        payload, _ = json.JSONDecoder().raw_decode(content[content.index('{'):])
        return payload, response

    for task in tasks:
        original = data_rows[task['row_index']]
        assert task['claim'] == original['claim'] and task['label'] == str(original['label']).lower()
        folder = root / 'runs' / task['id']
        initial = check_search(folder / 'initial', task['claim'])
        initial_urls = {s['url'] for s in initial['sources']}
        for arm in run.ARMS:
            material, row = run.read(folder / arm / 'material.json'), run.read(folder / arm / 'result.json')
            assert all(row[k] == task[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index'))
            assert row['arm'] == arm and row['status'] == 'completed'
            assert row['search_requests'] == manifest['search_budget'][arm]
            assert row['model_calls'] == (1 if arm == 'initial_only' else 2)
            searches = [initial]
            response_list = []
            if arm in run.PLANNERS:
                prompt = manifest['query_template'].format(guidance=manifest['query_guidance'][arm],
                            knowledge=run.render([initial]), claim=task['claim'])
                payload, response = check_call(folder / arm / 'planner', prompt)
                assert payload['search_query'].strip() == row['query']
                response_list.append(response)
                extra = check_search(folder / arm / 'search', row['query'])
                searches.append(extra)
                novelty[arm]['returned_sources'] += len(extra['sources'])
                novelty[arm]['new_urls'] += sum(s['url'] not in initial_urls for s in extra['sources'])
                novelty[arm]['empty_searches'] += int(not extra['sources'])
                novelty[arm]['repeated_initial_queries'] += int(row['query'].lower().strip() == task['claim'].lower().strip())
            assert material['searches'] == searches and material['knowledge'] == run.render(searches)
            prompt = manifest['final_template'].replace('[STATEMENT]', task['claim']).replace('[KNOWLEDGE]', run.render(searches)).strip(' \n')
            assert material['final_prompt'] == prompt
            payload, response = check_call(folder / arm / 'verdict', prompt)
            assert payload == row['parsed'] and payload['final_answer'].lower() == row['prediction']
            assert row['correct'] == (row['prediction'] == row['label'])
            response_list.append(response)
            assert row['input_tokens'] == sum(r['usage']['prompt_tokens'] for r in response_list)
            assert row['output_tokens'] == sum(r['usage']['completion_tokens'] for r in response_list)
            signatures[arm].update((r.get('model'), r.get('system_fingerprint')) for r in response_list)
            results[arm][task['id']] = row
        if results['generic_search'][task['id']]['prediction'] != results['targeted_search'][task['id']]['prediction']:
            discordant.append({k: task[k] for k in ('id', 'claim', 'label')} | {
                'predictions': {a: results[a][task['id']]['prediction'] for a in run.ARMS},
                'effect': 'helped' if results['targeted_search'][task['id']]['correct'] else 'harmed',
                'initial_sources': initial['sources'],
                'extra_searches': {a: run.read(folder / a / 'search/sources.json') for a in run.PLANNERS}})

    metrics, pairs = {}, {}
    for arm, rows in results.items():
        confusion = {k: 0 for k in ('tp', 'tn', 'fp', 'fn')}
        for r in rows.values():
            key = ('tp' if r['prediction'] == 'true' else 'fn') if r['label'] == 'true' else ('fp' if r['prediction'] == 'true' else 'tn')
            confusion[key] += 1
        tp, tn, fp, fn = (confusion[k] for k in ('tp', 'tn', 'fp', 'fn'))
        metrics[arm] = {'correct': tp + tn, 'accuracy': (tp + tn) / 80, 'confusion': confusion,
            'macro_f1': (2 * tp / (2 * tp + fp + fn) + 2 * tn / (2 * tn + fp + fn)) / 2,
            'tokens': sum(r['input_tokens'] + r['output_tokens'] for r in rows.values())}
        saved = summary['arms'][arm]
        assert saved['accuracy'] == metrics[arm]['accuracy'] and saved['confusion'] == confusion
        assert abs(saved['macro_f1'] - metrics[arm]['macro_f1']) < 1e-12
        assert saved['input_tokens'] + saved['output_tokens'] == metrics[arm]['tokens']
    for control, candidate in (('generic_search', 'targeted_search'),
                               ('initial_only', 'generic_search'), ('initial_only', 'targeted_search')):
        helped = sum(results[candidate][i]['correct'] and not results[control][i]['correct'] for i in results[control])
        harmed = sum(results[control][i]['correct'] and not results[candidate][i]['correct'] for i in results[control])
        n = helped + harmed
        pair = {'attempted_pairs': 80, 'candidate_only_correct': helped, 'control_only_correct': harmed,
                'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed)+1)) / 2**n) if n else 1.}
        key = f'{candidate}_vs_{control}'
        assert summary['paired'][key] == pair
        pairs[key] = pair
    assert len(list((root / 'runs').glob('*/initial/http/*/request.json'))) == 80
    assert len(list((root / 'runs').glob('*/*/search/http/*/request.json'))) == 160
    assert len(list((root / 'runs').glob('*/*/*/calls/*/response.json'))) == 400
    ratio = metrics['targeted_search']['tokens'] / metrics['generic_search']['tokens']
    assert summary['targeted_token_ratio'] == ratio
    screen = (metrics['targeted_search']['correct'] >= metrics['generic_search']['correct'] + 4
        and metrics['targeted_search']['macro_f1'] >= metrics['generic_search']['macro_f1'] and ratio <= 1.5)
    assert summary['screen_passed'] == screen
    report = {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
        'new_model_calls': 400, 'unique_logical_searches': 240, 'all_valid': True,
        'matched_search_budgets': True, 'native_verdict_prompts_match': True,
        'source_records_match_raw_responses': True, 'labels_and_exclusions_match': True,
        'frozen_code_hashes_match': True, 'statistics_independently_match': True,
        'metrics': metrics, 'paired': pairs, 'token_ratio': ratio, 'screen_passed': screen,
        'source_novelty': novelty, 'primary_discordant': discordant,
        'provider_signatures': {a: [{'model': k[0], 'fingerprint': k[1], 'count': n}
                                    for k, n in counts.items()] for a, counts in signatures.items()},
        'source_record_hashes': provenance_hashes,
        'manifest_sha256': run.pilot.sha(root / 'manifest.json'),
        'summary_sha256': run.pilot.sha(root / 'summary.json'),
        'audit_script_sha256': run.pilot.sha(run.pilot.PROJECT / 'scripts/audit_fire_evidence_targeting.py')}
    run.pilot.write(root / 'audit.json', report)
    print(json.dumps({k: report[k] for k in ('new_model_calls', 'unique_logical_searches',
        'metrics', 'paired', 'token_ratio', 'screen_passed', 'source_novelty')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
