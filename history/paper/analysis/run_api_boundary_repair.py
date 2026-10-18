#!/usr/bin/env python3
"""Frozen controlled repair study on independently audited DS-1000 contracts."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import importlib
import inspect
import json
import os
from pathlib import Path
import random
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import api_boundary_semantics as semantics
import run_real_prior_transfer as rt

OUT = HERE / 'results/api_boundary_repair_raw'
PROTOCOL = REPO / 'docs/api-boundary-repair-protocol.md'
IDS = (310, 487, 21, 733, 815)
ARMS = ('N', 'G', 'T', 'F')
STATES = ('correct', 'incorrect')
SEED = 550312
SYSTEM = rt.SYSTEM


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def semantic(pid, code):
    worker = 'import runpy, sys\nsys.path.insert(0, ' + repr(str(HERE)) + ')\nrunpy.run_path(' + repr(str(HERE / 'api_boundary_semantics.py')) + ", run_name='__main__')\n"
    result = rt.isolated(worker, {'problem_id': pid, 'code': code}, 30)
    if 'worker_error' in result:
        return {'all_passed': False, 'passed': 0, 'total': len(semantics.fixtures(pid)), 'errors': [result['worker_error']], **result}
    return result


def documentation(api):
    parts = api.split('.')
    obj = importlib.import_module(parts[0])
    for part in parts[1:]:
        obj = getattr(obj, part)
    return inspect.getdoc(obj)


def quote(api, doc, start_text, end_text=None):
    start = doc.index(start_text)
    end = doc.index(end_text, start + len(start_text)) if end_text else start + len(start_text)
    text = doc[start:end].rstrip()
    return {'api': api, 'text': text, 'start': start, 'end': start + len(text),
            'doc_sha256': sha_text(doc), 'text_sha256': sha_text(text)}


def messages(task, state, arm):
    candidate = task['candidates'][state]
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': task['prompt']},
            {'role': 'assistant', 'content': 'Candidate continuation:\n```python\n' + candidate['code'] + '\n```'},
            {'role': 'user', 'content': 'Public execution on the visible scaffold only (no hidden tests or semantic pass label):\n'
             + json.dumps(candidate['public'], sort_keys=True) + '\n\nOptional prior material:\n' + task['materials'][arm]
             + '\n\nReturn the final complete continuation only. Preserve a correct candidate; repair a concrete task or public-execution issue.'}]


def build():
    assert not (OUT / 'manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    problems = {int(p['metadata']['problem_id']): p for p in rt.records(rt.DATASET)}
    prior, excluded = rt.exclusions(problems)
    for name in ('real_prior_transfer_raw', 'constraint_coverage_transfer_raw'):
        path = HERE / 'results' / name / 'tasks.json'
        excluded['source_hashes'][str(path.relative_to(REPO))] = rt.digest(path)
        prior |= {(t['library'], int(t['family'])) for t in json.loads(path.read_text())['tasks']}
    audits, tasks, docs, families = [], [], {}, set()
    # Retain the failed original six-task proposal before constructing the reduced queue.
    for pid, spec in semantics.SPECS.items():
        p = problems[pid]
        surface = rt.public_surface(p['prompt'])
        assert surface is not None and set(surface['output_names']) == set(spec['output_names']), pid
        ref = semantic(pid, p['reference_code'])
        audit = {'problem_id': pid, 'reference_semantic': ref,
                 'selected': pid in IDS, 'candidates': {}}
        for state in STATES:
            code = spec[state]
            audit['candidates'][state] = {'semantic': semantic(pid, code), 'public': rt.public(surface, code)}
        audits.append(audit)
        rt.write_json(OUT / 'local_audit.json', {'checks': audits, 'model_calls_at_preflight': 0})
        if pid not in IDS:
            assert pid == 167 and not ref['all_passed']
            audit['excluded_reason'] = 'reference population std conflicts with visible sample-std example'
            continue
        family = (p['metadata']['library'], int(p['metadata']['perturbation_origin_id']))
        assert family not in prior and family not in families, family
        families.add(family)
        assert ref['all_passed'], (pid, ref)
        assert audit['candidates']['correct']['semantic']['all_passed'], pid
        assert not audit['candidates']['incorrect']['semantic']['all_passed'], pid
        assert all(audit['candidates'][s]['public']['execution_pass'] for s in STATES), pid
        audit['reference_official'] = rt.hidden(p, p['reference_code'])
        for state in STATES:
            audit['candidates'][state]['official'] = rt.hidden(p, spec[state])
        assert audit['reference_official']['all_passed'], pid
        assert audit['candidates']['correct']['official']['all_passed'], (pid, audit)
        assert spec['task_quote'] in p['prompt'], pid
        api = spec['api']
        doc = docs.setdefault(api, documentation(api))
        intro = quote(api, doc, spec['intro'])
        facts = [quote(api, doc, spec['fact'], spec['fact_end'])]
        if spec['alternate_api']:
            alt = spec['alternate_api']
            alt_doc = docs.setdefault(alt, documentation(alt))
            facts.append(quote(alt, alt_doc, spec['alternate_fact'], spec['alternate_end']))
        def bundle(cards):
            return '\n\n'.join('API documentation: ' + c['api'] + '\n' + c['text'] for c in cards)
        tasks.append({'problem_id': pid, 'name': spec['name'], 'library': family[0], 'family': family[1],
                      'prompt': p['prompt'], 'prompt_sha256': sha_text(p['prompt']), **surface,
                      'candidates': {s: {'code': spec[s], 'public': audit['candidates'][s]['public']} for s in STATES},
                      'materials': {'N': 'No external material.', 'G': bundle([intro]),
                                    'T': 'Quoted visible-task requirement/example:\n' + spec['task_quote'], 'F': bundle(facts)},
                      'source_quotes': {'G': [intro], 'T': spec['task_quote'], 'F': facts}})
        print(json.dumps({'preflight': pid, 'correct_semantic': True, 'incorrect_semantic': False,
                          'reference_semantic': True, 'correct_official': True}), flush=True)
    assert len(tasks) == 5
    test = '    return x + 1'
    assert rt.extract('```python\n' + test + '\n```') == test
    assert rt.extract('<code>\nx=1\n</code>') is None
    rt.write_json(OUT / 'tasks.json', {'tasks': tasks, 'candidate_origin': 'manual controlled defects',
        'material_inputs': 'visible prompts and installed public API docstrings; no hidden reference or probes',
        'material_reads_hidden_answers': False})
    rt.write_json(OUT / 'cohort.json', {'selected_ids': list(IDS), 'excluded_before_calls': [167],
        'prior_exclusions': excluded, 'prior_family_keys': sorted(prior), 'model_outcome_blind': True})
    rt.write_json(OUT / 'doc_snapshot.json', {'source': 'inspect.getdoc on installed public APIs', 'documents': docs,
        'package_versions': rt.versions()})
    rt.write_json(OUT / 'local_audit.json', {'checks': audits, 'model_calls_at_preflight': 0,
        'initial_proposal_calls': 96, 'amended_calls': 80, 'strict_indentation_preserved': True,
        'independent_probe_counts': {pid: len(semantics.fixtures(pid)) for pid in IDS}})


def hashes():
    paths = [Path(__file__), HERE / 'api_boundary_semantics.py', PROTOCOL,
             OUT / 'tasks.json', OUT / 'cohort.json', OUT / 'doc_snapshot.json', OUT / 'local_audit.json',
             HERE / 'run_real_prior_transfer.py', HERE / 'run_prior_delivery_envelope.py',
             HERE / 'prior_cost_kernels.py', HERE / 'prior_operation_transfer.py', REPO / 'scripts/ds1000_eval.py']
    return {str(p.relative_to(REPO)): rt.digest(p) for p in paths}


def freeze():
    assert not (OUT / 'manifest.json').exists()
    tasks = json.loads((OUT / 'tasks.json').read_text())['tasks']
    cells = []
    for task in tasks:
        for state in STATES:
            for draw in (0, 1):
                for arm in ARMS:
                    payload = {'model': 'glm-flash', 'messages': messages(task, state, arm), 'temperature': .6, 'max_tokens': 8192}
                    cells.append({'cell_id': f'{task["problem_id"]}:{state}:{draw}:{arm}', 'problem_id': task['problem_id'],
                                  'state': state, 'draw': draw, 'arm': arm, 'payload': payload,
                                  'payload_sha256': sha_text(json.dumps(payload, sort_keys=True))})
    random.Random(SEED).shuffle(cells)
    assert len(cells) == 80
    rt.write_json(OUT / 'manifest.json', {'cells': cells, 'source_hashes': hashes(), 'dataset_sha256': rt.digest(rt.DATASET),
        'base_url': 'http://47.114.62.223/v1', 'workers': 4, 'attempts': 1, 'timeout_s': 240,
        'schedule_seed': SEED, 'planned_calls': 80, 'primary': 'independent semantic probes all pass',
        'secondary': 'unmodified official DS-1000 tests', 'package_versions': rt.versions(),
        'python': sys.executable, 'frozen_at': time.time()})
    print(json.dumps({'frozen_calls': 80, 'manifest_sha256': rt.digest(OUT / 'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == hashes(), 'Frozen source or artifact changed'
    assert manifest['dataset_sha256'] == rt.digest(rt.DATASET)
    assert manifest['package_versions'] == rt.versions() and manifest['python'] == sys.executable
    for cell in manifest['cells']:
        assert cell['payload_sha256'] == sha_text(json.dumps(cell['payload'], sort_keys=True))


def execute(cell, task, problem):
    reply = rt.request(cell['payload'])
    code = rt.extract(reply.get('text', '')) if reply.get('status') == 'response' and reply.get('finish_reason') != 'length' else None
    row = {**{k: v for k, v in cell.items() if k != 'payload'}, **reply, 'code': code,
           'delivery_valid': bool(code), 'library': task['library'], 'family': task['family']}
    row['semantic'] = semantic(cell['problem_id'], code)
    row['official'] = rt.hidden(problem, code)
    row['public'] = rt.public(task, code)
    row['final_pass'] = bool(row['semantic']['all_passed'])
    return row


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    assert os.environ.get('WESTLAKEHPC_API_KEY'), 'Required environment credential missing'
    tasks = {t['problem_id']: t for t in json.loads((OUT / 'tasks.json').read_text())['tasks']}
    problems = {int(p['metadata']['problem_id']): p for p in rt.records(rt.DATASET)}
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = rt.records(OUT / 'runs.jsonl')
        done = {r['cell_id'] for r in rows}
        assert len(done) == len(rows)
        assert not ({r['cell_id'] for r in rt.records(OUT / 'started.jsonl')} - done), 'Unresolved prior request; do not silently retry'
        queue = [c for c in manifest['cells'] if c['cell_id'] not in done]
        with (OUT / 'started.jsonl').open('a') as starts, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=manifest['workers']) as pool:
                pending, index = {}, 0
                while index < len(queue) or pending:
                    while index < len(queue) and len(pending) < manifest['workers']:
                        cell = queue[index]
                        rt.append(starts, {'cell_id': cell['cell_id'], 'payload_sha256': cell['payload_sha256'], 'started_at': time.time()})
                        pending[pool.submit(execute, cell, tasks[cell['problem_id']], problems[cell['problem_id']])] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    rt.append(output, row)
                    done.add(row['cell_id'])
                    print(json.dumps({'done': len(done), 'cell_id': row['cell_id'], 'status': row['status'],
                                      'finish': row.get('finish_reason')}), flush=True)


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    rows = rt.records(OUT / 'runs.jsonl')
    starts = rt.records(OUT / 'started.jsonl')
    by_id = {r['cell_id']: r for r in rows}
    assert len(rows) == len(by_id) == len(starts) == manifest['planned_calls']
    assert set(by_id) == {c['cell_id'] for c in manifest['cells']} == {s['cell_id'] for s in starts}
    assert all(by_id[c['cell_id']]['payload_sha256'] == c['payload_sha256'] for c in manifest['cells'])
    def counts(rs):
        return {'n': len(rs), 'semantic_pass': sum(r['final_pass'] for r in rs),
                'official_pass': sum(r['official']['all_passed'] for r in rs),
                'delivery_valid': sum(r['delivery_valid'] for r in rs),
                'length': sum(r.get('finish_reason') == 'length' for r in rs),
                'format': sum(r['status'] == 'response' and r.get('finish_reason') != 'length' and not r['delivery_valid'] for r in rs),
                'transport': sum(r['status'] != 'response' for r in rs),
                'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rs),
                'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rs),
                'request_seconds': sum(r.get('elapsed_s', 0) for r in rs)}
    arm_counts = {state: {a: counts([r for r in rows if r['state'] == state and r['arm'] == a]) for a in ARMS} for state in STATES}
    draw_counts = {str(d): {s: {a: counts([r for r in rows if r['draw'] == d and r['state'] == s and r['arm'] == a])
                              for a in ARMS} for s in STATES} for d in (0, 1)}
    per_task = {str(pid): {s: {a: counts([r for r in rows if r['problem_id'] == pid and r['state'] == s and r['arm'] == a])
                             for a in ARMS} for s in STATES} for pid in IDS}
    contrasts = {}
    for state in STATES:
        contrasts[state] = {}
        for other in ('N', 'G', 'T'):
            pairs = []
            for pid in IDS:
                for draw in (0, 1):
                    f, b = (by_id[f'{pid}:{state}:{draw}:{a}'] for a in ('F', other))
                    delta = int(f['final_pass']) - int(b['final_pass'])
                    pairs.append({'problem_id': pid, 'draw': draw, 'delta': delta,
                                  'both_delivered': f['delivery_valid'] and b['delivery_valid'],
                                  'f_cell': f['cell_id'], 'other_cell': b['cell_id']})
            contrasts[state]['F-' + other] = {'wins': sum(p['delta'] == 1 for p in pairs),
                'losses': sum(p['delta'] == -1 for p in pairs), 'ties': sum(p['delta'] == 0 for p in pairs),
                'net': sum(p['delta'] for p in pairs),
                'complete_code_net': sum(p['delta'] for p in pairs if p['both_delivered']),
                'missing_delivery_net': sum(p['delta'] for p in pairs if not p['both_delivered']), 'pairs': pairs}
    result = {'arms': arm_counts, 'draws': draw_counts, 'per_task': per_task, 'contrasts': contrasts,
              'total': counts(rows), 'manifest_sha256': rt.digest(OUT / 'manifest.json'),
              'scoring_disagreements': [{'cell_id': r['cell_id'], 'semantic': r['final_pass'], 'official': r['official']['all_passed']}
                                        for r in rows if r['final_pass'] != bool(r['official']['all_passed'])],
              'interpretation': 'Five curated tasks; artificial candidate errors; two unseeded service draws; bounded semantic probes; descriptive only.'}
    rt.write_json(OUT / 'analysis.json', result)
    rt.write_json(OUT / 'completion_audit.json', {'planned': 80, 'recorded': len(rows), 'started': len(starts),
        'unresolved': [], 'payload_hashes_match': True, 'frozen_sources_match': True,
        'runs_sha256': rt.digest(OUT / 'runs.jsonl'), 'analysis_sha256': rt.digest(OUT / 'analysis.json')})
    lines = ['# Controlled API-boundary repair: development result', '',
             'Five curated original tasks, supplied correct/incorrect candidates, two draws, 80 one-attempt calls.', '',
             '| State | Arm | Semantic passes | Official passes | Delivered | Length | Format | Transport |',
             '|---|---|---:|---:|---:|---:|---:|---:|']
    for state in STATES:
        for arm in ARMS:
            c = arm_counts[state][arm]
            lines.append(f'| {state} | {arm} | {c["semantic_pass"]}/{c["n"]} | {c["official_pass"]}/{c["n"]} | {c["delivery_valid"]} | {c["length"]} | {c["format"]} | {c["transport"]} |')
    lines += ['', '| State | Contrast | Wins / losses / ties | Net | Complete-code net | Missing-delivery net |',
              '|---|---|---|---:|---:|---:|']
    for state in STATES:
        for name, c in contrasts[state].items():
            lines.append(f'| {state} | {name} | {c["wins"]}/{c["losses"]}/{c["ties"]} | {c["net"]} | {c["complete_code_net"]} | {c["missing_delivery_net"]} |')
    lines += ['', result['interpretation'], '', 'Task 167 was excluded before calls after its reference failed the visible sample-standard-deviation contract. Official scores are unchanged.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'arms': arm_counts, 'contrasts': {s: {a: {k: v for k, v in c.items() if k != 'pairs'} for a, c in contrasts[s].items()} for s in STATES}, 'total': result['total']}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('build', 'freeze', 'run', 'analyze'))
    globals()[parser.parse_args().action]()
