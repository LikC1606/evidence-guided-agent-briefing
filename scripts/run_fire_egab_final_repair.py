#!/usr/bin/env python3
"""Compare three final prompts on exactly the archived EGAB v2 evidence (no searches)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import socket
import sys
import time

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
from fire_egab_repairs import calibrated_final_prompt
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics

ROOT = pilot.PROJECT / 'artifacts/fire-egab-final-repair-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'
ARMS = ('native_final', 'v2_final', 'calibrated_final')


def prepare(core):
    original = json.loads((SOURCE / 'manifest.json').read_text())
    assert json.loads((SOURCE / 'summary.json').read_text())['all_episodes_completed']
    inputs = []
    for task in original['tasks']:
        folder = SOURCE / 'runs/egab' / task['id']
        row = json.loads((folder / 'result.json').read_text())
        assert row['status'] == 'completed'
        history = [{'search_id': f'S{i+1}', 'query': s['query'], 'knowledge': s['result']}
                   for i, s in enumerate(row['searches']['google_searches'])]
        prompt = core._MUST_HAVE_FINAL_ANSWER_FORMAT.replace(core._STATEMENT_PLACEHOLDER, task['claim'])
        prompt = core.utils.strip_string(prompt.replace(core._KNOWLEDGE_PLACEHOLDER,
                                                        '\n'.join(s['knowledge'] for s in history)))
        stub = EvidenceModel.__new__(EvidenceModel)
        stub.arm, stub.brief, stub.history, stub.note = 'egab', (SOURCE / 'egab_brief.md').read_text(), history, ''
        stub.state = json.loads((folder / 'state_events' / f"{row['model_calls']:03d}.json").read_text())['before']
        prompts = {'native_final': prompt, 'v2_final': stub.render_prompt(prompt),
                   'calibrated_final': calibrated_final_prompt(prompt)}
        if row['forced_final_calls']:
            saved = json.loads((folder / 'calls' / f"{row['model_calls']:03d}" / 'request.json').read_text())
            assert saved['messages'][1]['content'] == prompts['v2_final'], 'v2 final reconstruction differs'
        inputs.append({**task, 'prior_result_sha256': pilot.sha(folder / 'result.json'),
                       'history': history, 'was_forced_final': bool(row['forced_final_calls']), 'prompts': prompts})
    manifest = {'version': 'fire-egab-final-repair-v1', 'model': 'deepseek', 'base_url': pilot.BASE,
        'source_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'), 'inputs': inputs, 'arms': list(ARMS),
        'expected_episodes': len(inputs)*len(ARMS), 'temperature': .5, 'max_tokens': 2048,
        'new_search_requests': 0, 'selection': 'All 80 v2 development claims; all outcomes retained',
        'paired_evidence': 'Each prompt receives the same archived EGAB passages for that claim',
        'v2_state': 'Before the archived final-producing call; forced prompts reproduced exactly',
        'arm_order': 'Rotate three prompt arms by original task position; two concurrent claim blocks',
        'selection_rule': 'Adopt calibration if accuracy exceeds v2_final and is no worse than native_final; otherwise use native_final reset only',
        'code_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in (
            'scripts/fire_egab_repairs.py', 'scripts/run_fire_egab_final_repair.py',
            'scripts/fire_egab_adapter.py', 'scripts/run_fire_pilot.py')},
        'limitations': ['Reused development claims; not an independent test', 'One stochastic generation per prompt',
            'v2_vs_native changes memory and instructions together; calibrated_vs_native isolates the added final rule',
            'Evidence is frozen from v2; this does not measure end-to-end agent gains']}
    path = ROOT / 'manifest.json'
    if path.exists():
        assert json.loads(path.read_text()) == manifest, 'Frozen diagnostic changed'
    else:
        pilot.write(path, manifest)
    return manifest


def execute(task, arm, core, proxy):
    folder = ROOT / 'runs' / arm / task['id']
    path = folder / 'result.json'
    if path.exists() and json.loads(path.read_text())['status'] == 'completed':
        return json.loads(path.read_text())
    row = {k: task[k] for k in ('id','claim','label','dataset','row_index')}
    row.update(arm=arm, status='infrastructure_failure', prediction=None, correct=None,
               search_requests=0, searches={'google_searches': []})
    # Use only the recorded transport/retry machinery; these prompts are already rendered.
    model = EvidenceModel(folder, 'fire', '', [], [], proxy, core.utils.extract_json_from_output)
    started = time.monotonic()
    try:
        response, _ = model.generate(task['prompts'][arm])
        parsed = core.utils.extract_json_from_output(response)
        if isinstance(parsed, dict) and parsed.get('final_answer') in ('True','False'):
            prediction = parsed['final_answer'].lower()
            row.update(status='completed', prediction=prediction, correct=prediction == task['label'],
                       evidence_status=parsed.get('evidence_status'), parsed=parsed)
        else:
            row['status'] = 'model_output_failure'
    except (Exception, ProviderUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        model.client.close()
    usage = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    row.update(model_calls=model.index, seconds=time.monotonic()-started,
               input_tokens=sum(u.get('prompt_tokens',0) for u in usage),
               output_tokens=sum(u.get('completion_tokens',0) for u in usage))
    pilot.write(path,row)
    return row


def summarize(manifest, results):
    metrics = {a:statistics.metrics(list(results[a].values())) for a in ARMS}
    pairs = {}
    for a,b in [('native_final','v2_final'),('calibrated_final','v2_final'),('calibrated_final','native_final')]:
        ids = [t['id'] for t in manifest['inputs'] if all(
            t['id'] in results[x] and results[x][t['id']]['status']=='completed' for x in (a,b))]
        helped=sum(results[a][i]['correct'] and not results[b][i]['correct'] for i in ids)
        harmed=sum(not results[a][i]['correct'] and results[b][i]['correct'] for i in ids)
        n=helped+harmed
        pairs[a+'_vs_'+b]={'completed_pairs':len(ids), 'first_only_correct':helped,
            'second_only_correct':harmed,'accuracy_difference':(helped-harmed)/len(ids) if ids else None,
            'mcnemar_exact_p':min(1.,2*sum(math.comb(n,k) for k in range(min(helped,harmed)+1))/2**n) if n else 1.}
    complete=all(metrics[a]['completed']==len(manifest['inputs']) for a in ARMS)
    selected=None
    if complete:
        selected='calibrated_final' if metrics['calibrated_final']['accuracy']>metrics['v2_final']['accuracy'] and metrics['calibrated_final']['accuracy']>=metrics['native_final']['accuracy'] else 'native_final'
    statuses={status:{'n':sum(r.get('evidence_status')==status for r in results['calibrated_final'].values()),
        'true_predictions':sum(r.get('evidence_status')==status and r['prediction']=='true' for r in results['calibrated_final'].values()),
        'false_predictions':sum(r.get('evidence_status')==status and r['prediction']=='false' for r in results['calibrated_final'].values())}
        for status in ('supported','refuted','insufficient')}
    report={'all_completed':complete,'completed_episodes':sum(m['completed'] for m in metrics.values()),
        'expected_episodes':manifest['expected_episodes'],'arms':metrics,'paired':pairs,'selected_final_prompt':selected,
        'calibrated_evidence_statuses':statuses,'new_search_requests':0,'limitations':manifest['limitations']}
    pilot.write(ROOT/'summary.json',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args()
    assert socket.gethostname().split('.')[0]=='nv-h100-022' and os.getenv('SLURM_JOB_ID')
    os.environ.update(CUDA_VISIBLE_DEVICES='',HF_HOME=str(pilot.ROOT/'hf-cache'),HF_HUB_OFFLINE='1')
    core=pilot.load_core()
    manifest=prepare(core)
    if args.prepare_only:
        print(json.dumps({'status':'prepared','episodes':manifest['expected_episodes'],'new_searches':0}),flush=True)
        return 0
    assert os.getenv('WESTLAKEHPC_API_KEY')
    results={a:{} for a in ARMS}
    proxy=os.getenv('FIRE_PROXY','http://127.0.0.1:18488')
    import threading
    stopped=threading.Event()
    def block(index,task):
        rows=[]
        for arm in ARMS[index%3:]+ARMS[:index%3]:
            if stopped.is_set():break
            row=execute(task,arm,core,proxy);rows.append(row)
            if row['status']=='infrastructure_failure':stopped.set()
        return rows
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures=[executor.submit(block,i,t) for i,t in enumerate(manifest['inputs'])]
        for future in as_completed(futures):
            for row in future.result():results[row['arm']][row['id']]=row
            report=summarize(manifest,results)
            progress={'completed':report['completed_episodes'],'expected':manifest['expected_episodes'],
                      'failures':sum(m['failures'] for m in report['arms'].values()),'host':socket.gethostname()}
            pilot.write(ROOT/'progress.json',progress)
            print(json.dumps(progress),flush=True)
    report=summarize(manifest,results)
    return 0 if report['all_completed'] else 3


if __name__=='__main__':
    raise SystemExit(main())
