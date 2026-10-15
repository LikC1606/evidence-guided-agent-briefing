"""Fixed-evidence diagnosis of conservative scope filtering on 32 exposed dev tasks."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_fire_reasoningbank_screen as screen
from scripts import fire_memory_scope as scope

pilot, memory = screen.pilot, screen.memory
SOURCE = screen.ROOT
ROOT = pilot.PROJECT / 'artifacts/fire-memory-scope-diagnosis-20261015'
ARMS = ('none', 'raw', 'filtered')
FILES = ('scripts/fire_memory_scope.py', 'scripts/run_fire_memory_scope_diagnosis.py',
         'scripts/run_fire_reasoningbank_screen.py', 'scripts/fire_egab_adapter.py',
         'scripts/run_fire_pilot.py', 'scripts/run_fire_remaining_controls.py')


def prepare():
    saved = ROOT / 'manifest.json'
    if saved.exists():
        manifest = memory.read(saved)
        for name, digest in {**manifest['code_hashes'], **manifest['input_hashes']}.items():
            if pilot.sha(pilot.PROJECT / name) != digest:
                raise ValueError('frozen diagnostic file changed: ' + name)
        return manifest
    if memory.read(SOURCE / 'audit-and-analysis.json')['status'] != 'passed':
        raise ValueError('source screen must pass audit')
    original = memory.read(SOURCE / 'manifest.json')
    retrieval = memory.read(SOURCE / 'retrieval.json')
    paths = {SOURCE / name for name in ('manifest.json', 'retrieval.json', 'audit-and-analysis.json')}
    tasks, inputs = [], {}
    for task in original['tasks']:
        folder = SOURCE / 'runs/fire' / task['id']
        paths.add(folder / 'result.json')
        if memory.read(folder / 'result.json')['status'] != 'completed':
            raise ValueError('source baseline episode incomplete')
        history_path = folder / 'public_searches.json'
        history = memory.read(history_path) if history_path.exists() else []
        if history_path.exists():
            paths.add(history_path)
        source_id = retrieval[task['id']]['source_task_id']
        candidate_path = SOURCE / 'extractions' / source_id / 'candidates.json'
        paths.add(candidate_path)
        candidate = memory.read(candidate_path)
        if candidate['prose'] != retrieval[task['id']]['brief']:
            raise ValueError('retrieved text differs from candidate')
        case_id = hashlib.sha256(('memory-scope-v1:' + task['id']).encode()).hexdigest()[:16]
        inputs[case_id] = scope.scope_input(task['claim'], candidate['memory_items'])
        tasks.append({**task, 'case_id': case_id, 'memory_items': candidate['memory_items'],
                      'source_task_id': source_id,
                      'searches': [{'query': h['query'], 'result': h['knowledge']} for h in history]})
    pilot.write(ROOT / 'annotation-inputs.json', inputs)
    paths.add(ROOT / 'annotation-inputs.json')
    manifest = {'version': 'fire-memory-scope-diagnosis-v1', 'tasks': tasks, 'arms': list(ARMS),
                'repeats': 2, 'model': 'deepseek', 'base_url': pilot.BASE,
                'generation': {'temperature': .5, 'max_tokens': 2048},
                'annotation': {'temperature': 0, 'max_tokens': 1400, 'output_retries': 0},
                'annotation_screen': 'Require at least 24 valid annotations and at least one removal before final judgments',
                'code_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in FILES},
                'input_hashes': {str(p.relative_to(pilot.PROJECT)): pilot.sha(p) for p in sorted(paths)},
                'author_source_hashes': original['source_hashes'],
                'evidence_policy': 'Every arm uses all saved baseline public observations; no new searches or pages',
                'annotation_policy': 'Claim plus memory titles/descriptions only; all annotations sealed before judgments; invalid or uncertain keeps original text',
                'coupling': 'Within each task and repeat, identical full prompts share one response; no sharing across repeats',
                'screen': 'Consistent signal requires filtered-vs-raw net corrections >=1 in BOTH repeats and no accuracy loss vs none in EITHER repeat',
                'limitations': ['Post-hoc mechanism diagnosis on all 32 already exposed development tasks',
                               'Forced final judgments, not a full agent run or fresh generalization test',
                               'One same-model scope annotator; exact quotes do not prove semantic validity',
                               'Original source/evaluation fact overlap remains; labels unchanged',
                               'Two stochastic repeats are not 64 independent tasks; no significance claim',
                               'Filtering overhead must be counted separately from final-judgment tokens']}
    pilot.write(saved, manifest)
    return manifest


def annotate(case_id, payload, manifest, proxy):
    folder = ROOT / 'annotations' / case_id
    if (folder / 'result.json').exists():
        return memory.read(folder / 'result.json')
    request = {'model': 'deepseek', 'messages': scope.request_messages(payload),
               'temperature': 0, 'max_tokens': 1400, 'response_format': {'type': 'json_object'}}
    pilot.write(folder / 'request.json', request)
    model = pilot.RecordedModel(folder, 'deepseek', proxy)
    result = {'case_id': case_id, 'status': 'infrastructure_failure', 'annotation': None, 'tokens': 0}
    try:
        path = folder / 'response.json'
        if path.exists():
            response = memory.read(path)
        else:
            response = model.client.chat.completions.create(**request).model_dump(mode='json')
            pilot.write(path, response)
        usage = response.get('usage') or {}
        result['tokens'] = usage.get('prompt_tokens', 0) + usage.get('completion_tokens', 0)
        try:
            annotation = json.loads(response['choices'][0]['message']['content'])
            # Validate against the original items without exposing them to the model.
            task = next(t for t in manifest['tasks'] if t['case_id'] == case_id)
            filtered = scope.filter_items(payload, annotation, task['memory_items'])
            result.update(status=filtered['status'], annotation=annotation)
        except (ValueError, TypeError, KeyError, IndexError):
            result['status'] = 'invalid_annotation'
    except Exception as exc:
        result.update(error_type=type(exc).__name__, http_status=getattr(exc, 'status_code', None))
    finally:
        model.client.close()
    pilot.write(folder / 'result.json', result)
    return result


def one_task(task, repeat, manifest, filtered, core, proxy):
    briefs = {'none': '', 'raw': '\n\n'.join(task['memory_items']), 'filtered': filtered['brief']}
    offset = (manifest['tasks'].index(task) + repeat) % len(ARMS)
    order = ARMS[offset:] + ARMS[:offset]
    shared = {}
    for arm in order:
        folder = ROOT / 'runs' / f'rep-{repeat}' / arm / task['id']
        saved = folder / 'result.json'
        brief = briefs[arm]
        if saved.exists():
            row = memory.read(saved)
        elif brief in shared:
            row = {**shared[brief], 'arm': arm, 'shared_response': True}
            pilot.write(saved, row)
        else:
            model = screen.ExperienceModel(folder, 'fire', brief, [], [], proxy, core.utils.extract_json_from_output)
            row = {k: task[k] for k in ('id', 'claim', 'label')}
            row.update(arm=arm, repeat=repeat, status='infrastructure_failure', prediction=None,
                       correct=None, search_requests=0, response_folder=str(folder.relative_to(ROOT)),
                       shared_response=False)
            try:
                searches = [core.GoogleSearchResult(**s) for s in task['searches']]
                answer, _ = core.must_get_final_answer(task['claim'], searches, model)
                if answer is not None and answer.answer in ('True', 'False'):
                    row.update(status='completed', prediction=answer.answer.lower(),
                               correct=answer.answer.lower() == task['label'],
                               final_answer=dataclasses.asdict(answer))
                else:
                    row['status'] = 'model_output_failure'
            except (Exception, screen.adapter.ProviderUnavailable) as exc:
                row['error_type'] = type(exc).__name__
            finally:
                model.client.close()
            responses = [memory.read(p) for p in folder.glob('calls/*/response.json')]
            row.update(model_calls=len(responses), input_tokens=sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in responses),
                       output_tokens=sum((r.get('usage') or {}).get('completion_tokens', 0) for r in responses))
            pilot.write(saved, row)
        if row['status'] != 'completed':
            raise RuntimeError('final judgment failed; no output resampling or task replacement')
        shared[brief] = row
    return task['id'], repeat


def summarize(manifest):
    repeats = {}
    for rep in range(1, manifest['repeats'] + 1):
        rows = {a: {} for a in ARMS}
        for arm in ARMS:
            for task in manifest['tasks']:
                path = ROOT / 'runs' / f'rep-{rep}' / arm / task['id'] / 'result.json'
                if path.exists():
                    rows[arm][task['id']] = memory.read(path)
        ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in rows[a] and rows[a][t['id']]['status'] == 'completed' for a in ARMS)]
        metrics = {a: screen.statistics.metrics([rows[a][i] for i in ids]) for a in ARMS}
        contrasts = {}
        for treatment, control in [('raw', 'none'), ('filtered', 'raw'), ('filtered', 'none')]:
            helped = sum(rows[treatment][i]['correct'] and not rows[control][i]['correct'] for i in ids)
            harmed = sum(rows[control][i]['correct'] and not rows[treatment][i]['correct'] for i in ids)
            contrasts[f'{treatment}-{control}'] = {'corrected': helped, 'harmed': harmed, 'net': helped-harmed}
        repeats[str(rep)] = {'complete_triplets': len(ids), 'metrics': metrics, 'contrasts': contrasts}
    complete = all(r['complete_triplets'] == len(manifest['tasks']) for r in repeats.values())
    passed = complete and all(r['contrasts']['filtered-raw']['net'] >= 1 and r['contrasts']['filtered-none']['net'] >= 0 for r in repeats.values())
    unique_responses = list((ROOT / 'runs').glob('rep-*/*/*/calls/*/response.json'))
    report = {'complete': complete, 'repeats': repeats, 'new_search_requests': 0,
              'physical_final_responses': len(unique_responses),
              'physical_final_tokens': sum(sum((memory.read(p).get('usage') or {}).get(k, 0) for k in ('prompt_tokens', 'completion_tokens')) for p in unique_responses),
              'screen': 'consistent_signal' if passed else ('no_consistent_signal' if complete else 'incomplete'),
              'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', report)
    return report


def run(manifest):
    if socket.gethostname().split('.')[0] != 'nv-h100-022' or not os.getenv('SLURM_JOB_ID'):
        raise RuntimeError('use a Slurm CPU allocation on nv-h100-022')
    proxy = os.environ['FIRE_PROXY']
    inputs = memory.read(ROOT / 'annotation-inputs.json')
    with ThreadPoolExecutor(max_workers=4) as pool:
        annotations = dict(zip(inputs, pool.map(lambda cid: annotate(cid, inputs[cid], manifest, proxy), inputs)))
    filtered = {t['id']: scope.filter_items(inputs[t['case_id']], annotations[t['case_id']]['annotation'], t['memory_items']) for t in manifest['tasks']}
    seal = {'annotation_hashes': {cid: pilot.sha(ROOT / 'annotations' / cid / 'result.json') for cid in inputs},
            'annotation_statuses': dict(Counter(r['status'] for r in annotations.values())),
            'annotation_tokens': sum(r['tokens'] for r in annotations.values()),
            'tasks_with_removals': sum(bool(r['dropped']) for r in filtered.values()),
            'removed_items': sum(len(r['dropped']) for r in filtered.values()), 'filtered': filtered}
    path = ROOT / 'annotation-freeze.json'
    if path.exists():
        if memory.read(path) != seal:
            raise ValueError('sealed annotations changed')
    else:
        pilot.write(path, seal)
    print(json.dumps({k: v for k, v in seal.items() if k not in ('annotation_hashes', 'filtered')}), flush=True)
    if seal['annotation_statuses'].get('valid', 0) < 24 or not seal['tasks_with_removals']:
        report = {'complete': False, 'screen': 'no_testable_intervention',
                  'annotation_statuses': seal['annotation_statuses'], 'tasks_with_removals': seal['tasks_with_removals'],
                  'new_search_requests': 0, 'physical_final_responses': 0,
                  'reason': 'Insufficient valid scope annotations or no changed memory; final judgments skipped'}
        pilot.write(ROOT / 'summary.json', report)
        return report
    for name, digest in manifest['author_source_hashes'].items():
        if pilot.sha(pilot.UPSTREAM / name) != digest:
            raise ValueError('FIRE author source changed')
    core = pilot.load_core()
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = [pool.submit(one_task, task, rep, manifest, filtered[task['id']], core, proxy)
                   for rep in range(1, manifest['repeats'] + 1) for task in manifest['tasks']]
        for completed, future in enumerate(as_completed(pending), 1):
            future.result()
            if completed % 8 == 0 or completed == len(pending):
                report = summarize(manifest)
                print(json.dumps({'completed_blocks': completed,
                                  'complete_triplets': {r: v['complete_triplets'] for r, v in report['repeats'].items()}}), flush=True)
    return summarize(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    if args.run:
        print(json.dumps(run(manifest)), flush=True)
    else:
        print(json.dumps({'status': 'frozen', 'tasks': len(manifest['tasks']), 'repeats': manifest['repeats']}))


if __name__ == '__main__':
    main()
