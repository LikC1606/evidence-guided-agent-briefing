"""Frozen development screen: author FIRE vs retrieved ReasoningBank-style memory."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import socket
import sys
import time
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fire_egab_adapter as adapter
import run_fire_egab_development as development
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics
import run_fire_serper_reproduction as serper
from scripts import reasoningbank_prior as memory

ROOT = pilot.PROJECT / 'artifacts/fire-reasoningbank-screen-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-egab-development-20261014'
ARMS = ('fire', 'experience')
FILES = ('scripts/run_fire_reasoningbank_screen.py', 'scripts/reasoningbank_prior.py',
         'scripts/_vendor_reasoningbank.py', 'scripts/fire_egab_adapter.py',
         'scripts/run_fire_egab_development.py', 'scripts/run_fire_pilot.py',
         'scripts/run_fire_serper_reproduction.py')


def prepare():
    saved = ROOT / 'manifest.json'
    if saved.exists():
        manifest = memory.read(saved)
        for name, digest in manifest['implementation_hashes'].items():
            if pilot.sha(pilot.PROJECT / name) != digest:
                raise ValueError('frozen screen implementation changed: ' + name)
        for source in manifest['exclusion_manifests']:
            if pilot.sha(pilot.PROJECT / source['path']) != source['sha256']:
                raise ValueError('historical manifest changed')
        if pilot.sha(SOURCE / 'manifest.json') != manifest['development_manifest_sha256']:
            raise ValueError('development source manifest changed')
        if pilot.sha(pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl') != manifest['dataset_sha256']:
            raise ValueError('source dataset changed')
        return manifest
    used_ids, used_claims, exclusions = set(), set(), []
    normalize = lambda text: ' '.join(text.casefold().split())

    def visit(value):
        if isinstance(value, dict):
            if isinstance(value.get('id'), str) and value['id'].startswith('factcheckbench-'):
                used_ids.add(value['id'])
                if isinstance(value.get('claim'), str):
                    used_claims.add(normalize(value['claim']))
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    for path in sorted((pilot.PROJECT / 'artifacts').glob('fire-*/manifest.json')):
        if path != saved:
            visit(memory.read(path))
            exclusions.append({'path': str(path.relative_to(pilot.PROJECT)), 'sha256': pilot.sha(path)})
    data = pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'
    rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    pool = [i for i, row in enumerate(rows) if f'factcheckbench-{i:04d}' not in used_ids
            and normalize(row['claim']) not in used_claims]
    rng = random.Random(2026101507)
    selected = sorted(rng.sample(pool, 32))
    source = memory.read(SOURCE / 'manifest.json')
    source_ids = sorted(rng.sample([t['id'] for t in source['tasks']], 32))
    tasks = [{'id': f'factcheckbench-{i:04d}', 'dataset': 'factcheckbench', 'row_index': i,
              'claim': rows[i]['claim'], 'label': str(rows[i]['label']).lower()} for i in selected]
    manifest = {
        'version': 'egab.reasoningbank_screen.v1', 'created_at': time.time(), 'seed': 2026101507,
        'tasks': tasks, 'source_task_ids': source_ids, 'source_runs': str(SOURCE.relative_to(pilot.PROJECT)),
        'development_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'),
        'exclusion_manifests': exclusions, 'excluded_task_ids': sorted(used_ids),
        'available_new_development_tasks': len(pool),
        'reserved_indices': [i for i in pool if i not in selected],
        'selection': '32 uniform new development tasks and 32 uniform old baseline traces; no outcome filtering',
        'dataset_sha256': pilot.sha(data), 'model': 'deepseek', 'base_url': pilot.BASE,
        'upstream_fire_commit': source['upstream_commit'], 'reasoningbank': memory.UPSTREAM,
        'source_hashes': source['source_hashes'],
        'implementation_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in FILES},
        'parameters': source['parameters'], 'arms': list(ARMS),
        'retrieval': 'One nearest old query by normalized cached FIRE all-MiniLM-L6-v2 embedding; all its memory items',
        'extraction': {'temperature': 1.0, 'max_tokens': 2048, 'feedback': 'development-only gold correctness',
                       'retry_model_output': False, 'minimum_valid_candidates': 24},
        'memory_policy': 'Unreviewed model hypotheses, optional advisory; observed task evidence overrides them',
        'screen': {'minimum_net_corrections': 2, 'requires_positive_macro_f1_gain': True,
                   'maximum_token_ratio': 1.5, 'requires_all_32_pairs': True},
        'limitations': ['Exploratory development screen, not a paper holdout or significance claim',
                       'Component adaptation, not full ReasoningBank reproduction; different embeddings and feedback',
                       'Memory causes and transfer remain unverified; no EGAB cards or causal attribution',
                       'Live search results can differ across arms; same limits and rotating order control budget/time',
                       'Absence from historical manifests does not prove absence from all historical access'],
    }
    pilot.write(saved, manifest)
    return manifest


def extract(task_id, manifest, proxy):
    folder = ROOT / 'extractions' / task_id
    result_path = folder / 'result.json'
    if result_path.exists():
        return memory.read(result_path)
    prepared_path = folder / 'prepared.json'
    if not prepared_path.exists():
        pilot.write(prepared_path, memory.prepare(SOURCE / 'runs/fire' / task_id,
                    SOURCE / 'manifest.json', ROOT / 'manifest.json'))
    prepared = memory.read(prepared_path)
    if prepared['status'] != 'ready':
        result = {'id': task_id, 'status': 'source_unavailable', 'reason': prepared['reason']}
    else:
        model = pilot.RecordedModel(folder, 'deepseek', proxy)
        request = {'model': 'deepseek', 'messages': prepared['messages'], **{
            k: manifest['extraction'][k] for k in ('temperature', 'max_tokens')}}
        pilot.write(folder / 'request.json', request)
        try:
            response_path = folder / 'response.json'
            if response_path.exists():
                response = memory.read(response_path)
            else:
                response = model.client.chat.completions.create(**request).model_dump(mode='json')
                pilot.write(response_path, response)
            text = response['choices'][0]['message']['content']
            (folder / 'response.md').write_text(text or '', encoding='utf-8')
            candidate = memory.collect(prepared, text or '')
            pilot.write(folder / 'candidates.json', candidate)
            result = {'id': task_id, 'status': 'candidate', 'items': len(candidate['memory_items']),
                      'source_outcome': prepared['outcome'], 'usage': response.get('usage') or {}}
        except Exception as exc:
            result = {'id': task_id, 'status': 'extraction_failure', 'error_type': type(exc).__name__,
                      'http_status': getattr(exc, 'status_code', None)}
        finally:
            model.client.close()
    pilot.write(result_path, result)
    print(json.dumps({'extraction': task_id, 'status': result['status']}), flush=True)
    return result


class ExperienceModel(adapter.EvidenceModel):
    def __init__(self, folder, arm, brief, cards, history, proxy, parse):
        super().__init__(folder, 'fire', '', [], history, proxy, parse)
        self.experience = brief

    def render_prompt(self, prompt):
        if not self.experience:
            return prompt
        return prompt + ('\n\nRETRIEVED DEVELOPMENT EXPERIENCE (optional advisory):\n'
                         'The following is a model-extracted hypothesis, not current-task evidence or a truth verdict. '
                         'Use only when relevant; current observations override this advice. '
                         'All original searches and answers remain legal.\n' + self.experience)


def run_episode(task, arm, core, brief, proxy):
    # Reuse the saved original full-loop runner in a separate namespace.
    # The original driver, adapter, and their frozen ROOT remain untouched.
    namespace = dict(development.run_one.__globals__, ROOT=ROOT,
                     adapter=types.SimpleNamespace(EvidenceModel=ExperienceModel,
                                                   ProviderUnavailable=adapter.ProviderUnavailable))
    runner = types.FunctionType(development.run_one.__code__, namespace)
    return runner(task, arm, core, {'cards': []}, brief, proxy)


def summarize(manifest):
    results = {a: {} for a in ARMS}
    for arm in ARMS:
        for task in manifest['tasks']:
            path = ROOT / 'runs' / arm / task['id'] / 'result.json'
            if path.exists():
                results[arm][task['id']] = memory.read(path)
    ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in results[a]
           and results[a][t['id']]['status'] == 'completed' for a in ARMS)]
    metrics = {a: statistics.metrics([results[a][i] for i in ids]) for a in ARMS}
    helped = sum(results['experience'][i]['correct'] and not results['fire'][i]['correct'] for i in ids)
    harmed = sum(results['fire'][i]['correct'] and not results['experience'][i]['correct'] for i in ids)
    n = helped + harmed
    ratio = lambda a, b: a / b if b else None
    tokens = {a: metrics[a]['input_tokens'] + metrics[a]['output_tokens'] for a in ARMS}
    delta = metrics['experience']['macro_f1'] - metrics['fire']['macro_f1'] if ids else None
    token_ratio = ratio(tokens['experience'], tokens['fire'])
    complete = len(ids) == len(manifest['tasks'])
    passed = complete and helped - harmed >= 2 and delta > 0 and token_ratio <= 1.5
    report = {'captured_at': time.time(), 'expected_pairs': len(manifest['tasks']), 'completed_pairs': len(ids),
              'recorded_episodes': {a: len(results[a]) for a in ARMS}, 'paired_metrics': metrics,
              'corrected': helped, 'harmed': harmed, 'macro_f1_difference': delta, 'token_ratio': token_ratio,
              'mcnemar_exact_two_sided_p': min(1.0, 2 * sum(math.comb(n, i) for i in range(min(helped, harmed)+1)) / 2**n),
              'screen': 'pass' if passed else ('stop' if complete else 'incomplete'),
              'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', report)
    return report


def run(manifest):
    if socket.gethostname().split('.')[0] != 'nv-h100-022' or not os.getenv('SLURM_JOB_ID'):
        raise RuntimeError('experiments require a Slurm CPU allocation on nv-h100-022')
    proxy = os.environ['FIRE_PROXY']
    for name, digest in manifest['source_hashes'].items():
        if pilot.sha(pilot.UPSTREAM / name) != digest:
            raise ValueError('frozen FIRE source changed')
    with ThreadPoolExecutor(max_workers=2) as pool:
        extracted = list(pool.map(lambda task_id: extract(task_id, manifest, proxy), manifest['source_task_ids']))
    pilot.write(ROOT / 'extraction-summary.json', {'expected': len(extracted),
                'valid': sum(r['status'] == 'candidate' for r in extracted), 'results': extracted})
    if sum(r['status'] == 'candidate' for r in extracted) < manifest['extraction']['minimum_valid_candidates']:
        raise RuntimeError('too few valid extraction candidates; evaluation not started')
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', CUDA_VISIBLE_DEVICES='')
    core = pilot.load_core()
    for key, value in manifest['parameters'].items():
        if hasattr(core.fire_config, key) and getattr(core.fire_config, key) != value:
            raise ValueError('FIRE configuration changed: ' + key)
    sys.modules['eval.fire.query_serper'].requests = development.ScopedRequests()
    source_tasks = {t['id']: t for t in memory.read(SOURCE / 'manifest.json')['tasks']}
    source_ids = manifest['source_task_ids']
    vectors = core.sbert_model.encode([source_tasks[i]['claim'] for i in source_ids], normalize_embeddings=True)
    queries = core.sbert_model.encode([t['claim'] for t in manifest['tasks']], normalize_embeddings=True)
    retrieval = {}
    for task, query in zip(manifest['tasks'], queries):
        scores = vectors @ query
        index = int(scores.argmax())
        source_id = source_ids[index]
        candidate_path = ROOT / 'extractions' / source_id / 'candidates.json'
        brief = memory.read(candidate_path)['prose'] if candidate_path.exists() else ''
        retrieval[task['id']] = {'source_task_id': source_id, 'similarity': float(scores[index]),
                                 'candidate_available': bool(brief), 'brief': brief,
                                 'candidate_sha256': pilot.sha(candidate_path) if candidate_path.exists() else None}
    pilot.write(ROOT / 'retrieval.json', retrieval)
    for position, task in enumerate(manifest['tasks']):
        order = ARMS if position % 2 == 0 else tuple(reversed(ARMS))
        for arm in order:
            row = run_episode(task, arm, core, retrieval[task['id']]['brief'] if arm == 'experience' else '', proxy)
            report = summarize(manifest)
            print(json.dumps({'id': row['id'], 'arm': arm, 'status': row['status'],
                              'completed_pairs': report['completed_pairs']}), flush=True)
            if row['status'] != 'completed':
                raise RuntimeError('episode failed; stop without filtering or replacing tasks')
    return summarize(manifest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    if args.run:
        report = run(manifest)
        print(json.dumps(report), flush=True)
    else:
        print(json.dumps({'status': 'frozen', 'sources': len(manifest['source_task_ids']),
                          'new_development_tasks': len(manifest['tasks']),
                          'available_pool': manifest['available_new_development_tasks']}))


if __name__ == '__main__':
    main()
