#!/usr/bin/env python3
"""Matched-budget evidence acquisition on 80 previously unused development claims."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
from pathlib import Path
import random
import socket
import threading
import time

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics
import run_fire_serper_reproduction as serper

ROOT = pilot.PROJECT / 'artifacts/fire-evidence-targeting-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'
ARMS = ('initial_only', 'generic_search', 'targeted_search')
PLANNERS = ARMS[1:]
SEED = 2026101503
QUERY_TEMPLATE = '''You are given a factual STATEMENT and initial search results.
Propose ONE new Google search query that would provide evidence useful for deciding whether the statement is true or false. Do not give the verdict.
{guidance}
Return only a JSON object: {{"search_query": "your query"}}.

INITIAL SEARCH RESULTS:
{knowledge}

STATEMENT:
{claim}'''
GUIDANCE = {
    'generic_search': 'Seek relevant information not already present in these results.',
    'targeted_search': (
        'Locate the most consequential unresolved distinction: the exact entity identity, '
        'the claimed relation or responsibility, or a time/scope qualifier. Choose the '
        'distinction that these results leave uncertain. Form a neutral query that can '
        'separate the competing interpretations, rather than repeating the whole claim '
        'or assuming its truth. Prefer a query likely to return a primary or official '
        'source. Treat unrelated namesakes and general background as insufficient for '
        'establishing that specific relation.')}
CODE = ('scripts/run_fire_evidence_targeting.py', 'scripts/fire_egab_adapter.py',
        'scripts/run_fire_pilot.py', 'scripts/run_fire_remaining_controls.py',
        'scripts/run_fire_serper_reproduction.py')


def read(path):
    return json.loads(path.read_text())


def prepare(core):
    previous = read(SOURCE / 'manifest.json')
    data = pilot.UPSTREAM / 'datasets/factcheckbench/data.jsonl'
    assert pilot.sha(data) == previous['dataset_sha256']
    rows = [json.loads(line) for line in data.read_text().splitlines() if line.strip()]
    excluded = set(previous['excluded_v1_indices']) | {t['row_index'] for t in previous['tasks']}
    assert len(excluded) == 160
    pool = [i for i in range(len(rows)) if i not in excluded]
    selected = sorted(random.Random(SEED).sample(pool, 80))
    tasks = [{'id': f'factcheckbench-{i:04d}', 'row_index': i, 'dataset': 'factcheckbench',
              'claim': rows[i]['claim'], 'label': str(rows[i]['label']).lower()} for i in selected]
    manifest = {
        'version': 'fire-evidence-targeting-v1', 'tasks': tasks, 'arms': ARMS,
        'seed': SEED, 'excluded_indices': sorted(excluded), 'dataset_rows': len(rows),
        'dataset_sha256': pilot.sha(data), 'previous_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'),
        'selection': 'Uniform 80 of rows outside v1/v2; no filtering by label or prior result',
        'model': 'deepseek', 'base_url': pilot.BASE, 'temperature': .5, 'max_tokens': 2048,
        'expected_episodes': 240, 'planned_model_calls': 400, 'planned_searches': 240,
        'initial_query': 'Literal claim text, shared once by all three arms',
        'search_budget': {'initial_only': 1, 'generic_search': 2, 'targeted_search': 2},
        'query_template': QUERY_TEMPLATE, 'query_guidance': GUIDANCE,
        'final_template': core._MUST_HAVE_FINAL_ANSWER_FORMAT,
        'evidence_rendering': 'Top-three organic results only, verbatim title/URL/snippet and attributes; same rendering in all arms',
        'primary': 'targeted_search vs generic_search under the same two-search budget',
        'secondary': 'Each two-search arm vs shared initial_only verdict; budget effect is confounded with extra evidence',
        'screen': 'All 240 valid; targeted correct count >= generic + 4, MacroF1 no lower, total arm tokens <= 1.5x generic; any promotion requires later independent validation',
        'ordering': 'Two concurrent claim blocks; rotate planner order and verdict order by task index',
        'failures': 'One generation per query and verdict; no output rerolls or invented fallback query; exhausted service failures stop queue',
        'code_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in CODE},
        'limitations': [
            'Fresh development subset, not a reserved publication test set',
            'Fixed two-search harness, not author FIRE adaptive stopping or full-paper reproduction',
            'Only retrieval objective is changed; no persistent prior/state protocol',
            'Search snippets and URLs are provenance records, not independently verified facts',
            'One stochastic run per arm and live search index; no seed variance estimate']}
    manifest = json.loads(json.dumps(manifest))
    path = ROOT / 'manifest.json'
    if path.exists():
        assert read(path) == manifest, 'Frozen evidence-targeting protocol changed'
    else:
        pilot.write(path, manifest)
    return manifest


def model_call(folder, prompt, core, proxy):
    model = EvidenceModel(folder, 'fire', '', [], [], proxy, core.utils.extract_json_from_output)
    try:
        content, _ = model.generate(prompt)
        payload = core.utils.extract_json_from_output(content)
    finally:
        model.client.close()
    response = read(folder / 'calls/001/response.json')
    usage = response.get('usage') or {}
    return payload, {'input_tokens': usage.get('prompt_tokens', 0),
                     'output_tokens': usage.get('completion_tokens', 0), 'model_calls': 1}


def search(folder, query, proxy):
    transport = serper.RecordedTransport(folder, proxy)
    try:
        response = transport.post('https://google.serper.dev/search', headers={
            'X-API-KEY': os.environ['SERPER_API_KEY'], 'Content-Type': 'application/json'},
            params={'q': query, 'gl': 'us', 'hl': 'en', 'num': 3})
        raw = response.json()
    finally:
        transport.session.close()
    sources = []
    for rank, result in enumerate(raw.get('organic', [])[:3], 1):
        sources.append({'rank': rank, 'title': result.get('title', ''),
            'url': result.get('link', ''), 'snippet': result.get('snippet', ''),
            'attributes': result.get('attributes', {})})
    parsed = {'query': query, 'sources': sources}
    path = folder / 'sources.json'
    if path.exists():
        assert read(path) == parsed
    else:
        pilot.write(path, parsed)
    return parsed


def render(materials):
    lines = []
    for index, material in enumerate(materials, 1):
        lines.append(f"SEARCH {index}: {material['query']}")
        for source in material['sources']:
            lines.extend([f"SOURCE S{index}.{source['rank']}", f"Title: {source['title']}",
                f"URL: {source['url']}", f"Snippet: {source['snippet']}"])
            for k, v in source['attributes'].items():
                lines.append(f'{k}: {v}')
        if not material['sources']:
            lines.append('No good Google Search result was found')
    return '\n'.join(lines)


def run_block(index, task, core, proxy):
    folder = ROOT / 'runs' / task['id']
    complete = folder / 'block.json'
    if complete.exists():
        saved = read(complete)
        if not any(r['status'] == 'infrastructure_failure' for r in saved):
            return saved
    started = time.monotonic()
    common = {k: task[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index')}
    rows = {a: {**common, 'arm': a, 'status': 'infrastructure_failure',
        'prediction': None, 'correct': None, 'input_tokens': 0, 'output_tokens': 0,
        'model_calls': 0, 'search_requests': 0} for a in ARMS}
    try:
        initial = search(folder / 'initial', task['claim'], proxy)
        materials = {'initial_only': [initial]}
        rows['initial_only']['search_requests'] = 1
        for arm in PLANNERS[index % 2:] + PLANNERS[:index % 2]:
            prompt = QUERY_TEMPLATE.format(guidance=GUIDANCE[arm], knowledge=render([initial]), claim=task['claim'])
            payload, usage = model_call(folder / arm / 'planner', prompt, core, proxy)
            rows[arm].update(usage)
            rows[arm]['search_requests'] = 1
            query = payload.get('search_query') if isinstance(payload, dict) else None
            if not isinstance(query, str) or not query.strip() or (isinstance(payload, dict) and payload.get('final_answer')):
                rows[arm]['status'] = 'model_output_failure'
                continue
            query = query.strip()
            rows[arm]['query'] = query
            extra = search(folder / arm / 'search', query, proxy)
            rows[arm]['search_requests'] = 2
            materials[arm] = [initial, extra]
        for arm in ARMS[index % 3:] + ARMS[:index % 3]:
            if arm not in materials:
                continue
            knowledge = render(materials[arm])
            prompt = core._MUST_HAVE_FINAL_ANSWER_FORMAT.replace(core._STATEMENT_PLACEHOLDER, task['claim'])
            prompt = core.utils.strip_string(prompt.replace(core._KNOWLEDGE_PLACEHOLDER, knowledge))
            pilot.write(folder / arm / 'material.json', {'searches': materials[arm], 'knowledge': knowledge,
                        'final_prompt': prompt})
            payload, usage = model_call(folder / arm / 'verdict', prompt, core, proxy)
            for key in ('input_tokens', 'output_tokens', 'model_calls'):
                rows[arm][key] += usage[key]
            if isinstance(payload, dict) and payload.get('final_answer') in ('True', 'False') and not payload.get('search_query'):
                prediction = payload['final_answer'].lower()
                rows[arm].update(status='completed', prediction=prediction,
                                 correct=prediction == task['label'], parsed=payload)
            else:
                rows[arm]['status'] = 'model_output_failure'
    except (Exception, ProviderUnavailable, serper.SearchUnavailable) as exc:
        for row in rows.values():
            if row['status'] == 'infrastructure_failure':
                row['error_type'] = type(exc).__name__
    for arm, row in rows.items():
        row['seconds_in_block'] = time.monotonic() - started
        # Account for any recorded calls completed before an infrastructure failure.
        responses = [read(f) for f in (folder / arm).glob('*/calls/*/response.json')]
        row['model_calls'] = len(responses)
        row['input_tokens'] = sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in responses)
        row['output_tokens'] = sum((r.get('usage') or {}).get('completion_tokens', 0) for r in responses)
        pilot.write(folder / arm / 'result.json', row)
    output = list(rows.values())
    pilot.write(complete, output)
    return output


def summarize(manifest, results):
    metrics = {a: statistics.metrics(list(results[a].values())) for a in ARMS}
    pairs = {}
    for control, candidate in (('generic_search', 'targeted_search'),
                               ('initial_only', 'generic_search'), ('initial_only', 'targeted_search')):
        ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in results[a] for a in (control, candidate))]
        helped = sum(results[candidate][i]['correct'] is True and results[control][i]['correct'] is not True for i in ids)
        harmed = sum(results[candidate][i]['correct'] is not True and results[control][i]['correct'] is True for i in ids)
        n = helped + harmed
        pairs[f'{candidate}_vs_{control}'] = {'attempted_pairs': len(ids),
            'candidate_only_correct': helped, 'control_only_correct': harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed)+1)) / 2**n) if n else 1.}
    all_valid = all(m['completed'] == 80 for m in metrics.values())
    all_attempted = all(m['attempted'] == 80 for m in metrics.values())
    tokens = {a: m['input_tokens'] + m['output_tokens'] for a, m in metrics.items()}
    ratio = tokens['targeted_search'] / tokens['generic_search'] if tokens['generic_search'] else None
    correct = {a: sum(r['correct'] is True for r in results[a].values()) for a in ARMS}
    screen = None
    if all_attempted:
        screen = all_valid and correct['targeted_search'] >= correct['generic_search'] + 4 and (
            metrics['targeted_search']['macro_f1'] >= metrics['generic_search']['macro_f1'] and ratio <= 1.5)
    summary = {'all_attempted': all_attempted, 'all_valid': all_valid, 'arms': metrics,
        'correct_all_80': correct, 'all_80_accuracy': {a: c / 80 for a, c in correct.items()},
        'paired': pairs, 'targeted_token_ratio': ratio, 'screen_passed': screen,
        'completed_episodes': sum(m['completed'] for m in metrics.values()),
        'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', summary)
    return summary


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', HF_HOME=str(pilot.ROOT / 'hf-cache'))
    core = pilot.load_core()
    manifest = prepare(core)
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18488')
    results = {a: {} for a in ARMS}
    stopped = threading.Event()

    def block(index, task):
        if stopped.is_set():
            return []
        rows = run_block(index, task, core, proxy)
        if any(r['status'] == 'infrastructure_failure' for r in rows):
            stopped.set()
        return rows

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(block, i, t) for i, t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result():
                results[row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'host': socket.gethostname(), 'completed': report['completed_episodes'],
                        'expected': 240, 'failures': sum(m['failures'] for m in report['arms'].values())}
            pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, results)
    for name, digest in manifest['code_hashes'].items():
        assert pilot.sha(pilot.PROJECT / name) == digest
    return 0 if report['all_valid'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
