#!/usr/bin/env python3
"""Run the upstream FIRE loop with a recorded API and search adapter on node 022."""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import html
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import socket
import subprocess
import sys
import threading
import time
import types
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/fire-pilot-20261014'
UPSTREAM = ROOT / 'upstream'
BASE = 'http://47.114.62.223/v1'
SYSTEM = 'You are a fact-checking agent responsible for verifying the accuracy of claims.'
SEARCH_LOCK = threading.Lock()
NEXT_SEARCH_AT = 0.0


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_core():
    # Provider adaptation replaces only the model wrapper, not FIRE's decisions.
    sys.path.insert(0, str(ROOT / 'runtime/packages'))
    sys.path.insert(0, str(UPSTREAM))
    adapter = types.ModuleType('common.modeling')
    adapter.Model = RecordedModel
    sys.modules['common.modeling'] = adapter
    shared = types.ModuleType('common.shared_config')
    shared.serper_api_key = os.environ.get('SERPER_API_KEY', '')
    sys.modules['common.shared_config'] = shared
    source = UPSTREAM / 'eval/fire/verify_atomic_claim.py'
    original = source.read_text()
    assert original.count("torch.device('cuda')") == 2
    adapted = original.replace("torch.device('cuda')", 'torch.device(device)')
    patched = ROOT / 'runtime/verify_atomic_claim_cpu.py'
    patched.parent.mkdir(parents=True, exist_ok=True)
    patched.write_text(adapted)
    spec = importlib.util.spec_from_file_location('fire_cpu_pilot_core', patched)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    assert str(module.sbert_model.device) == 'cpu'
    return module


class RecordedModel:
    def __init__(self, folder, model, proxy):
        import httpx
        from openai import OpenAI
        self.folder = folder
        self.model = model
        self.index = 0
        self.client = OpenAI(api_key=os.environ['WESTLAKEHPC_API_KEY'], base_url=BASE,
                             max_retries=0, timeout=120,
                             http_client=httpx.Client(proxy=proxy, trust_env=False))

    def generate(self, prompt):
        self.index += 1
        folder = self.folder / 'calls' / f'{self.index:03d}'
        request = {'model': self.model, 'messages': [
            {'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}],
            'temperature': 0.5, 'max_tokens': 2048}
        if (folder / 'response.json').exists():
            assert json.loads((folder / 'request.json').read_text()) == request
            response = json.loads((folder / 'response.json').read_text())
        else:
            write(folder / 'request.json', request)
            started = time.monotonic()
            try:
                response = self.client.chat.completions.create(**request).model_dump(mode='json')
            except Exception as exc:
                write(folder / 'error.json', {'type': type(exc).__name__,
                      'status_code': getattr(exc, 'status_code', None),
                      'seconds': time.monotonic() - started})
                raise
            write(folder / 'response.json', response)
            write(folder / 'timing.json', {'seconds': time.monotonic() - started})
        usage = response.get('usage') or {}
        content = response['choices'][0]['message'].get('content')
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError('Model returned empty content')
        return content, {'input_tokens': usage.get('prompt_tokens', 0),
                         'output_tokens': usage.get('completion_tokens', 0)}


class RecordedSearch:
    def __init__(self, folder, backend, proxy):
        import requests
        self.folder = folder
        self.backend = backend
        self.index = 0
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.proxies = {'http': proxy, 'https': proxy}
        self.session.headers['User-Agent'] = 'EvidenceAgentResearch/0.1 (academic pilot)'

    def __call__(self, query, **kwargs):
        global NEXT_SEARCH_AT
        self.index += 1
        folder = self.folder / 'searches' / f'{self.index:03d}'
        request = {'backend': self.backend, 'query': query, 'k': 3}
        if (folder / 'result.json').exists():
            assert json.loads((folder / 'request.json').read_text()) == request
            return json.loads((folder / 'result.json').read_text())['knowledge']
        write(folder / 'request.json', request)
        for attempt in range(3):
            attempt_folder = folder / 'attempts' / str(time.time_ns())
            with SEARCH_LOCK:
                time.sleep(max(0.0, NEXT_SEARCH_AT-time.monotonic()))
                started = time.monotonic()
                if self.backend == 'serper':
                    response = self.session.post('https://google.serper.dev/search',
                        headers={'X-API-KEY': os.environ['SERPER_API_KEY']},
                        params={'q': query, 'gl': 'us', 'hl': 'en', 'num': 3}, timeout=30)
                else:
                    response = self.session.get('https://en.wikipedia.org/w/api.php', params={
                        'action': 'query', 'list': 'search', 'srsearch': query,
                        'srlimit': 3, 'srprop': 'snippet', 'format': 'json'}, timeout=30)
                retry_after = response.headers.get('Retry-After')
                delay = 5.0
                if response.status_code == 429:
                    try:
                        delay = max(30.0 * (attempt+1), float(retry_after or 0))
                    except ValueError:
                        delay = 60.0
                NEXT_SEARCH_AT = time.monotonic() + delay
            write(attempt_folder / 'http.json', {'status': response.status_code,
                  'seconds': time.monotonic() - started, 'url': response.url,
                  'retry_after': retry_after})
            attempt_folder.joinpath('response.txt').write_text(response.text)
            if response.status_code != 429:
                break
        response.raise_for_status()
        raw = response.json()
        if self.backend == 'serper':
            from eval.fire.query_serper import SerperAPI
            knowledge = SerperAPI(os.environ['SERPER_API_KEY'], k=3)._parse_results(raw)
            sources = raw.get('organic', [])[:3]
        else:
            if 'error' in raw or 'query' not in raw:
                raise RuntimeError('Wikipedia response lacks a valid search result')
            sources = [{'title': item['title'],
                        'url': 'https://en.wikipedia.org/wiki/' + quote(item['title'].replace(' ', '_')),
                        'snippet': html.unescape(re.sub('<[^>]+>', '', item.get('snippet', '')))}
                       for item in raw['query'].get('search', [])]
            knowledge = ' '.join(item['snippet'] for item in sources) or 'No good Wikipedia Search result was found'
        write(folder / 'result.json', {'knowledge': knowledge, 'sources': sources})
        return knowledge


def prepare(model, backend):
    commit = subprocess.check_output(['git', '-C', str(UPSTREAM), 'rev-parse', 'HEAD'], text=True).strip()
    manifest_path = ROOT / 'manifest.json'
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
        assert manifest['model'] == model and manifest['search_backend'] == backend
        assert manifest['upstream_commit'] == commit
        return manifest
    selected, datasets = [], {}
    rng = random.Random(20261014)
    for name in ('factool_qa', 'felm_wk'):
        path = UPSTREAM / 'datasets' / name / 'data.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        datasets[name] = {'rows': len(rows), 'sha256': sha(path)}
        for index in sorted(rng.sample(range(len(rows)), 10)):
            row = rows[index]
            assert str(row['label']).lower() in ('true', 'false')
            selected.append({'id': f'{name}-{index:04d}', 'dataset': name, 'row_index': index,
                             'claim': row['claim'], 'label': str(row['label']).lower()})
    manifest = {'upstream_commit': commit, 'model': model, 'base_url': BASE,
        'search_backend': backend, 'seed': 20261014, 'sample_size': len(selected),
        'selection': '10 uniformly sampled rows per dataset, no outcome filtering',
        'datasets': datasets, 'selected': selected,
        'parameters': {'temperature': 0.5, 'max_tokens': 2048, 'max_steps': 5,
                       'max_retries': 10, 'max_tolerance': 2, 'diverse_prompt': False},
        'adaptations': ['DeepSeek API model adapter with original system prompt',
                       'two hardcoded CUDA tensor transfers changed to the original device variable',
                       'Wikipedia top-three search snippets replace Serper' if backend == 'wikipedia'
                       else 'Original Serper query parameters and snippet parser'],
        'full_paper_reproduction': False, 'paper_score_comparable': False,
        'source_hashes': {name: sha(UPSTREAM / name) for name in (
            'eval/fire/verify_atomic_claim.py', 'eval/fire/config.py', 'common/modeling.py',
            'common/utils.py', 'eval/fire/query_serper.py')},
        'created_at': time.time()}
    write(manifest_path, manifest)
    return manifest


def summarize(manifest):
    results = []
    for task in manifest['selected']:
        path = ROOT / 'runs' / task['id'] / 'result.json'
        if path.exists():
            results.append(json.loads(path.read_text()))
    def metrics(rows):
        valid = [row for row in rows if row['status'] == 'completed']
        confusion = {key: 0 for key in ('tp', 'tn', 'fp', 'fn')}
        for row in valid:
            gold, pred = row['label'] == 'true', row['prediction'] == 'true'
            confusion['tp' if gold and pred else 'fn' if gold else 'fp' if pred else 'tn'] += 1
        tp, tn, fp, fn = (confusion[k] for k in ('tp', 'tn', 'fp', 'fn'))
        f1p = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0
        f1n = 2 * tn / (2 * tn + fp + fn) if 2 * tn + fp + fn else 0
        return {'attempted': len(rows), 'completed': len(valid), 'failures': len(rows)-len(valid),
            'accuracy_completed': (tp+tn)/len(valid) if valid else None,
            'macro_f1_completed': (f1p+f1n)/2 if valid else None, 'confusion': confusion,
            'search_requests': sum(row['search_requests'] for row in rows),
            'zero_search_completed': sum(row['search_requests'] == 0 for row in valid),
            'wrong_zero_search': sum(row['search_requests'] == 0 and not row['correct'] for row in valid),
            'input_tokens': sum(row['input_tokens'] for row in rows),
            'output_tokens': sum(row['output_tokens'] for row in rows)}
    summary = {'expected': manifest['sample_size'], 'captured_at': time.time(),
               'search_backend': manifest['search_backend'], 'model': manifest['model'],
               'full_paper_reproduction': False, 'overall': metrics(results),
               'datasets': {name: metrics([r for r in results if r['dataset'] == name])
                            for name in manifest['datasets']}}
    write(ROOT / 'summary.json', summary)
    return summary


def run_one(task, core, model_name, backend, proxy, folder=None):
    folder = Path(folder) if folder is not None else ROOT / 'runs' / task['id']
    if (folder / 'result.json').exists():
        return json.loads((folder / 'result.json').read_text())
    started = time.monotonic()
    model = RecordedModel(folder, model_name, proxy)
    search = RecordedSearch(folder, backend, proxy)
    # A separate shallow module namespace provides a task-local search callback.
    local = types.ModuleType('fire_task_' + task['id'].replace('-', '_'))
    local.__dict__.update(core.__dict__)
    local.call_search = search
    for name in ('final_answer_or_next_search', 'must_get_final_answer', 'verify_atomic_claim'):
        function = getattr(core, name)
        copied = types.FunctionType(function.__code__, local.__dict__, function.__name__,
                                   function.__defaults__, function.__closure__)
        copied.__kwdefaults__ = function.__kwdefaults__
        setattr(local, name, copied)
    result = {**task, 'status': 'infrastructure_failure', 'prediction': None, 'correct': None}
    try:
        answer, searches, usage = local.verify_atomic_claim(task['claim'], model)
        result['searches'] = searches
        if answer is not None and str(answer.answer).lower() in ('true', 'false'):
            result.update(status='completed', prediction=str(answer.answer).lower(),
                          correct=str(answer.answer).lower() == task['label'],
                          final_answer=dataclasses.asdict(answer))
        else:
            result['status'] = 'model_output_failure'
    except Exception as exc:
        status = getattr(exc, 'status_code', None)
        if status is None and getattr(exc, 'response', None) is not None:
            status = exc.response.status_code
        result['error'] = {'type': type(exc).__name__, 'status_code': status}
    finally:
        model.client.close()
        search.session.close()
    input_tokens = output_tokens = 0
    for path in sorted(folder.glob('calls/*/response.json')):
        usage = json.loads(path.read_text()).get('usage') or {}
        input_tokens += usage.get('prompt_tokens', 0)
        output_tokens += usage.get('completion_tokens', 0)
    result.update(seconds=time.monotonic()-started, model_calls=model.index,
                  search_requests=search.index, input_tokens=input_tokens, output_tokens=output_tokens)
    write(folder / 'result.json', result)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', default='deepseek')
    parser.add_argument('--backend', choices=('serper', 'wikipedia'), default='wikipedia')
    parser.add_argument('--workers', type=int, default=2)
    parser.add_argument('--retry-infrastructure', action='store_true')
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.environ.get('WESTLAKEHPC_API_KEY')
    if args.backend == 'serper':
        assert os.environ.get('SERPER_API_KEY'), 'SERPER_API_KEY is required for the original search backend'
    proxy = os.environ.get('FIRE_PROXY', 'http://127.0.0.1:18487')
    os.environ['CUDA_VISIBLE_DEVICES'] = ''
    os.environ['HF_HOME'] = str(ROOT / 'hf-cache')
    os.environ['HF_HUB_DISABLE_XET'] = '1'
    for name in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY'):
        os.environ[name] = proxy
    manifest = prepare(args.model, args.backend)
    if args.retry_infrastructure:
        for task in manifest['selected']:
            path = ROOT / 'runs' / task['id'] / 'result.json'
            if path.exists() and json.loads(path.read_text())['status'] == 'infrastructure_failure':
                path.rename(path.with_name(f'result-infrastructure-{time.time_ns()}.json'))
        write(ROOT / 'recovery.json', {'reason': 'Wikipedia HTTP 429', 'created_at': time.time(),
              'search_spacing_seconds': 5, 'search_http_attempts': 3,
              'rate_limit_backoff': 'at least 30 and 60 seconds; honor numeric Retry-After',
              'replay': 'existing model responses and successful searches',
              'completed_results_preserved': True})
    write(ROOT / 'progress.json', {'phase': 'loading_cpu_encoder', 'host': socket.gethostname(),
          'job_id': os.environ['SLURM_JOB_ID'], 'started_at': time.time()})
    core = load_core()
    write(ROOT / 'progress.json', {'phase': 'running', 'host': socket.gethostname(),
          'job_id': os.environ['SLURM_JOB_ID'], 'started_at': time.time()})
    print(json.dumps({'phase': 'running', 'samples': manifest['sample_size'],
                      'backend': args.backend, 'encoder_device': str(core.sbert_model.device)}), flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(run_one, task, core, args.model, args.backend, proxy)
                   for task in manifest['selected']]
        for future in as_completed(futures):
            row = future.result()
            summary = summarize(manifest)
            print(json.dumps({'id': row['id'], 'status': row['status'], 'correct': row['correct'],
                  'searches': row['search_requests'], 'attempted': summary['overall']['attempted']}), flush=True)
    summary = summarize(manifest)
    write(ROOT / 'progress.json', {'phase': 'finished', 'finished_at': time.time(),
                                  'attempted': summary['overall']['attempted']})
    print(json.dumps(summary, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
