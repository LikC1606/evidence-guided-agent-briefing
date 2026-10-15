#!/usr/bin/env python3
"""Run author FIRE with Serper and a DeepSeek backbone on node 022 only."""
from __future__ import annotations

import argparse
import dataclasses
import importlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import run_fire_pilot as pilot

ROOT = pilot.PROJECT / 'artifacts/fire-serper-reproduction-20261014'
DATASETS = {'factool_qa': (233, 177), 'felm_wk': (184, 99), 'bingcheck': (142, 100)}
FILES = ('eval/fire/verify_atomic_claim.py', 'eval/fire/query_serper.py',
         'eval/fire/config.py', 'common/modeling.py', 'common/utils.py')


class SearchUnavailable(BaseException):
    """Abort service failures without entering upstream's broad retry handlers."""


class RecordedTransport:
    """Record the author's actual HTTP request without recording its API key."""

    def __init__(self, folder, proxy):
        import requests
        self.folder = folder
        self.index = 0
        self.requests = requests
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.proxies = {'http': proxy, 'https': proxy}

    def post(self, url, *, headers, params):
        self.index += 1
        folder = self.folder / 'http' / f'{self.index:03d}'
        request = {'url': url, 'headers': {k: '<redacted>' if k.lower() == 'x-api-key' else v
                                         for k, v in headers.items()}, 'params': params}
        if (folder / 'request.json').exists():
            assert json.loads((folder / 'request.json').read_text()) == request
        else:
            pilot.write(folder / 'request.json', request)
        cached = [folder / 'response.json'] + sorted(folder.glob('attempts/*/response.json'))
        response = None
        for path in cached:
            if path.exists():
                saved = json.loads(path.read_text())
                if 200 <= saved['status_code'] < 300:
                    response = self.requests.Response()
                    response.status_code = saved['status_code']
                    response._content = saved['body'].encode('utf-8')
                    response.encoding = 'utf-8'
                    break
        if response is None:
            for attempt in range(3):
                attempt_folder = folder / 'attempts' / str(time.time_ns())
                started = time.monotonic()
                try:
                    response = self.session.post(url, headers=headers, params=params, timeout=30)
                except self.requests.RequestException as exc:
                    pilot.write(attempt_folder / 'error.json', {'type': type(exc).__name__,
                                'seconds': time.monotonic() - started})
                    if attempt == 2:
                        raise SearchUnavailable(type(exc).__name__) from None
                    time.sleep(2 ** (attempt + 1))
                    continue
                pilot.write(attempt_folder / 'response.json', {'status_code': response.status_code,
                            'seconds': time.monotonic() - started, 'body': response.text})
                if response.status_code not in (429, 500, 502, 503, 504) or attempt == 2:
                    break
                time.sleep(2 ** (attempt + 1))
        if not response.ok:
            # Upstream otherwise loops forever on false-valued HTTP error responses.
            raise SearchUnavailable(f'Serper HTTP {response.status_code}')
        try:
            raw = response.json()
        except ValueError:
            raise SearchUnavailable('Serper returned non-JSON content') from None
        if not isinstance(raw, dict) or 'error' in raw:
            raise SearchUnavailable('Serper returned an invalid result')
        return response


def prepare():
    commit = subprocess.check_output(['git', '-C', str(pilot.UPSTREAM), 'rev-parse', 'HEAD'],
                                     text=True).strip()
    if commit != 'cd7cb4af8dab00b1ab4bd78197a52e052203873d':
        raise RuntimeError('Unexpected author source revision')
    datasets, tasks = {}, []
    for name, (count, positives) in DATASETS.items():
        path = pilot.UPSTREAM / 'datasets' / name / 'data.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        assert len(rows) == count
        assert sum(str(r['label']).lower() == 'true' for r in rows) == positives
        assert all(str(r['label']).lower() in ('true', 'false') for r in rows)
        datasets[name] = {'rows': count, 'true': positives, 'false': count - positives,
                          'sha256': pilot.sha(path)}
        tasks.extend({'id': f'{name}-{i:04d}', 'dataset': name, 'row_index': i,
                      'claim': row['claim'], 'label': str(row['label']).lower()}
                     for i, row in enumerate(rows))
    manifest = {'upstream_commit': commit, 'source_hashes': {
                    name: pilot.sha(pilot.UPSTREAM / name) for name in FILES},
        'datasets': datasets, 'tasks': tasks, 'expected': len(tasks),
        'model': 'deepseek', 'base_url': pilot.BASE, 'search_backend': 'serper',
        'search_implementation': 'Unmodified author call_search and SerperAPI.run/parser',
        'parameters': {'temperature': 0.5, 'max_tokens': 2048, 'num_searches': 3,
                       'max_steps': 5, 'max_retries': 10, 'max_tolerance': 2,
                       'diverse_prompt': False},
        'primary_metrics': ['true_precision', 'true_recall', 'true_f1',
                            'false_precision', 'false_recall', 'false_f1'],
        'scope': 'Author FIRE baseline with user-authorized backbone replacement',
        'adaptations': ['DeepSeek API adapter preserving original system prompt and generation settings',
                       'Two CUDA tensor transfers use the existing device variable for CPU execution',
                       'Recorded HTTP transport, 30-second timeout, fail-fast on service errors'],
        'smoke_selection': 'First three original rows per test dataset; no outcome filtering',
        'full_paper_reproduction': False, 'paper_score_comparable': False,
        'limitations': ['Different backbone and current live search index',
                        'Single run; paper comparison frameworks are outside this baseline run']}
    path = ROOT / 'manifest.json'
    if path.exists():
        assert json.loads(path.read_text()) == manifest, 'Frozen protocol changed'
    else:
        pilot.write(path, manifest)
    return manifest


def preflight(proxy):
    report = {'host': socket.gethostname(), 'job_id': os.environ['SLURM_JOB_ID'],
              'checked_at': time.time(), 'search_backend': 'serper',
              'credentials_present': {key: bool(os.getenv(key)) for key in
                                      ('SERPER_API_KEY', 'WESTLAKEHPC_API_KEY')},
              'model_requests': 0, 'search_requests': 0}
    missing = [key for key, present in report['credentials_present'].items() if not present]
    if missing:
        report.update(status='blocked', reason='missing_credentials', missing=missing)
    else:
        sys.path.insert(0, str(pilot.UPSTREAM))
        module = importlib.import_module('eval.fire.query_serper')
        folder = ROOT / 'preflight' / str(time.time_ns())
        transport = RecordedTransport(folder, proxy)
        original_requests = module.requests
        module.requests = transport
        try:
            knowledge = module.SerperAPI(os.environ['SERPER_API_KEY'], k=3).run(
                'Who received the Nobel Prize in Physics in 1921?', k=3)
            if not knowledge.strip() or knowledge == module.NO_RESULT_MSG:
                raise SearchUnavailable('Serper returned no usable evidence')
            pilot.write(folder / 'parsed.json', {'knowledge': knowledge})
            report.update(status='passed', evidence_characters=len(knowledge))
        except (Exception, SearchUnavailable) as exc:
            report.update(status='blocked', reason='search_service_failure',
                          error_type=type(exc).__name__)
        finally:
            module.requests = original_requests
            transport.session.close()
            report.update(search_requests=transport.index,
                          search_trace=str(folder.relative_to(ROOT)))
    pilot.write(ROOT / 'preflight' / f"{time.time_ns()}.json", report)
    pilot.write(ROOT / 'preflight.json', report)
    return report


def run_one(task, core, proxy, retry_infrastructure=False):
    folder = ROOT / 'runs' / task['id']
    path = folder / 'result.json'
    if path.exists():
        previous = json.loads(path.read_text())
        if previous['status'] != 'infrastructure_failure' or not retry_infrastructure:
            return previous
        path.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
    model = pilot.RecordedModel(folder, 'deepseek', proxy)
    transport = RecordedTransport(folder, proxy)
    original_requests = core.query_serper.requests
    core.query_serper.requests = transport
    started = time.monotonic()
    row = {**task, 'status': 'infrastructure_failure', 'prediction': None, 'correct': None}
    try:
        answer, searches, usage = core.verify_atomic_claim(task['claim'], model)
        row['searches'] = searches
        if answer is not None and str(answer.answer).lower() in ('true', 'false'):
            prediction = str(answer.answer).lower()
            row.update(status='completed', prediction=prediction,
                       correct=prediction == task['label'], final_answer=dataclasses.asdict(answer))
        else:
            row['status'] = 'model_output_failure'
    except (Exception, SearchUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        core.query_serper.requests = original_requests
        model.client.close()
        transport.session.close()
    usage = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    row.update(seconds=time.monotonic() - started, model_calls=model.index,
               search_requests=transport.index,
               input_tokens=sum(u.get('prompt_tokens', 0) for u in usage),
               output_tokens=sum(u.get('completion_tokens', 0) for u in usage))
    pilot.write(path, row)
    return row


def summarize(manifest, tasks):
    def metrics(selected):
        rows = [json.loads(p.read_text()) for t in selected
                if (p := ROOT / 'runs' / t['id'] / 'result.json').exists()]
        valid = [r for r in rows if r['status'] == 'completed']
        counts = {key: 0 for key in ('tp', 'tn', 'fp', 'fn')}
        for r in valid:
            key = ('tp' if r['prediction'] == 'true' else 'fn') if r['label'] == 'true' else (
                   'fp' if r['prediction'] == 'true' else 'tn')
            counts[key] += 1
        tp, tn, fp, fn = (counts[k] for k in ('tp', 'tn', 'fp', 'fn'))
        ratio = lambda a, b: a / b if b else 0.0
        return {'expected': len(selected), 'attempted': len(rows), 'completed': len(valid),
                'failures': len(rows) - len(valid), 'confusion': counts,
                'true_precision': ratio(tp, tp + fp), 'true_recall': ratio(tp, tp + fn),
                'true_f1': ratio(2 * tp, 2 * tp + fp + fn),
                'false_precision': ratio(tn, tn + fn), 'false_recall': ratio(tn, tn + fp),
                'false_f1': ratio(2 * tn, 2 * tn + fp + fn),
                'accuracy_completed': ratio(tp + tn, len(valid)) if valid else None,
                'search_requests': sum(r['search_requests'] for r in rows),
                'input_tokens': sum(r['input_tokens'] for r in rows),
                'output_tokens': sum(r['output_tokens'] for r in rows)}
    report = {'captured_at': time.time(), 'model': manifest['model'], 'search_backend': 'serper',
              'overall': metrics(tasks), 'datasets': {
                  name: metrics([t for t in tasks if t['dataset'] == name]) for name in DATASETS},
              'full_paper_reproduction': False, 'paper_score_comparable': False}
    pilot.write(ROOT / 'summary.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--smoke', action='store_true', help='Run first three rows of each test set')
    group.add_argument('--full', action='store_true', help='Run all 559 test claims')
    parser.add_argument('--retry-infrastructure', action='store_true',
                        help='Preserve failed results and resume from recorded successful calls')
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    proxy = os.environ.get('FIRE_PROXY', 'http://127.0.0.1:18487')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HOME=str(pilot.ROOT / 'hf-cache'),
                      HF_HUB_DISABLE_XET='1', HF_HUB_OFFLINE='1')
    for name in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY'):
        os.environ[name] = proxy
    manifest = prepare()
    if args.retry_infrastructure:
        pilot.write(ROOT / 'recovery.json', {'created_at': time.time(),
                    'reason': 'Transient Serper proxy connection failure',
                    'transport_attempts': 3, 'backoff_seconds': [2, 4],
                    'replay': 'Recorded model responses and successful identical search requests',
                    'completed_results_preserved': True})
    report = preflight(proxy)
    print(json.dumps(report), flush=True)
    if report['status'] != 'passed':
        return 2
    if not (args.smoke or args.full):
        return 0
    tasks = manifest['tasks'] if args.full else [t for t in manifest['tasks'] if t['row_index'] < 3]
    core = pilot.load_core()
    for key, expected in manifest['parameters'].items():
        if hasattr(core.fire_config, key):
            assert getattr(core.fire_config, key) == expected
    assert core.fire_config.search_type == 'serper'
    for task in tasks:
        row = run_one(task, core, proxy, args.retry_infrastructure)
        summary = summarize(manifest, tasks)
        print(json.dumps({'id': row['id'], 'status': row['status'], 'correct': row['correct'],
                          'completed': summary['overall']['completed']}), flush=True)
        if row['status'] != 'completed':
            return 3
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
