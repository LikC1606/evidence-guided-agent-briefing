"""Two fixed neutral ridge-program checks, with no scientific cohort selection."""

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

import numpy as np
from threadpoolctl import threadpool_limits

import run_prior_eeg_agent_calibration as core
import run_prior_real_science_screen as llm


OUT = core.eeg.REPO / 'paper/analysis/results/prior_numerical_delivery_calibration_raw'
PROTOCOL = core.eeg.REPO / 'docs/prior-numerical-delivery-calibration-protocol.md'
TASK = '''Return only a complete Python program defining
fit_predict(train_source, train_target, query_source), with NumPy imports.
Inputs are finite float arrays with stimulus, repetition, feature axes.
Train source and target share stimulus count but can have different feature
dimensions and repetition counts; query source has arbitrary stimulus/repetition
counts and the same source features as training. Implement precisely this recipe:
average repeats separately in source training, target training, and query;
compute source and target coordinate means across training stimuli;
center source/target training means by those templates; fit W using
(X.T @ X + 3.0 * identity) W = X.T @ Y, without standardization;
return (query_mean-source_template) @ W + target_template.
Output shape is (query_stimuli, target_features), in native target units.
Use one CPU thread. No files, network, printing, external data or installation.
No explanation or extra function arguments. Include all necessary imports.'''


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def worker(request_path, result_path):
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (30, 30))
    resource.setrlimit(resource.RLIMIT_AS, (4 * 1024**3, 4 * 1024**3))
    try:
        code = json.loads(Path(request_path).read_text())['code']
        core.static_check(code)
        ns = {'__name__': 'candidate'}
        with threadpool_limits(limits=1):
            exec(compile(code, '<neutral-candidate>', 'exec'), ns)
            rng = np.random.default_rng(611099)
            x, y, q = rng.normal(size=(19, 4, 7)), rng.normal(size=(19, 3, 5)), rng.normal(size=(6, 12, 7))
            checks = []
            for constant in [False, True]:
                xx = np.full_like(x, 2.) if constant else x.copy()
                qm = np.full_like(q, 2.) if constant else q.copy()
                xm, ym = xx.mean(1), y.mean(1)
                sx, sy = xm.mean(0), ym.mean(0)
                xc, yc = xm - sx, ym - sy
                w = np.linalg.solve(xc.T @ xc + 3 * np.eye(7), xc.T @ yc)
                expected = (qm.mean(1) - sx) @ w + sy
                result = np.asarray(ns['fit_predict'](xx.copy(), y.copy(), qm.copy()))
                assert result.shape == (6, 5) and np.isfinite(result).all()
                np.testing.assert_allclose(result, expected, rtol=1e-8, atol=1e-9)
                checks.append({'constant_source': constant, 'passed': True})
        write(Path(result_path), {'passed': True, 'checks': checks})
    except Exception as exc:
        write(Path(result_path), {'passed': False, 'error': type(exc).__name__ + ': ' + str(exc)[:500]})


def request(payload):
    sys.path.insert(0, str(core.eeg.REPO / 'scripts'))
    from egab_llm_client import _api_key, _slot
    began = time.monotonic()
    try:
        with _slot():
            req = urllib.request.Request('http://47.114.62.223/v1/chat/completions',
                data=json.dumps(payload).encode(), headers={'Authorization': 'Bearer ' + _api_key(),
                                                            'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=480) as response:
                raw = response.read(2000001)
            assert len(raw) <= 2000000, 'Oversize response'
            body = json.loads(raw)
        choice = (body.get('choices') or [{}])[0]
        return {'status': 'response', 'body': body, 'finish_reason': choice.get('finish_reason'),
                'text': (choice.get('message') or {}).get('content') or '',
                'usage': body.get('usage') or {}, 'elapsed_seconds': time.monotonic() - began}
    except urllib.error.HTTPError as exc:
        return {'status': 'http_error', 'http_status': exc.code,
                'detail': exc.read(700).decode(errors='replace'), 'elapsed_seconds': time.monotonic() - began}
    except Exception as exc:
        return {'status': 'transport_unknown', 'error_type': type(exc).__name__,
                'elapsed_seconds': time.monotonic() - began}


def execute(cell):
    model = cell['payload']['model']
    write(OUT / (model + '_started.json'), {'started_at': time.time(), 'payload_sha256': cell['payload_sha256']})
    reply = request(cell['payload'])
    code = llm.extract(reply.get('text', ''))
    evaluation = {'passed': False, 'error': 'No stop-terminated complete program'}
    if reply.get('finish_reason') == 'stop' and code:
        (OUT / (model + '.py')).write_text(code)
        with tempfile.TemporaryDirectory(prefix='egab-numeric-delivery-') as folder:
            folder = Path(folder)
            source, result = folder / 'request.json', folder / 'result.json'
            write(source, {'code': code})
            try:
                proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'worker', str(source), str(result)],
                    cwd=folder, env={'PATH': os.defpath, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1',
                                    'MKL_NUM_THREADS': '1'}, timeout=45, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                evaluation = json.loads(result.read_text()) if result.exists() else \
                    {'passed': False, 'error': 'Missing worker result', 'returncode': proc.returncode}
            except subprocess.TimeoutExpired:
                evaluation = {'passed': False, 'error': 'Worker wall timeout'}
    record = {'model': model, 'payload_sha256': cell['payload_sha256'], 'reply': reply,
              'code': code, 'evaluation': evaluation, 'finished_at': time.time()}
    write(OUT / (model + '_result.json'), record)
    return record


def main():
    assert not OUT.exists(), 'Do not duplicate neutral interface requests.'
    OUT.mkdir()
    cells = []
    for model in ['deepseek-flash', 'glm-flash']:
        payload = {'model': model, 'temperature': .6, 'max_tokens': 32768,
                   'messages': [{'role': 'user', 'content': TASK}]}
        cells.append({'payload': payload, 'payload_sha256': llm.hash_payload(payload)})
    sources = [Path(__file__).resolve(), PROTOCOL,
               core.eeg.REPO / 'paper/analysis/run_prior_eeg_agent_calibration.py',
               core.eeg.REPO / 'paper/analysis/run_prior_real_science_screen.py',
               core.eeg.REPO / 'scripts/egab_llm_client.py']
    write(OUT / 'manifest.json', {'frozen_at': time.time(), 'cells': cells,
          'source_hashes': {str(p): sha(p) for p in sources}, 'timeout': 480, 'max_calls': 2})
    records = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(execute, c) for c in cells]
        for future in as_completed(futures):
            r = future.result()
            records[r['model']] = r
            print(json.dumps({'model': r['model'], 'status': r['reply']['status'],
                'finish_reason': r['reply'].get('finish_reason'), 'passed': r['evaluation']['passed'],
                'usage': r['reply'].get('usage')}), flush=True)
    selected = next((m for m in ['deepseek-flash', 'glm-flash'] if records[m]['evaluation']['passed']), None)
    result = {'requests': len(records), 'selected_model': selected,
              'passed': {m: r['evaluation']['passed'] for m, r in records.items()},
              'result_hashes': {m: sha(OUT / (m + '_result.json')) for m in records},
              'manifest_sha256': sha(OUT / 'manifest.json'), 'scientific_calls': 0,
              'limit': 'Two neutral programs do not establish difficult-task delivery or prior utility.'}
    write(OUT / 'analysis.json', result)
    print(json.dumps(result), flush=True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'worker':
        worker(*sys.argv[2:])
    else:
        main()
