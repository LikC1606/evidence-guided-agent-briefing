#!/usr/bin/env python3
"""One relation-constrained rule versus fresh native verdicts on frozen evidence."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import socket
import threading

import run_fire_compact_rule_diagnostic as base

ROOT = base.pilot.PROJECT / 'artifacts/fire-relation-rule-diagnostic-20261015'
PREVIOUS = base.ROOT
CONDITIONS = base.CONDITIONS
ARMS = ('native', 'relation_rule')
RULE = (
    '\n\nVERDICT RULE: Judge exact entities, relations and qualifiers. Evidence about a '
    'related entity or weaker relation cannot establish this claim; explicit '
    'distinctions override generic plausibility. Missing evidence is not refutation. '
    'Use compatible background knowledge for incomplete retrieval. '
    'Return only the original final_answer JSON object.'
)


def read(path):
    return json.loads(path.read_text())


def prepare():
    previous = read(PREVIOUS / 'manifest.json')
    assert read(PREVIOUS / 'summary.json')['all_valid']
    for name, digest in previous['code_hashes'].items():
        assert base.pilot.sha(base.pilot.PROJECT / name) == digest
    tasks = []
    for old in previous['tasks']:
        task = {k: old[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index')}
        task['evidence'] = {}
        for condition in CONDITIONS:
            evidence = old['evidence'][condition]
            prompt = evidence['prompts']['native_final']
            task['evidence'][condition] = {
                'source_result_sha256': evidence['source_result_sha256'],
                'observed_searches': evidence['observed_searches'],
                'prompts': {'native': prompt, 'relation_rule': prompt + RULE}}
        tasks.append(task)
    manifest = {
        'version': 'fire-relation-rule-diagnostic-v1', 'tasks': tasks,
        'model': previous['model'], 'base_url': previous['base_url'],
        'temperature': .5, 'max_tokens': 2048, 'conditions': CONDITIONS, 'arms': ARMS,
        'expected_episodes': 320, 'planned_new_model_calls': 320, 'reused_episodes': 0,
        'new_searches': 0, 'rule': RULE, 'rule_word_count': len(RULE.split()),
        'hypothesis': 'Respect exact entities, relations and qualifiers while retaining compatible inference; avoid the compact rule false positives',
        'selection': 'All 80 development claims with unchanged labels; no outcome filtering',
        'screen': 'All outputs valid, strictly higher accuracy and nonlower MacroF1 in both evidence conditions, tokens <= 1.25x fresh native',
        'arm_order': 'Rotate evidence order by index and prompt order by index//2; two concurrent claim blocks',
        'previous_manifest_sha256': base.pilot.sha(PREVIOUS / 'manifest.json'),
        'code_hashes': {**previous['code_hashes'],
            'scripts/run_fire_relation_rule_diagnostic.py': base.pilot.sha(base.pilot.PROJECT / 'scripts/run_fire_relation_rule_diagnostic.py')},
        'limitations': [
            'One candidate informed by previous development errors; not a held-out test',
            'Mandatory verdicts with frozen evidence; not end-to-end agent performance',
            'One stochastic generation per prompt; two evidence conditions share claims',
            'No new task facts or evidence-state protocol; this tests calibration only',
            'Previous compact-rule results are historical comparisons only']}
    manifest = json.loads(json.dumps(manifest))
    path = ROOT / 'manifest.json'
    if path.exists():
        assert read(path) == manifest, 'Frozen relation diagnostic changed'
    else:
        base.pilot.write(path, manifest)
    return manifest


def summarize(manifest, results):
    conditions = {}
    valid = attempted = True
    for condition in CONDITIONS:
        arms = results[condition]
        metrics = {a: base.statistics.metrics(list(arms[a].values())) for a in ARMS}
        ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in arms[a] for a in ARMS)]
        helped = sum(arms['relation_rule'][i]['correct'] is True and arms['native'][i]['correct'] is not True for i in ids)
        harmed = sum(arms['relation_rule'][i]['correct'] is not True and arms['native'][i]['correct'] is True for i in ids)
        n = helped + harmed
        tokens = {a: m['input_tokens'] + m['output_tokens'] for a, m in metrics.items()}
        conditions[condition] = {
            'arms': metrics,
            'all_80_accuracy': {a: sum(r['correct'] is True for r in arms[a].values()) / 80 for a in ARMS},
            'paired': {'attempted_pairs': len(ids), 'rule_only_correct': helped,
                'native_only_correct': harmed,
                'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed)+1)) / 2**n) if n else 1.},
            'token_ratio': tokens['relation_rule'] / tokens['native'] if tokens['native'] else None}
        valid &= all(m['completed'] == 80 for m in metrics.values())
        attempted &= all(m['attempted'] == 80 for m in metrics.values())
    screen = None
    if attempted:
        screen = valid and all(
            c['all_80_accuracy']['relation_rule'] > c['all_80_accuracy']['native']
            and c['arms']['relation_rule']['macro_f1'] >= c['arms']['native']['macro_f1']
            and c['token_ratio'] <= 1.25 for c in conditions.values())
    report = {'all_attempted': attempted, 'all_valid': valid,
        'completed_episodes': sum(m['completed'] for c in conditions.values() for m in c['arms'].values()),
        'conditions': conditions, 'screen_passed': screen, 'new_searches': 0,
        'limitations': manifest['limitations']}
    base.pilot.write(ROOT / 'summary.json', report)
    return report


def audit(manifest, results):
    assert base.pilot.sha(PREVIOUS / 'manifest.json') == manifest['previous_manifest_sha256']
    for name, digest in manifest['code_hashes'].items():
        assert base.pilot.sha(base.pilot.PROJECT / name) == digest
    calls = 0
    for task in manifest['tasks']:
        for condition in CONDITIONS:
            evidence = task['evidence'][condition]
            source = base.SOURCE / 'runs' / condition.removesuffix('_evidence') / task['id'] / 'result.json'
            assert base.pilot.sha(source) == evidence['source_result_sha256']
            assert evidence['prompts']['relation_rule'] == evidence['prompts']['native'] + RULE
            for arm in ARMS:
                row = results[condition][arm][task['id']]
                for k in ('id', 'claim', 'label', 'dataset', 'row_index'):
                    assert row[k] == task[k]
                assert not row['reused'] and row['search_requests'] == 0
                folder = ROOT / 'runs' / condition / arm / task['id']
                assert len(list(folder.glob('calls/*/request.json'))) == row['model_calls'] == 1
                request = read(folder / 'calls/001/request.json')
                response = read(folder / 'calls/001/response.json')
                assert request['messages'][1]['content'] == evidence['prompts'][arm]
                assert all(request[k] == manifest[k] for k in ('model', 'temperature', 'max_tokens'))
                assert response['usage']['prompt_tokens'] == row['input_tokens']
                assert response['usage']['completion_tokens'] == row['output_tokens']
                content = response['choices'][0]['message']['content']
                payload, _ = json.JSONDecoder().raw_decode(content[content.index('{'):])
                assert payload == row['parsed'] and payload['final_answer'].lower() == row['prediction']
                assert row['correct'] == (row['prediction'] == row['label'])
                calls += 1
    assert calls == 320
    base.pilot.write(ROOT / 'audit.json', {
        'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
        'frozen_hashes_match': True, 'input_labels_and_evidence_match': True,
        'recorded_requests_and_responses_match': True, 'new_model_calls': calls,
        'new_searches': 0, 'reused_episodes': 0,
        'manifest_sha256': base.pilot.sha(ROOT / 'manifest.json'),
        'summary_sha256': base.pilot.sha(ROOT / 'summary.json')})


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', HF_HOME=str(base.pilot.ROOT / 'hf-cache'))
    core = base.pilot.load_core()
    manifest = prepare()
    base.ROOT = ROOT
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18488')
    results = {c: {a: {} for a in ARMS} for c in CONDITIONS}
    stopped = threading.Event()

    def block(index, task):
        rows = []
        for condition in CONDITIONS[index % 2:] + CONDITIONS[:index % 2]:
            for arm in ARMS[(index // 2) % 2:] + ARMS[:(index // 2) % 2]:
                if stopped.is_set():
                    return rows
                row = base.execute(task, condition, arm, core, proxy)
                rows.append(row)
                if row['status'] == 'infrastructure_failure':
                    stopped.set()
        return rows

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(block, i, t) for i, t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result():
                results[row['condition']][row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'completed': report['completed_episodes'], 'expected': 320,
                'host': socket.gethostname(), 'failures': sum(
                    m['failures'] for c in report['conditions'].values() for m in c['arms'].values())}
            base.pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, results)
    if report['all_valid']:
        audit(manifest, results)
    return 0 if report['all_valid'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
