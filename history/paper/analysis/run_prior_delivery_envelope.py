#!/usr/bin/env python3
"""Frozen, matched plain/JSON follow-up with new scientific target inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import random
import resource
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import prior_operation_transfer as source
from prior_cost_kernels import append, digest, records, write_json
from calibrate_prior_code_delivery import extract

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_delivery_envelope_raw'
PROTOCOL = REPO / 'docs/prior-delivery-envelope-protocol.md'
TASKS = OUT / 'tasks.json'
CALIBRATION = HERE / 'results/prior_code_delivery_calibration_raw/analysis.json'
ENVELOPES = ('plain', 'json')


def child(pair, path):
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (2*1024**3, 2*1024**3))
    payload = json.load(sys.stdin)
    with np.load(path, allow_pickle=False) as stored:
        reference = {k: stored[k] for k in stored.files}
    data = {k: v for k, v in reference.items() if not k.startswith('ref_')}
    for v in data.values():
        v.flags.writeable = False
    with contextlib.redirect_stdout(io.StringIO()):
        run, trace = source.instrument(payload['code'])
        output = run(data)
    valid, correct = source.score(pair, output, reference)
    result = np.asarray(output)
    fresh_bytes = 0 if any(np.shares_memory(result, v) for v in data.values()) else result.nbytes
    avoided = fresh_bytes == 0 if pair == 'column_standardize' else not any(t['operation'] in source.SPECS[pair]['avoided'] for t in trace)
    print(json.dumps({'executed': True, 'delivery_valid': valid, 'task_correct': correct,
                      'trace': trace, 'new_result_storage_bytes': int(fresh_bytes),
                      'avoided_generic_api': avoided}, allow_nan=False))


def evaluate(pair, code, path):
    try:
        p = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), 'child', '--pair', pair, '--fixture', str(path)],
                           input=json.dumps({'code': code}), capture_output=True, text=True, timeout=30,
                           env={'PATH': os.defpath, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}, cwd='/tmp')
        if p.returncode or len(p.stdout.encode()) > 65536:
            return {'executed': False, 'delivery_valid': False, 'task_correct': False,
                    'returncode': p.returncode, 'error': p.stderr[-500:]}
        return json.loads(p.stdout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as e:
        return {'executed': False, 'delivery_valid': False, 'task_correct': False, 'error_type': type(e).__name__}


def build():
    assert not (OUT / 'manifest.json').exists()
    previous = json.loads(source.TASKS.read_text())['tasks']
    store = OUT / 'fixtures'
    store.mkdir(parents=True, exist_ok=True)
    tasks, audit = [], []
    for index, task in enumerate(previous):
        pair = task['pair_id']
        files, scores = {}, {}
        for regime in source.REGIMES:
            files[regime], scores[regime] = [], []
            for size in range(3):
                seed = 290109 + 100*index + size
                path = store / f'{pair}_{regime}_{size}.npz'
                np.savez(path, **source.fixture(pair, seed, regime, size))
                files[regime].append({'path': str(path.relative_to(REPO)), 'sha256': digest(path), 'seed': seed})
                methods = {name: evaluate(pair, code, path) for name, code in [
                    ('source', task['source']), ('general', task['baseline']), ('guarded', source.guarded(task))]}
                assert methods['source']['task_correct'] == (regime == 'applicable'), (pair, regime, methods)
                assert methods['general']['task_correct'] and not methods['general']['avoided_generic_api'], (pair, methods)
                assert methods['guarded']['task_correct'] and methods['guarded']['avoided_generic_api'] == (regime == 'applicable'), (pair, methods)
                scores[regime].append(methods)
        tasks.append({**task, 'files': files, 'cpu_timing_reliable': False})
        audit.append({'pair_id': pair, 'scores': scores})
    write_json(TASKS, {'tasks': tasks, 'new_input_family': False})
    write_json(OUT / 'local_audit.json', {'tasks_sha256': digest(TASKS), 'workloads': audit,
                                         'all_new_target_contracts_passed': True, 'timing_measured': False})
    print(json.dumps({'audited_workloads': len(tasks), 'new_target_fixtures': 36, 'timing_measured': False}))


def hashes():
    paths = [Path(__file__), PROTOCOL, TASKS, OUT / 'local_audit.json', CALIBRATION,
             source.TASKS, HERE / 'prior_operation_transfer.py', HERE / 'prior_cost_kernels.py',
             HERE / 'prior_condition_executor_corrected.py', HERE / 'prior_condition_public.py',
             HERE / 'run_prior_condition_transfer.py', HERE / 'calibrate_prior_code_delivery.py']
    return {str(p.relative_to(REPO)): digest(p) for p in paths}


def freeze():
    assert not (OUT / 'manifest.json').exists()
    calibration = json.loads(CALIBRATION.read_text())
    assert calibration['selected_config_id'] == 'glm_json'
    tasks = json.loads(TASKS.read_text())['tasks']
    cells = []
    for task in tasks:
        for arm in source.ARMS:
            for envelope in ENVELOPES:
                output = 'Return only one JSON object with exactly one key code, whose string value is a complete Python program defining analyze(data).' if envelope == 'json' else 'Reply only with a Python program defining analyze(data), optionally inside one complete Python code fence.'
                messages = [{'role': 'system', 'content': 'Optimize a NumPy kernel while preserving the complete target objective. ' + output + ' Any correct legal algorithm is accepted. You may retain the correct starting program. There is one response, no interactive execution. External source advice is optional.'},
                            {'role': 'user', 'content': task['contract'] + '\n\nInterface: data contains the named NumPy arrays. Allowed imports: numpy, math, statistics, collections, itertools. No files, network, subprocess or introspection. Return the specified array, or equivalent list with the same shape and numeric type. Inputs are read-only. Correctness is required on every input. Use any correct optimization, including a universal route; no method name or specific check is mandatory.\n\nCorrect starting program:\n' + task['baseline'] + '\nExternal material:\n' + task['materials'][arm]}]
                payload = {'model': 'glm-flash', 'messages': messages, 'max_tokens': 8192, 'temperature': .6}
                if envelope == 'json':
                    payload['response_format'] = {'type': 'json_object'}
                cells.append({'cell_id': f'glm-flash:{envelope}:{arm}:{task["pair_id"]}:0', 'pair_id': task['pair_id'],
                              'arm': arm, 'envelope': envelope, 'draw': 0, 'payload': payload,
                              'payload_sha256': hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()})
    random.Random(290110).shuffle(cells)
    write_json(OUT / 'manifest.json', {'source_hashes': hashes(), 'base_url': source.BASE_URL, 'planned_calls': 48,
               'fixture_hashes': {f['path']: f['sha256'] for t in tasks for fs in t['files'].values() for f in fs},
               'selected_config': calibration['selected_config'], 'timeout_s': 240, 'transport_attempts': 1, 'workers': 2,
               'cells': cells, 'schedule_seed': 290110, 'frozen_at': time.time(), 'timing_measured': False})
    print(json.dumps({'frozen_calls': 48, 'manifest_sha256': digest(OUT / 'manifest.json'), 'base_url': source.BASE_URL}))


def request(payload):
    import urllib.request
    import urllib.error
    began = time.monotonic()
    req = urllib.request.Request(source.BASE_URL + '/chat/completions', data=json.dumps(payload).encode(),
                                headers={'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=240) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return {'status': 'oversize_unknown', 'elapsed_s': time.monotonic()-began}
        body = json.loads(raw)
        choice = (body.get('choices') or [{}])[0]
        message = choice.get('message') or {}
        return {'status': 'response', 'body': body, 'text': message.get('content') or '', 'finish_reason': choice.get('finish_reason'),
                'reasoning_chars': len(message.get('reasoning_content') or message.get('reasoning') or ''),
                'usage': body.get('usage') or {}, 'elapsed_s': time.monotonic()-began}
    except urllib.error.HTTPError as e:
        return {'status': 'http_error', 'http_status': e.code, 'error': e.read(1500).decode(errors='replace'), 'elapsed_s': time.monotonic()-began}
    except Exception as e:
        return {'status': 'transport_unknown', 'error_type': type(e).__name__, 'elapsed_s': time.monotonic()-began}


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['source_hashes'] == hashes()
    assert all(digest(REPO / p) == h for p, h in manifest['fixture_hashes'].items())
    tasks = {t['pair_id']: t for t in json.loads(TASKS.read_text())['tasks']}
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = records(OUT / 'runs.jsonl')
        done = {r['cell_id'] for r in previous}
        assert len(done) == len(previous)
        assert not ({r['cell_id'] for r in records(OUT / 'started.jsonl')} - done)
        remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
        def one(cell):
            reply = request(cell['payload'])
            row = {**{k: v for k, v in cell.items() if k != 'payload'}, **reply}
            row['code'] = extract(row.get('text', ''), cell['envelope'])
            row['budget_valid'] = row.get('finish_reason') != 'length'
            row['regime_scores'] = {}
            for regime in source.REGIMES:
                es = []
                if row['status'] == 'response' and row['budget_valid'] and row['code']:
                    es = [evaluate(cell['pair_id'], row['code'], REPO / f['path']) for f in tasks[cell['pair_id']]['files'][regime]]
                correct = len(es) == 3 and all(e['task_correct'] for e in es)
                row['regime_scores'][regime] = {'evaluation': es, 'task_correct': correct,
                     'delivery_valid': len(es) == 3 and all(e['delivery_valid'] for e in es),
                     'correct_and_avoids_generic_api': correct and all(e['avoided_generic_api'] for e in es)}
            row['correct_both'] = all(s['task_correct'] for s in row['regime_scores'].values())
            return row
        with (OUT / 'started.jsonl').open('a') as intents, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending, index = {}, 0
                while index < len(remaining) or pending:
                    while index < len(remaining) and len(pending) < 2:
                        cell = remaining[index]
                        append(intents, {'cell_id': cell['cell_id'], 'started_at': time.time()})
                        pending[pool.submit(one, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    append(output, row)
                    done.add(row['cell_id'])
                    print(json.dumps({'completed': len(done), 'planned': 48, 'cell_id': row['cell_id'],
                                      'status': row['status'], 'correct_both': row['correct_both']}), flush=True)


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    rows = records(OUT / 'runs.jsonl')
    assert len(rows) == 48 and {r['cell_id'] for r in rows} == {c['cell_id'] for c in manifest['cells']}
    summaries, material_contrasts, envelope_pairs = [], [], []
    lookup = {(r['pair_id'], r['arm'], r['envelope']): r for r in rows}
    for envelope in ENVELOPES:
        for arm in source.ARMS:
            rs = [r for r in rows if r['envelope'] == envelope and r['arm'] == arm]
            summaries.append({'envelope': envelope, 'arm': arm, 'calls': len(rs),
                              'correct_both': sum(r['correct_both'] for r in rs),
                              'applicable_joint': sum(r['regime_scores']['applicable']['correct_and_avoids_generic_api'] for r in rs),
                              'length': sum(not r['budget_valid'] for r in rs), 'transport': sum(r['status'] != 'response' for r in rs),
                              'valid_but_wrong': sum(any(s['delivery_valid'] and not s['task_correct'] for s in r['regime_scores'].values()) for r in rs),
                              'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rs)})
        for left, right in [('L1', 'L0'), ('L1', 'Lneutral'), ('L1', 'N')]:
            matched = []
            for pair in source.SPECS:
                a, b = lookup[pair, left, envelope], lookup[pair, right, envelope]
                both = a['correct_both'] and b['correct_both']
                joint = int(a['regime_scores']['applicable']['correct_and_avoids_generic_api']) - int(b['regime_scores']['applicable']['correct_and_avoids_generic_api'])
                matched.append({'pair_id': pair, 'correct_both_delta': int(a['correct_both'])-int(b['correct_both']),
                                'joint_delta': joint, 'difference_between_two_correct_programs': joint if both else 0,
                                'difference_without_two_correct_programs': joint if not both else 0})
            material_contrasts.append({'envelope': envelope, 'contrast': left+'-'+right, 'matched': matched,
                                      **{k: sum(r[k] for r in matched) for k in ['correct_both_delta', 'joint_delta', 'difference_between_two_correct_programs', 'difference_without_two_correct_programs']}})
    for pair in source.SPECS:
        for arm in source.ARMS:
            a, b = lookup[pair, arm, 'json'], lookup[pair, arm, 'plain']
            envelope_pairs.append({'pair_id': pair, 'arm': arm, 'json_minus_plain_correct_both': int(a['correct_both'])-int(b['correct_both']),
                                   'json_minus_plain_joint': int(a['regime_scores']['applicable']['correct_and_avoids_generic_api'])-int(b['regime_scores']['applicable']['correct_and_avoids_generic_api'])})
    model_cost = {'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rows),
                  'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rows),
                  'summed_request_seconds': sum(r['elapsed_s'] for r in rows),
                  'unknown_usage_calls': sum(not r.get('usage') for r in rows)}
    report = {'raw_sha256': digest(OUT / 'runs.jsonl'), 'manifest_sha256': digest(OUT / 'manifest.json'),
              'summaries': summaries, 'material_contrasts': material_contrasts, 'envelope_pairs': envelope_pairs,
              'envelope_correct_both_gain_count': sum(r['json_minus_plain_correct_both'] for r in envelope_pairs),
              'envelope_joint_gain_count': sum(r['json_minus_plain_joint'] for r in envelope_pairs), 'cost': model_cost, 'timing_measured': False}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Matched delivery-envelope follow-up', '',
             '48/48 frozen requests completed. Six reused authored workloads with new target inputs, four materials and two envelopes. Input sizes and regimes are not independent generations. This is development replication, not held-out-family generalization.', '',
             '| Envelope | Material | Correct both / 6 | Applicable correct-and-avoid / 6 | Length | Transport | Valid but wrong |',
             '|---|---|---:|---:|---:|---:|---:|']
    for r in summaries:
        lines.append(f"| {r['envelope']} | {r['arm']} | {r['correct_both']} | {r['applicable_joint']} | {r['length']} | {r['transport']} | {r['valid_but_wrong']} |")
    lines += ['', f"Matched json-minus-plain counts across 24 workload/material pairs: correct-both {report['envelope_correct_both_gain_count']:+d}; applicable correct-and-avoid {report['envelope_joint_gain_count']:+d}.", '',
              '| Envelope | Material contrast | Correct-both difference | Joint difference | Between two correct programs | Without two correct programs |',
              '|---|---|---:|---:|---:|---:|']
    for r in material_contrasts:
        lines.append(f"| {r['envelope']} | {r['contrast']} | {r['correct_both_delta']:+d} | {r['joint_delta']:+d} | {r['difference_between_two_correct_programs']:+d} | {r['difference_without_two_correct_programs']:+d} |")
    lines += ['', '| Workload | Envelope | Material | Correct applicable | Avoid if correct | Correct inapplicable |',
              '|---|---|---|---:|---:|---:|']
    for pair in source.SPECS:
        for envelope in ENVELOPES:
            for arm in source.ARMS:
                r = lookup[pair, arm, envelope]
                a, b = r['regime_scores']['applicable'], r['regime_scores']['inapplicable']
                lines.append(f"| {pair} | {envelope} | {arm} | {int(a['task_correct'])} | {int(a['correct_and_avoids_generic_api'])} | {int(b['task_correct'])} |")
    lines += ['', 'N=no source; L0=source code; Lneutral=L0 plus generic review; L1=L0 plus specific condition/check/fallback. JSON extraction is strict; both API field and envelope instruction change, so this design cannot isolate them. Public API omission is not a complete measure of computation, and returned-storage aliasing is not peak memory. No runtime speed endpoint is measured.', '',
              'Differences between correct programs locate observed operation changes; cells without two correct programs include delivery and scientific failures. This is descriptive accounting, not mediation. All truncation and transport outcomes stay in operational denominators. One draw and six reused authored tasks cannot establish population significance, expected utility or full EGAB improvement.', '',
              f"Cost: {model_cost['prompt_tokens']} prompt tokens; {model_cost['completion_tokens']} completion tokens; {model_cost['summed_request_seconds']:.1f} summed request seconds; {model_cost['unknown_usage_calls']} calls with unknown usage."]
    (OUT / 'analysis.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'completed': 48, 'summaries': summaries, 'envelope_correct_both_gain_count': report['envelope_correct_both_gain_count'],
                      'envelope_joint_gain_count': report['envelope_joint_gain_count']}))


def main():
    p = argparse.ArgumentParser()
    p.add_argument('action', choices=['build', 'freeze', 'run', 'analyze', 'child'])
    p.add_argument('--pair')
    p.add_argument('--fixture')
    a = p.parse_args()
    if a.action == 'child':
        try:
            child(a.pair, a.fixture)
        except Exception as e:
            print(json.dumps({'executed': False, 'delivery_valid': False, 'task_correct': False,
                              'error_type': type(e).__name__, 'error': str(e)[:300]}))
    else:
        {'build': build, 'freeze': freeze, 'run': run, 'analyze': analyze}[a.action]()


if __name__ == '__main__':
    main()
