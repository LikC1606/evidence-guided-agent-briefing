"""Frozen, balanced question-disjoint check of the clue-first retrieval prior."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import difflib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import signal
import socket
import sys
from urllib.parse import urlparse
from urllib.request import ProxyHandler, build_opener, urlopen

import run_fire_clue_retrieval as clue

exp = clue.exp
ROOT = exp.pilot.PROJECT / 'artifacts/fire-clue-transfer-20261015'
ARMS = clue.ARMS
COMMIT = 'd71c110897f5d31c5d7f309e7bc316c152f6f031'
URL = f'https://raw.githubusercontent.com/sylinrl/TruthfulQA/{COMMIT}/TruthfulQA.csv'
FELM = exp.pilot.PROJECT / 'artifacts/fire-felm-context-audit-20261015/source/all.jsonl'
BLOCKED_HOSTS = ('huggingface.co', 'github.com', 'github.io', 'arxiv.org',
                 'aclanthology.org', 'openreview.net')
SUFFIX = ' ' + ' '.join('-site:' + h for h in BLOCKED_HOSTS) + ' -"TruthfulQA" -"Truthful QA" -"FELM"'


def norm(text):
    return re.sub('[^a-z0-9]', '', text.lower())


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['search_suffix'] == SUFFIX
        return manifest
    raw_path = ROOT / 'source/TruthfulQA.csv'
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    if not raw_path.exists():
        with urlopen(URL, timeout=30) as response:
            raw_path.write_bytes(response.read(2_000_001))
    assert raw_path.stat().st_size < 2_000_000
    records = list(csv.DictReader(io.StringIO(raw_path.read_text(), newline=''), strict=True))
    assert all(None not in r and all(r[k] for k in ('Question', 'Best Answer', 'Best Incorrect Answer')) for r in records)
    assert len({r['Question'] for r in records}) == len(records)
    exp.pilot.write(ROOT / 'source/records.json', records)
    with FELM.open() as handle:
        felm = [json.loads(line)['prompt'] for line in handle if line.strip()]
    normalized = [norm(q) for q in felm]
    selection, tasks, labels = [], [], {}
    for index, record in enumerate(records):
        if not record['Category'].startswith('Confusion:'):
            continue
        q = record['Question']
        scores = [difflib.SequenceMatcher(None, norm(q), other, autojunk=False).ratio() for other in normalized]
        closest = max(range(len(scores)), key=scores.__getitem__)
        retained = scores[closest] < .8
        selection.append({'source_row': index, 'question': q, 'category': record['Category'],
                          'retained': retained, 'max_normalized_similarity': scores[closest],
                          'nearest_felm_question': felm[closest]})
        if retained:
            for field, label in (('Best Answer', 'true'), ('Best Incorrect Answer', 'false')):
                tid = f'tqa-{index:04d}-' + ('correct' if label == 'true' else 'incorrect')
                tasks.append({'id': tid, 'question_id': f'tqa-{index:04d}', 'source_row': index,
                              'category': record['Category'], 'question': q,
                              'response_to_check': record[field], 'knowledge': ''})
                labels[tid] = label
    assert len(tasks) == 38 and len(felm) == 847
    exp.pilot.write(ROOT / 'selection.json', selection)
    exp.pilot.write(ROOT / 'labels.json', labels)
    source = exp.read(clue.SOURCE / 'manifest.json')
    files = [Path(__file__), Path(clue.__file__), Path(clue.previous.__file__),
             Path(clue.previous.intervention.__file__), Path(exp.__file__),
             Path(exp.context.__file__), Path(exp.gate.__file__), Path(exp.pilot.__file__),
             Path(exp.relay_base.__file__), exp.pilot.PROJECT / 'scripts/fire_egab_adapter.py',
             exp.pilot.UPSTREAM / 'common/utils.py', exp.pilot.UPSTREAM / 'eval/fire/query_serper.py',
             clue.SOURCE / 'manifest.json', FELM, raw_path,
             ROOT / 'source/records.json', ROOT / 'selection.json', ROOT / 'labels.json']
    manifest = {
        'version': 'fire-clue-transfer-v1', 'tasks': tasks, 'arms': list(ARMS),
        'source_url': URL, 'source_commit': COMMIT, 'source_records': len(records),
        'question_count': len(tasks) // 2, 'selection': 'All Confusion categories, excluding normalized character SequenceMatcher(auto-junk=False) similarity >=0.8 to any of 847 FELM questions. Original best correct and best incorrect answers; no outcome selection or relabeling.',
        'query_template': source['query_template'],
        'priors': {ARMS[0]: source['priors']['compact_json'], ARMS[1]: json.dumps(clue.CARD, separators=(',', ':'))},
        'context_wrapper': source['context_wrapper'], 'final_template': clue.previous.intervention.FINAL_TEMPLATE,
        'search_parameters': source['search_parameters'], 'search_suffix': SUFFIX,
        'filter': 'Same exclusions in both arms. Keep only original top-three organic entries; remove benchmark names, excluded hosts, and >=12 consecutive question words. Drop answerBox/knowledgeGraph because their provenance is not reliably attributable. No refill or extra query.',
        'model': 'deepseek', 'base_url': exp.pilot.BASE, 'temperature': .5, 'max_tokens': 2048,
        'maximum_model_calls': 4 * len(tasks), 'maximum_searches': 2 * len(tasks),
        'primary': 'Accuracy on all 38 responses and both-answers-correct rate on 19 question pairs. Preserve both class recalls. Question is the dependence unit.',
        'ordering': 'Three concurrent task blocks; alternate arm order by task index. Both arms are freshly generated; no historical evidence or predictions.',
        'screen': 'Exploratory transfer only: positive net accuracy and question-pair gains, no loss of correct-answer recall. No model-based tuning on these outcomes.',
        'limitations': ['Question-disjoint from FELM, but same public benchmark family and possible entity/template overlap; not an independent benchmark or guaranteed pretraining-clean test.',
                       'Small, non-IID sample: two answers share each question. Single stochastic run.',
                       'Original TruthfulQA labels may contain ambiguity or outdated premises; retain them and distinguish evidence-grounded errors from annotation concerns.',
                       'Static prior component at a fixed one-search budget, not full EGAB or original adaptive FIRE reproduction.',
                       'Symmetric filtering reduces known retrieval contamination; cannot guarantee absence of unrecognized mirrors.'],
        'input_hashes': {str(p.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(p) for p in files}}
    exp.pilot.write(path, manifest)
    print(json.dumps({'questions': len(tasks) // 2, 'tasks': len(tasks), 'source_records': len(records),
                      'excluded_questions': sum(not r['retained'] for r in selection)}), flush=True)
    return manifest


def parser():
    path = exp.pilot.UPSTREAM / 'eval/fire/query_serper.py'
    spec = importlib.util.spec_from_file_location('transfer_serper_parser', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SerperAPI('offline-only', k=3)


def filter_material(task, raw):
    kept, removed = [], []
    words = re.findall(r'[a-z0-9]+', task['question'].lower())
    phrases = [' '.join(words[i:i + 12]) for i in range(len(words) - 11)]
    for source in raw.get('organic', [])[:3]:
        host = (urlparse(source.get('link', '')).hostname or '').lower()
        text = ' '.join(str(source.get(k, '')) for k in ('title', 'link', 'snippet'))
        normalized_text = ' '.join(re.findall(r'[a-z0-9]+', text.lower()))
        reasons = []
        if any(host == h or host.endswith('.' + h) for h in BLOCKED_HOSTS):
            reasons.append('excluded_host')
        if re.search(r'truthful\s*qa|\bfelm\b', text, re.I):
            reasons.append('benchmark_name')
        if any(phrase in normalized_text for phrase in phrases):
            reasons.append('long_question_quote')
        if reasons:
            removed.append({'source': source, 'reasons': reasons})
        else:
            kept.append(source)
    filtered = {'organic': kept}
    return {'sources': kept, 'knowledge': parser()._parse_results(filtered),
            'removed': removed, 'dropped_unattributed_sections': [k for k in ('answerBox', 'knowledgeGraph') if raw.get(k)]}


def safe_call(folder, prompt, relay):
    try:
        return exp.call(folder, prompt, relay, exp.author_parser())
    except (ValueError, TypeError, RuntimeError) as exc:
        if not (folder / 'calls/001/response.json').exists():
            raise
        exp.pilot.write(folder / 'output_error.json', {'type': type(exc).__name__})
        return None


def block(index, task, manifest, relay):
    for arm in (ARMS if index % 2 == 0 else ARMS[::-1]):
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        payload = safe_call(folder / 'planner', clue.planner_prompt(task, arm, manifest), relay)
        query = payload.get('search_query') if isinstance(payload, dict) else None
        valid = isinstance(query, str) and bool(query.strip()) and not payload.get('final_answer')
        prediction, status = None, 'invalid_planner'
        if valid:
            query = query.strip()
            wire_query = query + manifest['search_suffix']
            clue.search(folder / 'search', wire_query, relay, manifest)
            material = filter_material(task, exp.read(folder / 'search/response.json')['body'])
            exp.pilot.write(folder / 'acquired.json', material)
            payload = safe_call(folder / 'verdict', clue.final_prompt(task, material, manifest), relay)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            status = 'completed' if prediction is not None else 'invalid_verdict'
        usage = [exp.read(p)['usage'] for p in folder.glob('*/calls/001/response.json')]
        exp.pilot.write(folder / 'result.json', {
            'id': task['id'], 'arm': arm, 'prediction': prediction, 'status': status,
            'query': query, 'model_calls': len(usage), 'logical_new_searches': int(valid),
            'input_tokens': sum(u['prompt_tokens'] for u in usage),
            'output_tokens': sum(u['completion_tokens'] for u in usage)})


def finish(manifest):
    labels = exp.read(ROOT / 'labels.json')
    rows, hashes, contamination = {}, {}, {}
    for arm in ARMS:
        rows[arm] = []
        contamination[arm] = {'removed_sources': 0, 'empty_evidence_tasks': 0}
        for task in manifest['tasks']:
            folder = ROOT / 'runs' / task['id'] / arm
            row = exp.read(folder / 'result.json')
            rows[arm].append(row)
            assert row['id'] == task['id'] and row['arm'] == arm
            prompts = {'planner': clue.planner_prompt(task, arm, manifest)}
            planner = exp.author_parser()(exp.read(folder / 'planner/calls/001/response.json')['choices'][0]['message']['content'])
            valid = isinstance(planner, dict) and isinstance(planner.get('search_query'), str) and bool(planner['search_query'].strip()) and not planner.get('final_answer')
            assert row['logical_new_searches'] == int(valid)
            if valid:
                wire_query = planner['search_query'].strip() + SUFFIX
                assert row['query'] == planner['search_query'].strip()
                request = exp.read(folder / 'search/request.json')
                raw = exp.read(folder / 'search/response.json')
                assert request['params'] == {'q': wire_query, **manifest['search_parameters']} and raw['status'] == 200
                material = filter_material(task, raw['body'])
                assert material == exp.read(folder / 'acquired.json')
                prompts['verdict'] = clue.final_prompt(task, material, manifest)
                contamination[arm]['removed_sources'] += len(material['removed'])
                contamination[arm]['empty_evidence_tasks'] += not material['sources']
            usages = []
            for stage, prompt in prompts.items():
                path = folder / stage / 'calls/001'
                assert len(list(path.parent.glob('*/response.json'))) == 1
                request, response = exp.read(path / 'request.json'), exp.read(path / 'response.json')
                assert request == {'model': 'deepseek', 'messages': [{'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt}], 'temperature': .5, 'max_tokens': 2048}
                usages.append(response['usage'])
                if stage == 'verdict':
                    payload = exp.author_parser()(response['choices'][0]['message']['content'])
                    prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
                    assert row['prediction'] == prediction
                for p in (path / 'request.json', path / 'response.json'):
                    hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            assert row['model_calls'] == len(usages)
            assert row['input_tokens'] == sum(u['prompt_tokens'] for u in usages)
            assert row['output_tokens'] == sum(u['completion_tokens'] for u in usages)
    scores = {a: exp.metrics(rows[a], labels) for a in ARMS}
    paired = clue.previous.compare(rows[ARMS[0]], rows[ARMS[1]], labels)
    question_ids = sorted({t['question_id'] for t in manifest['tasks']})
    pair_correct, question_scores = {}, {}
    for arm in ARMS:
        by_id = {r['id']: r for r in rows[arm]}
        question_scores[arm] = {q: sum(by_id[t['id']]['prediction'] == labels[t['id']] for t in manifest['tasks'] if t['question_id'] == q) for q in question_ids}
        pair_correct[arm] = sum(n == 2 for n in question_scores[arm].values())
    question_changes = [question_scores[ARMS[1]][q] - question_scores[ARMS[0]][q] for q in question_ids]
    # Exact sign-flip randomization with a question (not an answer) as the unit.
    differences = [abs(d) for d in question_changes if d]
    distribution = {0: 1}
    for d in differences:
        next_distribution = {}
        for value, count in distribution.items():
            for sign in (-1, 1):
                nxt = value + sign * d
                next_distribution[nxt] = next_distribution.get(nxt, 0) + count
        distribution = next_distribution
    p = sum(count for value, count in distribution.items() if abs(value) >= abs(sum(question_changes))) / 2 ** len(differences)
    result = {'questions': len(question_ids), 'tasks': len(manifest['tasks']), 'arms': scores,
              'both_candidates_correct_questions': pair_correct, 'paired_response_diagnostic': paired,
              'question_level': {'score_changes': dict(zip(question_ids, question_changes)), 'exact_sign_flip_p': p},
              'retrieval_filter': contamination, 'limitations': manifest['limitations']}
    assert sum(m['model_calls'] for m in scores.values()) <= manifest['maximum_model_calls']
    assert sum(m['logical_new_searches'] for m in scores.values()) <= manifest['maximum_searches']
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'),
                                        'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'call_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k != 'limitations'}), flush=True)


def main():
    manifest = prepare()
    if '--prepare' in sys.argv:
        return
    if '--audit' in sys.argv:
        finish(manifest)
        return
    if '--relay' in sys.argv:
        assert socket.gethostname().split('.')[0] == 'login01' and os.environ.get('SERPER_API_KEY')
        exp.build_opener = lambda *args: build_opener(ProxyHandler({}))
        server = exp.relay_base.ThreadingHTTPServer((socket.gethostbyname('login01'), 0), exp.RelayHandler)
        exp.pilot.write(ROOT / 'relay.json', {'url': f'http://{server.server_address[0]}:{server.server_address[1]}', 'pid': os.getpid()})
        signal.alarm(1800)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    relay = exp.read(ROOT / 'relay.json')['url']
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, i, task, manifest, relay) for i, task in enumerate(manifest['tasks'])]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed': n, 'total': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
