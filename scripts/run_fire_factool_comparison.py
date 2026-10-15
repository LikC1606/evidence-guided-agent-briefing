#!/usr/bin/env python3
"""Compare upstream FIRE and its forced-verdict prompt on all FacTool-QA claims."""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
from pathlib import Path
import shutil
import socket
import time
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED

import run_fire_pilot as pilot

ROOT = pilot.PROJECT / 'artifacts/fire-factool-comparison-20261014'
ARMS = ('no_retrieval', 'fire_wikipedia')


def prepare():
    source = pilot.UPSTREAM / 'datasets/factool_qa/data.jsonl'
    old = json.loads((pilot.ROOT / 'manifest.json').read_text())
    rows = [json.loads(line) for line in source.read_text().splitlines() if line.strip()]
    assert len(rows) == 233 and pilot.sha(source) == old['datasets']['factool_qa']['sha256']
    pilot_ids = [r['id'] for r in old['selected'] if r['dataset'] == 'factool_qa']
    tasks = [{'id': f'factool_qa-{i:04d}', 'dataset': 'factool_qa', 'row_index': i,
              'claim': row['claim'], 'label': str(row['label']).lower()} for i, row in enumerate(rows)]
    manifest = {'dataset': 'factool_qa', 'dataset_sha256': pilot.sha(source),
        'tasks': tasks, 'expected_per_arm': len(tasks), 'arms': list(ARMS),
        'model': old['model'], 'base_url': old['base_url'], 'upstream_commit': old['upstream_commit'],
        'source_hashes': old['source_hashes'], 'parameters': old['parameters'],
        'no_retrieval': 'Original must_get_final_answer with an empty search history; original parsing and retry bound',
        'fire_wikipedia': 'Original verify_atomic_claim loop with Wikipedia top-three snippets and CPU transfers',
        'reused_pilot_ids': pilot_ids, 'heldout_count': len(tasks)-len(pilot_ids),
        'primary_metrics': ['macro_f1', 'false_recall', 'paired_accuracy_difference'],
        'secondary_metrics': ['accuracy', 'searches', 'tokens', 'delivery_failures'],
        'paired_analysis': 'Same completed claim pairs; also report the 223 claims not used in the pilot',
        'limitations': ['Wikipedia replaces original Serper search', 'one stochastic run per arm',
                        'gold label disagreements may reflect missing context, time, or annotation issues'],
        'full_paper_reproduction': False, 'paper_score_comparable': False}
    path = ROOT / 'manifest.json'
    if path.exists():
        previous = json.loads(path.read_text())
        assert {k:v for k,v in previous.items() if k != 'created_at'} == manifest
        manifest = previous
    else:
        manifest['created_at'] = time.time()
        pilot.write(path, manifest)
    for task_id in pilot_ids:
        origin = pilot.ROOT / 'runs' / task_id
        destination = ROOT / 'runs/fire_wikipedia' / task_id
        row = json.loads((origin / 'result.json').read_text())
        assert row['status'] == 'completed'
        if not destination.exists():
            shutil.copytree(origin, destination)
    return manifest


def direct(task, core, model_name, proxy):
    folder = ROOT / 'runs/no_retrieval' / task['id']
    if (folder / 'result.json').exists():
        return json.loads((folder / 'result.json').read_text())
    started = time.monotonic()
    model = pilot.RecordedModel(folder, model_name, proxy)
    result = {**task, 'status': 'infrastructure_failure', 'prediction': None, 'correct': None,
              'search_requests': 0, 'searches': {'google_searches': []}}
    try:
        answer = None
        for _ in range(core.fire_config.max_retries + 1):
            answer, _usage = core.must_get_final_answer(task['claim'], searches=[], model=model)
            # The upstream helper catches provider errors. Stop infrastructure
            # failures here instead of silently retrying eleven paid requests.
            error = folder / 'calls' / f'{model.index:03d}' / 'error.json'
            if error.exists() and not error.with_name('response.json').exists():
                result['error'] = json.loads(error.read_text())
                break
            if answer is not None:
                break
        if answer is not None:
            prediction = str(answer.answer).lower()
            result.update(status='completed', prediction=prediction,
                          correct=prediction == task['label'], final_answer=dataclasses.asdict(answer))
        elif 'error' not in result:
            result['status'] = 'model_output_failure'
    except Exception as exc:
        result['error'] = {'type': type(exc).__name__, 'status_code': getattr(exc, 'status_code', None)}
    finally:
        model.client.close()
    usage = [json.loads(path.read_text()).get('usage') or {}
             for path in folder.glob('calls/*/response.json')]
    result.update(seconds=time.monotonic()-started, model_calls=model.index,
                  input_tokens=sum(u.get('prompt_tokens', 0) for u in usage),
                  output_tokens=sum(u.get('completion_tokens', 0) for u in usage))
    pilot.write(folder / 'result.json', result)
    return result


def metrics(rows):
    valid = [row for row in rows if row['status'] == 'completed']
    tp = sum(r['label'] == 'true' and r['prediction'] == 'true' for r in valid)
    tn = sum(r['label'] == 'false' and r['prediction'] == 'false' for r in valid)
    fp = sum(r['label'] == 'false' and r['prediction'] == 'true' for r in valid)
    fn = sum(r['label'] == 'true' and r['prediction'] == 'false' for r in valid)
    f1p = 2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else 0
    f1n = 2*tn/(2*tn+fp+fn) if 2*tn+fp+fn else 0
    return {'attempted': len(rows), 'completed': len(valid), 'failures': len(rows)-len(valid),
        'accuracy': (tp+tn)/len(valid) if valid else None,
        'macro_f1': (f1p+f1n)/2 if valid else None,
        'false_recall': tn/(tn+fp) if tn+fp else None,
        'confusion': {'tp': tp, 'tn': tn, 'fp': fp, 'fn': fn},
        'search_requests': sum(r['search_requests'] for r in rows),
        'input_tokens': sum(r['input_tokens'] for r in rows),
        'output_tokens': sum(r['output_tokens'] for r in rows),
        'zero_search_completed': sum(r['search_requests'] == 0 for r in valid),
        'wrong_zero_search': sum(r['search_requests'] == 0 and not r['correct'] for r in valid)}


def paired(rows, allowed):
    ids = sorted(set(rows[ARMS[0]]) & set(rows[ARMS[1]]) & set(allowed))
    ids = [i for i in ids if all(rows[a][i]['status']=='completed' for a in ARMS)]
    helped = sum(not rows['no_retrieval'][i]['correct'] and rows['fire_wikipedia'][i]['correct'] for i in ids)
    harmed = sum(rows['no_retrieval'][i]['correct'] and not rows['fire_wikipedia'][i]['correct'] for i in ids)
    discordant = helped+harmed
    p = min(1.0, 2*sum(math.comb(discordant, i) for i in range(min(helped,harmed)+1)) / 2**discordant) if discordant else 1.0
    return {'completed_pairs': len(ids), 'fire_correct_direct_wrong': helped,
            'fire_wrong_direct_correct': harmed,
            'accuracy_difference': (helped-harmed)/len(ids) if ids else None,
            'mcnemar_exact_two_sided_p': p,
            'arms_on_same_pairs': {a:metrics([rows[a][i] for i in ids]) for a in ARMS}}


def summarize(manifest):
    rows = {arm: {} for arm in ARMS}
    for task in manifest['tasks']:
        for arm in ARMS:
            path = ROOT / 'runs' / arm / task['id'] / 'result.json'
            if path.exists():
                row = json.loads(path.read_text())
                assert row['claim'] == task['claim'] and row['label'] == task['label']
                rows[arm][task['id']] = row
    ids = [t['id'] for t in manifest['tasks']]
    heldout = sorted(set(ids)-set(manifest['reused_pilot_ids']))
    summary = {'captured_at': time.time(), 'expected_per_arm': len(ids),
        'all_trials_finished': all(len(rows[a])==len(ids) for a in ARMS),
        'all_trials_valid': all(len(rows[a])==len(ids) and all(r['status']=='completed' for r in rows[a].values()) for a in ARMS),
        'arms': {a:metrics(list(rows[a].values())) for a in ARMS},
        'paired_full': paired(rows, ids), 'paired_unseen': paired(rows, heldout),
        'majority_true_reference': {'accuracy': 177/233, 'macro_f1': (2*177/(2*177+56))/2},
        'full_paper_reproduction': False}
    pilot.write(ROOT / 'summary.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--retry-infrastructure', action='store_true')
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.environ.get('WESTLAKEHPC_API_KEY')
    proxy = os.environ.get('FIRE_PROXY', 'http://127.0.0.1:18487')
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    os.environ['HF_HOME'] = str(pilot.ROOT / 'hf-cache')
    os.environ['HF_HUB_DISABLE_XET'] = '1'
    for name in ('http_proxy','https_proxy','HTTP_PROXY','HTTPS_PROXY','all_proxy','ALL_PROXY'):
        os.environ[name] = proxy
    manifest = prepare()
    if args.retry_infrastructure:
        for arm in ARMS:
            for task in manifest['tasks']:
                path = ROOT / 'runs' / arm / task['id'] / 'result.json'
                if path.exists() and json.loads(path.read_text())['status']=='infrastructure_failure':
                    path.rename(path.with_name(f'result-infrastructure-{time.time_ns()}.json'))
    pilot.write(ROOT / 'progress.json', {'phase':'loading_encoder','job_id':os.environ['SLURM_JOB_ID'],
               'host':socket.gethostname(),'started_at':time.time()})
    core = pilot.load_core()
    assert not core.sbert_model.device.type == 'cuda'
    # Interleave arms for the same task; all outcomes and infrastructure failures
    # remain visible. Submit incrementally so repeated service failures stop spending.
    pending_tasks = [(arm, task) for task in manifest['tasks'] for arm in ARMS
                     if not (ROOT/'runs'/arm/task['id']/'result.json').exists()]
    iterator = iter(pending_tasks)
    failure_streak = 0
    stop = False
    pilot.write(ROOT / 'progress.json', {'phase':'running','job_id':os.environ['SLURM_JOB_ID'],
               'host':socket.gethostname(),'new_trials':len(pending_tasks),'started_at':time.time()})
    def execute(arm, task):
        if arm == 'no_retrieval':
            return direct(task, core, manifest['model'], proxy)
        return pilot.run_one(task, core, manifest['model'], 'wikipedia', proxy,
                             folder=ROOT/'runs'/arm/task['id'])
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {}
        while futures or not stop:
            while not stop and len(futures)<args.workers:
                try:
                    arm, task = next(iterator)
                except StopIteration:
                    stop = True
                    break
                futures[executor.submit(execute, arm, task)] = arm
            if not futures:
                break
            done, _ = wait(futures, return_when=FIRST_COMPLETED)
            for future in done:
                arm = futures.pop(future)
                row = future.result()
                failure_streak = failure_streak+1 if row['status']=='infrastructure_failure' else 0
                print(json.dumps({'arm':arm,'id':row['id'],'status':row['status'],
                      'correct':row['correct'],'searches':row['search_requests']}),flush=True)
                if failure_streak>=4 or row.get('error',{}).get('status_code') in (401,403):
                    stop = True
            summarize(manifest)
    summary = summarize(manifest)
    pilot.write(ROOT / 'progress.json', {'phase':'finished' if summary['all_trials_finished'] else 'service_blocked',
               'finished_at':time.time(),'job_id':os.environ['SLURM_JOB_ID']})
    print(json.dumps(summary),flush=True)


if __name__ == '__main__':
    main()
